"""Kiểm thử video: quản trị viên tải video (té ngã / sinh hoạt) lên, worker chạy đúng pipeline đang triển khai
(YOLO-pose → XGB → xác nhận tư thế) ở chế độ nhanh nhất, trả về sự kiện + xác suất theo thời gian + keypoint để phát lại.
Kết quả không tạo cảnh báo thật và không gửi thông báo.
"""
import shutil
import uuid
from pathlib import Path
from statistics import median
from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..core.config import get_settings
from ..core.db import get_db, utcnow
from ..models import AuditLog, User, VideoTest
from ..services import registry
from ..services.realtime import hub
from .deps import require_admin, require_staff, require_worker

router = APIRouter(prefix="/api/video-tests", tags=["video tests"])
worker = APIRouter(prefix="/api/worker/video-tests", tags=["worker"], dependencies=[Depends(require_worker)])

EXTS = {".mp4", ".mov", ".m4v", ".avi", ".mkv", ".webm"}
LabelT = Literal["fall", "adl", "unknown"]


# ------------------------------------------------------------------ đánh giá một video
def outcome(v: VideoTest) -> dict:
    """detected: có cảnh báo xác nhận, hoặc video hết khi còn đang chờ xác nhận (cách chấm 'chờ dở = ngã' như test ngoài)."""
    r = v.result or {}
    if v.status != "done":
        return {"detected": None, "correct": None}
    confirmed = r.get("first_confirmed_t") is not None
    pending_end = bool(r.get("pending_at_end"))
    detected = confirmed or pending_end
    correct = None if v.label == "unknown" else (detected if v.label == "fall" else not detected)
    return {"detected": detected, "confirmed": confirmed, "pending_end": pending_end, "correct": correct}


def out(v: VideoTest, full: bool = False) -> dict:
    r = v.result or {}
    d = {"id": v.id, "name": v.name, "note": v.note, "label": v.label, "status": v.status, "progress": round(v.progress or 0, 3),
         "size_bytes": v.size_bytes, "duration_s": v.duration_s, "model_version": v.model_version, "error": v.error,
         "settings": v.settings or {}, "created_at": v.created_at, "started_at": v.started_at, "finished_at": v.finished_at,
         "created_by": v.created_by.full_name if v.created_by else None, "has_dets": bool(v.dets_path),
         "first_suspected_t": r.get("first_suspected_t"), "first_confirmed_t": r.get("first_confirmed_t"),
         "n_confirmed": r.get("n_confirmed"), "speed_x": r.get("speed_x"), **outcome(v)}
    if full:
        d["result"] = r
    return d


def publish(v: VideoTest):
    hub.publish("video_test.updated", out(v))


def _get(db: Session, vid: int) -> VideoTest:
    v = db.get(VideoTest, vid)
    if v is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy video")
    return v


def _media(rel: str | None) -> Path:
    root = get_settings().media_dir.resolve()
    p = (root / rel).resolve() if rel else None
    if p is None or root not in p.parents or not p.exists():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không có dữ liệu")
    return p


# ------------------------------------------------------------------ API người dùng
@router.get("")
def list_tests(label: str | None = None, db: Session = Depends(get_db), _: User = Depends(require_staff)):
    stmt = select(VideoTest).order_by(VideoTest.id.desc())
    if label:
        stmt = stmt.where(VideoTest.label == label)
    return [out(v) for v in db.scalars(stmt)]


