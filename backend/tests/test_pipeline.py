"""The automatic pipeline from a dropped file to a decided report."""
import io
import json
import os
import tempfile
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

os.environ.setdefault("DATABASE_URL", f"sqlite:///{tempfile.mkdtemp()}/test.db")

import pytest
from fastapi.testclient import TestClient

from app import models
from app.core.config import settings
from app.core.security import hash_password
from app.db.base import Base
from app.db.session import engine, get_session
from app.main import app
from app.services import detection_model, pipeline

client = TestClient(app)
HEAD = "txn_id,account_id,amount,type,timestamp,direction,counterparty,country,customer_id,customer_name\n"


def row(i, account, amount, hours, customer, kind="cash_deposit"):
    when = datetime.utcnow() - timedelta(days=9) + timedelta(hours=hours)
    return f"{account}-{i},{account},{amount},{kind},{when.isoformat()},in,Payer {i},United Kingdom,{customer},{customer} Ltd\n"


@pytest.fixture
def db(tmp_path, monkeypatch):
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    monkeypatch.setattr(settings, "INBOX_DIR", str(tmp_path))
    monkeypatch.setattr(settings, "SPOT_CHECK_RATE", 1.0)
    monkeypatch.setattr(settings, "SMTP_HOST", None)
    with get_session() as session:
        session.add(models.User(username="boss", email="boss@example.com", hashed_password=hash_password("password1"), role="admin"))
        session.commit()
        yield session


def drop(name, text):
    path = Path(settings.INBOX_DIR) / name
    path.write_text(text)
    os.utime(path, (1, 1))


