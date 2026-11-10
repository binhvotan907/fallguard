"""Gửi thông báo đẩy tới app mobile (Expo Push API) khi có cảnh báo té ngã.

Chạy ở luồng nền để không chặn API. Token hết hạn (DeviceNotRegistered) được xóa khỏi DB.
"""
import logging
import threading

import httpx
from sqlalchemy import select

from ..core.config import get_settings
from ..core.db import SessionLocal
from ..models import Alert, AlertEvent, CameraAssignment, OpsEvent, PushToken, Role, User

log = logging.getLogger("fallguard.notifier")


def recipients(db, camera_id: int, suspected: bool) -> list[User]:
    """Admin nhận mọi camera; thành viên gia đình nhận camera của mình / được chia sẻ."""
    assigned = set(db.scalars(select(CameraAssignment.user_id).where(CameraAssignment.camera_id == camera_id)))
    users = db.scalars(select(User).where(User.is_active.is_(True), User.notify_push.is_(True))).all()
    out = [u for u in users if u.role == Role.ADMIN or u.id in assigned]
    return [u for u in out if u.notify_suspected] if suspected else out


def _send(alert_id: int, suspected: bool, escalation: bool = False):
    s = get_settings()
    with SessionLocal() as db:
        alert = db.get(Alert, alert_id)
        if alert is None:
            return
        users = recipients(db, alert.camera_id, suspected)
        tokens = db.scalars(select(PushToken).where(PushToken.user_id.in_([u.id for u in users]))).all() if users else []
        if not tokens:
            return
        cam = alert.camera
        title = "⏰ CHƯA AI ĐẾN HỖ TRỢ" if escalation else "⚠️ Nghi té ngã" if suspected else "🚨 PHÁT HIỆN TÉ NGÃ"
        where = f"{cam.name}" + (f" - {cam.location}" if cam.location else "")
        body = (f"{where} - cú ngã chưa có ai nhận xử lý, hãy kiểm tra ngay" if escalation
                else f"{where} - mở ứng dụng để xem và xác nhận")
        messages = [{"to": t.token, "title": title, "body": body, "sound": "default", "priority": "high",
                     "channelId": "fall-alerts", "data": {"alert_id": alert.id, "camera_id": cam.id,
                                                          "kind": "escalation" if escalation else "alert"}}
                    for t in tokens]
        sent, removed = 0, 0
        try:
            r = httpx.post(s.expo_push_url, json=messages, timeout=10)
            r.raise_for_status()
            for t, res in zip(tokens, r.json().get("data", [])):
                if res.get("status") == "ok":
                    sent += 1
                elif res.get("details", {}).get("error") == "DeviceNotRegistered":
                    db.delete(t)
                    removed += 1
        except Exception as e:   # mất mạng / Expo lỗi: không làm hỏng luồng cảnh báo
            log.warning("Gửi push thất bại: %s", e)
            db.add(AlertEvent(alert_id=alert.id, kind="notify_failed", message=str(e)[:500]))
            db.commit()
            return
        db.add(AlertEvent(alert_id=alert.id, kind="notified",
                          message=f"Đã gửi thông báo tới {sent}/{len(tokens)} thiết bị ({len({t.user_id for t in tokens})} người)"
                          + (f", xóa {removed} token hết hạn" if removed else "")))
        db.commit()


def notify_alert(alert_id: int, suspected: bool = False):
    if not get_settings().push_enabled:
        return
    threading.Thread(target=_send, args=(alert_id, suspected), daemon=True).start()


def notify_escalation(alert_id: int):
    """Báo lại khi cú ngã đã xác nhận mà chưa ai nhận xử lý (gửi cả người tắt "nhận thông báo nghi ngã")."""
    if not get_settings().push_enabled:
        return
    threading.Thread(target=_send, args=(alert_id, False, True), daemon=True).start()


def _send_ops(event_id: int):
    """Sự cố vận hành → điện thoại của quản trị viên."""
    s = get_settings()
    with SessionLocal() as db:
        e = db.get(OpsEvent, event_id)
        if e is None:
            return
        admins = db.scalars(select(User.id).where(User.is_active.is_(True), User.notify_push.is_(True), User.role == Role.ADMIN)).all()
        tokens = db.scalars(select(PushToken).where(PushToken.user_id.in_(admins))).all() if admins else []
        if not tokens:
            return
        icon = {"critical": "🔴", "warning": "🟠"}.get(e.severity, "🔵")
        messages = [{"to": t.token, "title": f"{icon} {e.title}", "body": (e.message or "")[:200], "sound": "default",
                     "priority": "high" if e.severity == "critical" else "default", "channelId": "fall-alerts",
                     "data": {"kind": "ops", "ops_id": e.id, "camera_id": e.camera_id}} for t in tokens]
        try:
            httpx.post(s.expo_push_url, json=messages, timeout=10).raise_for_status()
        except Exception as ex:
            log.warning("Gửi push vận hành thất bại: %s", ex)


def notify_ops(event_id: int):
    s = get_settings()
    if not (s.push_enabled and s.ops_push):
        return
    threading.Thread(target=_send_ops, args=(event_id,), daemon=True).start()