@router.get("/summary")
def summary(db: Session = Depends(get_db), _: User = Depends(require_staff)):
    rows = db.scalars(select(VideoTest)).all()
    done = [v for v in rows if v.status == "done"]
    falls = [v for v in done if v.label == "fall"]
    adl = [v for v in done if v.label == "adl"]
    speed = [v.result.get("speed_x") for v in done if (v.result or {}).get("speed_x")]
    hours = sum((v.duration_s or 0) for v in adl) / 3600
    adl_alerts = sum((v.result or {}).get("n_confirmed", 0) for v in adl)
    return {"total": len(rows), "done": len(done), "queued": sum(v.status in ("queued", "processing") for v in rows),
            "failed": sum(v.status == "failed" for v in rows),
            "falls_total": len(falls), "falls_detected": sum(bool(outcome(v)["detected"]) for v in falls),
            "falls_confirmed": sum(bool(outcome(v)["confirmed"]) for v in falls),
            "adl_total": len(adl), "adl_alarmed": sum(bool(outcome(v)["detected"]) for v in adl),
            "adl_hours": round(hours, 3), "adl_alerts": adl_alerts,
            "false_alarms_per_hour": round(adl_alerts / hours, 2) if hours > 0 else None,
            "median_speed_x": round(median(speed), 2) if speed else None}


@router.post("", status_code=201)
async def upload(file: UploadFile = File(...), label: LabelT = Form("unknown"), note: str | None = Form(None),
                 analysis_fps: float | None = Form(None), db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    s = get_settings()
    ext = Path(file.filename or "").suffix.lower()
    if ext not in EXTS:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Định dạng không hỗ trợ ({ext or 'không rõ'}) - dùng {', '.join(sorted(EXTS))}")
    rel = Path("video_tests") / f"{utcnow():%Y%m}" / f"{uuid.uuid4().hex}{ext}"
    dst = s.media_dir / rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    size, limit = 0, s.video_test_max_mb * 1024 * 1024
    with open(dst, "wb") as fh:
        while chunk := await file.read(1024 * 1024):
            size += len(chunk)
            if size > limit:
                fh.close()
                dst.unlink(missing_ok=True)
                raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, f"Video vượt quá {s.video_test_max_mb} MB")
            fh.write(chunk)
    fps = analysis_fps if analysis_fps is not None else s.video_test_fps
    v = VideoTest(name=(file.filename or rel.name)[:255], note=note, label=label, file_path=rel.as_posix(), size_bytes=size,
                  created_by_id=admin.id, settings={"analysis_fps": max(0.0, float(fps))})
    db.add(v)
    db.flush()
    db.add(AuditLog(user_id=admin.id, action="video_test.upload", target=f"video_test:{v.id}", detail={"name": v.name, "label": label}))
    db.commit()
    db.refresh(v)
    publish(v)
    return out(v)


@router.get("/{vid}")
def get_test(vid: int, db: Session = Depends(get_db), _: User = Depends(require_staff)):
    return out(_get(db, vid), full=True)


class TestUpdate(BaseModel):
    label: LabelT | None = None
    note: str | None = Field(default=None, max_length=2000)


