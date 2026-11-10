"""Mô hình gia đình: 1 quản trị viên + thành viên gia đình tự thêm camera của mình."""
from app.core.db import SessionLocal
from app.models import Role, User
from app.services import background

from .conftest import login


def _member(client, admin, email):
    r = client.post("/api/users", headers=admin, json={"email": email, "full_name": "Thành viên " + email, "password": "123456", "role": "viewer"})
    assert r.status_code == 201
    return login(client, email, "123456")


def test_member_adds_and_manages_own_camera(client, admin):
    a = _member(client, admin, "con-trai@test.vn")
    b = _member(client, admin, "con-gai@test.vn")
    r = client.post("/api/cameras", headers=a, json={"name": "Phòng ngủ bố", "source_url": "rtsp://user:pw@192.168.1.20/stream1"})
    assert r.status_code == 201, r.text
    cam = r.json()
    assert cam["can_manage"] is True and cam["source_url"].startswith("rtsp://")
    assert cam["id"] in [c["id"] for c in client.get("/api/cameras", headers=a).json()]     # tự gán cho người thêm
    assert cam["id"] not in [c["id"] for c in client.get("/api/cameras", headers=b).json()]  # người khác chưa thấy
    # admin thấy mọi camera, kể cả nguồn
    got = next(c for c in client.get("/api/cameras", headers=admin).json() if c["id"] == cam["id"])
    assert got["can_manage"] is True and got["source_url"]

    # thành viên không được chỉnh tham số mô hình, không được nhập file / replay
    assert client.patch(f"/api/cameras/{cam['id']}", headers=a, json={"threshold": 0.5}).status_code == 403
    assert client.post("/api/cameras", headers=a, json={"name": "x", "source_url": "replay:C:/a.pkl"}).status_code == 422
    assert client.post("/api/cameras", headers=a, json={"name": "x", "source_url": "C:/video.mp4"}).status_code == 422
    assert client.post("/api/cameras", headers=a, json={"name": "Webcam", "source_url": "0"}).status_code == 201
    r = client.patch(f"/api/cameras/{cam['id']}", headers=a, json={"name": "Phòng ngủ ông bà", "location": "Tầng 2"})
    assert r.status_code == 200 and r.json()["name"] == "Phòng ngủ ông bà"

    # chia sẻ cho thành viên khác bằng mã mời → người đó chỉ xem, không sửa / xóa, không thấy nguồn
    code = client.post("/api/invites", headers=a, json={"camera_ids": [cam["id"]]}).json()["code"]
    assert client.post("/api/invites/redeem", headers=b, json={"code": code}).status_code == 200
    shared = next(c for c in client.get("/api/cameras", headers=b).json() if c["id"] == cam["id"])
    assert shared["can_manage"] is False and shared["source_url"] is None
    assert client.patch(f"/api/cameras/{cam['id']}", headers=b, json={"name": "y"}).status_code == 403
    assert client.delete(f"/api/cameras/{cam['id']}", headers=b).status_code == 403

    # trang kỹ thuật / MLOps vẫn chỉ admin
    assert client.get("/api/monitoring/drift", headers=a).status_code == 403
    assert client.get("/api/users", headers=a).status_code == 403

    assert client.delete(f"/api/cameras/{cam['id']}", headers=a).status_code == 204
    assert cam["id"] not in [c["id"] for c in client.get("/api/cameras", headers=admin).json()]


def test_operator_converted_to_member(client, admin):
    with SessionLocal() as db:
        u = User(email="old-op@test.vn", full_name="Nhân viên cũ", role=Role.OPERATOR, hashed_password="x")
        db.add(u)
        db.commit()
        uid = u.id
    background.bootstrap()
    with SessionLocal() as db:
        assert db.get(User, uid).role == Role.VIEWER
