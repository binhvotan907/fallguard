"""MLflow (khi chưa cấu hình), số liệu Prometheus cho MLOps, tự động kích hoạt tái huấn luyện (continuous training)."""
import json
from datetime import datetime, timedelta, timezone

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.models import AuditLog, RetrainJob
from app.services import mlflow_sync, retrain

from .conftest import WORKER


def ts(offset=0.0):
    return (datetime.now(timezone.utc) + timedelta(seconds=offset)).isoformat()


def test_mlflow_disabled(client, admin):
    s = client.get("/api/mlflow/status", headers=admin).json()
    assert s["enabled"] is False and s["versions"] == {} and s["registered_model"] == "fall-detector"
    assert client.post("/api/mlflow/sync", headers=admin).status_code == 409
    mlflow_sync.submit("sync")          # không cấu hình → không làm gì, không lỗi


def test_metrics_mlops(client):
    text = client.get("/metrics").text
    assert 'fallguard_model_info{algorithm="xgboost",experiment="M37_lag3_s7"' in text
    assert "fallguard_drift_status -1.0" in text            # chưa có mẫu đặc trưng
    assert "fallguard_mlflow_up -1.0" in text


def test_auto_retrain(client, admin, monkeypatch):
    s = get_settings()
    cam = client.post("/api/cameras", headers=admin, json={"name": "Phòng CT", "source_url": "replay:x.pkl"}).json()
    client.post("/api/worker/alerts", headers=WORKER, json={"key": "ct-false-01", "camera_id": cam["id"], "kind": "suspected",
                                                            "at": ts(-30), "onset_at": ts(-30), "probability": 0.7})
    clip = {"fps": 10, "onset_t": 5.0, "confirm_t": 6.5, "frames": []}
    client.post("/api/worker/alerts/ct-false-01/clip", headers=WORKER, files={"file": ("c.json", json.dumps(clip).encode(), "application/json")})
    aid = next(a["id"] for a in client.get("/api/alerts", headers=admin, params={"include_cancelled": True, "camera_id": cam["id"]}).json()["items"])
    assert client.post(f"/api/alerts/{aid}/verdict", headers=admin, json={"verdict": "false_alarm"}).status_code == 200

    auto = client.get("/api/retrain/summary", headers=admin).json()["auto"]
    assert auto["enabled"] is False and auto["hard_since_last"] >= 1
    assert retrain.auto_check() is None                     # mặc định tắt
    monkeypatch.setattr(retrain, "_pipeline", lambda job_id: None)   # không gọi Kaggle
    monkeypatch.setattr(s, "retrain_auto", True)
    monkeypatch.setattr(s, "retrain_enabled", True)
    monkeypatch.setattr(s, "retrain_auto_min_hard", auto["hard_since_last"] + 1)
    assert retrain.auto_check() is None                     # chưa đủ mẫu khó
    monkeypatch.setattr(s, "retrain_auto_min_hard", auto["hard_since_last"])
    job_id = retrain.auto_check()
    assert job_id is not None
    assert retrain.auto_check() is None                     # đang có job chạy
    with SessionLocal() as db:
        job = db.get(RetrainJob, job_id)
        assert job.report["policy"] == "hard" and "Tự động" in job.report["trigger"] and job.created_by_id is None
        assert db.query(AuditLog).filter(AuditLog.action == "retrain.auto").count() == 1
        db.delete(job)                                      # dọn để các test khác thấy danh sách job rỗng
        db.commit()


def test_json_nan_safe():
    """Kết quả phân tích có NaN (khung không có người) phải ghi được vào cột JSON (PostgreSQL từ chối NaN)."""
    import json
    from app.core.db import json_dumps
    s = json_dumps({"p": float("nan"), "s": [1.0, float("inf"), {"x": -float("inf")}], "n": 2})
    assert json.loads(s) == {"p": None, "s": [1.0, None, {"x": None}], "n": 2} and "NaN" not in s