@router.patch("/{vid}")
def update_test(vid: int, body: TestUpdate, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    v = _get(db, vid)
    if body.label is not None:
        v.label = body.label
    if body.note is not None:
        v.note = body.note
    db.commit()
    publish(v)
    return out(v, full=True)


@router.post("/{vid}/rerun")
def rerun(vid: int, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    """Chạy lại (vd sau khi triển khai mô hình mới)."""
    v = _get(db, vid)
    if v.status == "processing" and v.started_at and v.started_at > utcnow() - timedelta(minutes=15):
        raise HTTPException(status.HTTP_409_CONFLICT, "Video đang được xử lý")
    v.status, v.progress, v.result, v.error, v.started_at, v.finished_at = "queued", 0.0, {}, None, None, None
    db.commit()
    publish(v)
    return out(v)


@router.delete("/{vid}", status_code=204)
def delete_test(vid: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    v = _get(db, vid)
    root = get_settings().media_dir
    for rel in (v.file_path, v.dets_path, (v.result or {}).get("playback")):
        if rel:
            (root / rel).unlink(missing_ok=True)
    db.add(AuditLog(user_id=admin.id, action="video_test.delete", target=f"video_test:{v.id}", detail={"name": v.name}))
    db.delete(v)
    db.commit()
    hub.publish("video_test.deleted", {"id": vid})


@router.get("/{vid}/video")
def video(vid: int, db: Session = Depends(get_db), _: User = Depends(require_staff)):
    v = _get(db, vid)
    play = (v.result or {}).get("playback")          # bản H.264 worker chuyển sẵn (trình duyệt nào cũng phát được)
    if play and (get_settings().media_dir / play).exists():
        return FileResponse(_media(play), media_type="video/mp4")
    ext = Path(v.file_path).suffix.lower()
    mt = {".mp4": "video/mp4", ".m4v": "video/mp4", ".mov": "video/quicktime", ".webm": "video/webm", ".mkv": "video/x-matroska",
          ".avi": "video/x-msvideo"}.get(ext, "application/octet-stream")
    return FileResponse(_media(v.file_path), media_type=mt)   # hỗ trợ Range (tua video trên trình duyệt / iOS)


@router.get("/{vid}/dets")
def dets(vid: int, db: Session = Depends(get_db), _: User = Depends(require_staff)):
    return FileResponse(_media(_get(db, vid).dets_path), media_type="application/json")


# ------------------------------------------------------------------ API worker
@worker.post("/claim")
def claim(db: Session = Depends(get_db)):
    """Worker nhận video tiếp theo trong hàng đợi (null nếu không có)."""
    mv = registry.production(db)
    if mv is None:
        return None
    for _ in range(3):
        v = db.scalars(select(VideoTest).where(VideoTest.status == "queued").order_by(VideoTest.id)).first()
        if v is None:
            return None
        n = db.execute(update(VideoTest).where(VideoTest.id == v.id, VideoTest.status == "queued")
                       .values(status="processing", started_at=utcnow(), progress=0.0, model_version=registry.label(mv))).rowcount
        db.commit()
        if n:
            db.refresh(v)
            publish(v)
            return {"id": v.id, "name": v.name, "settings": v.settings or {},
                    "model": {"version_id": mv.id, "label": registry.label(mv), "package_path": mv.package_path, "threshold": mv.threshold}}
    return None


@worker.get("/{vid}/file")
def worker_file(vid: int, db: Session = Depends(get_db)):
    return FileResponse(_media(_get(db, vid).file_path), media_type="application/octet-stream")


class ProgressIn(BaseModel):
    progress: float = Field(ge=0, le=1)
    duration_s: float | None = None


@worker.post("/{vid}/progress", status_code=204)
def worker_progress(vid: int, body: ProgressIn, db: Session = Depends(get_db)):
    v = _get(db, vid)
    v.progress = body.progress
    if body.duration_s:
        v.duration_s = body.duration_s
    db.commit()
    publish(v)


class ResultIn(BaseModel):
    ok: bool = True
    error: str | None = None
    duration_s: float | None = None
    result: dict = {}


@worker.post("/{vid}/result", status_code=204)
def worker_result(vid: int, body: ResultIn, db: Session = Depends(get_db)):
    v = _get(db, vid)
    v.status, v.finished_at, v.progress = ("done" if body.ok else "failed"), utcnow(), 1.0 if body.ok else v.progress
    play = (v.result or {}).get("playback")
    v.error, v.result = body.error, {**body.result, **({"playback": play} if play else {})}
    if body.duration_s:
        v.duration_s = body.duration_s
    db.commit()
    publish(v)


@worker.post("/{vid}/playback", status_code=204)
async def worker_playback(vid: int, file: UploadFile = File(...), db: Session = Depends(get_db)):
    v = _get(db, vid)
    rel = Path(v.file_path).with_suffix(".play.mp4")
    p = get_settings().media_dir / rel
    with open(p, "wb") as fh:
        shutil.copyfileobj(file.file, fh)
    v.result = {**(v.result or {}), "playback": rel.as_posix()}
    db.commit()


@worker.post("/{vid}/dets", status_code=204)
async def worker_dets(vid: int, file: UploadFile = File(...), db: Session = Depends(get_db)):
    v = _get(db, vid)
    rel = Path(v.file_path).with_suffix(".dets.json")
    p = get_settings().media_dir / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "wb") as fh:
        shutil.copyfileobj(file.file, fh)
    v.dets_path = rel.as_posix()
    db.commit()
