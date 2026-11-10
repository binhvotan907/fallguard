import os
import tempfile
from pathlib import Path

import pytest

_tmp = Path(tempfile.mkdtemp(prefix="fallguard_test_"))
os.environ["FG_DATABASE_URL"] = f"sqlite:///{(_tmp / 'test.db').as_posix()}"
os.environ["FG_MEDIA_DIR"] = str(_tmp / "media")
os.environ["FG_PUSH_ENABLED"] = "false"
os.environ["FG_MLFLOW_TRACKING_URI"] = ""        # không đồng bộ MLflow khi kiểm thử (dù backend/.env có cấu hình)
os.environ["FG_RETRAIN_AUTO"] = "false"
os.environ["FG_WORKER_TOKEN"] = "test-worker"
os.environ["FG_FIRST_ADMIN_EMAIL"] = "admin@test.vn"
os.environ["FG_FIRST_ADMIN_PASSWORD"] = "admin123"

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

WORKER = {"X-Worker-Token": "test-worker"}


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


def login(client, email, password):
    r = client.post("/api/auth/login", data={"username": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="session")
def admin(client):
    return login(client, "admin@test.vn", "admin123")