def admin():
    r = client.post("/api/auth/login", data={"username": "boss", "password": "password1"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


STRUCTURED = HEAD + "".join(row(i, "BAD", 9400 + i, 5 * i, "C-BAD") for i in range(12))
ORDINARY = HEAD + row(0, "OK", 40, 0, "C-OK") + row(1, "OK", 75, 90, "C-OK")


def test_file_becomes_a_report_and_only_a_person_can_approve_it(db):
    drop("bank.csv", STRUCTURED + ORDINARY.split("\n", 1)[1])
    assert pipeline.run_once(db) == []
    inbox = client.get("/api/approvals/", headers=admin()).json()
    assert [p["customer"]["customer_id"] for p in inbox["pending"]] == ["C-BAD"]
    assert inbox["pending"][0]["reminders_sent"] == 1 and inbox["pending"][0]["approved"] is False
    assert [c["customer"]["customer_id"] for c in inbox["spot_checks"]] == ["C-OK"]
    assert inbox["pipeline"]["running"]
    assert "aegis-pipeline" in {u["username"] for u in client.get("/api/admin/users", headers=admin()).json()}

    assert db.query(models.CQIScore).one().evidence_coverage == 1.0

    # Nothing new: no second case, no second reminder
    assert pipeline.run_once(db) == []
    assert db.query(models.SARReport).count() == 1 and db.query(models.Case).count() == 1

    sar = inbox["pending"][0]["id"]
    assert client.get(f"/api/sar/{sar}/package", headers=admin()).status_code == 409
    assert client.post(f"/api/sar/{sar}/decision", headers=admin(), json={"decision": "approved"}).status_code == 200
    assert client.post(f"/api/sar/{sar}/decision", headers=admin(), json={"decision": "rejected", "note": "x"}).status_code == 409
    z = zipfile.ZipFile(io.BytesIO(client.get(f"/api/sar/{sar}/package", headers=admin()).content))
    assert json.loads(z.read("decision.json"))["approved_by"] == "boss"
    assert z.read("transactions.csv").decode().count("BAD-") == 12


def test_returning_needs_a_reason_and_reopens_the_case(db):
    drop("bank.csv", STRUCTURED)
    pipeline.run_once(db)
    url = "/api/sar/1/decision"
    assert client.post(url, headers=admin(), json={"decision": "returned", "note": " "}).status_code == 400
    assert client.post(url, headers=admin(), json={"decision": "returned", "note": "Ask the branch"}).status_code == 200
    db.expire_all()
    assert db.get(models.Case, 1).status == models.CaseStatus.open


def test_new_activity_replaces_an_undecided_draft(db):
    drop("a.csv", STRUCTURED)
    pipeline.run_once(db)
    drop("b.csv", HEAD + "".join(row(i, "BAD", 9300, 5 * i, "C-BAD") for i in range(12, 18)))
    pipeline.run_once(db)
    db.expire_all()
    assert [s.decision for s in db.query(models.SARReport).order_by(models.SARReport.id)] == ["replaced", "pending"]
    assert db.query(models.Case).count() == 1
    assert "18 transactions occurred" in db.get(models.SARReport, 2).narrative


def test_reminders_repeat_then_escalate_without_naming_anyone(db, monkeypatch):
    sent = []
    monkeypatch.setattr(pipeline, "_email", lambda to, subject, body: sent.append((to, subject, body)))
    monkeypatch.setattr(settings, "SMTP_HOST", "mail")
    monkeypatch.setattr(settings, "ESCALATION_EMAIL", "head@example.com")
    drop("a.csv", STRUCTURED)
    pipeline.run_once(db)
    for _ in range(3):
        pipeline.run_once(db)  # too soon, sends nothing
        db.query(models.SARReport).update({"last_reminded_at": datetime.utcnow() - timedelta(hours=25)})
        db.commit()
        pipeline.run_once(db)
    assert [m[0] for m in sent] == [["boss@example.com"]] * 4 + [["head@example.com"]]
    assert not any("C-BAD" in s + b for _, s, b in sent)


def test_a_failed_email_is_reported_and_retried(db, monkeypatch):
    def down(*_):
        raise ConnectionError("mail server is down")
    monkeypatch.setattr(settings, "SMTP_HOST", "mail")
    monkeypatch.setattr(pipeline, "_email", down)
    drop("a.csv", STRUCTURED)
    assert "mail server is down" in pipeline.run_once(db)[0]
    assert db.get(models.SARReport, 1).reminders_sent == 0
    assert "mail server" in client.get("/api/approvals/", headers=admin()).json()["pipeline"]["last_error"]


def test_bad_files_change_nothing_and_say_why(db):
    drop("a.csv", STRUCTURED.replace(",9405,", ",lots,"))
    drop("b.csv", HEAD.replace(",customer_id,customer_name", "") + "T1,NOBODY,5,ach,2026-01-01,in,,\n")
    problems = pipeline.run_once(db)
    assert len(problems) == 2 and db.query(models.Transaction).count() == 0
    reasons = " ".join(p.read_text() for p in (Path(settings.INBOX_DIR) / "failed").glob("*.reason.txt"))
    assert "Line 7" in reasons and "NOBODY" in reasons


def test_the_same_file_twice_adds_nothing(db):
    assert pipeline.import_transactions(db, STRUCTURED) == 12
    assert pipeline.import_transactions(db, STRUCTURED) == 0


def test_overturned_dismissal_opens_a_case(db):
    drop("a.csv", ORDINARY)
    pipeline.run_once(db)
    r = client.post("/api/approvals/spot-checks/1", headers=admin(), json={"agree": False})
    assert r.status_code == 200 and r.json()["case_id"]
    assert client.post("/api/approvals/spot-checks/1", headers=admin(), json={"agree": True}).status_code == 404
    assert len(client.get("/api/approvals/", headers=admin()).json()["pending"]) == 1


def test_nobody_can_sign_in_as_the_pipeline_or_see_approvals_without_the_role(db):
    pipeline.system_user(db)
    assert client.post("/api/auth/login", data={"username": "aegis-pipeline", "password": ""}).status_code in (401, 403, 422)
    assert client.get("/api/approvals/").status_code == 401


def test_model_ignores_order_and_currency_and_handles_missing_columns():
    t = [i * 7200.0 for i in range(20)]
    a = [100.0 + 13 * (i % 7) for i in range(20)]
    inc = [i % 2 == 0 for i in range(20)]
    who = [f"p{i % 6}" for i in range(20)]
    base = detection_model.score(t, a, inc)
    assert detection_model.score(t[::-1], a[::-1], inc[::-1]) == base
    assert detection_model.score(t, [x * 80 for x in a], inc)["rank"] == pytest.approx(base["rank"], abs=0.02)
    assert 0 <= detection_model.score(t, a)["rank"] <= 1
    assert detection_model.score(t[:2], a[:2]) is None


def test_checks_are_reminded_even_with_no_report_waiting(db, monkeypatch):
    sent = []
    monkeypatch.setattr(pipeline, "_email", lambda *m: sent.append(m))
    monkeypatch.setattr(settings, "SMTP_HOST", "mail")
    shown = []
    monkeypatch.setattr(pipeline, "_desktop", shown.append)
    monkeypatch.setattr(settings, "DESKTOP_REMINDERS", True)
    drop("a.csv", ORDINARY)
    pipeline.run_once(db)
    pipeline.run_once(db)
    assert shown == ["0 report(s) need your decision and 1 other item(s) need a check."]
    assert len(sent) == 1 and "1 other item(s) need a check" in sent[0][2]
    db.query(models.AuditLog).filter_by(action="CHECKS_REMINDER").update({"timestamp": datetime.utcnow() - timedelta(hours=25)})
    db.commit()
    pipeline.run_once(db)
    assert len(sent) == 2


def test_new_activity_never_overwrites_a_persons_edit(db):
    drop("a.csv", STRUCTURED)
    pipeline.run_once(db)
    text = db.get(models.SARReport, 1).narrative + " Checked with the branch."
    assert client.post("/api/sar/1/revise", headers=admin(), json={"narrative": text}).status_code == 200
    drop("b.csv", HEAD + "".join(row(i, "BAD", 9300, 5 * i, "C-BAD") for i in range(12, 18)))
    pipeline.run_once(db)
    db.expire_all()
    assert db.get(models.SARReport, 2).decision == "pending" and db.query(models.Case).count() == 2


def test_a_shopper_with_many_payees_is_not_an_alert():
    """The bank statement showed this: a model that saw names flagged ordinary spending on most days."""
    from types import SimpleNamespace as N
    from app.services.risk_analysis_service import model_finding
    start = datetime(2026, 5, 1, 9)
    days = [N(timestamp=start + timedelta(hours=11 * i), amount=40 + 17 * (i * 7 % 11), txn_type="card", direction="out" if i % 6 else "in", counterparty=f"Shop {i}") for i in range(11)]
    assert not model_finding(days)["alert"]
