"""End-to-end API checks on a throwaway SQLite database."""
import os
import tempfile

os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/test.db"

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
    assert client.post("/api/sar/generate", headers=auth["admin"], json={"case_id": 2}).status_code == 409  # the case is closed now
    client.post("/api/cases/", headers=auth["admin"], json={"case_ref": "CASE-OWN", "title": "Admin's own", "customer_id": 1})
    own = client.post("/api/sar/generate", headers=auth["admin"], json={"case_id": 3}).json()["id"]
    assert client.post(f"/api/sar/{own}/approve", headers=auth["admin"]).status_code == 403


def test_audit_keeps_details_and_is_restricted(auth, sar):
    assert client.get("/api/audit/", headers=auth["analyst"]).status_code == 403
    logs = client.get("/api/audit/", headers=auth["auditor"]).json()
    assert any(l["action"] == "SAR_DRAFTED" and "fact_check=passed" in l["meta_data"] for l in logs)


def test_deactivation_ends_existing_sessions(auth):
    assert client.post("/api/admin/users/3/deactivate", headers=auth["admin"]).status_code == 200
    assert client.get("/api/cases/", headers=auth["analyst2"]).status_code == 401
    assert client.post("/api/admin/users/1/deactivate", headers=auth["admin"]).status_code == 400


def test_failed_fact_check_saves_nothing(auth, monkeypatch):
    from app.services import ai_service
    real = ai_service.compose_narrative
    monkeypatch.setattr(ai_service, "compose_narrative", lambda *a: real(*a).replace("9,400.00", "9,500.00"))
    before = len(client.get("/api/sar/", headers=auth["admin"]).json())
    with pytest.raises(RuntimeError, match="fact check"):
        client.post("/api/sar/generate", headers=auth["admin"], json={"case_id": 3})
    assert len(client.get("/api/sar/", headers=auth["admin"]).json()) == before


def test_editing_keeps_history_checks_citations_and_changes_the_author(auth):
    case = client.post("/api/cases/", headers=auth["analyst"], json={"case_ref": "CASE-EDIT", "title": "Editing", "customer_id": 1}).json()
    first = client.post("/api/sar/generate", headers=auth["analyst"], json={"case_id": case["id"]}).json()
    text = first["narrative"] + "\n\nThe branch manager confirmed the deposits were made in person."
    url = f"/api/sar/{first['id']}/revise"
    bad = client.post(url, headers=auth["admin"], json={"narrative": text.replace("9,400.00", "4,900.00", 1)})
    assert bad.status_code == 422 and "TXN-" in bad.json()["detail"]
    assert client.post(url, headers=auth["auditor"], json={"narrative": text}).status_code == 403
    second = client.post(url, headers=auth["admin"], json={"narrative": text})
    assert second.status_code == 200, second.text
    assert client.get(f"/api/sar/{first['id']}", headers=auth["analyst"]).json()["decision"] == "replaced"
    assert client.post(url, headers=auth["analyst"], json={"narrative": text}).status_code == 409
    assert client.post(f"/api/sar/{second.json()['id']}/approve", headers=auth["admin"]).status_code == 403  # edited it, so can't approve it


def test_links_come_from_suspicious_transactions_only(auth):
    """Two customers share a shop and a shell company. Only the shell company is a link."""
    from datetime import datetime, timedelta
    db = get_session()
    for n in (1, 2):
        customer = models.Customer(customer_id=f"LINK-{n}", name=f"Linked {n}")
        db.add(customer)
        db.flush()
        account = models.Account(account_id=f"LINK-ACC-{n}", customer_id=customer.id)
        db.add(account)
        db.flush()
        for i, (amount, way, who) in enumerate([(60_000, "in", f"Payer {n}"), (58_000, "out", "Shell Co"), (12, "out", "Corner Shop")]):
            db.add(models.Transaction(txn_id=f"LINK-{n}-{i}", account_id=account.id, amount=amount, txn_type="ach", direction=way, counterparty=who,
                                      timestamp=datetime(2026, 5, 1) + timedelta(days=30 if i == 2 else 0, hours=i)))
        db.commit()
        case = client.post("/api/cases/", headers=auth["admin"], json={"case_ref": f"LINK-{n}", "title": "Linked", "customer_id": customer.id}).json()
        assert client.post("/api/sar/generate", headers=auth["admin"], json={"case_id": case["id"]}).status_code == 200
    db.close()
    links = client.get("/api/risk/intelligence/cross-case", headers=auth["admin"]).json()["intelligence"]["shared_counterparties"]
    assert [(l["counterparty"], l["customers"]) for l in links] == [("Shell Co", ["Linked 1", "Linked 2"])]


