"""Sanctions checks: reading each list's format, comparing names, and a person's answer. All names here are invented."""
import os
import tempfile
from datetime import datetime, timedelta
from types import SimpleNamespace as N

os.environ.setdefault("DATABASE_URL", f"sqlite:///{tempfile.mkdtemp()}/test.db")

import pytest
from fastapi.testclient import TestClient

from app import models
from app.core.security import hash_password
from app.db.base import Base
from app.db.session import engine, get_session
from app.main import app
from app.services import pipeline, sanctions

client = TestClient(app)
FILLER = [f"{a}{b}ov {c}{d}enko" for a in ("Bar", "Tel", "Mir", "Gos", "Pen") for b in ("an", "ol", "ek") for c in ("Dav", "Rus", "Lit", "Kor") for d in ("it", "ul")]
UN = """<CONSOLIDATED_LIST dateGenerated="2026-01-01T00:00:00"><INDIVIDUALS>
<INDIVIDUAL><FIRST_NAME>Qasim</FIRST_NAME><SECOND_NAME>Mohammed</SECOND_NAME><THIRD_NAME>Zubaydov</THIRD_NAME><REFERENCE_NUMBER>XXi.001</REFERENCE_NUMBER>
<NATIONALITY><VALUE>Nowhere</VALUE></NATIONALITY><INDIVIDUAL_DATE_OF_BIRTH><YEAR>1970</YEAR></INDIVIDUAL_DATE_OF_BIRTH>
<INDIVIDUAL_ALIAS><QUALITY>Low</QUALITY><ALIAS_NAME>The Tall One</ALIAS_NAME></INDIVIDUAL_ALIAS></INDIVIDUAL>%s</INDIVIDUALS>
<ENTITIES><ENTITY><FIRST_NAME>Northern Lantern Trading Company</FIRST_NAME><REFERENCE_NUMBER>XXe.002</REFERENCE_NUMBER></ENTITY></ENTITIES></CONSOLIDATED_LIST>"""


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def refuse(url):
        raise OSError("tests must not download anything")
    monkeypatch.setattr(sanctions, "_download", refuse)


@pytest.fixture
def lists(tmp_path):
    (tmp_path / "un.xml").write_text(UN % "".join(f"<INDIVIDUAL><FIRST_NAME>{n}</FIRST_NAME><REFERENCE_NUMBER>F{i}</REFERENCE_NUMBER></INDIVIDUAL>" for i, n in enumerate(FILLER)))
    blank = '"-0- "' + ',"-0- "' * 6
    (tmp_path / "sdn.csv").write_text("".join(f'{i},"{n.split()[1]}, {n.split()[0]}","individual","TEST","-0- ",{blank},"-0- "\n' for i, n in enumerate(FILLER))
                                      + f'900,"VELTRANO, Marisol","individual","TEST",{blank},"DOB 1980."\n901,"SEA BREEZE","vessel","TEST",{blank},"-0- "\n\x1a\n')
    (tmp_path / "alt.csv").write_text('900,1,"aka","OKTAVENSKA, Marisol","-0- "\n901,2,"aka","GOOD HOPE","-0- "\n')
    head = "Unique ID,Name 6,Name 1,Name 2,Name 3,Name 4,Name 5,Alias strength,Regime Name,\"Individual, Entity, Ship\",D.O.B\n"
    (tmp_path / "uk.csv").write_text("Report Date: 01-Jan-2026\n" + head + "".join(f"U{i},{n.split()[1]},{n.split()[0]},,,,,,Test,Individual,\n" for i, n in enumerate(FILLER))
                                     + "U900,Zubaydov,Qasim,,,,,,Test,Individual,dd/mm/1970\nU901,Ocean Star,,,,,,,Test,Ship,\n")
    return tmp_path


@pytest.fixture
def db(lists):
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with get_session() as session:
        session.add(models.User(username="boss", email="boss@example.com", hashed_password=hash_password("password1"), role="admin"))
        for ref, name in (("C1", "Harbour Cafe Ltd"), ("C2", "Kasim Muhamad Zubaidov")):
            customer = models.Customer(customer_id=ref, name=name)
            account = models.Account(account_id=f"A-{ref}", customer=customer)
            session.add_all([customer, account])
            session.flush()
            for i, party in enumerate(("Marisol Veltrano", "Corner Shop", "Sea Breeze")):
                session.add(models.Transaction(txn_id=f"{ref}-{i}", account_id=account.id, amount=50, txn_type="card_payment", counterparty=party if ref == "C1" else None,
                                               timestamp=datetime.utcnow() - timedelta(days=i)))
        session.commit()
        yield session


def test_reads_every_format(db, lists):
    assert sanctions.update_lists(db, str(lists)) == []
    names = {(n.source, n.name): n for n in db.query(models.SanctionedName)}
    assert names["UN", "Qasim Mohammed Zubaydov"].details == "Person. Born 1970. Nowhere"
    assert ("OFAC", "Marisol VELTRANO") in names and ("OFAC", "Marisol OKTAVENSKA") in names and ("UK", "Qasim Zubaydov") in names
    assert not [n for _, n in names if n in ("The Tall One", "SEA BREEZE", "GOOD HOPE", "Ocean Star")]


