"""Lược đồ cơ sở dữ liệu.

Nhóm bảng:
- người dùng / phân quyền: users, camera_assignments, push_tokens, audit_logs
- camera và vận hành: cameras, camera_metrics
- kết quả dự đoán: predictions (tóm tắt mỗi giây), alerts + alert_events (sự kiện té ngã và lịch sử xử lý)
- MLOps: model_versions (registry), feature_samples (giám sát drift), retrain_jobs, ops_events (cảnh báo vận hành)
"""
from datetime import datetime

from sqlalchemy import JSON, Boolean, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .core.db import Base, UTCDateTime, utcnow


class Role:
    """Hệ thống dùng trong gia đình: 1 quản trị viên + các thành viên gia đình."""
    ADMIN = "admin"          # quản trị: mọi camera, quản lý thành viên, mô hình, MLOps
    VIEWER = "viewer"        # thành viên gia đình: tự thêm camera của mình, xem camera được chia sẻ, xử lý cảnh báo
    OPERATOR = "operator"    # vai trò cũ (nhân viên giám sát) - không còn dùng, tự chuyển thành viewer khi khởi động
    ALL = (ADMIN, VIEWER)


class AlertStatus:
    SUSPECTED = "suspected"        # nghi ngã, đang chờ xác nhận tư thế
    CANCELLED = "cancelled"        # hủy: người đó đứng / ngồi thẳng trong thời gian chờ
    CONFIRMED = "confirmed"        # đã xác nhận ngã → gửi thông báo
    ACKNOWLEDGED = "acknowledged"  # người chăm sóc đã nhận, đang xử lý
    RESOLVED = "resolved"          # đã xử lý xong / người ngã tự đứng dậy
    OPEN = (SUSPECTED, CONFIRMED, ACKNOWLEDGED)


class Verdict:
    TRUE_FALL = "true_fall"
    FALSE_ALARM = "false_alarm"


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(255))
    phone: Mapped[str | None] = mapped_column(String(32))
    hashed_password: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(16), default=Role.VIEWER)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    notify_push: Mapped[bool] = mapped_column(Boolean, default=True)
    notify_suspected: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    last_login_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    cameras: Mapped[list["Camera"]] = relationship(secondary="camera_assignments", back_populates="users")


class Camera(Base):
    __tablename__ = "cameras"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(128))
    location: Mapped[str | None] = mapped_column(String(255))
    source_url: Mapped[str] = mapped_column(String(1024))          # 0 = webcam, rtsp://..., đường dẫn video
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    privacy_mode: Mapped[bool] = mapped_column(Boolean, default=True)  # chỉ lưu / hiển thị khung xương, không lưu ảnh
    threshold: Mapped[float | None] = mapped_column(Float)          # None = ngưỡng của mô hình
    confirm_seconds: Mapped[float] = mapped_column(Float, default=1.5)
    confirm_rule: Mapped[str] = mapped_column(String(8), default="k")
    note: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), default="offline")  # online / offline / error
    status_message: Mapped[str | None] = mapped_column(String(512))
    last_heartbeat_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    fps: Mapped[float | None] = mapped_column(Float)
    model_version: Mapped[str | None] = mapped_column(String(128))
    # người thêm camera (thành viên gia đình được sửa / xóa camera do mình thêm); None = admin thêm
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)

    users: Mapped[list[User]] = relationship(secondary="camera_assignments", back_populates="cameras")


class CameraAssignment(Base):
    __tablename__ = "camera_assignments"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    camera_id: Mapped[int] = mapped_column(ForeignKey("cameras.id", ondelete="CASCADE"), primary_key=True)


class Alert(Base):
    __tablename__ = "alerts"
    __table_args__ = (Index("ix_alerts_camera_onset", "camera_id", "onset_at"), Index("ix_alerts_status", "status"))

    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(64), unique=True)        # do worker sinh, để ghép các sự kiện của cùng một cú ngã
    camera_id: Mapped[int] = mapped_column(ForeignKey("cameras.id", ondelete="CASCADE"))
    track_id: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16), default=AlertStatus.SUSPECTED)
    probability: Mapped[float | None] = mapped_column(Float)
    model_version: Mapped[str | None] = mapped_column(String(128))
    onset_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    confirmed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    cancelled_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    acknowledged_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    acknowledged_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    resolved_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    resolved_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    resolution: Mapped[str | None] = mapped_column(String(32))       # stood_up / manual
    verdict: Mapped[str | None] = mapped_column(String(16))          # true_fall / false_alarm (phản hồi để tái huấn luyện)
    verdict_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    verdict_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    snapshot_path: Mapped[str | None] = mapped_column(String(512))
    clip_path: Mapped[str | None] = mapped_column(String(512))       # keypoint quanh thời điểm ngã (không có ảnh)

    camera: Mapped[Camera] = relationship()
    acknowledged_by: Mapped[User | None] = relationship(foreign_keys=[acknowledged_by_id])
    resolved_by: Mapped[User | None] = relationship(foreign_keys=[resolved_by_id])
    verdict_by: Mapped[User | None] = relationship(foreign_keys=[verdict_by_id])
    events: Mapped[list["AlertEvent"]] = relationship(back_populates="alert", order_by="AlertEvent.at",
                                                      cascade="all, delete-orphan")


