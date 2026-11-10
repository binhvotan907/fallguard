"""Cảnh báo vận hành (ops alerting) cho quản trị viên.

Khác với cảnh báo té ngã (gửi người chăm sóc), đây là sự cố của chính hệ thống ML:
  - camera_offline / camera_error : worker không gửi heartbeat → camera đó KHÔNG được giám sát (nghiêm trọng)
  - drift                         : dữ liệu đầu vào khác dữ liệu huấn luyện kéo dài ≥ `drift_sustain_minutes`
  - mlflow_down                   : mất kết nối MLflow (phát hiện té ngã vẫn chạy, chỉ dừng đồng bộ registry / ghi run)
  - retrain_*                     : tự kích hoạt tái huấn luyện, kết quả cổng chất lượng, job lỗi

Mỗi sự cố có `key`; trong lúc sự cố còn mở thì không tạo trùng, hết sự cố thì tự đóng (resolved_at).
Sự kiện mới được đẩy realtime tới admin / operator trên web (WebSocket) và gửi thông báo đẩy tới điện thoại của admin.
"""
import logging
import time

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.config import get_settings
from ..core.db import SessionLocal, utcnow
from ..models import Camera, OpsEvent
from .realtime import hub

log = logging.getLogger("fallguard.ops")

_drift = {"since": None}        # thời điểm bắt đầu chuỗi trạng thái drift liên tục
_mlflow = {"down": 0}           # số lần kiểm tra liên tiếp không kết nối được MLflow


def out(e: OpsEvent) -> dict:
    return {"id": e.id, "at": e.at, "key": e.key, "kind": e.kind, "severity": e.severity, "title": e.title,
            "message": e.message, "camera_id": e.camera_id, "data": e.data or {}, "resolved_at": e.resolved_at,
            "resolved_note": e.resolved_note}


def open_event(db: Session, key: str) -> OpsEvent | None:
    return db.scalars(select(OpsEvent).where(OpsEvent.key == key, OpsEvent.resolved_at.is_(None))).first()


def raise_event(db: Session, key: str | None, kind: str, severity: str, title: str, message: str | None = None,
                camera_id: int | None = None, data: dict | None = None, push: bool | None = None) -> OpsEvent | None:
    """Tạo sự kiện (bỏ qua nếu key đang mở). key = None → sự kiện thông tin, đóng ngay."""
    if not get_settings().ops_enabled:
        return None
    if key and open_event(db, key):
        return None
    e = OpsEvent(key=key, kind=kind, severity=severity, title=title, message=message, camera_id=camera_id,
                 data=data or {}, resolved_at=None if key else utcnow())
    db.add(e)
    db.commit()
    db.refresh(e)
    log.warning("[ops/%s] %s - %s", severity, title, message or "")
    hub.publish("ops.event", out(e), staff_only=True)
    if push if push is not None else severity != "info":
        from . import notifier
        notifier.notify_ops(e.id)
    return e


def resolve(db: Session, key: str, note: str) -> OpsEvent | None:
    e = open_event(db, key)
    if e is None:
        return None
    e.resolved_at, e.resolved_note = utcnow(), note
    db.commit()
    log.info("[ops] đóng %s: %s", key, note)
    hub.publish("ops.resolved", out(e), staff_only=True)
    return e


# ------------------------------------------------------------------ các kiểm tra định kỳ (gọi từ background.loop)
def check_cameras():
    """Mỗi ~5 s, ngay sau mark_offline. Chỉ báo camera đã từng chạy (có heartbeat) và đang bật."""
    with SessionLocal() as db:
        opened = set(db.scalars(select(OpsEvent.key).where(OpsEvent.resolved_at.is_(None), OpsEvent.key.like("camera_%"))))
        for c in db.scalars(select(Camera)).all():
            k_off, k_err = f"camera_offline:{c.id}", f"camera_error:{c.id}"
            if c.status == "offline" and c.enabled and c.last_heartbeat_at is not None and k_off not in opened:
                raise_event(db, k_off, "camera_offline", "critical", f"Camera mất kết nối: {c.name}",
                            "Worker không gửi tín hiệu. Hệ thống KHÔNG phát hiện té ngã ở camera này cho tới khi kết nối lại.",
                            camera_id=c.id)
            elif c.status == "error" and c.enabled and k_err not in opened:
                raise_event(db, k_err, "camera_error", "warning", f"Camera báo lỗi: {c.name}", c.status_message, camera_id=c.id)
            if c.status == "online":
                if k_off in opened:
                    resolve(db, k_off, "Camera đã kết nối lại")
                if k_err in opened:
                    resolve(db, k_err, "Camera hoạt động bình thường")
            elif not c.enabled:
                for k in (k_off, k_err):
                    if k in opened:
                        resolve(db, k, "Camera đã tắt")


