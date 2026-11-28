import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

import pytest

DATA = Path(tempfile.mkdtemp(prefix="uniplan_test_"))
os.environ["SLOTIFY_DATA_DIR"] = str(DATA)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


@pytest.fixture(scope="session")
def client():
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app) as c:
        yield c
    shutil.rmtree(DATA, ignore_errors=True)


def login(client, user="admin", pw="Admin@2026"):
    r = client.post("/api/auth/login", json={"username": user, "password": pw})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


@pytest.fixture(scope="session")
def admin(client):
    return login(client)


def wait_job(client, headers, job_id, timeout=300):
    t0 = time.time()
    while time.time() - t0 < timeout:
        s = client.get(f"/api/jobs/{job_id}", headers=headers).json()
        if s["state"] in ("done", "error"):
            return s
        time.sleep(0.5)
    raise TimeoutError


@pytest.fixture(scope="session")
def timetable(client, admin):
    r = client.post("/api/timetables/generate", headers=admin, json={"time_limit": 25})
    s = wait_job(client, admin, r.json()["id"])
    assert s["state"] == "done", s
    return client.get(f"/api/timetables/{s['timetable_id']}", headers=admin).json()
