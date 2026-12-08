"""Tác vụ nền: đánh dấu camera mất kết nối, cảnh báo vận hành, dọn dữ liệu dự đoán cũ, khởi tạo dữ liệu ban đầu."""
import asyncio
import logging
from datetime import timedelta

from sqlalchemy import delete, select

from ..core.config import get_settings
from ..core.db import SessionLocal, utcnow
from ..core.security import hash_password
from ..models import Camera, CameraMetric, FeatureSample, Prediction, Role, User
from . import registry
from .realtime import hub

log = logging.getLogger("fallguard")


def bootstrap():
    s = get_settings()
    with SessionLocal() as db:
        if db.scalars(select(User).where(User.role == Role.ADMIN)).first() is None:
            db.add(User(email=s.first_admin_email.lower(), full_name=s.first_admin_name, role=Role.ADMIN,
                        hashed_password=hash_password(s.first_admin_password)))
            db.commit()
            log.warning("Đã tạo tài khoản quản trị %s - hãy đổi mật khẩu sau khi đăng nhập", s.first_admin_email)
        # bỏ vai trò "nhân viên giám sát" (hệ thống dùng trong gia đình) → tài khoản cũ thành thành viên gia đình
        for u in db.scalars(select(User).where(User.role == Role.OPERATOR)):
            u.role = Role.VIEWER
            log.info("Chuyển %s từ operator sang thành viên gia đình", u.email)
        # job tái huấn luyện bị ngắt giữa chừng (API tắt khi đang xuất / tải lên) → lỗi, để không chặn job mới
        from ..models import RetrainJob
        for j in db.scalars(select(RetrainJob).where(RetrainJob.status.in_(("pending", "exporting", "uploading")))):
            j.status, j.finished_at = "failed", utcnow()
            j.log = (j.log or "") + "API khởi động lại khi job đang chạy dở - đánh dấu lỗi\n"
        db.commit()
        n = registry.seed_history(db)
        if n:
            log.info("Registry: khai báo %d phiên bản mô hình từ %s", n, s.models_dir)
    if s.secret_key == "dev-secret-change-me" and s.environment != "development":
        log.error("FG_SECRET_KEY đang là giá trị mặc định - KHÔNG an toàn khi triển khai thật")


def mark_offline():
    s = get_settings()
    limit = utcnow() - timedelta(seconds=s.camera_offline_seconds)
    with SessionLocal() as db:
        stale = db.scalars(select(Camera).where(Camera.status != "offline",
                                                (Camera.last_heartbeat_at.is_(None)) | (Camera.last_heartbeat_at < limit))).all()
        for c in stale:
            c.status, c.status_message = "offline", "Mất kết nối với worker"
        db.commit()
        for c in stale:
            hub.publish("camera.status", {"id": c.id, "status": "offline", "message": c.status_message}, camera_id=c.id)


def escalate():
    """Cú ngã đã xác nhận mà quá `escalate_after_seconds` chưa ai bấm "Tôi đang đến" → ghi sự kiện, báo lại (một lần)."""
    from ..models import Alert, AlertEvent, AlertStatus
    from . import alerts as alert_svc, notifier
    s = get_settings()
    limit = utcnow() - timedelta(seconds=s.escalate_after_seconds)
    with SessionLocal() as db:
        due = db.scalars(select(Alert).where(Alert.status == AlertStatus.CONFIRMED, Alert.acknowledged_at.is_(None),
                                             Alert.confirmed_at.is_not(None), Alert.confirmed_at < limit)).all()
        for a in due:
            if any(e.kind == "escalated" for e in a.events):
                continue
            mins = max(1, round(s.escalate_after_seconds / 60))
            db.add(AlertEvent(alert_id=a.id, kind="escalated", message=f"Sau {mins} phút chưa ai nhận xử lý - đã báo lại cho mọi người"))
            db.commit()
            db.refresh(a)
            alert_svc.publish(a, "alert.updated")
            hub.publish("alert.escalated", {"id": a.id, "camera_id": a.camera_id}, camera_id=a.camera_id)
            notifier.notify_escalation(a.id)


def cleanup():
    s = get_settings()
    limit = utcnow() - timedelta(days=s.prediction_retention_days)
    with SessionLocal() as db:
        for model in (Prediction, CameraMetric, FeatureSample):
            db.execute(delete(model).where(model.ts < limit))
        db.commit()


async def loop():
    n = 0
    while True:
        try:
            await asyncio.to_thread(mark_offline)
            from . import ops
            await asyncio.to_thread(ops.check_cameras)          # cảnh báo vận hành: camera mất kết nối / lỗi
            if n % 12 == 0:           # ~ mỗi phút: drift kéo dài, MLflow mất kết nối
                await asyncio.to_thread(ops.check_periodic)
            if n % 6 == 0:            # ~ mỗi 30 s: báo lại cú ngã chưa ai nhận xử lý
                await asyncio.to_thread(escalate)
            if n % 720 == 0:          # ~ mỗi giờ
                await asyncio.to_thread(cleanup)
            if n % max(1, get_settings().retrain_poll_seconds // 5) == 0:   # job tái huấn luyện đang chạy trên Kaggle
                from . import retrain
                await asyncio.to_thread(retrain.poll_once)
            if n % 6 == 0:            # ~ mỗi 30 s: đủ ngưỡng phản hồi mới → tự tái huấn luyện / báo quản trị viên
                from . import retrain
                await asyncio.to_thread(retrain.auto_check)
            if n % max(1, get_settings().mlflow_sync_seconds // 5) == 0:     # đồng bộ registry với MLflow (nếu bật)
                from . import mlflow_sync
                mlflow_sync.submit("sync")
        except Exception:
            log.exception("Lỗi tác vụ nền")
        n += 1
        await asyncio.sleep(5)
