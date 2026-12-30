"""Each check fires on the behaviour it names, stays quiet on ordinary activity, and never guesses at missing data."""
from datetime import datetime, timedelta
from types import SimpleNamespace as N

from app.services.risk_analysis_service import rule_findings

T0 = datetime(2026, 3, 1, 9)


def tx(hours, amount, direction="in", who="Someone", country="United Kingdom", kind="ach"):
    return N(txn_id=f"{hours}-{amount}-{who}", timestamp=T0 + timedelta(hours=hours), amount=amount, direction=direction, counterparty=who, country=country, txn_type=kind)


def found(txs, history=None, expected=None):
    by_time = lambda ts: sorted(ts, key=lambda t: t.timestamp)
    return {f["type"]: f for f in rule_findings(N(expected_monthly_volume=expected), by_time(txs), by_time(history or txs))}


def test_ordinary_life_raises_nothing():
    life = [tx(24 * 30 * m, 3200, who="Payroll") for m in range(6)] + [tx(20 * i, 25 + i, "out", f"Shop {i % 9}") for i in range(200)]
    assert found(life) == {}


def test_structuring():
    f = found([tx(20 * i, 9400) for i in range(5)])["structuring"]
    assert "5 transactions within 4 days" in f["evidence"] and "47,000.00" in f["evidence"] and len(f["transactions"]) == 5
    assert "structuring" not in found([tx(20 * i, 10_000) for i in range(5)])   # at the limit, so already reported
    assert "structuring" not in found([tx(24 * 20 * i, 9400) for i in range(5)])  # weeks apart


def test_pass_through_needs_direction():
    txs = [tx(0, 60_000), tx(5, 40_000), tx(30, 97_000, "out")]
    assert "100,000.00 came in and 97,000.00 went out" in found(txs)["layering"]["evidence"]
    for t in txs:
        t.direction, t.txn_type = None, "wire_transfer"
    assert found(txs) == {}
    assert "layering" not in found([tx(0, 60_000), tx(24 * 10, 58_000, "out")])


def test_wires_and_large_amounts_alone_are_not_suspicious():
    assert found([tx(24 * 9 * i, 80_000, kind="wire_transfer", who=f"Client {i}") for i in range(6)]) == {}


def test_round_trip_and_funnel():
    assert "Orvane sent 50,000.00 and was sent 48,000.00 back" == found([tx(0, 50_000, who="Orvane"), tx(200, 48_000, "out", "Orvane")])["round_trip"]["evidence"]
    many = [tx(i, 2000, who=f"P{i}") for i in range(12)]
    assert "12 different parties paid in 24,000.00" in found(many + [tx(40, 23_000, "out", "Boss")])["funnel_account"]["evidence"]
    assert "funnel_account" not in found(many)


def test_velocity_compares_with_the_customers_own_days():
    quiet = [tx(24 * d, 20, "out") for d in range(40)]
    assert "velocity_anomaly" in found(quiet + [tx(24 * 20 + i / 10, 20, "out") for i in range(60)])
    assert "velocity_anomaly" not in found([tx(24 * d + h / 2, 20, "out") for d in range(40) for h in range(30)])  # always this busy


def test_income_uses_the_declared_figure_or_the_past():
    month = [tx(24 * 5 * i, 40_000, who=f"C{i}") for i in range(5)]
    assert "6.7 times as much" in found(month, expected=30_000)["income_mismatch"]["evidence"]
    assert found(month, expected=150_000) == {} and found(month) == {}
    past = [tx(-24 * 30 * m, 3000) for m in range(1, 7)]
    assert "unusual_volume" in found(month, history=past + month)


def test_geography_follows_the_fatf_lists():
    assert found([tx(0, 500, "out", country="IR")])["geographic_risk"]["severity"] == "HIGH"
    assert found([tx(0, 500, "out", country="Viet Nam")])["geographic_risk"]["severity"] == "MEDIUM"
    for country in ("Switzerland", "Hong Kong", "Panama", "Bulgaria", "Monaco", None, ""):
        assert found([tx(0, 500, "out", country=country)]) == {}
