"""Vòng đời một cảnh báo té ngã.

Worker (fallcore, báo 2 mức) gửi sự kiện theo `key` của từng cú ngã:
    suspected → (chờ xác nhận tư thế) → confirmed   → [người chăm sóc] acknowledged → resolved
                                     ↘ cancelled (đứng / ngồi thẳng lại)
    confirmed / acknowledged → cleared (người ngã tự đứng dậy) → resolved (resolution = stood_up)
Nếu camera tắt xác nhận tư thế (confirm_seconds = 0) worker gửi thẳng confirmed.
"""
from sqlalchemy.orm import Session, selectinload

from ..core.db import utcnow
from ..models import Alert, AlertEvent, AlertStatus, AuditLog, User
from ..schemas import AlertDetail, AlertOut, WorkerAlertEvent
from .notifier import notify_alert
from .realtime import commands, hub


def alert_out(a: Alert, detail: bool = False) -> AlertOut:
    data = AlertDetail if detail else AlertOut
    out = data.model_validate(a)
    out.has_snapshot, out.has_clip = bool(a.snapshot_path), bool(a.clip_path)
    return out


def publish(a: Alert, event: str):
    hub.publish(event, alert_out(a), camera_id=a.camera_id)


def load_alert(db: Session, alert_id: int) -> Alert | None:
    return db.get(Alert, alert_id, options=[selectinload(Alert.events).selectinload(AlertEvent.user)])


def apply_worker_event(db: Session, ev: WorkerAlertEvent) -> Alert:
    a = db.query(Alert).filter(Alert.key == ev.key).one_or_none()
    created = a is None
    if created:
        a = Alert(key=ev.key, camera_id=ev.camera_id, track_id=ev.track_id, probability=ev.probability,
                  model_version=ev.model_version, onset_at=ev.onset_at or ev.at, status=AlertStatus.SUSPECTED)
        db.add(a)
    if ev.probability is not None:
        a.probability = max(a.probability or 0.0, ev.probability)
    if ev.track_id is not None:
        a.track_id = ev.track_id

    notify, suspected_notify = False, False
    if ev.kind == "suspected" and created:
        db.add(AlertEvent(alert=a, at=ev.at, kind="suspected", message="Nghi té ngã - đang chờ xác nhận tư thế"))
        suspected_notify = True
    elif ev.kind == "confirmed" and a.status in (AlertStatus.SUSPECTED, AlertStatus.CANCELLED):
        a.status, a.confirmed_at, a.cancelled_at = AlertStatus.CONFIRMED, ev.at, None
        db.add(AlertEvent(alert=a, at=ev.at, kind="confirmed", message="Xác nhận té ngã: người đó vẫn nằm / không đứng dậy"))
        notify = True
    elif ev.kind == "cancelled" and a.status == AlertStatus.SUSPECTED:
        a.status, a.cancelled_at = AlertStatus.CANCELLED, ev.at
        db.add(AlertEvent(alert=a, at=ev.at, kind="cancelled", message="Hủy: người đó đứng / ngồi thẳng lại trong thời gian chờ"))
    elif ev.kind == "cleared" and a.status in (AlertStatus.CONFIRMED, AlertStatus.ACKNOWLEDGED):
        a.status, a.resolved_at, a.resolution = AlertStatus.RESOLVED, ev.at, "stood_up"
        db.add(AlertEvent(alert=a, at=ev.at, kind="resolved", message="Người ngã đã tự đứng dậy"))
    db.commit()
    db.refresh(a)
    publish(a, "alert.created" if created else "alert.updated")
    if notify:
        notify_alert(a.id)
    elif suspected_notify:
        notify_alert(a.id, suspected=True)
    return a


def acknowledge(db: Session, a: Alert, user: User):
    if a.status == AlertStatus.CONFIRMED:
        a.status, a.acknowledged_at, a.acknowledged_by_id = AlertStatus.ACKNOWLEDGED, utcnow(), user.id
        db.add(AlertEvent(alert=a, kind="acknowledged", user_id=user.id, message="Đã nhận cảnh báo, đang xử lý"))
        db.commit()
        publish(a, "alert.updated")


def resolve(db: Session, a: Alert, user: User, note: str | None):
    if a.status in AlertStatus.OPEN:
        if a.status == AlertStatus.CONFIRMED:
            a.acknowledged_at, a.acknowledged_by_id = utcnow(), user.id
        a.status, a.resolved_at, a.resolved_by_id, a.resolution = AlertStatus.RESOLVED, utcnow(), user.id, "manual"
        db.add(AlertEvent(alert=a, kind="resolved", user_id=user.id, message=note or "Đã xử lý xong"))
        db.commit()
        if a.track_id is not None:   # bỏ trạng thái "đã ngã" của người đó trong worker (giống phím c ở demo)
            commands.push(a.camera_id, {"type": "clear", "track_id": a.track_id, "alert_key": a.key})
        publish(a, "alert.updated")


def set_verdict(db: Session, a: Alert, user: User, verdict: str, note: str | None):
    a.verdict, a.verdict_by_id, a.verdict_at = verdict, user.id, utcnow()
    label = "Té ngã thật" if verdict == "true_fall" else "Báo nhầm"
    db.add(AlertEvent(alert=a, kind="verdict", user_id=user.id, message=label + (f" - {note}" if note else "")))
    db.add(AuditLog(user_id=user.id, action="alert.verdict", target=f"alert:{a.id}", detail={"verdict": verdict}))
    db.commit()
    if verdict == "false_alarm" and a.status in AlertStatus.OPEN:
        # báo nhầm = không có ai ngã → không còn gì phải xử lý: đóng luôn cảnh báo (và bỏ trạng thái "đã ngã" trong worker),
        # nếu không cảnh báo vẫn treo ở "đã nhận" và màn hình giám sát vẫn hiện "Té ngã"
        resolve(db, a, user, "Báo nhầm - không có ai ngã, đóng cảnh báo")
        return
    publish(a, "alert.updated")


def report_missed(db: Session, user: User, camera_id: int, start_at, end_at, note: str | None) -> Alert:
    """Người dùng báo một cú ngã mà hệ thống KHÔNG cảnh báo (bỏ sót). Ghi thành cảnh báo đã xử lý, đánh giá "té ngã thật",
    và yêu cầu worker lưu đoạn keypoint quanh thời điểm đó (bộ đệm ~90 s) làm dữ liệu tái huấn luyện."""
    import uuid
    end_at = end_at or start_at
    a = Alert(key=f"missed-{uuid.uuid4().hex[:12]}", camera_id=camera_id, status=AlertStatus.RESOLVED, onset_at=start_at,
              resolved_at=end_at, resolved_by_id=user.id, resolution="missed", verdict="true_fall", verdict_by_id=user.id,
              verdict_at=utcnow())
    db.add(a)
    db.add(AlertEvent(alert=a, kind="missed", user_id=user.id, message=note or "Báo bỏ sót: có té ngã nhưng hệ thống không cảnh báo"))
    db.add(AuditLog(user_id=user.id, action="alert.missed", target=f"camera:{camera_id}", detail={"start": start_at.isoformat()}))
    db.commit()
    db.refresh(a)
    commands.push(camera_id, {"type": "dump_clip", "alert_key": a.key, "start_at": start_at.timestamp(), "end_at": end_at.timestamp()})
    publish(a, "alert.created")
    return a


def add_note(db: Session, a: Alert, user: User, message: str):
    db.add(AlertEvent(alert=a, kind="note", user_id=user.id, message=message))
    db.commit()
    publish(a, "alert.updated")
