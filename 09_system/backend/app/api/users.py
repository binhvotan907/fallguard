from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..core.db import get_db
from ..core.security import hash_password
from ..models import AuditLog, Camera, Role, User
from ..schemas import Page, UserCreate, UserOut, UserUpdate
from .deps import require_admin

router = APIRouter(prefix="/api/users", tags=["users"])


def user_out(u: User) -> UserOut:
    out = UserOut.model_validate(u)
    out.camera_ids = [c.id for c in u.cameras]
    return out


def _set_cameras(db: Session, u: User, ids: list[int]):
    cams = db.scalars(select(Camera).where(Camera.id.in_(ids))).all() if ids else []
    if len(cams) != len(set(ids)):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Có camera không tồn tại")
    u.cameras = list(cams)


@router.get("", response_model=Page[UserOut])
def list_users(q: str | None = None, role: str | None = None, page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=200),
               db: Session = Depends(get_db), _: User = Depends(require_admin)):
    stmt = select(User)
    if q:
        stmt = stmt.where(or_(User.full_name.ilike(f"%{q}%"), User.email.ilike(f"%{q}%"), User.phone.ilike(f"%{q}%")))
    if role:
        stmt = stmt.where(User.role == role)
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.order_by(User.id).offset((page - 1) * size).limit(size)).all()
    return Page(items=[user_out(u) for u in rows], total=total, page=page, size=size)


@router.post("", response_model=UserOut, status_code=201)
def create_user(body: UserCreate, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    email = body.email.strip().lower()
    if db.scalars(select(User).where(User.email == email)).first():
        raise HTTPException(status.HTTP_409_CONFLICT, "Email đã được sử dụng")
    u = User(email=email, full_name=body.full_name, phone=body.phone, role=body.role,
             hashed_password=hash_password(body.password))
    _set_cameras(db, u, body.camera_ids)
    db.add(u)
    db.flush()
    db.add(AuditLog(user_id=admin.id, action="user.create", target=f"user:{u.id}", detail={"email": email, "role": body.role}))
    db.commit()
    return user_out(u)


@router.get("/{user_id}", response_model=UserOut)
def get_user(user_id: int, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    u = db.get(User, user_id)
    if u is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy người dùng")
    return user_out(u)


@router.patch("/{user_id}", response_model=UserOut)
def update_user(user_id: int, body: UserUpdate, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    u = db.get(User, user_id)
    if u is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy người dùng")
    data = body.model_dump(exclude_unset=True)
    if u.id == admin.id and (data.get("role", Role.ADMIN) != Role.ADMIN or data.get("is_active") is False):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Không thể tự hạ quyền hoặc khóa chính mình")
    if "password" in data:
        pw = data.pop("password")
        if pw:
            u.hashed_password = hash_password(pw)
    if "camera_ids" in data:
        _set_cameras(db, u, data.pop("camera_ids") or [])
    for k, v in data.items():
        setattr(u, k, v)
    db.add(AuditLog(user_id=admin.id, action="user.update", target=f"user:{u.id}",
                    detail={k: v for k, v in body.model_dump(exclude_unset=True).items() if k != "password"}))
    db.commit()
    return user_out(u)


@router.delete("/{user_id}", status_code=204)
def delete_user(user_id: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    u = db.get(User, user_id)
    if u is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy người dùng")
    if u.id == admin.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Không thể xóa chính mình")
    db.add(AuditLog(user_id=admin.id, action="user.delete", target=f"user:{u.id}", detail={"email": u.email}))
    db.delete(u)
    db.commit()
