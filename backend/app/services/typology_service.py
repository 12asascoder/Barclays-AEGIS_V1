import json
from datetime import datetime

from .. import models


def detect_typologies(db, sar_id: int, detections: list[dict]):
    """Record what the transaction checks found. Words in a narrative are not evidence, so they add nothing here."""
    sar = db.get(models.SARReport, sar_id)
    if not sar:
        raise ValueError("SAR not found")
    results = [models.TypologyDetection(sar_id=sar.id, detection_type=d["type"], score=d["score"],
                                        details=json.dumps({"severity": d["severity"], "evidence": d["evidence"], "transactions": d.get("transactions", [])}),
                                        created_at=sar.created_at or datetime.utcnow()) for d in detections]
    db.add_all(results)
    db.commit()
    return results
