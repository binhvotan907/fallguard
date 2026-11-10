from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.db import get_db, utcnow
from ..core.security import create_access_token, hash_password, verify_password
from ..models import AuditLog, PushToken, User
from ..schemas import PasswordChange, ProfileUpdate, PushTokenIn, Token, UserOut
from .deps import get_current_user
from .users import user_out

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login", response_model=Token)
def login(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = db.scalars(select(User).where(User.email == form.username.strip().lower())).first()
    if user is None or not verify_password(form.password, user.hashed_password):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Email hoặc mật khẩu không đúng")
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Tài khoản đã bị khóa")
    user.last_login_at = utcnow()
    db.add(AuditLog(user_id=user.id, action="auth.login"))
    db.commit()
    return Token(access_token=create_access_token(user.id, user.role), user=user_out(user))


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user_out(user)


@router.patch("/me", response_model=UserOut)
def update_me(body: ProfileUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(user, k, v)
    db.commit()
    return user_out(user)


@router.post("/change-password", status_code=204)
def change_password(body: PasswordChange, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not verify_password(body.current_password, user.hashed_password):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Mật khẩu hiện tại không đúng")
    user.hashed_password = hash_password(body.new_password)
    db.add(AuditLog(user_id=user.id, action="auth.change_password"))
    db.commit()


@router.post("/push-tokens", status_code=204)
def register_push_token(body: PushTokenIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    tok = db.scalars(select(PushToken).where(PushToken.token == body.token)).first()
    if tok is None:
        db.add(PushToken(user_id=user.id, token=body.token, platform=body.platform, device_name=body.device_name))
    else:   # thiết bị đổi người đăng nhập
        tok.user_id, tok.device_name = user.id, body.device_name
    db.commit()


@router.delete("/push-tokens", status_code=204)
def unregister_push_token(body: PushTokenIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    tok = db.scalars(select(PushToken).where(PushToken.token == body.token, PushToken.user_id == user.id)).first()
    if tok is not None:
        db.delete(tok)
        db.commit()
