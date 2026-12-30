"""Patterns across reports and cases, counted from what the transaction checks recorded."""
import json
from collections import Counter, defaultdict
from datetime import datetime, timedelta

from .. import models

TERMS = ("cryptocurrency", "crypto", "bitcoin", "wallet", "mixer", "darknet", "ransomware", "mule", "stablecoin", "nft", "deepfake", "gambling", "shell company")


def generate_intelligence_report(db) -> dict:
    reports = db.query(models.SARReport).filter(models.SARReport.decision != "replaced").order_by(models.SARReport.created_at).all()
    drift, terms, networks, repeat = _drift(reports), _terms(reports), _shared_counterparties(db, reports), _repeat_customers(db)
    result = {
        "total_reports_analyzed": len(reports),
        "analysis_date": datetime.utcnow().isoformat(),
        "pattern_clusters": _groups(reports),
        "drift_alerts": drift,
        "emerging_typologies": terms,
        "shared_counterparties": networks,
        "network_risks": repeat,
        "recommendations": _actions(drift, terms, networks, repeat),
    }
    db.add(models.AuditLog(action="CROSS_CASE_INTELLIGENCE_GENERATED", entity_type="System", meta_data=f"reports={len(reports)}"))
    db.commit()
    return result


def _groups(reports):
    """Reports whose transactions showed exactly the same set of patterns"""
    groups = defaultdict(list)
    for s in reports:
        kinds = tuple(sorted({t.detection_type for t in s.typologies}))
        if kinds:
            groups[kinds].append(s)
    return [{"patterns": list(k), "size": len(v), "sars": [{"id": s.id, "case_ref": s.case_ref} for s in v]}
            for k, v in sorted(groups.items(), key=lambda g: -len(g[1])) if len(v) > 1]


def _drift(reports):
    """Patterns in the last 30 days against the 30 before. Needs five or more, because small counts swing wildly."""
    now = datetime.utcnow()
    recent, before = Counter(), Counter()
    for s in reports:
        age = now - s.created_at
        bucket = recent if age <= timedelta(days=30) else before if age <= timedelta(days=60) else None
        if bucket is not None:
            bucket.update({t.detection_type for t in s.typologies})
    out = []
    for kind in recent.keys() | before.keys():
        a, b = recent[kind], before[kind]
        if a + b >= 5 and (a >= 1.5 * b or b >= 1.5 * a):
            out.append({"typology": kind, "trend": "INCREASING" if a > b else "DECREASING", "recent_count": a, "previous_count": b,
                        "recommendation": "Check whether the cases are connected" if a > b else "Check that the detection rules still catch it"})
    return sorted(out, key=lambda d: -abs(d["recent_count"] - d["previous_count"]))


def _terms(reports):
    """Watched terms that appear in two or more recent reports"""
    cutoff = datetime.utcnow() - timedelta(days=30)
    texts = [(s.narrative or "").lower() for s in reports if s.created_at >= cutoff]
    counts = {term: sum(term in text for text in texts) for term in TERMS}
    return [{"pattern_keyword": k, "frequency": n} for k, n in sorted(counts.items(), key=lambda c: -c[1]) if n >= 2]


def _shared_counterparties(db, reports):
    """Counterparties in the suspicious transactions of more than one customer.

    Only transactions behind a finding count. Otherwise every shared supermarket would look like a link.
    """
    ids = sorted({i for s in reports for t in s.typologies for i in json.loads(t.details or "{}").get("transactions", [])})
    rows = [r for n in range(0, len(ids), 500) for r in
            db.query(models.Transaction.counterparty, models.Customer.id, models.Customer.name, models.Transaction.amount)
            .join(models.Account, models.Transaction.account_id == models.Account.id)
            .join(models.Customer, models.Account.customer_id == models.Customer.id)
            .filter(models.Transaction.counterparty.isnot(None), models.Transaction.txn_id.in_(ids[n:n + 500]))]
    seen = defaultdict(lambda: {"names": Counter(), "customers": {}, "amount": 0.0, "count": 0})
    for name, customer_id, customer, amount in rows:
        s = seen[name.strip().lower()]
        s["names"][name.strip()] += 1
        s["customers"][customer_id] = customer
        s["amount"] += amount
        s["count"] += 1
    linked = [{"counterparty": s["names"].most_common(1)[0][0], "customers": sorted(s["customers"].values()), "transactions": s["count"], "amount": round(s["amount"], 2)}
              for s in seen.values() if len(s["customers"]) > 1]
    return sorted(linked, key=lambda l: (-len(l["customers"]), -l["amount"]))[:20]


def _repeat_customers(db):
    groups = defaultdict(list)
    for case in db.query(models.Case).filter(models.Case.customer_id.isnot(None)):
        groups[case.customer].append(case.case_ref)
    return sorted(({"customer_id": c.customer_id, "customer_name": c.name, "linked_cases": refs, "case_count": len(refs)}
                   for c, refs in groups.items() if len(refs) > 1), key=lambda r: -r["case_count"])


def _actions(drift, terms, networks, repeat):
    rising = [d for d in drift if d["trend"] == "INCREASING"]
    out = []
    if networks:
        out.append({"category": "Shared counterparties", "finding": f"{len(networks)} counterparties appear in the suspicious transactions of more than one customer",
                    "action": "Review those customers' cases together"})
    if repeat:
        out.append({"category": "Repeat customers", "finding": f"{len(repeat)} customers have more than one case", "action": "Read each customer's earlier cases before deciding on the new one"})
    if rising:
        out.append({"category": "Rising patterns", "finding": f"{', '.join(d['typology'].replace('_', ' ') for d in rising)} rose in the last 30 days", "action": "Check whether the cases are connected"})
    if terms:
        out.append({"category": "Watched terms", "finding": f"{', '.join(t['pattern_keyword'] for t in terms)} came up in several recent reports", "action": "Compare those reports"})
    return out
