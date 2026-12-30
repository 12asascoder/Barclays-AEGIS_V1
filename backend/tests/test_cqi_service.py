from datetime import datetime
from types import SimpleNamespace as N

from app.services.cqi_service import measure

CUSTOMER = N(name="Harbour Lane", customer_id="C-7", accounts=[N(account_id="ACC-7")])
TXS = [N(txn_id=f"X{i}", timestamp=datetime(2026, 1, i + 1), amount=100.0) for i in range(8)]
GOOD = ("Harbour Lane (C-7), account ACC-7, received 800.00 in January 2026, which is suspicious. " * 3
        + "\n" + "\n".join(f"- 0{i + 1} Jan 2026  X{i}  card  100.00" for i in range(5)))


def test_a_backed_report_scores_full_marks_and_an_empty_one_none():
    assert measure(GOOD, CUSTOMER, TXS, 0.9, 0) == {"evidence_coverage": 1.0, "traceability": 1.0, "completeness": 1.0, "confidence": 0.9}
    assert set(measure("", CUSTOMER, TXS, 0.0, 0).values()) == {0.0}


def test_buzzwords_earn_nothing():
    m = measure("likely probable evidence transaction txn_1 txn_2 txn_3 txn_4 txn_5 " * 50, CUSTOMER, TXS, 0.0, 0)
    assert m["evidence_coverage"] == m["traceability"] == m["confidence"] == m["completeness"] == 0


def test_wrong_citations_cost_traceability():
    assert measure(GOOD, CUSTOMER, TXS, 0.9, 2)["traceability"] == 0.6
