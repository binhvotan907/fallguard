"""Cảnh báo vận hành (ops): camera mất kết nối, drift kéo dài, kết quả tái huấn luyện."""
import json
from datetime import datetime, timedelta, timezone

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.models import Camera, OpsEvent, RetrainJob
from app.services import background, ops, prom, retrain

from .conftest import WORKER, login


def ts(offset=0.0):
    return (datetime.now(timezone.utc) + timedelta(seconds=offset)).isoformat()


def _open(client, admin, kind):
    return [e for e in client.get("/api/ops/events", headers=admin, params={"open_only": True}).json()["items"] if e["kind"] == kind]


def test_camera_offline_event(client, admin):
    cam = client.post("/api/cameras", headers=admin, json={"name": "Phòng OPS", "source_url": "replay:x.pkl"}).json()
    ops.check_cameras()
    assert not [e for e in _open(client, admin, "camera_offline") if e["camera_id"] == cam["id"]]   # chưa từng chạy → không báo
    client.post("/api/worker/heartbeat", headers=WORKER, json={"camera_id": cam["id"]})
    with SessionLocal() as db:                       # giả lập worker im lặng 1 phút
        c = db.get(Camera, cam["id"])
        c.last_heartbeat_at = c.last_heartbeat_at - timedelta(minutes=1)
        db.commit()
    background.mark_offline()
    ops.check_cameras()
    ops.check_cameras()                              # gọi lại không tạo trùng
    ev = [e for e in _open(client, admin, "camera_offline") if e["camera_id"] == cam["id"]]
    assert len(ev) == 1 and ev[0]["severity"] == "critical" and "Phòng OPS" in ev[0]["title"]
    text = client.get("/metrics").text
    assert 'fallguard_ops_open{kind="camera_offline",severity="critical"}' in text

    client.post("/api/worker/heartbeat", headers=WORKER, json={"camera_id": cam["id"]})
    ops.check_cameras()
    assert not [e for e in _open(client, admin, "camera_offline") if e["camera_id"] == cam["id"]]
    with SessionLocal() as db:
        e = db.get(OpsEvent, ev[0]["id"])
        assert e.resolved_at is not None and e.resolved_note == "Camera đã kết nối lại"


def test_ops_permissions_and_manual_resolve(client, admin):
    r = client.post("/api/users", headers=admin, json={"email": "ops-viewer@test.vn", "full_name": "Người nhà OPS",
                                                      "password": "123456", "role": "viewer"})
    assert r.status_code == 201
    viewer = login(client, "ops-viewer@test.vn", "123456")
    assert client.get("/api/ops/events", headers=viewer).status_code == 403
    with SessionLocal() as db:
        e = ops.raise_event(db, "test:manual", "test", "warning", "Sự cố thử")
        eid = e.id
    assert client.post(f"/api/ops/events/{eid}/resolve", headers=viewer).status_code == 403
    out = client.post(f"/api/ops/events/{eid}/resolve", headers=admin, json={"note": "Đã kiểm tra"}).json()
    assert out["resolved_at"] is not None and out["resolved_note"] == "Đã kiểm tra"


def test_drift_event(client, admin, monkeypatch):
    """Drift kéo dài → sự cố báo quản trị viên (không tự tái huấn luyện vì drift); ổn định lại → tự đóng."""
    s = get_settings()
    ops._drift["since"] = None
    monkeypatch.setattr(prom, "_drift", lambda db: (0.42, 2, 600))      # PSI trung vị 0,42 → drift
    t0 = 1_000_000.0
    ops.check_drift(now=t0)
    assert not _open(client, admin, "drift")                            # chưa kéo dài đủ
    ops.check_drift(now=t0 + (s.drift_sustain_minutes + 1) * 60)
    ev = _open(client, admin, "drift")
    assert len(ev) == 1 and ev[0]["data"]["median_psi"] == 0.42
    monkeypatch.setattr(prom, "_drift", lambda db: (0.03, 0, 600))      # ổn định trở lại → đóng sự cố
    ops.check_drift(now=t0 + 3600)
    assert not _open(client, admin, "drift")


def test_retrain_result_event(client, admin):
    with SessionLocal() as db:
        job = RetrainJob(status="running", report={})
        db.add(job)
        db.commit()
        retrain._set(db, job, "rejected", "Mô hình mới KHÔNG qua cổng chất lượng: báo nhầm tăng")
        e = db.query(OpsEvent).filter(OpsEvent.kind == "retrain_rejected").order_by(OpsEvent.id.desc()).first()
        assert e is not None and e.severity == "warning" and f"#{job.id}" in e.title
        db.delete(job)
        db.commit()
