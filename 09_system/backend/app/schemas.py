from datetime import datetime
from typing import Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T")
RoleT = Literal["admin", "viewer"]
EMAIL_RE = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    size: int


# ---------- auth / users ----------
class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: "UserOut"


class UserBrief(ORM):
    id: int
    full_name: str
    email: str


class UserOut(ORM):
    id: int
    email: str
    full_name: str
    phone: str | None
    role: RoleT
    is_active: bool
    notify_push: bool
    notify_suspected: bool
    created_at: datetime
    last_login_at: datetime | None
    camera_ids: list[int] = []


class UserCreate(BaseModel):
    email: str = Field(pattern=EMAIL_RE, max_length=255)
    full_name: str = Field(min_length=1, max_length=255)
    phone: str | None = None
    password: str = Field(min_length=6, max_length=128)
    role: RoleT = "viewer"
    camera_ids: list[int] = []


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=255)
    phone: str | None = None
    role: RoleT | None = None
    is_active: bool | None = None
    password: str | None = Field(default=None, min_length=6, max_length=128)
    camera_ids: list[int] | None = None


class ProfileUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=255)
    phone: str | None = None
    notify_push: bool | None = None
    notify_suspected: bool | None = None


class PasswordChange(BaseModel):
    current_password: str
    new_password: str = Field(min_length=6, max_length=128)


class PushTokenIn(BaseModel):
    token: str = Field(min_length=10, max_length=255)
    platform: str = "expo"
    device_name: str | None = None


# ---------- cameras ----------
class CameraBase(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    location: str | None = None
    source_url: str = Field(min_length=1, max_length=1024)
    enabled: bool = True
    privacy_mode: bool = True
    threshold: float | None = Field(default=None, gt=0, lt=1)
    confirm_seconds: float = Field(default=1.5, ge=0, le=10)
    confirm_rule: Literal["k", "v0"] = "k"
    note: str | None = None


class CameraCreate(CameraBase):
    pass


class CameraUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    location: str | None = None
    source_url: str | None = Field(default=None, min_length=1, max_length=1024)
    enabled: bool | None = None
    privacy_mode: bool | None = None
    threshold: float | None = Field(default=None, gt=0, lt=1)
    confirm_seconds: float | None = Field(default=None, ge=0, le=10)
    confirm_rule: Literal["k", "v0"] | None = None
    note: str | None = None


class CameraOut(ORM):
    id: int
    name: str
    location: str | None
    source_url: str | None = None      # chỉ trả cho admin và người thêm camera (có thể chứa mật khẩu RTSP)
    created_by_id: int | None = None
    can_manage: bool = False           # người đang xem được sửa / xóa camera này
    enabled: bool
    privacy_mode: bool
    threshold: float | None
    confirm_seconds: float
    confirm_rule: str
    note: str | None
    status: str
    status_message: str | None
    last_heartbeat_at: datetime | None
    fps: float | None
    model_version: str | None
    created_at: datetime
    open_alerts: int = 0
    viewers: int = 0
    frame_at: datetime | None = None


# ---------- alerts ----------
AlertStatusT = Literal["suspected", "cancelled", "confirmed", "acknowledged", "resolved"]
VerdictT = Literal["true_fall", "false_alarm"]


class AlertEventOut(ORM):
    id: int
    at: datetime
    kind: str
    message: str | None
    user: UserBrief | None


class CameraBrief(ORM):
    id: int
    name: str
    location: str | None


class AlertOut(ORM):
    id: int
    key: str
    camera: CameraBrief
    track_id: int | None
    status: AlertStatusT
    probability: float | None
    model_version: str | None
    onset_at: datetime
    confirmed_at: datetime | None
    cancelled_at: datetime | None
    acknowledged_at: datetime | None
    acknowledged_by: UserBrief | None
    resolved_at: datetime | None
    resolved_by: UserBrief | None
    resolution: str | None
    verdict: VerdictT | None
    verdict_by: UserBrief | None
    verdict_at: datetime | None
    has_snapshot: bool = False
    has_clip: bool = False


class AlertDetail(AlertOut):
    events: list[AlertEventOut] = []


class NoteIn(BaseModel):
    message: str = Field(min_length=1, max_length=2000)


class VerdictIn(BaseModel):
    verdict: VerdictT
    note: str | None = Field(default=None, max_length=2000)


class MissedIn(BaseModel):
    camera_id: int
    start_at: datetime
    end_at: datetime | None = None
    note: str | None = Field(default=None, max_length=2000)


class ResolveIn(BaseModel):
    note: str | None = Field(default=None, max_length=2000)


# ---------- models / registry ----------
class ModelVersionOut(ORM):
    id: int
    name: str
    version: int
    experiment: str
    algorithm: str
    package_path: str
    stage: str
    threshold: float | None
    metrics: dict
    params: dict
    description: str | None
    mlflow_run_id: str | None
    created_at: datetime
    promoted_at: datetime | None


class ModelVersionUpdate(BaseModel):
    description: str | None = None


# ---------- worker ----------
class WorkerCameraConfig(BaseModel):
    id: int
    name: str
    source_url: str
    privacy_mode: bool
    threshold: float | None
    confirm_seconds: float
    confirm_rule: str


class WorkerModelConfig(BaseModel):
    version_id: int
    label: str
    package_path: str
    threshold: float | None


class WorkerConfig(BaseModel):
    cameras: list[WorkerCameraConfig]
    model: WorkerModelConfig | None


class HeartbeatIn(BaseModel):
    camera_id: int
    status: Literal["online", "error", "starting"] = "online"
    message: str | None = None
    fps: float | None = None
    pose_ms: float | None = None
    model_ms: float | None = None
    n_people: float | None = None
    kp_conf: float | None = None
    model_version: str | None = None
    frame_at: datetime | None = None     # mốc thời gian của frame vừa xử lý (biết worker đang xử lý tới đâu / trễ bao nhiêu)


class HeartbeatOut(BaseModel):
    viewers: int = 0
    commands: list[dict] = []
    config_version: int = 0


class PredictionIn(BaseModel):
    ts: datetime
    n_people: int = 0
    max_prob: float | None = None
    mean_prob: float | None = None
    label: Literal["fall", "not_fall"] = "not_fall"
    state: Literal["normal", "detecting", "suspected", "fallen"] = "normal"
    latency_ms: float | None = None


class PredictionBatch(BaseModel):
    camera_id: int
    model_version: str | None = None
    items: list[PredictionIn]


class FeatureBatch(BaseModel):
    camera_id: int
    model_version: str | None = None
    items: list[tuple[datetime, list[float | None]]]


class WorkerAlertEvent(BaseModel):
    key: str = Field(min_length=4, max_length=64)
    camera_id: int
    kind: Literal["suspected", "confirmed", "cancelled", "cleared"]
    at: datetime
    onset_at: datetime | None = None
    track_id: int | None = None
    probability: float | None = None
    model_version: str | None = None


# ---------- stats / monitoring ----------
class OverviewStats(BaseModel):
    cameras_total: int
    cameras_online: int
    open_alerts: int
    alerts_today: int
    alerts_7d: int
    false_alarms_7d: int
    true_falls_7d: int
    median_ack_seconds_7d: float | None
    model_version: str | None


class DailyCount(BaseModel):
    day: str
    confirmed: int
    cancelled: int
    false_alarm: int
    true_fall: int


Token.model_rebuild()
