import asyncio
import time

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import Response, StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core.db import get_db
from ..models import Alert, AlertStatus, AuditLog, Camera, Role, User
from ..schemas import CameraCreate, CameraOut, CameraUpdate
from ..services.realtime import commands, hub, live
from .deps import get_current_user, get_visible_camera, require_admin, visible_camera_ids

router = APIRouter(prefix="/api/cameras", tags=["cameras"])


def camera_out(db: Session, c: Camera, user: User) -> CameraOut:
    out = CameraOut.model_validate(c)
    if user.role != Role.ADMIN:
        out.source_url = None
    out.open_alerts = db.scalar(select(func.count(Alert.id)).where(
        Alert.camera_id == c.id, Alert.status.in_([AlertStatus.CONFIRMED, AlertStatus.ACKNOWLEDGED]))) or 0
    out.viewers = live.viewers(c.id)
    out.frame_at = live.frame_at(c.id)
    return out


@router.get("", response_model=list[CameraOut])
def list_cameras(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    stmt = select(Camera).order_by(Camera.id)
    ids = visible_camera_ids(db, user)
    if ids is not None:
        stmt = stmt.where(Camera.id.in_(ids))
    return [camera_out(db, c, user) for c in db.scalars(stmt)]


@router.post("", response_model=CameraOut, status_code=201)
def create_camera(body: CameraCreate, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    c = Camera(**body.model_dump())
    db.add(c)
    db.flush()
    db.add(AuditLog(user_id=admin.id, action="camera.create", target=f"camera:{c.id}", detail={"name": c.name}))
    db.commit()
    commands.bump_config()
    out = camera_out(db, c, admin)
    hub.publish("camera.updated", out, camera_id=c.id)
    return out


@router.get("/{camera_id}", response_model=CameraOut)
def get_camera(cam: Camera = Depends(get_visible_camera), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return camera_out(db, cam, user)


@router.patch("/{camera_id}", response_model=CameraOut)
def update_camera(camera_id: int, body: CameraUpdate, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    c = db.get(Camera, camera_id)
    if c is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy camera")
    data = body.model_dump(exclude_unset=True)
    for k, v in data.items():
        setattr(c, k, v)
    if data.get("enabled") is False:
        c.status = "offline"
    db.add(AuditLog(user_id=admin.id, action="camera.update", target=f"camera:{c.id}",
                    detail={k: v for k, v in data.items() if k != "source_url"}))
    db.commit()
    commands.bump_config()
    out = camera_out(db, c, admin)
    hub.publish("camera.updated", out, camera_id=c.id)
    return out


@router.delete("/{camera_id}", status_code=204)
def delete_camera(camera_id: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    c = db.get(Camera, camera_id)
    if c is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy camera")
    db.add(AuditLog(user_id=admin.id, action="camera.delete", target=f"camera:{c.id}", detail={"name": c.name}))
    db.delete(c)
    db.commit()
    commands.bump_config()
    hub.publish("camera.deleted", {"id": camera_id}, camera_id=camera_id)


@router.get("/{camera_id}/snapshot")
def latest_frame(cam: Camera = Depends(get_visible_camera)):
    jpeg, ts = live.latest(cam.id)
    if jpeg is None or time.time() - ts > 10:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Chưa có hình ảnh - camera chưa kết nối hoặc chưa có người xem")
    return Response(jpeg, media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@router.get("/{camera_id}/live")
async def live_stream(request: Request, cam: Camera = Depends(get_visible_camera)):
    """MJPEG: <img src="/api/cameras/1/live?access_token=..."> - worker chỉ gửi ảnh khi có người xem.
    Camera ở chế độ riêng tư: ảnh là khung xương trên nền tối, không có hình người thật."""
    cam_id = cam.id
    boundary = "frame"

    async def gen():
        live.add_viewer(cam_id, +1)
        last_ts = 0.0
        try:
            while not await request.is_disconnected():
                jpeg, ts = live.latest(cam_id)
                if jpeg is not None and ts > last_ts:
                    last_ts = ts
                    yield (f"--{boundary}\r\nContent-Type: image/jpeg\r\nContent-Length: {len(jpeg)}\r\n\r\n").encode() + jpeg + b"\r\n"
                await asyncio.sleep(0.02)
        finally:
            live.add_viewer(cam_id, -1)

    return StreamingResponse(gen(), media_type=f"multipart/x-mixed-replace; boundary={boundary}",
                             headers={"Cache-Control": "no-store"})