def check_drift(now: float | None = None):
    """Mỗi ~60 s. Drift phải kéo dài liên tục `drift_sustain_minutes`; ổn định trở lại thì đóng.
    "Cần theo dõi" ngắt chuỗi đếm nhưng không đóng sự kiện; chưa đủ mẫu (không có người) thì giữ nguyên."""
    from . import prom
    s = get_settings()
    now = now or time.time()
    with SessionLocal() as db:
        d = prom._drift(db)                      # (PSI trung vị, mã trạng thái, số mẫu), lưu đệm 60 s
        code = d[1] if d else -1
        if code == 2:
            _drift["since"] = _drift["since"] or now
            mins = (now - _drift["since"]) / 60
            if mins >= s.drift_sustain_minutes:
                raise_event(db, "drift", "drift", "warning", "Phát hiện drift dữ liệu đầu vào",
                            f"PSI trung vị {d[0]:.3f} trên {d[2]} mẫu gần nhất, kéo dài ≥ {s.drift_sustain_minutes} phút. "
                            "Dữ liệu camera khác dữ liệu huấn luyện: kiểm tra góc đặt camera, ánh sáng; "
                            "đánh giá các cảnh báo gần đây để có dữ liệu tái huấn luyện.",
                            data={"median_psi": d[0], "n": d[2], "minutes": round(mins)})
        elif code == 1:
            _drift["since"] = None
        elif code == 0:
            _drift["since"] = None
            resolve(db, "drift", "Dữ liệu đầu vào ổn định trở lại")


def check_mlflow():
    """Mỗi ~60 s. Mất kết nối 2 lần liên tiếp mới báo (tránh báo khi MLflow khởi động lại)."""
    from . import mlflow_sync
    st = mlflow_sync.status()
    if not st["enabled"] or st["reachable"] is None:
        return
    with SessionLocal() as db:
        if st["reachable"]:
            _mlflow["down"] = 0
            resolve(db, "mlflow_down", "Đã kết nối lại MLflow")
            return
        _mlflow["down"] += 1
        if _mlflow["down"] >= 2:
            raise_event(db, "mlflow_down", "mlflow_down", "warning", "Mất kết nối MLflow",
                        f"{st['tracking_uri']}: {st['error'] or 'không phản hồi'}. Phát hiện té ngã vẫn chạy bình thường; "
                        "tạm dừng đồng bộ registry và ghi run cho tới khi kết nối lại.")


def check_periodic():
    for f in (check_drift, check_mlflow):
        try:
            f()
        except Exception:
            log.exception("ops: kiểm tra %s lỗi", f.__name__)


# ------------------------------------------------------------------ tái huấn luyện
def retrain_result(db: Session, job, status: str, msg: str | None):
    title = {"passed": f"Job tái huấn luyện #{job.id}: mô hình mới QUA cổng chất lượng - chờ duyệt",
             "rejected": f"Job tái huấn luyện #{job.id}: mô hình mới bị cổng chất lượng TỪ CHỐI",
             "failed": f"Job tái huấn luyện #{job.id} lỗi"}[status]
    raise_event(db, None, f"retrain_{status}", "info" if status == "passed" else "warning", title, msg,
                data={"job_id": job.id}, push=True)


def retrain_started(db: Session, job, reason: str):
    raise_event(db, None, "retrain_auto", "info", f"Tự động bắt đầu tái huấn luyện (job #{job.id})", reason,
                data={"job_id": job.id}, push=True)
