"""Trải nghiệm người nhà / người chăm sóc (vai trò viewer = thành viên gia đình, admin cũng dùng được).

- Trang chủ gia đình: mỗi camera được theo dõi một thẻ (đang theo dõi / mất kết nối, trạng thái lúc này, cảnh báo đang mở,
  lần ngã gần nhất, hồ sơ người được chăm sóc, những ai cùng theo dõi).
- Hồ sơ người được chăm sóc: tên, năm sinh, điện thoại, địa chỉ, ghi chú sức khỏe, người liên hệ - hiện trên màn hình báo động.
- Mã mời: người lắp đặt / người nhà tạo mã cho camera; người được mời tự tạo tài khoản (viewer) hoặc thêm camera vào tài khoản.
"""
import secrets
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core.config import get_settings
from ..core.db import get_db, utcnow
from ..core.security import create_access_token, hash_password
from ..models import Alert, AlertStatus, AuditLog, Camera, CameraAssignment, CareProfile, Invite, Prediction, Role, User
from ..schemas import Token
from ..services.realtime import hub
from .deps import get_current_user, get_visible_camera, visible_camera_ids
from .users import user_out

router = APIRouter(tags=["family"])
ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"      # bỏ 0/O, 1/I dễ nhầm khi đọc qua điện thoại
OPEN = (AlertStatus.SUSPECTED, AlertStatus.CONFIRMED, AlertStatus.ACKNOWLEDGED)


# ------------------------------------------------------------------ schema
class Contact(BaseModel):
    name: str = Field(max_length=128)
    phone: str = Field(max_length=32)
    relation: str | None = Field(default=None, max_length=64)


class ProfileIn(BaseModel):
    person_name: str | None = Field(default=None, max_length=128)
    birth_year: int | None = Field(default=None, ge=1900, le=2100)
    phone: str | None = Field(default=None, max_length=32)
    address: str | None = Field(default=None, max_length=512)
    medical_notes: str | None = Field(default=None, max_length=4000)
    contacts: list[Contact] = Field(default_factory=list, max_length=10)
    emergency_number: str = Field(default="115", max_length=16)


class ProfileOut(ProfileIn):
    camera_id: int
    updated_at: datetime | None = None


class InviteIn(BaseModel):
    camera_ids: list[int] = Field(min_length=1, max_length=20)
    max_uses: int = Field(default=5, ge=1, le=50)
    days: int | None = Field(default=None, ge=1, le=90)
    note: str | None = Field(default=None, max_length=255)


class RegisterIn(BaseModel):
    code: str
    full_name: str = Field(min_length=2, max_length=255)
    email: str = Field(min_length=5, max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=6, max_length=128)
    phone: str | None = Field(default=None, max_length=32)


class RedeemIn(BaseModel):
    code: str


# ------------------------------------------------------------------ tiện ích
def norm_code(code: str) -> str:
    return "".join(ch for ch in code.upper() if ch.isalnum())


def fmt_code(code: str) -> str:
    return f"{code[:4]}-{code[4:]}"


def can_edit_camera(db: Session, user: User, cam: Camera) -> bool:
    ids = visible_camera_ids(db, user)
    return ids is None or cam.id in ids


def profile_out(cam_id: int, p: CareProfile | None) -> ProfileOut:
    if p is None:
        return ProfileOut(camera_id=cam_id)
    return ProfileOut(camera_id=cam_id, person_name=p.person_name, birth_year=p.birth_year, phone=p.phone, address=p.address,
                      medical_notes=p.medical_notes, contacts=p.contacts or [], emergency_number=p.emergency_number or "115",
                      updated_at=p.updated_at)


def invite_out(db: Session, inv: Invite) -> dict:
    cams = db.scalars(select(Camera).where(Camera.id.in_(inv.camera_ids or []))).all()
    now = utcnow()
    exp = inv.expires_at if inv.expires_at.tzinfo else inv.expires_at.replace(tzinfo=now.tzinfo)
    state = "revoked" if inv.revoked else "expired" if exp < now else "used_up" if inv.uses >= inv.max_uses else "active"
    return {"id": inv.id, "code": fmt_code(inv.code), "cameras": [{"id": c.id, "name": c.name, "location": c.location} for c in cams],
            "max_uses": inv.max_uses, "uses": inv.uses, "expires_at": inv.expires_at, "note": inv.note, "state": state,
            "created_at": inv.created_at, "link_path": f"/register?code={fmt_code(inv.code)}",
            "link": (get_settings().public_url.rstrip("/") + f"/register?code={fmt_code(inv.code)}") if get_settings().public_url else None}


