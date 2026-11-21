"""Đánh giá "Báo nhầm" trên cảnh báo đang mở thì đóng luôn cảnh báo (không có ai ngã → không còn gì phải xử lý);
"Té ngã thật" thì cảnh báo vẫn mở cho tới khi người chăm sóc bấm "Đã xử lý"."""
from datetime import datetime, timedelta, timezone

from .conftest import WORKER


def now(dt=0.0):
    return (datetime.now(timezone.utc) + timedelta(seconds=dt)).isoformat()


def _alert(client, admin, cam_id, key):
    client.post("/api/worker/alerts", headers=WORKER, json={"key": key, "camera_id": cam_id, "kind": "confirmed", "at": now(), "track_id": 1})
    return [a for a in client.get("/api/alerts", headers=admin, params={"size": 200}).json()["items"] if a["key"] == key][0]


def test_false_alarm_verdict_closes_alert(client, admin):
    cam = client.post("/api/cameras", headers=admin, json={"name": "Bếp thử báo nhầm", "source_url": "replay:fa.pkl"}).json()
    a = _alert(client, admin, cam["id"], "fa-close-1")
    client.post(f"/api/alerts/{a['id']}/acknowledge", headers=admin)
    d = client.post(f"/api/alerts/{a['id']}/verdict", headers=admin, json={"verdict": "false_alarm"}).json()
    assert d["status"] == "resolved" and d["verdict"] == "false_alarm" and d["resolution"] == "manual"

    b = _alert(client, admin, cam["id"], "fa-close-2")
    d = client.post(f"/api/alerts/{b['id']}/verdict", headers=admin, json={"verdict": "true_fall"}).json()
    assert d["status"] == "confirmed" and d["verdict"] == "true_fall"       # ngã thật: vẫn chờ người chăm sóc xử lý
    client.delete(f"/api/cameras/{cam['id']}", headers=admin)