def test_a_broken_download_keeps_the_old_list(db, lists):
    sanctions.update_lists(db, str(lists))
    before = sanctions.current_version(db)
    (lists / "un.xml").write_text("<CONSOLIDATED_LIST/>")
    (lists / "uk.csv").write_text("<html>Service unavailable</html>")
    problems = sanctions.update_lists(db, str(lists))
    assert len(problems) == 2 and sanctions.current_version(db) == before


def test_nothing_is_downloaded_until_the_lists_are_first_loaded(db, lists, monkeypatch):
    monkeypatch.setattr(sanctions, "_last_try", datetime.min)
    assert pipeline.screen_sanctions(db) == []
    sanctions.update_lists(db, str(lists))
    assert pipeline.screen_sanctions(db) == []
    db.query(models.SanctionsList).update({"fetched_at": datetime.utcnow() - timedelta(hours=25)})
    assert len(pipeline.screen_sanctions(db)) == 3 and pipeline.screen_sanctions(db) == []  # tried once, then not again for an hour


@pytest.mark.parametrize("name,found", [
    ("Qasim Mohammed Zubaydov", True), ("ZUBAYDOV, Qasim Mohammed", True), ("Kassim Muhammad Zubaidov", True), ("QASIMMOHAMMEDZUBAYDOV", True),
    ("Northern Lantern Trading Co. Ltd", True), ("Mohammed Ahmed", False), ("Qasim Khan", False), ("Southern Trading Company", False), ("Zubaydov", False), ("Li", False)])
def test_names(name, found):
    listed = [N(source="UN", ref=str(i), name=n, details="") for i, n in enumerate([*FILLER, "Qasim Mohammed Zubaydov", "Northern Lantern Trading Company"] + ["Mohammed Harun", "General Trading"] * 9)]
    assert bool(sanctions.Matcher(listed).find(name)) is found


def test_a_missing_middle_name_still_asks_when_the_name_is_unusual():
    crowd = [N(source="UN", ref=str(i), name=f"Olga Common{'bcdfgklmnp'[i % 10]}{i}", details="") for i in range(3000)]
    find = sanctions.Matcher(crowd + [N(source="UN", ref="x", name="Qasim Harith Dawud Zubaydov", details="")]).find
    assert [n.ref for _, n in find("Qasim Zubaydov")] == ["x"] and not find("Olga Zubaydov")


def test_new_matching_rules_mean_a_new_check(db, lists, monkeypatch):
    sanctions.update_lists(db, str(lists))
    before = sanctions.current_version(db)
    monkeypatch.setattr(sanctions, "RULES", sanctions.RULES + 1)
    assert sanctions.current_version(db) != before


def test_a_person_decides_and_the_answer_is_kept(db, lists):
    assert sanctions.check_new(db) == 0  # no lists yet
    sanctions.update_lists(db, str(lists))
    assert pipeline.screen_sanctions(db) == []
    h = {"Authorization": f"Bearer {client.post('/api/auth/login', data={'username': 'boss', 'password': 'password1'}).json()['access_token']}"}
    waiting = client.get("/api/approvals/", headers=h).json()["sanctions"]
    assert {(m["name"], m["source"]) for m in waiting} == {("Marisol Veltrano", "OFAC"), ("Kasim Muhamad Zubaidov", "UN")}
    assert pipeline.remind(db) == 0 and db.query(models.AuditLog).filter_by(action="CHECKS_REMINDER").count() == 1

    ids = {k: [m["id"] for m in waiting if m["is_customer"] is k] for k in (True, False)}
    assert client.post("/api/approvals/sanctions", headers=h, json={"ids": ids[True] + ids[False], "same": False}).status_code == 409  # two customers at once
    assert client.post("/api/approvals/sanctions", headers=h, json={"ids": ids[True], "same": False}).json()["case_id"] is None
    case_id = client.post("/api/approvals/sanctions", headers=h, json={"ids": ids[False], "same": True}).json()["case_id"]
    assert client.post("/api/approvals/sanctions", headers=h, json={"ids": ids[False], "same": False}).status_code == 409

    db.expire_all()
    report = db.query(models.SARReport).filter_by(case_id=case_id).one()
    assert "Marisol VELTRANO on the OFAC sanctions list" in report.narrative and "C1-0" in report.narrative and report.decision == "pending"

    # A changed list means every name is compared again, but answered questions stay answered
    (lists / "alt.csv").write_text('900,1,"aka","SHOP, Corner","-0- "\n')
    assert sanctions.update_lists(db, str(lists)) == []
    assert sanctions.check_new(db) == 1 and sanctions.check_new(db) == 0
    assert db.query(models.SanctionsMatch).filter_by(decision="pending").one().name == "Corner Shop"
