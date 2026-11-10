import secrets

from fastapi import Depends, Header, HTTPException, Query, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.config import get_settings
from ..core.db import get_db
from ..core.security import decode_access_token
from ..models import Camera, CameraAssignment, Role, User

oauth2 = OAuth2PasswordBearer(tokenUrl="/api/auth/login", auto_error=False)


def user_from_token(db: Session, token: str | None) -> User | None:
    payload = decode_access_token(token) if token else None
    if not payload:
        return None
    user = db.get(User, int(payload["sub"]))
    return user if user and user.is_active else None


def get_current_user(db: Session = Depends(get_db), token: str | None = Depends(oauth2),
                     access_token: str | None = Query(default=None, include_in_schema=False)) -> User:
    """Token qua header Authorization, hoặc ?access_token= (dùng cho <img>/MJPEG không gắn được header)."""
    user = user_from_token(db, token or access_token)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Phiên đăng nhập không hợp lệ hoặc đã hết hạn",
                            headers={"WWW-Authenticate": "Bearer"})
    return user


def require_roles(*roles: str):
    def dep(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Bạn không có quyền thực hiện thao tác này")
        return user
    return dep


require_admin = require_roles(Role.ADMIN)
require_staff = require_roles(Role.ADMIN)   # trang kỹ thuật / MLOps: chỉ quản trị viên


def visible_camera_ids(db: Session, user: User) -> list[int] | None:
    """None = xem được mọi camera (admin); thành viên gia đình chỉ xem camera mình thêm hoặc được chia sẻ."""
    if user.role == Role.ADMIN:
        return None
    return list(db.scalars(select(CameraAssignment.camera_id).where(CameraAssignment.user_id == user.id)))


def get_visible_camera(camera_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> Camera:
    cam = db.get(Camera, camera_id)
    ids = visible_camera_ids(db, user)
    if cam is None or (ids is not None and cam.id not in ids):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy camera")
    return cam


def require_worker(x_worker_token: str | None = Header(default=None)) -> None:
    if not x_worker_token or not secrets.compare_digest(x_worker_token, get_settings().worker_token):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Worker token không hợp lệ")
