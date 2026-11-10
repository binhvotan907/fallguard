"""Kiểm thử video: tải lên → worker nhận → tiến độ → kết quả → đánh giá theo nhãn → tổng hợp; phân quyền."""
from .conftest import WORKER, login


def _upload(client, h, name, label):
    return client.post("/api/video-tests", headers=h, data={"label": label, "note": "test"},
                       files={"file": (name, b"\x00\x00\x00\x18ftypmp42" + b"0" * 2048, "video/mp4")})


def test_video_test_flow(client, admin):
    assert client.post("/api/video-tests", headers=admin, files={"file": ("a.txt", b"x", "text/plain")}).status_code == 400
    r1 = _upload(client, admin, "nga_1.mp4", "fall")
    r2 = _upload(client, admin, "di_lai.mov", "adl")
    assert r1.status_code == 201, r1.text
    v1, v2 = r1.json(), r2.json()
    assert v1["status"] == "queued" and v1["settings"]["analysis_fps"] == 10.0

    # trình duyệt tải video có Range (tua được)
    part = client.get(f"/api/video-tests/{v1['id']}/video", headers={**admin, "Range": "bytes=0-99"})
    assert part.status_code == 206 and len(part.content) == 100

    # worker nhận lần lượt theo thứ tự tải lên
    job = client.post("/api/worker/video-tests/claim", headers=WORKER).json()
    assert job["id"] == v1["id"] and job["model"]["package_path"]
    assert client.get(f"/api/worker/video-tests/{v1['id']}/file", headers=WORKER).content.startswith(b"\x00\x00\x00\x18ftyp")
    assert client.post(f"/api/worker/video-tests/{v1['id']}/progress", headers=WORKER, json={"progress": 0.5, "duration_s": 12.0}).status_code == 204
    assert client.get(f"/api/video-tests/{v1['id']}", headers=admin).json()["status"] == "processing"
    res = {"first_suspected_t": 4.2, "first_confirmed_t": 5.7, "n_confirmed": 1, "pending_at_end": False, "speed_x": 2.5,
           "events": [{"t": 4.2, "kind": "suspected"}, {"t": 5.7, "kind": "confirmed"}], "series": [[0.0, 0.1], [5.0, 0.9]]}
    client.post(f"/api/worker/video-tests/{v1['id']}/result", headers=WORKER, json={"ok": True, "duration_s": 12.0, "result": res})
    client.post(f"/api/worker/video-tests/{v1['id']}/dets", headers=WORKER, files={"file": ("d.json", b'{"frames":[]}', "application/json")})

    job2 = client.post("/api/worker/video-tests/claim", headers=WORKER).json()
    assert job2["id"] == v2["id"]
    client.post(f"/api/worker/video-tests/{v2['id']}/result", headers=WORKER,
                json={"ok": True, "duration_s": 1800.0, "result": {"first_suspected_t": 30.0, "first_confirmed_t": None, "n_confirmed": 0,
                                                                   "pending_at_end": False, "speed_x": 3.0}})
    assert client.post("/api/worker/video-tests/claim", headers=WORKER).json() is None

    d1 = client.get(f"/api/video-tests/{v1['id']}", headers=admin).json()
    assert d1["status"] == "done" and d1["detected"] is True and d1["correct"] is True and d1["has_dets"]
    assert client.get(f"/api/video-tests/{v1['id']}/dets", headers=admin).json() == {"frames": []}
    d2 = client.get(f"/api/video-tests/{v2['id']}", headers=admin).json()
    assert d2["detected"] is False and d2["correct"] is True        # chỉ nghi ngã rồi tự hủy → không báo

    s = client.get("/api/video-tests/summary", headers=admin).json()
    assert s["falls_detected"] >= 1 and s["adl_alarmed"] == 0 and s["false_alarms_per_hour"] == 0

    # đổi nhãn → đánh giá đổi theo; chạy lại; xóa
    assert client.patch(f"/api/video-tests/{v2['id']}", headers=admin, json={"label": "fall"}).json()["correct"] is False
    assert client.post(f"/api/video-tests/{v2['id']}/rerun", headers=admin).json()["status"] == "queued"
    assert client.delete(f"/api/video-tests/{v2['id']}", headers=admin).status_code == 204
    assert client.get(f"/api/video-tests/{v2['id']}", headers=admin).status_code == 404


def test_video_test_permissions(client, admin):
    client.post("/api/users", headers=admin, json={"email": "xem@test.vn", "full_name": "Xem", "password": "123456", "role": "viewer"})
    viewer = login(client, "xem@test.vn", "123456")
    assert client.get("/api/video-tests", headers=viewer).status_code == 403
    assert _upload(client, viewer, "x.mp4", "fall").status_code == 403
    assert client.post("/api/worker/video-tests/claim").status_code in (401, 403)
