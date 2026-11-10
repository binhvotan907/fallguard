"""Cảnh báo vận hành (ops) cho quản trị viên / nhân viên giám sát."""
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core.db import get_db, utcnow
from ..models import AuditLog, OpsEvent, User
from ..services import ops
from ..services.realtime import hub
from .deps import require_admin, require_staff

router = APIRouter(prefix="/api/ops", tags=["ops"])


@router.get("/events")
def list_events(open_only: bool = False, limit: int = Query(50, ge=1, le=200),
                db: Session = Depends(get_db), _: User = Depends(require_staff)):
    stmt = select(OpsEvent).order_by(OpsEvent.id.desc()).limit(limit)
    if open_only:
        stmt = stmt.where(OpsEvent.resolved_at.is_(None))
    items = [ops.out(e) for e in db.scalars(stmt)]
    counts = dict(db.execute(select(OpsEvent.severity, func.count(OpsEvent.id)).where(OpsEvent.resolved_at.is_(None))
                             .group_by(OpsEvent.severity)).all())
    return {"items": items, "open": {k: counts.get(k, 0) for k in ("critical", "warning", "info")}}


class ResolveIn(BaseModel):
    note: str | None = Field(None, max_length=255)


@router.post("/events/{event_id}/resolve")
def resolve_event(event_id: int, body: ResolveIn | None = None, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    """Quản trị viên đóng sự cố thủ công (ví dụ đã biết camera tạm tắt để bảo trì)."""
    e = db.get(OpsEvent, event_id)
    if e is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy sự kiện")
    if e.resolved_at is None:
        e.resolved_at = utcnow()
        e.resolved_note = (body.note if body and body.note else None) or f"Đóng thủ công bởi {admin.full_name}"
        db.add(AuditLog(user_id=admin.id, action="ops.resolve", target=f"ops:{e.id}", detail={"kind": e.kind, "title": e.title}))
        db.commit()
        hub.publish("ops.resolved", ops.out(e), staff_only=True)
    return ops.out(e)
