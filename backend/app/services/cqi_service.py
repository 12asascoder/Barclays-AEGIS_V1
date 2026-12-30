import re
from .. import models
from datetime import datetime
from .regulatory_simulation_service import simulate_regulatory_review


def calculate_cqi(db, sar_id: int):
    """
    Enhanced CQI calculation incorporating regulatory simulation
    Combines traditional metrics with defensibility analysis
    """
    sar = db.query(models.SARReport).filter(models.SARReport.id == sar_id).first()
    if not sar:
        raise ValueError("SAR not found")
    
    narrative = sar.narrative or ""
    
    # Traditional CQI metrics
    # Cited transactions: the drafted "- date  ID" lines whatever a bank's IDs look like, or TXN- IDs in hand-written text
    evidence_coverage = min(1.0, len(re.findall(r'^- \d\d \w{3} \d{4}  \S+|txn[-_]', narrative, re.I | re.M)) / 5.0)
    completeness = min(1.0, len(narrative) / 2000.0)
    confidence = 0.8 if 'likely' in narrative or 'probable' in narrative else 0.6
    traceability = 0.7 if 'evidence' in narrative or 'transaction' in narrative else 0.5
    
    # NEW: Incorporate regulatory defensibility score
    try:
        simulation = simulate_regulatory_review(db, sar_id)
        defensibility_score = simulation["overall_defensibility_score"]
    except Exception:
        # Fallback if simulation fails
        defensibility_score = 0.5
    
    # Enhanced overall score: 60% traditional metrics + 40% defensibility
    traditional_score = (evidence_coverage + completeness + confidence + traceability) / 4.0
    overall = (traditional_score * 0.6) + (defensibility_score * 0.4)
    
    cqi = models.CQIScore(
        sar_id=sar.id,
        evidence_coverage=float(evidence_coverage),
        completeness=float(completeness),
        confidence=float(confidence),
        traceability=float(traceability),
        overall_score=float(overall),
        calculated_at=datetime.utcnow(),
    )
    db.add(cqi)
    db.commit()
    db.refresh(cqi)
    return cqi

