"""Theo dõi chất lượng sau khi đổi mô hình production: báo nhầm tăng → sự cố cho quản trị viên; quay lại phiên bản trước → tự đóng."""
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.models import Alert, AlertStatus, ModelVersion, OpsEvent, Prediction
from app.services import ops

T_A = datetime(2020, 1, 1, tzinfo=timezone.utc)      # v cũ lên production
T_B = datetime(2020, 1, 10, tzinfo=timezone.utc)     # v mới lên production
NOW = datetime(2020, 1, 15, tzinfo=timezone.utc)     # thời điểm kiểm tra (dữ liệu năm 2020 không lẫn với các test khác)


def _seconds(db, cam_id, start, n):
    db.add_all([Prediction(camera_id=cam_id, ts=start + timedelta(seconds=i)) for i in range(n)])


def _false_alarm(db, cam_id, at, i, verdict="false_alarm"):
    db.add(Alert(key=f"mq-{at.isoformat()}-{i}", camera_id=cam_id, status=AlertStatus.RESOLVED, onset_at=at,
                 confirmed_at=at, verdict=verdict))


def test_quality_drop_after_promote_and_rollback(client, admin, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "quality_min_hours", 0.02)          # 72 giây giám sát mỗi bên là đủ cho kiểm thử
    cam = client.post("/api/cameras", headers=admin, json={"name": "Phòng chất lượng", "source_url": "replay:q.pkl"}).json()
    with SessionLocal() as db:
        saved = {mv.id: (mv.stage, mv.promoted_at) for mv in db.scalars(select(ModelVersion)).all()}
        for mv in db.scalars(select(ModelVersion)).all():
            mv.stage = "archived"
        a = ModelVersion(version=900, experiment="MQ_old", algorithm="xgboost", package_path="x/old", stage="archived", promoted_at=T_A)
        b = ModelVersion(version=901, experiment="MQ_new", algorithm="xgboost", package_path="x/new", stage="production", promoted_at=T_B)
        db.add_all([a, b])
        _seconds(db, cam["id"], T_A + timedelta(days=1), 100)   # v900: 100 giây, 1 báo nhầm
        _false_alarm(db, cam["id"], T_A + timedelta(days=2), 0)
        _seconds(db, cam["id"], T_B + timedelta(days=1), 100)   # v901: 100 giây, mới 1 báo nhầm → chưa đủ để kết luận
        _false_alarm(db, cam["id"], T_B + timedelta(days=1, hours=1), 1)
        db.commit()
        a_id, b_id = a.id, b.id
    try:
        assert ops.check_model_quality(now=NOW) is None

        with SessionLocal() as db:                              # v901 báo nhầm thêm 3 lần → 4 lần / 100 giây, gấp 4 v900
            for i in range(2, 5):
                _false_alarm(db, cam["id"], T_B + timedelta(days=2, minutes=i), i)
            db.commit()
        e = ops.check_model_quality(now=NOW)
        assert e is not None and e.kind == "model_degraded" and e.severity == "warning"
        assert e.data["prev_version_id"] == a_id and e.data["new"]["false_alarms"] == 4 and e.data["base"]["false_alarms"] == 1
        assert "v901" in e.title and "v900" in e.message
        assert ops.check_model_quality(now=NOW) is None       # đang mở → không tạo trùng
        assert ops.check_model_quality(now=T_B + timedelta(days=30)) is None   # quá thời gian theo dõi

        # quản trị viên quay lại phiên bản trước → sự cố tự đóng
        r = client.post(f"/api/models/{a_id}/promote", headers=admin)
        assert r.status_code == 200 and r.json()["stage"] == "production"
        with SessionLocal() as db:
            ev = db.get(OpsEvent, e.id)
            assert ev.resolved_at is not None and "v900" in ev.resolved_note
    finally:
        with SessionLocal() as db:
            for mv in db.scalars(select(ModelVersion)).all():
                if mv.id in (a_id, b_id):
                    db.delete(mv)
                elif mv.id in saved:
                    mv.stage, mv.promoted_at = saved[mv.id]
            for al in db.scalars(select(Alert).where(Alert.key.like("mq-%"))).all():
                db.delete(al)
            db.commit()


def test_missed_falls_trigger(client, admin, monkeypatch):
    """Bỏ sót nhiều hơn rõ rệt (dù báo nhầm không tăng) cũng là suy giảm."""
    s = get_settings()
    monkeypatch.setattr(s, "quality_min_hours", 0.02)
    cam = client.post("/api/cameras", headers=admin, json={"name": "Phòng bỏ sót", "source_url": "replay:m.pkl"}).json()
    t_a, t_b, now = T_A + timedelta(days=100), T_B + timedelta(days=100), NOW + timedelta(days=100)
    with SessionLocal() as db:
        saved = {mv.id: (mv.stage, mv.promoted_at) for mv in db.scalars(select(ModelVersion)).all()}
        for mv in db.scalars(select(ModelVersion)).all():
            mv.stage = "archived"
        a = ModelVersion(version=910, experiment="MQ_a", algorithm="xgboost", package_path="x/a", stage="archived", promoted_at=t_a)
        b = ModelVersion(version=911, experiment="MQ_b", algorithm="xgboost", package_path="x/b", stage="production", promoted_at=t_b)
        db.add_all([a, b])
        _seconds(db, cam["id"], t_a + timedelta(days=1), 100)
        for i in range(4):                                     # v910: bắt đúng 4/4 cú ngã
            _false_alarm(db, cam["id"], t_a + timedelta(days=2, minutes=i), i, verdict="true_fall")
        _seconds(db, cam["id"], t_b + timedelta(days=1), 100)
        _false_alarm(db, cam["id"], t_b + timedelta(days=2), 10, verdict="true_fall")
        for i in range(2):                                     # v911: 2 cú ngã người nhà báo bỏ sót
            at = t_b + timedelta(days=2, hours=i + 1)
            db.add(Alert(key=f"mq-missed-{i}", camera_id=cam["id"], status=AlertStatus.RESOLVED, onset_at=at,
                         resolution="missed", verdict="true_fall"))
        db.commit()
        a_id, b_id = a.id, b.id
    try:
        e = ops.check_model_quality(now=now)
        assert e is not None and e.data["new"]["missed"] == 2 and e.data["new"]["miss_rate"] > 0.6
        assert "bỏ sót" in e.message
    finally:
        with SessionLocal() as db:
            ev = ops.open_event(db, f"model_quality:{b_id}")
            if ev:
                ops.resolve(db, ev.key, "kết thúc kiểm thử")
            for mv in db.scalars(select(ModelVersion)).all():
                if mv.id in (a_id, b_id):
                    db.delete(mv)
                elif mv.id in saved:
                    mv.stage, mv.promoted_at = saved[mv.id]
            for al in db.scalars(select(Alert).where(Alert.key.like("mq-%"))).all():
                db.delete(al)
            db.commit()
