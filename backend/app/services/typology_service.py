import json
from datetime import datetime

from .. import models
from .risk_analysis_service import analyze_transaction_risk

KEYWORD_RULES = [
    ("structuring", 0.9, ("structur", "split", "smurf"), "Narrative describes structuring"),
    ("layering", 0.8, ("layer", "obfusc"), "Narrative describes layering"),
    ("velocity_anomaly", 0.85, ("rapid", "velocity", "many tx"), "Narrative describes high transaction velocity"),
]


def detect_typologies(db, sar_id: int, detections=None):
    """Transaction findings first; narrative keywords fill in types the transactions did not show."""
    sar = db.query(models.SARReport).filter(models.SARReport.id == sar_id).first()
    if not sar:
        raise ValueError("SAR not found")

    found = {}
    if detections is None:
        detections = analyze_transaction_risk(db, sar.case_id).get("detections", []) if sar.case_id else []
    for d in detections:
        found[d["type"]] = (d["score"], d["severity"], d["evidence"])
    narrative = (sar.narrative or "").lower()
    for kind, score, stems, evidence in KEYWORD_RULES:
        if kind not in found and any(s in narrative for s in stems):
            found[kind] = (score, "MEDIUM", evidence)

    results = [
        models.TypologyDetection(sar_id=sar.id, detection_type=kind, score=score,
                                 details=json.dumps({"severity": severity, "evidence": evidence}),
                                 created_at=sar.created_at or datetime.utcnow())
        for kind, (score, severity, evidence) in found.items()
    ]
    for r in results:
        db.add(r)
    db.commit()
    return results
