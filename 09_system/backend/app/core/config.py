"""Cấu hình hệ thống, đọc từ biến môi trường (tiền tố FG_) hoặc file backend/.env."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
SYSTEM_DIR = BACKEND_DIR.parent
KLTN_DIR = SYSTEM_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", env_prefix="FG_", extra="ignore")

    app_name: str = "FallGuard"
    environment: str = "development"
    database_url: str = f"sqlite:///{(BACKEND_DIR / 'data' / 'fallguard.db').as_posix()}"
    media_dir: Path = BACKEND_DIR / "data" / "media"

    secret_key: str = "dev-secret-change-me"
    access_token_minutes: int = 60 * 12
    worker_token: str = "dev-worker-token"

    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:8081"]

    first_admin_email: str = "admin@fallguard.local"
    first_admin_password: str = "admin123"
    first_admin_name: str = "Quản trị viên"

    # thư mục gói mô hình để khai báo sẵn các phiên bản vào registry lần chạy đầu
    models_dir: Path = KLTN_DIR / "05_models"
    # MLflow Tracking + Model Registry (để trống = tắt). Ví dụ http://localhost:5000 (mlops/mlflow/chay_mlflow.bat)
    mlflow_tracking_uri: str = ""
    mlflow_ui_url: str = ""                  # địa chỉ giao diện MLflow cho trình duyệt (mặc định = tracking URI)
    mlflow_registered_model: str = "fall-detector"
    mlflow_sync_seconds: int = 60            # chu kỳ đồng bộ registry hai chiều

    camera_offline_seconds: int = 15
    prediction_retention_days: int = 30
    # giám sát drift (PSI), hiệu chỉnh trên cửa sổ 600 mẫu (notebook kltn-09, 04_results/15_drift):
    # 40/40 cửa sổ MCFD → ổn định, 20/20 cửa sổ Le2i / URFD / UP-Fall → drift
    drift_feature_psi: float = 0.25      # một đặc trưng coi là lệch khi PSI vượt mức này
    drift_psi_warn: float = 0.1          # PSI trung vị → cần theo dõi
    drift_psi_alert: float = 0.2         # PSI trung vị → drift
    drift_warn_features: int = 10        # số đặc trưng lệch → cần theo dõi
    drift_alert_features: int = 15       # số đặc trưng lệch → drift
    drift_min_samples: int = 300
    # tái huấn luyện trên Kaggle (kaggle CLI đã cấu hình trên máy chạy API)
    retrain_enabled: bool = True
    kaggle_user: str = "bnhvtn"
    retrain_kernel: str = "kltn-10-retrain"
    retrain_feedback_dataset: str = "fallguard-feedback"
    retrain_production_dataset: str = "fallguard-production-model"
    retrain_holdout_exclude: str = "8,11,13,15,17"   # người UP-Fall dùng làm luồng phản hồi mô phỏng → bỏ khỏi test ngoài
    retrain_min_feedback: int = 20
    retrain_gate_val_drop: float = 0.01      # VAL PR-AUC được phép giảm tối đa
    retrain_gate_recall_drop: float = 0.01   # tỉ lệ phát hiện ngã trên tập giữ riêng được phép giảm tối đa
    retrain_poll_seconds: int = 120
    retrain_gpu: bool = True                 # kernel trên GPU T4 (CPU ~3 giờ)
    retrain_workdir: Path = BACKEND_DIR / "data" / "retrain"
    # continuous training: tự bắt đầu job (chính sách mẫu khó) khi có đủ báo nhầm + bỏ sót mới (mặc định tắt)
    retrain_auto: bool = False
    retrain_auto_min_hard: int = 20
    retrain_auto_cooldown_hours: int = 24
    # drift kéo dài + đã có ít mẫu khó → tái huấn luyện sớm hơn (ngưỡng thấp hơn retrain_auto_min_hard).
    # Drift mà chưa có phản hồi nào thì KHÔNG huấn luyện (không có nhãn mới) - chỉ báo quản trị viên.
    retrain_drift_trigger: bool = True
    retrain_drift_min_hard: int = 5
    # cảnh báo vận hành cho quản trị viên (bảng ops_events, realtime web, thông báo đẩy)
    ops_enabled: bool = True
    ops_push: bool = True
    drift_sustain_minutes: int = 30      # drift phải kéo dài bấy nhiêu phút mới báo (tránh dao động ngắn)
    # theo dõi chất lượng sau khi đổi mô hình production (so với phiên bản chạy trước đó, từ phản hồi người dùng)
    quality_watch_enabled: bool = True
    quality_watch_days: int = 14         # theo dõi trong ngần này ngày kể từ lúc đổi mô hình
    quality_baseline_days: int = 30      # phiên bản trước được đo trên tối đa ngần này ngày chạy cuối cùng của nó
    quality_min_hours: float = 24.0      # mỗi bên cần ít nhất ngần này giờ giám sát mới so sánh
    quality_fa_ratio: float = 1.5        # báo nhầm / giờ của mô hình mới ≥ ngần này lần mô hình trước → suy giảm
    quality_min_false_alarms: int = 3    # ... và có ít nhất ngần này lần báo nhầm (tránh kết luận từ 1-2 sự kiện)
    quality_min_missed: int = 2          # bỏ sót: ít nhất ngần này cú ngã bị bỏ sót ...
    quality_miss_delta: float = 0.10     # ... và tỉ lệ bỏ sót cao hơn mô hình trước ít nhất ngần này
    # kiểm thử video tải lên
    video_test_max_mb: int = 1024
    video_test_fps: float = 10.0             # tốc độ phân tích mặc định ≈ camera thật trên laptop (pose ~8-10 FPS)
    push_enabled: bool = True
    # cảnh báo xác nhận mà chưa ai bấm "Tôi đang đến" sau ngần này giây → báo lại cho mọi người nhà / nhân viên
    escalate_after_seconds: int = 120
    invite_days: int = 7                     # hạn mặc định của mã mời người nhà
    public_url: str = ""                     # địa chỉ web cho link mời (vd https://fallguard.example); trống = dùng địa chỉ trình duyệt
    expo_push_url: str = "https://exp.host/--/api/v2/push/send"

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")


@lru_cache
def get_settings() -> Settings:
    return Settings()
