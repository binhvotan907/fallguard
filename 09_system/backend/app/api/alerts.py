import csv
import io
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core.config import get_settings
from ..core.db import get_db
from ..models import Alert, Camera, User
from ..schemas import AlertDetail, AlertOut, MissedIn, NoteIn, Page, ResolveIn, VerdictIn
from ..services import alerts as svc
from ..services import retrain
from .deps import get_current_user, visible_camera_ids

router = APIRouter(prefix="/api/alerts", tags=["alerts"])


def _query(db: Session, user: User, status_: list[str] | None, camera_id: int | None, verdict: str | None,
           since: datetime | None, until: datetime | None, include_cancelled: bool):
    stmt = select(Alert).join(Camera)
    ids = visible_camera_ids(db, user)
    if ids is not None:
        stmt = stmt.where(Alert.camera_id.in_(ids))
    if status_:
        stmt = stmt.where(Alert.status.in_(status_))
    elif not include_cancelled:
        stmt = stmt.where(Alert.status != "cancelled")
    if camera_id:
        stmt = stmt.where(Alert.camera_id == camera_id)
    if verdict == "none":
        stmt = stmt.where(Alert.verdict.is_(None))
    elif verdict:
        stmt = stmt.where(Alert.verdict == verdict)
    if since:
        stmt = stmt.where(Alert.onset_at >= since)
    if until:
        stmt = stmt.where(Alert.onset_at < until)
    return stmt


@router.get("", response_model=Page[AlertOut])
def list_alerts(status: list[str] | None = Query(default=None), camera_id: int | None = None, verdict: str | None = None,
                since: datetime | None = None, until: datetime | None = None, include_cancelled: bool = False,
                page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=200),
                db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    stmt = _query(db, user, status, camera_id, verdict, since, until, include_cancelled)
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.order_by(Alert.onset_at.desc()).offset((page - 1) * size).limit(size)).all()
    return Page(items=[svc.alert_out(a) for a in rows], total=total, page=page, size=size)


@router.get("/export.csv")
def export_alerts(status: list[str] | None = Query(default=None), camera_id: int | None = None, verdict: str | None = None,
                  since: datetime | None = None, until: datetime | None = None, include_cancelled: bool = True,
                  db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    stmt = _query(db, user, status, camera_id, verdict, since, until, include_cancelled).order_by(Alert.onset_at)
    buf = io.StringIO()
    buf.write("﻿")   # BOM để Excel đọc đúng tiếng Việt
    w = csv.writer(buf)
    w.writerow(["id", "camera", "vi_tri", "trang_thai", "bat_dau", "xac_nhan", "nhan_xu_ly", "xu_ly_xong", "cach_xu_ly",
                "xac_suat", "danh_gia", "mo_hinh"])
    for a in db.scalars(stmt):
        w.writerow([a.id, a.camera.name, a.camera.location or "", a.status, a.onset_at.isoformat(),
                    a.confirmed_at.isoformat() if a.confirmed_at else "", a.acknowledged_at.isoformat() if a.acknowledged_at else "",
                    a.resolved_at.isoformat() if a.resolved_at else "", a.resolution or "",
                    f"{a.probability:.3f}" if a.probability is not None else "", a.verdict or "", a.model_version or ""])
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": "attachment; filename=canh_bao.csv"})


def _get(alert_id: int, db: Session, user: User) -> Alert:
    a = svc.load_alert(db, alert_id)
    ids = visible_camera_ids(db, user)
    if a is None or (ids is not None and a.camera_id not in ids):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy cảnh báo")
    return a


@router.post("/missed", response_model=AlertDetail, status_code=201)
def report_missed(body: MissedIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Báo bỏ sót: có người ngã nhưng hệ thống không cảnh báo."""
    ids = visible_camera_ids(db, user)
    if db.get(Camera, body.camera_id) is None or (ids is not None and body.camera_id not in ids):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy camera")
    a = svc.report_missed(db, user, body.camera_id, body.start_at, body.end_at, body.note)
    return svc.alert_out(svc.load_alert(db, a.id), detail=True)


@router.get("/{alert_id}", response_model=AlertDetail)
def get_alert(alert_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return svc.alert_out(_get(alert_id, db, user), detail=True)


@router.post("/{alert_id}/acknowledge", response_model=AlertDetail)
def acknowledge(alert_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    a = _get(alert_id, db, user)
    svc.acknowledge(db, a, user)
    return svc.alert_out(svc.load_alert(db, a.id), detail=True)


@router.post("/{alert_id}/resolve", response_model=AlertDetail)
def resolve(alert_id: int, body: ResolveIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    a = _get(alert_id, db, user)
    svc.resolve(db, a, user, body.note)
    return svc.alert_out(svc.load_alert(db, a.id), detail=True)


@router.post("/{alert_id}/verdict", response_model=AlertDetail)
def verdict(alert_id: int, body: VerdictIn, background: BackgroundTasks, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    a = _get(alert_id, db, user)
    svc.set_verdict(db, a, user, body.verdict, body.note)
    background.add_task(retrain.check_after_feedback)     # đủ ngưỡng phản hồi mới → tự tái huấn luyện / báo quản trị viên
    return svc.alert_out(svc.load_alert(db, a.id), detail=True)


@router.post("/{alert_id}/notes", response_model=AlertDetail)
def add_note(alert_id: int, body: NoteIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    a = _get(alert_id, db, user)
    svc.add_note(db, a, user, body.message)
    return svc.alert_out(svc.load_alert(db, a.id), detail=True)


def _media(rel: str | None) -> Path:
    root = get_settings().media_dir.resolve()
    p = (root / rel).resolve() if rel else None
    if p is None or root not in p.parents or not p.exists():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không có dữ liệu")
    return p


@router.get("/{alert_id}/snapshot")
def snapshot(alert_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return FileResponse(_media(_get(alert_id, db, user).snapshot_path), media_type="image/jpeg")


@router.get("/{alert_id}/clip")
def clip(alert_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Keypoint của người ngã quanh thời điểm ngã (JSON) để phát lại khung xương trên web / app."""
    return FileResponse(_media(_get(alert_id, db, user).clip_path), media_type="application/json")