def _valid_invite(db: Session, code: str) -> Invite:
    inv = db.scalars(select(Invite).where(Invite.code == norm_code(code))).first()
    if inv is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Mã mời không đúng")
    out = invite_out(db, inv)
    if out["state"] != "active":
        raise HTTPException(status.HTTP_410_GONE, {"revoked": "Mã mời đã bị thu hồi", "expired": "Mã mời đã hết hạn",
                                                   "used_up": "Mã mời đã dùng hết lượt"}[out["state"]])
    return inv


def _assign(db: Session, user: User, inv: Invite) -> list[str]:
    have = set(db.scalars(select(CameraAssignment.camera_id).where(CameraAssignment.user_id == user.id)))
    added = []
    for cam in db.scalars(select(Camera).where(Camera.id.in_(inv.camera_ids or []))):
        if cam.id not in have:
            db.add(CameraAssignment(user_id=user.id, camera_id=cam.id))
            added.append(cam.name)
    inv.uses += 1
    return added


# ------------------------------------------------------------------ trang chủ gia đình
@router.get("/api/family/home")
def family_home(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ids = visible_camera_ids(db, user)
    stmt = select(Camera).order_by(Camera.name)
    if ids is not None:
        stmt = stmt.where(Camera.id.in_(ids or [-1]))
    cams = db.scalars(stmt).all()
    now = utcnow()
    week = now - timedelta(days=7)
    out = []
    for c in cams:
        pred = db.scalars(select(Prediction).where(Prediction.camera_id == c.id).order_by(Prediction.ts.desc()).limit(1)).first()
        fresh = pred is not None and (now - (pred.ts if pred.ts.tzinfo else pred.ts.replace(tzinfo=now.tzinfo))).total_seconds() < 20
        open_a = db.scalars(select(Alert).where(Alert.camera_id == c.id, Alert.status.in_(OPEN)).order_by(Alert.onset_at.desc())).first()
        falls = select(Alert).where(Alert.camera_id == c.id, Alert.confirmed_at.is_not(None))
        last_fall = db.scalars(falls.order_by(Alert.onset_at.desc()).limit(1)).first()
        n_week = db.scalar(select(func.count()).select_from(falls.where(Alert.onset_at >= week).subquery())) or 0
        members = db.scalars(select(User.full_name).join(CameraAssignment, CameraAssignment.user_id == User.id)
                             .where(CameraAssignment.camera_id == c.id, User.is_active.is_(True))).all()
        p = db.scalars(select(CareProfile).where(CareProfile.camera_id == c.id)).first()
        if open_a is not None and open_a.status in (AlertStatus.CONFIRMED, AlertStatus.ACKNOWLEDGED):
            state = "fallen"
        elif c.status != "online":
            state = "offline"
        elif open_a is not None or (fresh and pred.state in ("suspected", "fallen")):
            state = "suspected"
        elif fresh:
            state = "normal" if (pred.n_people or 0) > 0 else "empty"
        else:
            state = "idle"
        out.append({
            "id": c.id, "name": c.name, "location": c.location, "status": c.status, "status_message": c.status_message,
            "last_heartbeat_at": c.last_heartbeat_at, "privacy_mode": c.privacy_mode, "state": state,
            "n_people": pred.n_people if fresh else None,
            "open_alert": {"id": open_a.id, "status": open_a.status, "onset_at": open_a.onset_at, "probability": open_a.probability,
                           "acknowledged_by": open_a.acknowledged_by.full_name if open_a.acknowledged_by else None} if open_a else None,
            "last_fall_at": last_fall.onset_at if last_fall else None, "falls_7d": n_week,
            "members": list(members), "profile": profile_out(c.id, p).model_dump() if p else None,
        })
    return {"user": {"id": user.id, "full_name": user.full_name, "role": user.role},
            "open_alerts": sum(1 for x in out if x["open_alert"]), "cameras": out}


# ------------------------------------------------------------------ hồ sơ người được chăm sóc
@router.get("/api/cameras/{camera_id}/profile", response_model=ProfileOut)
def get_profile(cam: Camera = Depends(get_visible_camera), db: Session = Depends(get_db)):
    return profile_out(cam.id, db.scalars(select(CareProfile).where(CareProfile.camera_id == cam.id)).first())


@router.put("/api/cameras/{camera_id}/profile", response_model=ProfileOut)
def put_profile(body: ProfileIn, cam: Camera = Depends(get_visible_camera), db: Session = Depends(get_db),
                user: User = Depends(get_current_user)):
    p = db.scalars(select(CareProfile).where(CareProfile.camera_id == cam.id)).first()
    if p is None:
        p = CareProfile(camera_id=cam.id)
        db.add(p)
    data = body.model_dump()
    data["contacts"] = [c for c in data["contacts"] if c.get("name") or c.get("phone")]
    for k, v in data.items():
        setattr(p, k, v)
    db.add(AuditLog(user_id=user.id, action="camera.profile", target=f"camera:{cam.id}"))
    db.commit()
    db.refresh(p)
    return profile_out(cam.id, p)


# ------------------------------------------------------------------ mã mời
@router.post("/api/invites", status_code=201)
def create_invite(body: InviteIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ids = visible_camera_ids(db, user)
    cams = db.scalars(select(Camera).where(Camera.id.in_(body.camera_ids))).all()
    if not cams or len(cams) != len(set(body.camera_ids)) or (ids is not None and any(c.id not in ids for c in cams)):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Chỉ mời được người nhà vào camera bạn đang theo dõi")
    code = "".join(secrets.choice(ALPHABET) for _ in range(8))
    while db.scalars(select(Invite).where(Invite.code == code)).first():
        code = "".join(secrets.choice(ALPHABET) for _ in range(8))
    inv = Invite(code=code, camera_ids=sorted(set(body.camera_ids)), max_uses=body.max_uses, note=body.note, created_by_id=user.id,
                 expires_at=utcnow() + timedelta(days=body.days or get_settings().invite_days))
    db.add(inv)
    db.add(AuditLog(user_id=user.id, action="invite.create", target=f"invite:{fmt_code(code)}", detail={"cameras": inv.camera_ids}))
    db.commit()
    db.refresh(inv)
    return invite_out(db, inv)


@router.get("/api/invites")
def list_invites(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    stmt = select(Invite).order_by(Invite.created_at.desc()).limit(100)
    if user.role != Role.ADMIN:
        stmt = stmt.where(Invite.created_by_id == user.id)
    return [invite_out(db, i) for i in db.scalars(stmt)]


@router.delete("/api/invites/{invite_id}", status_code=204)
def revoke_invite(invite_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    inv = db.get(Invite, invite_id)
    if inv is None or (user.role != Role.ADMIN and inv.created_by_id != user.id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy mã mời")
    inv.revoked = True
    db.add(AuditLog(user_id=user.id, action="invite.revoke", target=f"invite:{fmt_code(inv.code)}"))
    db.commit()


@router.get("/api/invites/check/{code}")
def check_invite(code: str, db: Session = Depends(get_db)):
    """Công khai: kiểm tra mã trước khi đăng ký (chỉ trả tên camera, không lộ thông tin khác)."""
    inv = _valid_invite(db, code)
    cams = db.scalars(select(Camera).where(Camera.id.in_(inv.camera_ids or []))).all()
    return {"valid": True, "code": fmt_code(inv.code), "expires_at": inv.expires_at,
            "cameras": [{"name": c.name, "location": c.location} for c in cams]}


@router.post("/api/auth/register", response_model=Token, status_code=201)
def register(body: RegisterIn, db: Session = Depends(get_db)):
    inv = _valid_invite(db, body.code)
    email = body.email.strip().lower()
    if db.scalars(select(User).where(User.email == email)).first():
        raise HTTPException(status.HTTP_409_CONFLICT, "Email đã có tài khoản - hãy đăng nhập rồi dùng mã mời trong Cài đặt")
    user = User(email=email, full_name=body.full_name.strip(), phone=body.phone, role=Role.VIEWER,
                hashed_password=hash_password(body.password), last_login_at=utcnow())
    db.add(user)
    db.flush()
    added = _assign(db, user, inv)
    db.add(AuditLog(user_id=user.id, action="auth.register", target=f"invite:{fmt_code(inv.code)}", detail={"cameras": added}))
    db.commit()
    db.refresh(user)
    return Token(access_token=create_access_token(user.id, user.role), user=user_out(user))


@router.post("/api/invites/redeem")
def redeem_invite(body: RedeemIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    inv = _valid_invite(db, body.code)
    added = _assign(db, user, inv)
    db.add(AuditLog(user_id=user.id, action="invite.redeem", target=f"invite:{fmt_code(inv.code)}", detail={"cameras": added}))
    db.commit()
    hub.grant(user.id, inv.camera_ids or [])
    return {"added": added}
