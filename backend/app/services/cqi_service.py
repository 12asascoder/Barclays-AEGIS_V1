"""Compliance Quality Index: how well a report is backed by the records. It never judges whether the suspicion is right."""
import re
from datetime import datetime

from .. import models
from .regulatory_simulation_service import simulate_regulatory_review

CITATION = re.compile(r"^- \d\d \w{3} \d{4}  (\S+)  .+?  -?[\d,]+\.\d\d$", re.M)


def measure(narrative: str, customer, txs, strongest: float, wrong: int) -> dict:
    """`wrong` is how many citations don't match the records"""
    lines = CITATION.findall(narrative)
    cited = [t for t in txs if t.txn_id in narrative]
    text = narrative.lower()
    parts = [
        bool(customer) and customer.name.lower() in text,
        bool(customer) and customer.customer_id.lower() in text,
        bool(customer) and any(a.account_id.lower() in text for a in customer.accounts),
        bool(re.search(r"\b(19|20)\d\d\b", text)),                # when
        bool(re.search(r"\d[\d,]*\.\d\d\b", text)),               # how much
        "suspicio" in text and len(text) > 200,                    # why
    ]
    return {
        "evidence_coverage": min(1.0, len(cited) / min(5, len(txs))) if txs else 0.0,
        "traceability": max(0.0, 1 - wrong / max(len(lines), 1)) if cited else 0.0,
        "completeness": sum(parts) / len(parts),
        "confidence": strongest,
    }


def calculate_cqi(db, sar_id: int):
    from .ai_service import check_citations

    sar = db.get(models.SARReport, sar_id)
    if not sar:
        raise ValueError("SAR not found")
    customer = sar.case.customer
    txs = [t for a in customer.accounts for t in a.transactions] if customer else []
    strongest = max((t.score for t in sar.typologies), default=0.0)
    m = measure(sar.narrative or "", customer, txs, strongest, len(check_citations(sar.narrative or "", txs)))
    review = simulate_regulatory_review(db, sar_id)["overall_defensibility_score"]
    cqi = models.CQIScore(sar_id=sar.id, **m, overall_score=0.6 * sum(m.values()) / 4 + 0.4 * review, calculated_at=datetime.utcnow())
    db.add(cqi)
    db.commit()
    db.refresh(cqi)
    return cqi
