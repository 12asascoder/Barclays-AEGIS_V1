"""End-to-end API checks on a throwaway SQLite database."""
import os
import tempfile

os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/test.db"
os.environ["OPENAI_API_KEY"] = ""

from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app import models
from app.core.security import hash_password
from app.db.base import Base
from app.db.session import engine, get_session
from app.main import app

client = TestClient(app)


@pytest.fixture(scope="module")
def auth():
    Base.metadata.create_all(engine)
    with get_session() as db:
        for name in ("admin", "analyst", "analyst2", "auditor"):
            db.add(models.User(username=name, email=f"{name}@example.com", hashed_password=hash_password("password1"),
                               role=name.rstrip("2")))
        customer = models.Customer(customer_id="C1", name="Test Trading", risk_rating=5)
        db.add(customer)
        db.flush()
        account = models.Account(account_id="A1", customer_id=customer.id)
        db.add(account)
        db.flush()
        for i in range(6):
            db.add(models.Transaction(txn_id=f"TXN-{i}", amount=9400, txn_type="cash_deposit", account_id=account.id,
                                      timestamp=datetime(2026, 1, 1) + timedelta(hours=5 * i)))
        db.add(models.Case(case_ref="PRIVATE", title="Someone else's case", assigned_to=3, status="assigned"))
        db.commit()

    def header(name):
        r = client.post("/api/auth/login", data={"username": name, "password": "password1"})
        return {"Authorization": f"Bearer {r.json()['access_token']}"}
    return {n: header(n) for n in ("admin", "analyst", "analyst2", "auditor")}


@pytest.fixture(scope="module")
def sar(auth):
    case = client.post("/api/cases/", headers=auth["analyst"], json={"case_ref": "CASE-1", "title": "Structuring", "customer_id": 1})
    assert case.status_code == 201
    r = client.post("/api/sar/generate", headers=auth["analyst"], json={"case_id": case.json()["id"]})
    assert r.status_code == 200, r.text
    return client.get(f"/api/sar/{r.json()['id']}", headers=auth["analyst"]).json()


def test_generated_sar_uses_case_facts(sar):
    assert "Test Trading" in sar["narrative"] and "TXN-0" in sar["narrative"]
    assert "structuring" in [t["detection_type"] for t in sar["typologies"]]
    assert 0 < sar["cqi"]["overall_score"] <= 1


def test_simulation_and_readiness(auth, sar):
    r = client.post(f"/api/risk/sar/{sar['id']}/simulate", headers=auth["analyst"])
    assert r.status_code == 200, r.text
    assert 0 < r.json()["simulation"]["overall_defensibility_score"] <= 1
    assert client.get(f"/api/risk/sar/{sar['id']}/readiness", headers=auth["analyst"]).status_code == 200


def test_dashboard_scores_are_percentages(auth, sar):
    assert client.get("/api/dashboard/metrics", headers=auth["analyst"]).json()["average_cqi"] > 1


def test_register_needs_admin(auth):
    new = {"username": "mallory", "email": "m@example.com", "password": "password1", "role": "admin"}
    assert client.post("/api/auth/register", json=new).status_code == 401
    assert client.post("/api/auth/register", json=new, headers=auth["analyst"]).status_code == 403
    assert client.post("/api/auth/register", json={**new, "role": "analyst"}, headers=auth["admin"]).status_code == 200


def test_analyst_sees_only_own_and_open_cases(auth):
    assert "PRIVATE" not in [c["case_ref"] for c in client.get("/api/cases/", headers=auth["analyst"]).json()]
    assert client.get("/api/cases/1", headers=auth["analyst"]).status_code == 404
    assert client.get("/api/risk/analyze/1", headers=auth["analyst"]).status_code == 404
    assert client.post("/api/sar/generate", headers=auth["analyst"], json={"case_id": 1}).status_code == 404
    assert client.get("/api/cases/1", headers=auth["analyst2"]).status_code == 200


def test_auditor_is_read_only(auth, sar):
    assert client.get(f"/api/sar/{sar['id']}", headers=auth["auditor"]).status_code == 200
    assert client.post("/api/sar/generate", headers=auth["auditor"], json={"case_id": 2}).status_code == 403
    assert client.post("/api/cases/", headers=auth["auditor"], json={"case_ref": "XYZ", "title": "Nope"}).status_code == 403


def test_approval_needs_a_different_admin(auth, sar):
    url = f"/api/sar/{sar['id']}/approve"
    assert client.post(url, headers=auth["analyst"]).status_code == 403
    assert client.post(url, headers=auth["auditor"]).status_code == 403
    assert client.post(url, headers=auth["admin"]).status_code == 200
    assert client.post(url, headers=auth["admin"]).status_code == 409
    own = client.post("/api/sar/generate", headers=auth["admin"], json={"case_id": 2}).json()["id"]
    assert client.post(f"/api/sar/{own}/approve", headers=auth["admin"]).status_code == 403


def test_audit_keeps_details_and_is_restricted(auth, sar):
    assert client.get("/api/audit/", headers=auth["analyst"]).status_code == 403
    logs = client.get("/api/audit/", headers=auth["auditor"]).json()
    assert any(l["action"] == "AI_INVOCATION" and "model=" in l["meta_data"] for l in logs)


def test_deactivation_ends_existing_sessions(auth):
    assert client.post("/api/admin/users/3/deactivate", headers=auth["admin"]).status_code == 200
    assert client.get("/api/cases/", headers=auth["analyst2"]).status_code == 401
    assert client.post("/api/admin/users/1/deactivate", headers=auth["admin"]).status_code == 400


def test_llm_failure_saves_nothing(auth, monkeypatch):
    from app.services import ai_service, llm_service

    def boom(_):
        raise llm_service.LLMError("down")
    monkeypatch.setattr(ai_service.settings, "OPENAI_API_KEY", "x")
    monkeypatch.setattr(llm_service, "generate", boom)
    before = len(client.get("/api/sar/", headers=auth["admin"]).json())
    assert client.post("/api/sar/generate", headers=auth["admin"], json={"case_id": 2}).status_code == 502
    assert len(client.get("/api/sar/", headers=auth["admin"]).json()) == before