def test_only_one_person_can_take_a_case(auth):
    case = client.post("/api/cases/", headers=auth["admin"], json={"case_ref": "CASE-TAKE", "title": "Free"}).json()["id"]
    assert client.post(f"/api/cases/{case}/take", headers=auth["auditor"]).status_code == 403
    assert client.post(f"/api/cases/{case}/take", headers=auth["analyst"]).json()["assignee"] == "analyst"
    assert client.post(f"/api/cases/{case}/take", headers=auth["admin"]).status_code == 409


def test_changing_a_password_ends_old_sessions(auth):
    new = {"username": "casey", "email": "casey@example.com", "password": "password1", "role": "analyst"}
    uid = client.post("/api/auth/register", json=new, headers=auth["admin"]).json()["id"]
    def sign_in(p):
        r = client.post("/api/auth/login", data={"username": "casey", "password": p})
        return {"Authorization": f"Bearer {r.json().get('access_token')}"}
    old = sign_in("password1")
    assert client.post("/api/auth/password", headers=old, json={"current_password": "wrong", "new_password": "password2"}).status_code == 400
    assert client.post("/api/auth/password", headers=old, json={"current_password": "password1", "new_password": "é" * 40}).status_code == 422
    assert client.post("/api/auth/password", headers=old, json={"current_password": "password1", "new_password": "password2"}).status_code == 200
    assert client.get("/api/cases/", headers=old).status_code == 401
    current = sign_in("password2")
    assert client.get("/api/cases/", headers=current).status_code == 200
    assert client.post(f"/api/admin/users/{uid}/password", headers=current, json={"new_password": "password3"}).status_code == 403
    assert client.post(f"/api/admin/users/{uid}/password", headers=auth["admin"], json={"new_password": "password3"}).status_code == 200
    assert client.get("/api/cases/", headers=current).status_code == 401


def test_forged_and_tampered_tokens_are_refused(auth):
    from jose import jwt
    good = auth["admin"]["Authorization"].split()[1]
    claims = jwt.get_unverified_claims(good)
    unsigned = "eyJhbGciOiJub25lIn0." + good.split(".")[1] + "."
    for token in (jwt.encode(claims, "guess", "HS256"), unsigned, good[:-4] + "AAAA", "", "x.y.z"):
        assert client.get("/api/admin/users", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_every_route_needs_a_sign_in(auth):
    open_routes = {"/api/auth/login", "/healthz"}
    for path, methods in app.openapi()["paths"].items():
        for method in methods:
            if path not in open_routes:
                r = client.request(method, path.replace("{case_id}", "1").replace("{sar_id}", "1").replace("{user_id}", "1").replace("{screening_id}", "1"), json={})
                assert r.status_code == 401, (method, path, r.status_code)


def test_hostile_input_is_stored_as_text(auth):
    evil = "'; DROP TABLE users; -- <script>alert(1)</script>"
    r = client.post("/api/cases/", headers=auth["analyst"], json={"case_ref": "CASE-EVIL", "title": evil, "description": evil})
    assert r.status_code == 201 and r.json()["title"] == evil
    assert client.post("/api/auth/login", data={"username": "' OR 1=1 --", "password": "x"}).status_code == 401
    assert client.get("/api/sar/99999999999999999999", headers=auth["admin"]).status_code in (404, 422)
    assert client.post("/api/cases/", headers=auth["analyst"], json={"case_ref": "CASE-X", "title": "No such customer", "customer_id": 10**30}).status_code in (400, 422)


def test_sign_in_locks_after_five_failures(auth):
    for _ in range(5):
        assert client.post("/api/auth/login", data={"username": "auditor", "password": "nope"}).status_code == 401
    assert client.post("/api/auth/login", data={"username": "auditor", "password": "password1"}).status_code == 429
    assert client.post("/api/auth/login", data={"username": "admin", "password": "password1"}).status_code == 200
