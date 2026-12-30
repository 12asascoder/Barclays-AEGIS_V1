"""Two-step sign-in: the codes, reuse, guessing, recovery and enforcement."""
import os
import tempfile
import time

os.environ.setdefault("DATABASE_URL", f"sqlite:///{tempfile.mkdtemp()}/test.db")

import base64

import pytest
from fastapi.testclient import TestClient

from app import models
from app.core import security
from app.core.config import settings
from app.db.base import Base
from app.db.session import engine, get_session
from app.main import app

client = TestClient(app)


@pytest.fixture
def db(monkeypatch):
    monkeypatch.setattr(settings, "JWT_SECRET", "a-private-value-for-tests")
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with get_session() as session:
        for name in ("admin", "analyst"):
            session.add(models.User(username=name, email=f"{name}@example.com", hashed_password=security.hash_password("password1"), role=name))
        session.commit()
        yield session


def now():
    return int(time.time()) // 30


def login(name, code=""):
    return client.post("/api/auth/login", data={"username": name, "password": "password1", "code": code})


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def turn_on(name):
    h = bearer(login(name).json()["access_token"])
    key = client.post("/api/auth/two-step/setup", headers=h, json={"password": "password1"}).json()["key"]
    done = client.post("/api/auth/two-step/on", headers=h, json={"code": security.totp(key, now())})
    assert done.status_code == 200
    return h, key, done.json()


def test_codes_match_the_published_standard():
    key = base64.b32encode(b"12345678901234567890").decode()  # RFC 6238, appendix B, last six digits
    assert [security.totp(key, t // 30) for t in (59, 1111111109, 20000000000)] == ["287082", "081804", "353130"]


def test_sign_in_needs_a_code_that_works_once(db):
    old, key, done = turn_on("analyst")
    assert client.get("/api/cases/", headers=old).status_code == 401  # earlier sessions end
    assert client.get("/api/cases/", headers=bearer(done["access_token"])).status_code == 200
    asked = login("analyst").json()
    assert asked["two_step_required"] and not asked["access_token"]
    code = security.totp(key, now() + 1)
    assert login("analyst", code).status_code == 200
    assert login("analyst", code).status_code == 401
    backup = done["backup_codes"][0]
    assert login("analyst", backup.lower()).status_code == 200 and login("analyst", backup).status_code == 401
    stored = db.query(models.User).filter_by(username="analyst").one()
    assert key not in stored.two_step_secret and backup.replace("-", "") not in stored.backup_codes


def test_guessing_codes_is_stopped(db):
    _, key, _ = turn_on("analyst")
    assert [login("analyst", "ABCD").status_code for _ in range(6)] == [401] * 5 + [429]
    assert login("analyst", security.totp(key, now() + 1)).status_code == 429


def test_turning_it_off_and_admin_reset(db):
    _, _, done = turn_on("analyst")
    h = bearer(done["access_token"])
    assert client.post("/api/auth/two-step/off", headers=h, json={"password": "password1", "code": "nope"}).status_code == 400
    assert client.post("/api/auth/two-step/off", headers=h, json={"password": "wrong", "code": done["backup_codes"][0]}).status_code == 400
    assert client.post("/api/auth/two-step/off", headers=h, json={"password": "password1", "code": done["backup_codes"][0]}).status_code == 200
    turn_on("analyst")
    admin, analyst = (db.query(models.User).filter_by(username=n).one().id for n in ("admin", "analyst"))
    boss = bearer(login("admin").json()["access_token"])
    assert client.post(f"/api/admin/users/{admin}/two-step-reset", headers=boss).status_code == 400
    assert client.post(f"/api/admin/users/{analyst}/two-step-reset", headers=boss).status_code == 200
    assert client.post(f"/api/admin/users/{analyst}/two-step-reset", headers=bearer(login("analyst").json()["access_token"])).status_code == 403


def test_when_required_nothing_else_works_first(db, monkeypatch):
    monkeypatch.setattr(settings, "REQUIRE_TWO_STEP", True)
    h = bearer(login("admin").json()["access_token"])
    assert client.get("/api/admin/users", headers=h).status_code == 403
    assert client.get("/api/auth/two-step", headers=h).json()["required"]
    _, _, done = turn_on("admin")
    h = bearer(done["access_token"])
    assert client.get("/api/admin/users", headers=h).status_code == 200
    assert client.post("/api/auth/two-step/off", headers=h, json={"password": "password1", "code": done["backup_codes"][0]}).status_code == 403
