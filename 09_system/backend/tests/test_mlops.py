"""MLflow (khi chưa cấu hình), số liệu Prometheus cho MLOps, tự động kích hoạt tái huấn luyện (continuous training)."""
import json
from datetime import datetime, timedelta, timezone

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.models import AuditLog, ModelVersion, OpsEvent, RetrainJob
from app.services import mlflow_sync, ops, retrain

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
    """Ngưỡng phản hồi mới do quản trị viên đặt; tắt tự động → báo "đủ phản hồi"; bật → tự bắt đầu job ngay."""
    s = get_settings()
    monkeypatch.setattr(s, "retrain_enabled", True)
    monkeypatch.setattr(retrain, "_pipeline", lambda job_id: None)   # không gọi Kaggle
    cam = client.post("/api/cameras", headers=admin, json={"name": "Phòng CT", "source_url": "replay:x.pkl"}).json()
    client.post("/api/worker/alerts", headers=WORKER, json={"key": "ct-true-01", "camera_id": cam["id"], "kind": "suspected",
                                                            "at": ts(-30), "onset_at": ts(-30), "probability": 0.8})
    clip = {"fps": 10, "onset_t": 5.0, "confirm_t": 6.5, "frames": []}
    client.post("/api/worker/alerts/ct-true-01/clip", headers=WORKER, files={"file": ("c.json", json.dumps(clip).encode(), "application/json")})
    aid = next(a["id"] for a in client.get("/api/alerts", headers=admin, params={"include_cancelled": True, "camera_id": cam["id"]}).json()["items"])
    assert client.post(f"/api/alerts/{aid}/verdict", headers=admin, json={"verdict": "true_fall"}).status_code == 200

    summ = client.get("/api/retrain/summary", headers=admin).json()
    n = summ["auto"]["new_feedback"]
    assert summ["auto"]["enabled"] is False and n >= 1 and summ["since_last_job"]["true_fall"] >= 1   # cảnh báo đúng cũng được đếm
    assert client.put("/api/retrain/config", headers=admin, json={"min_feedback": 0}).status_code == 422
    # chưa đủ ngưỡng → không làm gì
    cfg = client.put("/api/retrain/config", headers=admin, json={"min_feedback": n + 1}).json()
    assert cfg == {"auto_enabled": False, "min_feedback": n + 1}
    assert retrain.auto_check() is None
    with SessionLocal() as db:
        assert ops.open_event(db, "retrain_ready") is None
    # tắt tự động, hạ ngưỡng → sự cố "đủ phản hồi", không tự chạy
    client.put("/api/retrain/config", headers=admin, json={"min_feedback": n})
    with SessionLocal() as db:
        ready = ops.open_event(db, "retrain_ready")
        assert ready is not None and ready.data == {"new_feedback": n, "threshold": n}
        assert db.query(RetrainJob).count() == 0
    # bật tự động → job bắt đầu ngay (không chờ vòng nền, không có thời gian nghỉ)
    client.put("/api/retrain/config", headers=admin, json={"auto_enabled": True})
    with SessionLocal() as db:
        job = db.query(RetrainJob).order_by(RetrainJob.id.desc()).first()
        assert job is not None and job.report["policy"] == "all" and "fast" not in job.report
        assert "Tự động" in job.report["trigger"] and job.created_by_id is None
        assert db.query(AuditLog).filter(AuditLog.action == "retrain.auto").count() == 1
        assert ops.open_event(db, "retrain_ready") is None                  # có job → đóng sự cố
        started = db.query(OpsEvent).filter(OpsEvent.kind == "retrain_auto").order_by(OpsEvent.id.desc()).first()
        assert started is not None and started.data["job_id"] == job.id
        assert retrain.auto_check() is None                                  # đang có job chạy
        # kết quả test ngoài của mô hình gốc được dùng lại cho job sau
        prod = db.query(ModelVersion).filter(ModelVersion.stage == "production").first()
        old = {"falls_detected": 195, "falls_total": 207, "adl_alarms": 20, "adl_total": 248}
        job.base_version_id, job.status = prod.id, "rejected"
        job.report = {**job.report, "kaggle": {"holdout_confirm_1_5": {"old": old, "new": {**old, "adl_alarms": 25}}}}
        db.commit()
        assert retrain.cached_old_holdout(db, prod) is None                  # chấm trên tập khác (không có nhãn tập) → không dùng lại
        job.report = {**job.report, "kaggle": {**job.report["kaggle"], "holdout_set": retrain.HOLDOUT_SET}}
        db.commit()
        assert retrain.cached_old_holdout(db, prod) == old
        db.delete(job)                                                       # dọn để các test khác thấy danh sách job rỗng
        db.commit()
    client.put("/api/retrain/config", headers=admin, json={"auto_enabled": False, "min_feedback": 20})


def test_json_nan_safe():
    """Kết quả phân tích có NaN (khung không có người) phải ghi được vào cột JSON (PostgreSQL từ chối NaN)."""
    import json
    from app.core.db import json_dumps
    s = json_dumps({"p": float("nan"), "s": [1.0, float("inf"), {"x": -float("inf")}], "n": 2})
    assert json.loads(s) == {"p": None, "s": [1.0, None, {"x": None}], "n": 2} and "NaN" not in s
