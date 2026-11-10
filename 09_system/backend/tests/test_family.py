"""Người nhà: mã mời → tự đăng ký (viewer) → chỉ thấy camera được mời; hồ sơ người được chăm sóc; trang chủ gia đình;
báo lại khi cú ngã chưa ai nhận xử lý."""
from datetime import datetime, timedelta, timezone

from app.core.db import SessionLocal
from app.models import Alert, AlertEvent
from app.services import background

from .conftest import WORKER, login


def ts(offset=0.0):
    return (datetime.now(timezone.utc) + timedelta(seconds=offset)).isoformat()


def test_invite_register_and_scope(client, admin):
    mom = client.post("/api/cameras", headers=admin, json={"name": "Phòng ngủ của mẹ", "location": "Nhà Q7", "source_url": "replay:a.pkl"}).json()
    other = client.post("/api/cameras", headers=admin, json={"name": "Phòng khám", "source_url": "replay:b.pkl"}).json()

    inv = client.post("/api/invites", headers=admin, json={"camera_ids": [mom["id"]], "max_uses": 2}).json()
    assert len(inv["code"]) == 9 and inv["state"] == "active" and inv["cameras"][0]["name"] == "Phòng ngủ của mẹ"
    chk = client.get(f"/api/invites/check/{inv['code'].lower().replace('-', ' ')}").json()     # nhập thường / có khoảng trắng vẫn nhận
    assert chk["valid"] and chk["cameras"] == [{"name": "Phòng ngủ của mẹ", "location": "Nhà Q7"}]
    assert client.get("/api/invites/check/ZZZZ-ZZZZ").status_code == 404

    r = client.post("/api/auth/register", json={"code": inv["code"], "full_name": "Nguyễn Văn Con", "email": "con@nha.vn",
                                                "password": "123456", "phone": "0901234567"})
    assert r.status_code == 201, r.text
    tok = r.json()
    assert tok["user"]["role"] == "viewer" and tok["user"]["camera_ids"] == [mom["id"]]
    son = {"Authorization": f"Bearer {tok['access_token']}"}
    assert client.post("/api/auth/register", json={"code": inv["code"], "full_name": "Trùng", "email": "con@nha.vn",
                                                   "password": "123456"}).status_code == 409

    home = client.get("/api/family/home", headers=son).json()
    assert [c["name"] for c in home["cameras"]] == ["Phòng ngủ của mẹ"]
    assert home["cameras"][0]["state"] == "offline" and home["cameras"][0]["members"] == ["Nguyễn Văn Con"]
    assert [c["id"] for c in client.get("/api/cameras", headers=son).json()] == [mom["id"]]

    # người nhà mời thêm người thân - chỉ cho camera mình theo dõi
    assert client.post("/api/invites", headers=son, json={"camera_ids": [other["id"]]}).status_code == 403
    inv2 = client.post("/api/invites", headers=son, json={"camera_ids": [mom["id"]], "max_uses": 1}).json()
    assert [i["id"] for i in client.get("/api/invites", headers=son).json()] == [inv2["id"]]
    r = client.post("/api/auth/register", json={"code": inv2["code"], "full_name": "Chị Hai", "email": "chihai@nha.vn", "password": "abcdef"})
    assert r.status_code == 201
    assert client.post("/api/auth/register", json={"code": inv2["code"], "full_name": "Xuân", "email": "x@nha.vn",
                                                   "password": "abcdef"}).status_code == 410          # hết lượt

    # tài khoản có sẵn thêm camera bằng mã
    inv3 = client.post("/api/invites", headers=admin, json={"camera_ids": [other["id"]]}).json()
    assert client.post("/api/invites/redeem", headers=son, json={"code": inv3["code"]}).json() == {"added": ["Phòng khám"]}
    assert len(client.get("/api/family/home", headers=son).json()["cameras"]) == 2
    assert client.delete(f"/api/invites/{inv3['id']}", headers=admin).status_code == 204
    assert client.get(f"/api/invites/check/{inv3['code']}").status_code == 410


def test_profile_and_home_alert(client, admin):
    cam = client.post("/api/cameras", headers=admin, json={"name": "Phòng ông", "source_url": "replay:c.pkl"}).json()
    inv = client.post("/api/invites", headers=admin, json={"camera_ids": [cam["id"]]}).json()
    client.post("/api/auth/register", json={"code": inv["code"], "full_name": "Cháu", "email": "chau@nha.vn", "password": "123456"})
    chau = login(client, "chau@nha.vn", "123456")

    assert client.get(f"/api/cameras/{cam['id']}/profile", headers=chau).json()["person_name"] is None
    body = {"person_name": "Ông Tư", "birth_year": 1945, "phone": "0281234567", "address": "12 Lê Lợi, Q1",
            "medical_notes": "Huyết áp cao", "contacts": [{"name": "Bác Ba", "phone": "0909000111", "relation": "con trai"}]}
    p = client.put(f"/api/cameras/{cam['id']}/profile", headers=chau, json=body).json()
    assert p["person_name"] == "Ông Tư" and p["contacts"][0]["phone"] == "0909000111" and p["emergency_number"] == "115"
    other = client.post("/api/cameras", headers=admin, json={"name": "Không liên quan", "source_url": "replay:d.pkl"}).json()
    assert client.get(f"/api/cameras/{other['id']}/profile", headers=chau).status_code == 404

    # cú ngã xác nhận → thẻ camera chuyển "fallen", có cảnh báo đang mở và hồ sơ
    for kind in ("suspected", "confirmed"):
        client.post("/api/worker/alerts", headers=WORKER, json={"key": "fam-01", "camera_id": cam["id"], "kind": kind,
                                                                "at": ts(-300), "onset_at": ts(-302), "probability": 0.9})
    card = next(c for c in client.get("/api/family/home", headers=chau).json()["cameras"] if c["id"] == cam["id"])
    assert card["state"] == "fallen" and card["open_alert"]["status"] == "confirmed" and card["profile"]["person_name"] == "Ông Tư"
    assert card["falls_7d"] == 1 and card["last_fall_at"] is not None

    # chưa ai nhận xử lý quá 2 phút → báo lại đúng một lần
    background.escalate()
    background.escalate()
    with SessionLocal() as db:
        a = db.query(Alert).filter(Alert.key == "fam-01").one()
        assert db.query(AlertEvent).filter(AlertEvent.alert_id == a.id, AlertEvent.kind == "escalated").count() == 1
    # người nhà bấm "Tôi đang đến"
    assert client.post(f"/api/alerts/{a.id}/acknowledge", headers=chau, json={}).json()["status"] == "acknowledged"
    with SessionLocal() as db:                      # dọn để test đếm cảnh báo toàn hệ thống không bị ảnh hưởng
        db.delete(db.query(Alert).filter(Alert.key == "fam-01").one())
        db.commit()
