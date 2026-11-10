"""Kiểm thử luồng chính: camera → worker gửi sự kiện → cảnh báo → người chăm sóc xử lý → phản hồi → thống kê."""
from datetime import datetime, timedelta, timezone

from .conftest import WORKER, login


def now(offset=0.0):
    return (datetime.now(timezone.utc) + timedelta(seconds=offset)).isoformat()


def test_health_and_auth(client, admin):
    assert client.get("/api/health").json()["status"] == "ok"
    assert client.get("/api/cameras").status_code == 401
    assert client.post("/api/auth/login", data={"username": "admin@test.vn", "password": "sai"}).status_code == 401
    me = client.get("/api/auth/me", headers=admin).json()
    assert me["role"] == "admin"


def test_registry_seeded(client, admin):
    mv = client.get("/api/models", headers=admin).json()
    assert len(mv) >= 1
    prod = [m for m in mv if m["stage"] == "production"]
    assert len(prod) == 1 and prod[0]["experiment"] == "M37_lag3_s7"


def test_full_alert_flow(client, admin):
    cam = client.post("/api/cameras", headers=admin, json={"name": "Phòng khách", "location": "Tầng 1",
                                                             "source_url": "0"}).json()
    other = client.post("/api/cameras", headers=admin, json={"name": "Phòng ngủ", "source_url": "1"}).json()
    r = client.post("/api/users", headers=admin, json={"email": "nguoinha@test.vn", "full_name": "Người nhà",
                                                      "password": "123456", "role": "viewer", "camera_ids": [cam["id"]]})
    assert r.status_code == 201, r.text
    viewer = login(client, "nguoinha@test.vn", "123456")

    # viewer chỉ thấy camera được gán, không thấy URL nguồn
    cams = client.get("/api/cameras", headers=viewer).json()
    assert [c["id"] for c in cams] == [cam["id"]] and cams[0]["source_url"] is None
    # thành viên gia đình tự thêm được camera của mình (rồi xóa đi để không ảnh hưởng phần sau)
    own = client.post("/api/cameras", headers=viewer, json={"name": "x", "source_url": "0"})
    assert own.status_code == 201 and own.json()["can_manage"] is True
    assert client.delete(f"/api/cameras/{own.json()['id']}", headers=viewer).status_code == 204
    assert client.patch(f"/api/cameras/{cam['id']}", headers=viewer, json={"name": "y"}).status_code == 403   # camera của admin

    # worker
    assert client.get("/api/worker/config").status_code == 401
    cfg = client.get("/api/worker/config", headers=WORKER).json()
    assert {c["id"] for c in cfg["cameras"]} >= {cam["id"], other["id"]}
    assert cfg["model"]["package_path"] == "deployed/XGB"
    hb = client.post("/api/worker/heartbeat", headers=WORKER, json={"camera_id": cam["id"], "fps": 9.5, "pose_ms": 95,
                                                                   "model_ms": 2, "n_people": 1, "kp_conf": 0.8}).json()
    assert hb["viewers"] == 0 and hb["commands"] == []
    assert client.get(f"/api/cameras/{cam['id']}", headers=admin).json()["status"] == "online"

    with client.websocket_connect(f"/api/ws?token={viewer['Authorization'][7:]}") as ws:
        ev = {"key": "k-0001", "camera_id": cam["id"], "track_id": 3, "probability": 0.81, "model_version": "fall-detector v5"}
        assert client.post("/api/worker/alerts", headers=WORKER, json={**ev, "kind": "suspected", "at": now(-3)}).status_code == 204
        msg = ws.receive_json()
        assert msg["event"] == "alert.created" and msg["data"]["status"] == "suspected"
        client.post("/api/worker/alerts", headers=WORKER, json={**ev, "kind": "confirmed", "at": now(-1.5), "probability": 0.9})
        msg = ws.receive_json()
        assert msg["data"]["status"] == "confirmed" and msg["data"]["probability"] == 0.9

    # cú ngã thứ hai bị hủy khi xác nhận tư thế (ngồi xuống nhanh)
    client.post("/api/worker/alerts", headers=WORKER, json={"key": "k-0002", "camera_id": cam["id"], "kind": "suspected", "at": now()})
    client.post("/api/worker/alerts", headers=WORKER, json={"key": "k-0002", "camera_id": cam["id"], "kind": "cancelled", "at": now(1.5)})
    # camera không được gán cho viewer
    client.post("/api/worker/alerts", headers=WORKER, json={"key": "k-0003", "camera_id": other["id"], "kind": "confirmed", "at": now()})

    lst = client.get("/api/alerts", headers=viewer).json()
    assert [a["key"] for a in lst["items"]] == ["k-0001"]          # mặc định ẩn cảnh báo đã hủy
    assert lst["total"] == 1
    assert client.get("/api/alerts", headers=viewer, params={"include_cancelled": True}).json()["total"] == 2
    keys = {a["key"] for a in client.get("/api/alerts", headers=admin, params={"size": 200}).json()["items"]}
    assert {"k-0001", "k-0003"} <= keys and "k-0002" not in keys     # admin thấy mọi camera (test khác có thể thêm cảnh báo)
    a_id = lst["items"][0]["id"]

    d = client.post(f"/api/alerts/{a_id}/acknowledge", headers=viewer).json()
    assert d["status"] == "acknowledged" and d["acknowledged_by"]["full_name"] == "Người nhà"
    d = client.post(f"/api/alerts/{a_id}/notes", headers=viewer, json={"message": "Đã gọi điện, đang tới"}).json()
    d = client.post(f"/api/alerts/{a_id}/resolve", headers=viewer, json={"note": "Đã đỡ dậy"}).json()
    assert d["status"] == "resolved" and d["resolution"] == "manual"
    kinds = [e["kind"] for e in d["events"]]
    assert kinds == ["suspected", "confirmed", "acknowledged", "note", "resolved"]
    hb = client.post("/api/worker/heartbeat", headers=WORKER, json={"camera_id": cam["id"]}).json()
    assert hb["commands"] == [{"type": "clear", "track_id": 3, "alert_key": "k-0001"}]

    d = client.post(f"/api/alerts/{a_id}/verdict", headers=viewer, json={"verdict": "true_fall"}).json()
    assert d["verdict"] == "true_fall"

    # tự đứng dậy
    client.post("/api/worker/alerts", headers=WORKER, json={"key": "k-0004", "camera_id": cam["id"], "kind": "confirmed", "at": now()})
    client.post("/api/worker/alerts", headers=WORKER, json={"key": "k-0004", "camera_id": cam["id"], "kind": "cleared", "at": now(5)})
    a4 = [a for a in client.get("/api/alerts", headers=admin).json()["items"] if a["key"] == "k-0004"][0]
    assert a4["status"] == "resolved" and a4["resolution"] == "stood_up"

    # snapshot + clip
    jpeg = b"\xff\xd8\xff\xe0" + b"0" * 100
    assert client.post("/api/worker/alerts/k-0001/snapshot", headers=WORKER, files={"file": ("s.jpg", jpeg, "image/jpeg")}).status_code == 204
    assert client.get(f"/api/alerts/{a_id}/snapshot", headers=viewer).content == jpeg
    client.post("/api/worker/alerts/k-0001/clip", headers=WORKER, files={"file": ("c.json", b'{"fps":30}', "application/json")})
    assert client.get(f"/api/alerts/{a_id}/clip", headers=viewer).json() == {"fps": 30}

    # predictions + monitoring
    items = [{"ts": now(-i), "n_people": 1, "max_prob": 0.1 if i else 0.9, "label": "fall" if i == 0 else "not_fall",
              "latency_ms": 100 + i} for i in range(30)]
    assert client.post("/api/worker/predictions", headers=WORKER, json={"camera_id": cam["id"], "items": items}).status_code == 204
    p = client.get("/api/monitoring/predictions", headers=admin, params={"camera_id": cam["id"]}).json()
    assert p["total"] == 30 and p["fall"] == 1
    assert client.get("/api/monitoring/predictions", headers=viewer).status_code == 403
    m = client.get("/api/monitoring/metrics", headers=admin, params={"camera_id": cam["id"]}).json()
    assert m["points"] and m["points"][0]["fps"] == 9.5
    q = client.get("/api/monitoring/quality", headers=admin).json()
    assert q["by_model_version"]

    ov = client.get("/api/stats/overview", headers=viewer).json()
    assert ov["cameras_total"] == 1 and ov["true_falls_7d"] == 1
    daily = client.get("/api/stats/daily", headers=admin, params={"days": 7}).json()
    assert sum(d["confirmed"] for d in daily) == 3 and sum(d["cancelled"] for d in daily) == 1
    csv = client.get("/api/alerts/export.csv", headers=admin).text
    assert "Phòng khách" in csv
    assert "fallguard_camera_up" in client.get("/metrics").text


def test_promote_rollback(client, admin):
    mv = client.get("/api/models", headers=admin).json()
    if len(mv) < 2:
        return
    old = mv[1]
    r = client.post(f"/api/models/{old['id']}/promote", headers=admin).json()
    assert r["stage"] == "production"
    cfg = client.get("/api/worker/config", headers=WORKER).json()
    assert cfg["model"]["version_id"] == old["id"]
    client.post(f"/api/models/{mv[0]['id']}/promote", headers=admin)
    audit = client.get("/api/audit", headers=admin, params={"action": "model."}).json()
    assert [a["action"] for a in audit["items"]][:2] == ["model.promote", "model.rollback"]
