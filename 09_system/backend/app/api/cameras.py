import asyncio
import re
import time

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import Response, StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core.db import get_db
from ..models import Alert, AlertStatus, AuditLog, Camera, CameraAssignment, Role, User
from ..schemas import CameraCreate, CameraOut, CameraUpdate
from ..services.realtime import commands, hub, live
from .deps import get_current_user, get_visible_camera, visible_camera_ids

router = APIRouter(prefix="/api/cameras", tags=["cameras"])


# chỉnh mô hình cho từng camera là việc kỹ thuật → chỉ quản trị viên
TECH_FIELDS = ("threshold", "confirm_seconds", "confirm_rule")


def can_manage(user: User, c: Camera) -> bool:
    """Admin quản lý mọi camera; thành viên gia đình sửa / xóa camera do chính mình thêm."""
    return user.role == Role.ADMIN or (c.created_by_id is not None and c.created_by_id == user.id)


def camera_out(db: Session, c: Camera, user: User) -> CameraOut:
    out = CameraOut.model_validate(c)
    out.can_manage = can_manage(user, c)
    if not out.can_manage:
        out.source_url = None
    out.open_alerts = db.scalar(select(func.count(Alert.id)).where(
        Alert.camera_id == c.id, Alert.status.in_([AlertStatus.CONFIRMED, AlertStatus.ACKNOWLEDGED]))) or 0
    out.viewers = live.viewers(c.id)
    out.frame_at = live.frame_at(c.id)
    return out


# thành viên gia đình chỉ nhập luồng camera (IP camera RTSP / HTTP) hoặc số webcam của máy chạy worker;
# đường dẫn file và replay:<file.pkl> (worker đọc file trên máy chủ) chỉ dành cho quản trị viên
_FAMILY_SOURCE = re.compile(r"^(rtsps?|https?)://\S+$|^\d{1,2}$", re.IGNORECASE)


def _check_tech(user: User, data: dict, body) -> None:
    if user.role == Role.ADMIN:
        return
    if any(k in body.model_fields_set and data.get(k) is not None for k in TECH_FIELDS):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Chỉ quản trị viên được chỉnh ngưỡng và cách xác nhận của mô hình")
    src = data.get("source_url")
    if src is not None and not _FAMILY_SOURCE.match(src.strip()):
        raise HTTPException(422,
                            "Nguồn camera phải là địa chỉ rtsp:// hoặc http(s):// của camera, hoặc số webcam (0, 1...)")


def _managed(db: Session, camera_id: int, user: User) -> Camera:
    c = db.get(Camera, camera_id)
    ids = visible_camera_ids(db, user)
    if c is None or (ids is not None and c.id not in ids):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy camera")
    if not can_manage(user, c):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Camera này do người khác thêm - bạn chỉ được xem")
    return c


@router.get("", response_model=list[CameraOut])
def list_cameras(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    stmt = select(Camera).order_by(Camera.id)
    ids = visible_camera_ids(db, user)
    if ids is not None:
        stmt = stmt.where(Camera.id.in_(ids))
    return [camera_out(db, c, user) for c in db.scalars(stmt)]


@router.post("", response_model=CameraOut, status_code=201)
def create_camera(body: CameraCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Admin và thành viên gia đình đều thêm được camera; camera do thành viên thêm tự gán cho người đó."""
    data = body.model_dump()
    _check_tech(user, data, body)
    c = Camera(**data, created_by_id=user.id if user.role != Role.ADMIN else None)
    db.add(c)
    db.flush()
    if user.role != Role.ADMIN:
        db.add(CameraAssignment(user_id=user.id, camera_id=c.id))
    db.add(AuditLog(user_id=user.id, action="camera.create", target=f"camera:{c.id}", detail={"name": c.name}))
    db.commit()
    commands.bump_config()
    hub.grant(user.id, [c.id])
    out = camera_out(db, c, user)
    hub.publish("camera.updated", out.model_copy(update={"source_url": None, "can_manage": False}), camera_id=c.id)
    return out


@router.get("/{camera_id}", response_model=CameraOut)
def get_camera(cam: Camera = Depends(get_visible_camera), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return camera_out(db, cam, user)


@router.patch("/{camera_id}", response_model=CameraOut)
def update_camera(camera_id: int, body: CameraUpdate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    c = _managed(db, camera_id, user)
    data = body.model_dump(exclude_unset=True)
    _check_tech(user, data, body)
    for k, v in data.items():
        setattr(c, k, v)
    if data.get("enabled") is False:
        c.status = "offline"
    db.add(AuditLog(user_id=user.id, action="camera.update", target=f"camera:{c.id}",
                    detail={k: v for k, v in data.items() if k != "source_url"}))
    db.commit()
    commands.bump_config()
    out = camera_out(db, c, user)
    hub.publish("camera.updated", out.model_copy(update={"source_url": None, "can_manage": False}), camera_id=c.id)
    return out


@router.delete("/{camera_id}", status_code=204)
def delete_camera(camera_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    c = _managed(db, camera_id, user)
    db.add(AuditLog(user_id=user.id, action="camera.delete", target=f"camera:{c.id}", detail={"name": c.name}))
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
