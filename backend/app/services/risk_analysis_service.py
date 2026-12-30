"""Risk checks on one customer's transactions.

Every finding states what was measured and lists the transactions it rests on, because its text goes
into a report. A check stays silent when the data it needs is missing.
"""
from collections import defaultdict
from datetime import timedelta, timezone

from .. import models
from ..core.config import settings
from . import country_risk, detection_model, sanctions

CREDIT = ("deposit", "credit", "incoming")
DEBIT = ("withdraw", "debit", "payment", "purchase", "outgoing")


def analyze_transaction_risk(db, case_id: int) -> dict:
    """The case's customer, checked against the rules and the model"""
    case = db.get(models.Case, case_id)
    if not case or not case.customer:
        return {"error": "Case or customer not found"}
    return analyze_transactions(case.customer, [t for a in case.customer.accounts for t in a.transactions])


def analyze_transactions(customer, transactions, history=None) -> dict:
    """`transactions` is the period under review; `history` is everything known, for comparing with the past."""
    txs = sorted(transactions, key=lambda t: t.timestamp)
    found = rule_findings(customer, txs, sorted(history, key=lambda t: t.timestamp) if history else txs)
    found += sanctions.confirmed_findings(customer.sanctions_matches, txs)
    model = model_finding(txs)
    if model and model["watch"]:
        why = f", mainly for: {'; '.join(model['reasons'])}" if model["reasons"] else ""
        found.append(_finding("learned_pattern", model["rank"], "HIGH" if model["alert"] else "MEDIUM",
                              f"AEGIS's model ranks the last five days above {model['rank']:.1%} of ordinary accounts{why}",
                              "Review the last five days of transactions together", []))
    top = max((d["score"] for d in found), default=0.0)
    return {
        "customer_id": customer.id, "customer_name": customer.name, "risk_rating": customer.risk_rating,
        "total_transactions": len(txs), "total_volume": sum(t.amount for t in txs),
        "detections": found, "model": model and {**model, "version": detection_model.info()["version"]},
        "overall_risk_score": top,  # the strongest finding: averaging would let a weak one hide it
        "risk_level": "HIGH" if any(d["severity"] == "HIGH" for d in found) else "MEDIUM" if found else "LOW",
    }


def rule_findings(customer, txs, history=None) -> list[dict]:
    """`txs` in time order"""
    if not txs:
        return []
    checks = (_structuring(txs), _pass_through(txs), _round_trip(txs), _funnel(txs), _velocity(txs), _volume(customer, txs, history or txs), _geography(txs))
    return [f for f in checks if f]


def _finding(kind, score, severity, evidence, recommendation, txs):
    return {"type": kind, "score": round(min(float(score), 1.0), 4), "severity": severity, "evidence": evidence,
            "recommendation": recommendation, "transactions": [t.txn_id for t in txs]}


def _incoming(t):
    """True, False, or None when the record doesn't say"""
    if t.direction:
        return t.direction == "in"
    kind = t.txn_type.lower()
    return True if any(w in kind for w in CREDIT) else False if any(w in kind for w in DEBIT) else None


def _windows(txs, length):
    """Each run of transactions within `length` of the one that starts it"""
    end = 0
    for start in range(len(txs)):
        while end < len(txs) and txs[end].timestamp - txs[start].timestamp <= length:
            end += 1
        yield txs[start:end]


def _days(txs):
    n = (txs[-1].timestamp - txs[0].timestamp).days + 1
    return "one day" if n == 1 else f"{n} days"


def _structuring(txs):
    """Repeated amounts kept just under the reporting limit"""
    limit = settings.REPORTING_LIMIT
    near = [t for t in txs if 0.8 * limit <= t.amount < limit]
    best = max(_windows(near, timedelta(days=5)), key=len, default=[])
    if len(best) < 3:
        return None
    return _finding("structuring", 0.55 + 0.05 * len(best), "HIGH" if len(best) >= 6 else "MEDIUM",
                    f"{len(best)} transactions within {_days(best)} were each between {0.8 * limit:,.0f} and {limit:,.0f}, just under the {limit:,.0f} reporting limit. "
                    f"Together they come to {sum(t.amount for t in best):,.2f}", "Ask why the money was moved in separate amounts", best)


def _pass_through(txs):
    """Money that arrives and leaves again within two days"""
    if any(_incoming(t) is None for t in txs):
        return None
    total_in = sum(t.amount for t in txs if _incoming(t))
    best = None
    for w in _windows(txs, timedelta(hours=48)):
        if not _incoming(w[0]):
            continue
        came, left = (sum(t.amount for t in w if _incoming(t) is side) for side in (True, False))
        if came >= settings.REPORTING_LIMIT and 0.8 * came <= left <= 1.1 * came and came >= 0.5 * total_in and (not best or came > best[0]):
            best = came, left, w
    if not best:
        return None
    came, left, w = best
    share = came / total_in
    return _finding("layering", 0.6 + 0.4 * share, "HIGH" if share >= 0.8 else "MEDIUM",
                    f"{came:,.2f} came in and {left:,.2f} went out again within 48 hours. That is {share:.0%} of all money received in the period",
                    "Find out where the money came from and why it moved straight on", w)


