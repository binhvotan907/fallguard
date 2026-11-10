"""Báo bỏ sót + xuất dữ liệu phản hồi + cổng chất lượng của pipeline tái huấn luyện (không gọi Kaggle)."""
import csv
import io
import json
import zipfile
from datetime import datetime, timedelta, timezone

from app.services import retrain
from app.services.realtime import commands

from .conftest import WORKER


def ts(offset=0.0):
    return (datetime.now(timezone.utc) + timedelta(seconds=offset)).isoformat()


def test_missed_and_feedback_export(client, admin):
    cam = client.post("/api/cameras", headers=admin, json={"name": "Phòng tái huấn luyện", "source_url": "replay:x.pkl"}).json()
    base = client.get("/api/retrain/summary", headers=admin).json()["all"]
    # 1 cảnh báo đúng + 1 báo nhầm, có clip
    for key, verdict in (("rt-true-01", "true_fall"), ("rt-false-01", "false_alarm")):
        client.post("/api/worker/alerts", headers=WORKER, json={"key": key, "camera_id": cam["id"], "kind": "suspected", "at": ts(-30),
                                                                "onset_at": ts(-30), "probability": 0.8})
        clip = {"fps": 10, "onset_t": 12.0, "confirm_t": 13.5, "frames": []}
        client.post(f"/api/worker/alerts/{key}/clip", headers=WORKER, files={"file": ("c.json", json.dumps(clip).encode(), "application/json")})
        aid = client.get("/api/alerts", headers=admin, params={"include_cancelled": True, "camera_id": cam["id"]}).json()["items"]
        aid = next(a["id"] for a in aid if a["key"] == key)
        assert client.post(f"/api/alerts/{aid}/verdict", headers=admin, json={"verdict": verdict}).status_code == 200

    # báo bỏ sót → cảnh báo đã xử lý + lệnh dump_clip cho worker
    r = client.post("/api/alerts/missed", headers=admin, json={"camera_id": cam["id"], "start_at": ts(-20), "end_at": ts(-18), "note": "ngã ở góc"})
    assert r.status_code == 201, r.text
    m = r.json()
    assert m["status"] == "resolved" and m["resolution"] == "missed" and m["verdict"] == "true_fall"
    cmds = commands.pop_all(cam["id"])
    dump = [c for c in cmds if c["type"] == "dump_clip"]
    assert dump and dump[0]["alert_key"] == m["key"]
    assert client.post("/api/alerts/missed", headers=admin, json={"camera_id": 99999, "start_at": ts()}).status_code == 404
    # worker gửi clip của đoạn bị bỏ sót
    clip = {"fps": 10, "kind": "missed", "onset_t": 40.0, "confirm_t": 42.0, "frames": []}
    client.post(f"/api/worker/alerts/{m['key']}/clip", headers=WORKER, files={"file": ("c.json", json.dumps(clip).encode(), "application/json")})

    s = client.get("/api/retrain/summary", headers=admin).json()
    assert {k: s["all"][k] - base[k] for k in base} == {"total": 3, "true_fall": 1, "false_alarm": 1, "missed": 1}

    zh = client.get("/api/retrain/export.zip", headers=admin)          # mặc định: chỉ mẫu khó (báo nhầm + bỏ sót)
    with zipfile.ZipFile(io.BytesIO(zh.content)) as zf:
        hard = [r for r in csv.DictReader(io.StringIO(zf.read("feedback_labels.csv").decode("utf-8"))) if int(r["camera_id"]) == cam["id"]]
    assert sorted(r["source"] + r["label"] for r in hard) == ["alertadl", "missedfall"]
    z = client.get("/api/retrain/export.zip", headers=admin, params={"policy": "all"})
    assert z.status_code == 200
    with zipfile.ZipFile(io.BytesIO(z.content)) as zf:
        rows = list(csv.DictReader(io.StringIO(zf.read("feedback_labels.csv").decode("utf-8"))))
        assert len(rows) == base["total"] + 3 and all(r["clip_file"] in zf.namelist() for r in rows)
        rows = [r for r in rows if int(r["camera_id"]) == cam["id"]]
    by = {r["source"] + r["label"]: r for r in rows}
    assert float(by["alertfall"]["fall_start_t"]) == 11.0 and float(by["alertfall"]["fall_end_t"]) == 12.5
    assert float(by["missedfall"]["fall_start_t"]) == 40.0 and float(by["missedfall"]["fall_end_t"]) == 42.0
    assert by["alertadl"]["fall_start_t"] == ""


def test_gate():
    old = {"falls_total": 100, "falls_detected": 90, "adl_total": 200, "adl_alarms": 10}
    rep = {"old": {"val_pr_auc": 0.72}, "new": {"val_pr_auc": 0.715}, "holdout_confirm_1_5": {"old": old, "new": {**old, "falls_detected": 91}}}
    assert retrain.gate(rep)["passed"]
    rep["new"]["val_pr_auc"] = 0.69
    g = retrain.gate(rep)
    assert not g["passed"] and "VAL PR-AUC" in g["reasons"][0]
    rep["new"]["val_pr_auc"] = 0.73
    rep["holdout_confirm_1_5"]["new"]["adl_alarms"] = 14
    assert not retrain.gate(rep)["passed"]
    assert not retrain.gate({})["passed"]


def test_retrain_permissions(client, admin):
    r = client.post("/api/users", headers=admin, json={"email": "opr@test.vn", "full_name": "Thành viên", "password": "123456", "role": "viewer"})
    assert r.status_code == 201
    assert client.post("/api/users", headers=admin, json={"email": "opr2@test.vn", "full_name": "X", "password": "123456",
                                                          "role": "operator"}).status_code == 422   # vai trò cũ đã bỏ
    from .conftest import login
    op = login(client, "opr@test.vn", "123456")
    assert client.get("/api/retrain/summary", headers=op).status_code == 403     # trang MLOps chỉ dành cho admin
    assert client.post("/api/retrain/jobs", headers=op).status_code == 403
    assert client.get("/api/retrain/jobs", headers=op).status_code == 403
