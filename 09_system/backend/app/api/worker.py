"""API nội bộ cho worker xử lý camera (xác thực bằng header X-Worker-Token)."""
import uuid
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Request, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.config import get_settings
from ..core.db import get_db, utcnow
from ..models import Alert, Camera, CameraMetric, FeatureSample, Prediction
from ..schemas import (FeatureBatch, HeartbeatIn, HeartbeatOut, PredictionBatch, WorkerAlertEvent, WorkerCameraConfig,
                       WorkerConfig, WorkerModelConfig)
from ..services import alerts as alert_svc
from ..services import registry
from ..services.realtime import commands, hub, live
from .deps import require_worker

router = APIRouter(prefix="/api/worker", tags=["worker"], dependencies=[Depends(require_worker)])


@router.get("/config", response_model=WorkerConfig)
def config(db: Session = Depends(get_db)):
    cams = db.scalars(select(Camera).where(Camera.enabled.is_(True)).order_by(Camera.id)).all()
    mv = registry.production(db)
    return WorkerConfig(
        cameras=[WorkerCameraConfig.model_validate(c, from_attributes=True) for c in cams],
        model=WorkerModelConfig(version_id=mv.id, label=registry.label(mv), package_path=mv.package_path,
                                threshold=mv.threshold) if mv else None)


@router.post("/heartbeat", response_model=HeartbeatOut)
def heartbeat(body: HeartbeatIn, db: Session = Depends(get_db)):
    cam = db.get(Camera, body.camera_id)
    if cam is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "camera không tồn tại")
    was = cam.status
    cam.status = "online" if body.status in ("online", "starting") else "error"
    cam.status_message, cam.last_heartbeat_at = body.message, utcnow()
    cam.fps, cam.model_version = body.fps, body.model_version or cam.model_version
    if body.status == "online":
        db.add(CameraMetric(camera_id=cam.id, fps=body.fps, pose_ms=body.pose_ms, model_ms=body.model_ms,
                            n_people=body.n_people, kp_conf=body.kp_conf))
    db.commit()
    if body.frame_at is not None:
        live.set_frame_at(cam.id, body.frame_at)
    if was != cam.status:
        hub.publish("camera.status", {"id": cam.id, "status": cam.status, "message": cam.status_message}, camera_id=cam.id)
    return HeartbeatOut(viewers=live.viewers(cam.id), commands=commands.pop_all(cam.id), config_version=commands.config_version)


@router.post("/predictions", status_code=204)
def predictions(body: PredictionBatch, db: Session = Depends(get_db)):
    db.add_all([Prediction(camera_id=body.camera_id, model_version=body.model_version, **p.model_dump()) for p in body.items])
    db.commit()


@router.post("/features", status_code=204)
def features(body: FeatureBatch, db: Session = Depends(get_db)):
    db.add_all([FeatureSample(camera_id=body.camera_id, model_version=body.model_version, ts=ts, values=v)
                for ts, v in body.items])
    db.commit()


@router.post("/alerts", status_code=204)
def alert_event(body: WorkerAlertEvent, db: Session = Depends(get_db)):
    if db.get(Camera, body.camera_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "camera không tồn tại")
    alert_svc.apply_worker_event(db, body)


def _save(kind: str, alert: Alert, data: bytes, ext: str) -> str:
    rel = Path(kind) / f"{alert.onset_at:%Y%m}" / f"{alert.id}_{uuid.uuid4().hex[:8]}.{ext}"
    p = get_settings().media_dir / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)
    return rel.as_posix()


@router.post("/alerts/{key}/snapshot", status_code=204)
async def alert_snapshot(key: str, file: UploadFile = File(...), db: Session = Depends(get_db)):
    a = db.scalars(select(Alert).where(Alert.key == key)).first()
    if a is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "cảnh báo không tồn tại")
    a.snapshot_path = _save("snapshots", a, await file.read(), "jpg")
    db.commit()
    alert_svc.publish(a, "alert.updated")


@router.post("/alerts/{key}/clip", status_code=204)
async def alert_clip(key: str, background: BackgroundTasks, file: UploadFile = File(...), db: Session = Depends(get_db)):
    """clip JSON: keypoint mọi người trong khoảng [onset − 10 s, xác nhận + 5 s] - dùng phát lại và làm dữ liệu tái huấn luyện."""
    a = db.scalars(select(Alert).where(Alert.key == key)).first()
    if a is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "cảnh báo không tồn tại")
    a.clip_path = _save("clips", a, await file.read(), "json")
    db.commit()
    alert_svc.publish(a, "alert.updated")
    if a.verdict is not None:       # đánh giá / báo bỏ sót có trước clip → giờ mới thành phản hồi dùng được
        from ..services import retrain
        background.add_task(retrain.check_after_feedback)


@router.post("/cameras/{camera_id}/frame", status_code=204)
async def frame(camera_id: int, request: Request):
    body = await request.body()
    if not body.startswith(b"\xff\xd8"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "cần ảnh JPEG")
    live.put(camera_id, body)