def _round_trip(txs):
    """Money sent back to whoever sent it"""
    sides = defaultdict(lambda: ([], []))
    for t in txs:
        if t.counterparty and _incoming(t) is not None:
            sides[t.counterparty.strip().lower()][0 if _incoming(t) else 1].append(t)
    best = None
    for got, sent in sides.values():
        came, left = sum(t.amount for t in got), sum(t.amount for t in sent)
        if came >= settings.REPORTING_LIMIT and 0.8 * came <= left <= 1.2 * came and (not best or came > best[0]):
            best = came, left, got + sent
    if not best:
        return None
    came, left, both = best
    return _finding("round_trip", 0.8, "MEDIUM", f"{both[0].counterparty} sent {came:,.2f} and was sent {left:,.2f} back",
                    "Ask for the contract or loan agreement behind these payments", both)


def _funnel(txs):
    """Many payers feeding one or two receivers, or the reverse"""
    known = [t for t in txs if t.counterparty and _incoming(t) is not None]
    best = None
    for w in _windows(known, timedelta(days=5)):
        for side in (True, False):
            many = [t for t in w if _incoming(t) is side]
            few = [t for t in w if _incoming(t) is not side]
            a, b = ({t.counterparty.strip().lower() for t in s} for s in (many, few))
            moved, onward = sum(t.amount for t in many), sum(t.amount for t in few)
            if len(a) >= 8 and 1 <= len(b) <= 2 and moved >= settings.REPORTING_LIMIT and 0.8 * moved <= onward <= 1.2 * moved and (not best or len(a) > best[0]):
                best = len(a), len(b), side, moved, onward, many + few
    if not best:
        return None
    a, b, gathered, moved, onward, w = best
    ends = "one party" if b == 1 else "two parties"
    text = (f"{a} different parties paid in {moved:,.2f} within five days, and {onward:,.2f} went out to {ends}" if gathered
            else f"{onward:,.2f} came in from {ends}, and {moved:,.2f} went out to {a} different parties within five days")
    return _finding("funnel_account", 0.6 + 0.02 * a, "HIGH" if a >= 12 else "MEDIUM", text, "Check whether the customer is collecting or paying out for someone else", w)


def _velocity(txs):
    """A burst of activity far above the customer's own normal day"""
    burst = max(_windows(txs, timedelta(hours=24)), key=len)
    if len(burst) < 20:
        return None
    first, last = burst[0].timestamp, burst[-1].timestamp
    other = [t for t in txs if t.timestamp < first or t.timestamp > last]
    span = max((txs[-1].timestamp - txs[0].timestamp).total_seconds() / 86400 - 1, 1)
    if span < 14:
        text, score = "There are fewer than 14 other days to compare that with", 0.75
    else:
        usual = len(other) / span
        if len(burst) < 5 * max(usual, 1):
            return None
        text, score = f"The average on other days is {usual:.1f}", 0.8 + min(len(burst) / max(usual, 1), 40) / 200
    return _finding("velocity_anomaly", score, "HIGH" if score >= 0.9 else "MEDIUM", f"{len(burst)} transactions were made within 24 hours. {text}",
                    "Ask what the burst of payments was for", burst)


def _volume(customer, txs, history):
    """More money coming in than the customer said to expect, or than they have had before"""
    end = txs[-1].timestamp
    received = [t for t in history if _incoming(t)]
    if not received:
        return None
    month = [t for t in received if timedelta(0) <= end - t.timestamp <= timedelta(days=30)]
    total = sum(t.amount for t in month)
    declared = getattr(customer, "expected_monthly_volume", None)
    if declared:
        ratio = total / declared
        if ratio >= 3:
            return _finding("income_mismatch", 0.7 + min(ratio, 10) / 40, "HIGH" if ratio >= 5 else "MEDIUM",
                            f"{total:,.2f} came in over 30 days. The customer declared an expected {declared:,.2f} a month, so this is {ratio:.1f} times as much",
                            "Ask for proof of income and update the customer's profile", month)
        return None
    earlier = [t for t in received if end - t.timestamp > timedelta(days=30)]
    days = (end - received[0].timestamp).days - 30
    if days < 60 or total < settings.REPORTING_LIMIT:
        return None
    usual = sum(t.amount for t in earlier) / days * 30
    if not usual or total < 4 * usual:
        return None
    return _finding("unusual_volume", 0.7 + min(total / usual, 20) / 100, "MEDIUM",
                    f"{total:,.2f} came in over 30 days. The average before that was {usual:,.2f} a month, so this is {total / usual:.1f} times as much",
                    "Ask what changed", month)


def _geography(txs):
    """Payments naming a country on a FATF list"""
    hits = [(t, country_risk.listed(t.country)) for t in txs]
    hits = [(t, l) for t, l in hits if l]
    if not hits:
        return None
    worst = any(name == "call for action" for _, (_, name) in hits)
    places = sorted({f"{t.country} ({name})" for t, (_, name) in hits})
    return _finding("geographic_risk", 0.95 if worst else 0.6, "HIGH" if worst else "MEDIUM",
                    f"{len(hits)} transactions worth {sum(t.amount for t, _ in hits):,.2f} involve countries on the FATF lists of {country_risk.AS_OF}: {', '.join(places)}",
                    "Apply enhanced checks and screen the parties against sanctions lists" if worst else "Take the country into account when judging the rest of the activity",
                    [t for t, _ in hits])


def model_finding(txs):
    """Score the most recent five days with AEGIS's own model"""
    if not txs:
        return None
    start = max(t.timestamp for t in txs) - timedelta(days=detection_model.WINDOW_DAYS)
    recent = [t for t in txs if t.timestamp >= start]
    incoming = [_incoming(t) for t in recent]
    # A partly filled column would mislead the model, so it counts as unknown
    return detection_model.score([t.timestamp.replace(tzinfo=timezone.utc).timestamp() for t in recent], [abs(t.amount) for t in recent],
                                 None if None in incoming else incoming)