class AlertEvent(Base):
    __tablename__ = "alert_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    alert_id: Mapped[int] = mapped_column(ForeignKey("alerts.id", ondelete="CASCADE"), index=True)
    at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    kind: Mapped[str] = mapped_column(String(32))   # suspected / confirmed / cancelled / notified / acknowledged / resolved / verdict / note
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    message: Mapped[str | None] = mapped_column(Text)

    alert: Mapped[Alert] = relationship(back_populates="events")
    user: Mapped[User | None] = relationship()


class Prediction(Base):
    """Tóm tắt kết quả dự đoán mỗi giây của một camera (lịch sử dự đoán)."""
    __tablename__ = "predictions"
    __table_args__ = (Index("ix_predictions_camera_ts", "camera_id", "ts"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    camera_id: Mapped[int] = mapped_column(ForeignKey("cameras.id", ondelete="CASCADE"))
    ts: Mapped[datetime] = mapped_column(UTCDateTime)
    n_people: Mapped[int] = mapped_column(Integer, default=0)
    max_prob: Mapped[float | None] = mapped_column(Float)
    mean_prob: Mapped[float | None] = mapped_column(Float)
    label: Mapped[str] = mapped_column(String(16), default="not_fall")   # fall / not_fall (theo ngưỡng)
    state: Mapped[str] = mapped_column(String(16), default="normal")     # normal / detecting / suspected / fallen
    latency_ms: Mapped[float | None] = mapped_column(Float)
    model_version: Mapped[str | None] = mapped_column(String(128))


class CameraMetric(Base):
    """Chỉ số vận hành của worker theo từng nhịp heartbeat (FPS, độ trễ từng khối)."""
    __tablename__ = "camera_metrics"
    __table_args__ = (Index("ix_camera_metrics_camera_ts", "camera_id", "ts"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    camera_id: Mapped[int] = mapped_column(ForeignKey("cameras.id", ondelete="CASCADE"))
    ts: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    fps: Mapped[float | None] = mapped_column(Float)
    pose_ms: Mapped[float | None] = mapped_column(Float)
    model_ms: Mapped[float | None] = mapped_column(Float)
    n_people: Mapped[float | None] = mapped_column(Float)
    kp_conf: Mapped[float | None] = mapped_column(Float)     # độ tin cậy keypoint trung bình (tín hiệu drift ảnh đầu vào)


class ModelVersion(Base):
    """Registry phiên bản mô hình. Đồng bộ với MLflow Model Registry nếu có cấu hình FG_MLFLOW_TRACKING_URI."""
    __tablename__ = "model_versions"
    __table_args__ = (UniqueConstraint("name", "version"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(64), default="fall-detector")
    version: Mapped[int] = mapped_column(Integer)
    experiment: Mapped[str] = mapped_column(String(128))
    algorithm: Mapped[str] = mapped_column(String(32))
    package_path: Mapped[str] = mapped_column(String(1024))
    stage: Mapped[str] = mapped_column(String(16), default="archived")   # production / staging / archived
    threshold: Mapped[float | None] = mapped_column(Float)
    metrics: Mapped[dict] = mapped_column(JSON, default=dict)
    params: Mapped[dict] = mapped_column(JSON, default=dict)
    description: Mapped[str | None] = mapped_column(Text)
    mlflow_run_id: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    promoted_at: Mapped[datetime | None] = mapped_column(UTCDateTime)


class FeatureSample(Base):
    """Mẫu đặc trưng thu từ camera (1 cửa sổ / giây khi có người) để so phân bố với dữ liệu huấn luyện (drift)."""
    __tablename__ = "feature_samples"
    __table_args__ = (Index("ix_feature_samples_camera_ts", "camera_id", "ts"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    camera_id: Mapped[int] = mapped_column(ForeignKey("cameras.id", ondelete="CASCADE"))
    ts: Mapped[datetime] = mapped_column(UTCDateTime)
    model_version: Mapped[str | None] = mapped_column(String(128))
    values: Mapped[list] = mapped_column(JSON)


class RetrainJob(Base):
    __tablename__ = "retrain_jobs"

    id: Mapped[int] = mapped_column(primary_key=True)
    status: Mapped[str] = mapped_column(String(16), default="pending")  # pending / running / succeeded / failed / rejected / promoted
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    base_version_id: Mapped[int | None] = mapped_column(ForeignKey("model_versions.id", ondelete="SET NULL"))
    candidate_version_id: Mapped[int | None] = mapped_column(ForeignKey("model_versions.id", ondelete="SET NULL"))
    n_feedback: Mapped[int] = mapped_column(Integer, default=0)
    external_ref: Mapped[str | None] = mapped_column(String(255))     # vd Kaggle kernel slug / version
    report: Mapped[dict] = mapped_column(JSON, default=dict)
    log: Mapped[str | None] = mapped_column(Text)


class PushToken(Base):
    __tablename__ = "push_tokens"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token: Mapped[str] = mapped_column(String(255), unique=True)
    platform: Mapped[str] = mapped_column(String(16), default="expo")
    device_name: Mapped[str | None] = mapped_column(String(128))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    action: Mapped[str] = mapped_column(String(64))
    target: Mapped[str | None] = mapped_column(String(128))
    detail: Mapped[dict] = mapped_column(JSON, default=dict)

    user: Mapped[User | None] = relationship()


class VideoTest(Base):
    """Kiểm thử mô hình trên video tải lên (không tạo cảnh báo thật, không gửi thông báo)."""
    __tablename__ = "video_tests"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255))                       # tên file gốc
    note: Mapped[str | None] = mapped_column(Text)
    label: Mapped[str] = mapped_column(String(16), default="unknown")    # fall / adl / unknown
    status: Mapped[str] = mapped_column(String(16), default="queued", index=True)   # queued / processing / done / failed
    progress: Mapped[float] = mapped_column(Float, default=0.0)
    file_path: Mapped[str] = mapped_column(String(512))
    dets_path: Mapped[str | None] = mapped_column(String(512))
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    duration_s: Mapped[float | None] = mapped_column(Float)
    settings: Mapped[dict] = mapped_column(JSON, default=dict)            # analysis_fps, threshold, confirm
    result: Mapped[dict] = mapped_column(JSON, default=dict)
    model_version: Mapped[str | None] = mapped_column(String(128))
    error: Mapped[str | None] = mapped_column(Text)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    created_by: Mapped[User | None] = relationship()


class CareProfile(Base):
    """Hồ sơ người được chăm sóc ở một camera: hiện trên màn hình báo động để người nhà gọi / đến ngay."""
    __tablename__ = "care_profiles"

    id: Mapped[int] = mapped_column(primary_key=True)
    camera_id: Mapped[int] = mapped_column(ForeignKey("cameras.id", ondelete="CASCADE"), unique=True)
    person_name: Mapped[str | None] = mapped_column(String(128))
    birth_year: Mapped[int | None] = mapped_column(Integer)
    phone: Mapped[str | None] = mapped_column(String(32))
    address: Mapped[str | None] = mapped_column(String(512))
    medical_notes: Mapped[str | None] = mapped_column(Text)            # bệnh nền, thuốc, dị ứng...
    contacts: Mapped[list] = mapped_column(JSON, default=list)         # [{"name", "phone", "relation"}]
    emergency_number: Mapped[str] = mapped_column(String(16), default="115")
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)


class Invite(Base):
    """Mã mời người nhà: tạo tài khoản (vai trò viewer) và được gán sẵn camera, hoặc thêm camera vào tài khoản đã có."""
    __tablename__ = "invites"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(16), unique=True, index=True)
    camera_ids: Mapped[list] = mapped_column(JSON, default=list)
    note: Mapped[str | None] = mapped_column(String(255))
    max_uses: Mapped[int] = mapped_column(Integer, default=5)
    uses: Mapped[int] = mapped_column(Integer, default=0)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class OpsEvent(Base):
    """Cảnh báo vận hành cho quản trị viên: camera mất kết nối, drift kéo dài, MLflow mất kết nối, kết quả tái huấn luyện.

    `key` dùng để chống trùng: mỗi key chỉ có một sự kiện đang mở (resolved_at = None); hết sự cố thì đóng lại.
    Sự kiện thông tin (kết quả job) không có key và được đóng ngay khi tạo.
    """
    __tablename__ = "ops_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)
    key: Mapped[str | None] = mapped_column(String(64), index=True)
    kind: Mapped[str] = mapped_column(String(32))          # camera_offline / drift / mlflow_down / retrain_* ...
    severity: Mapped[str] = mapped_column(String(16))      # info / warning / critical
    title: Mapped[str] = mapped_column(String(255))
    message: Mapped[str | None] = mapped_column(Text)
    camera_id: Mapped[int | None] = mapped_column(ForeignKey("cameras.id", ondelete="CASCADE"))
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    resolved_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    resolved_note: Mapped[str | None] = mapped_column(String(255))
