from collections import defaultdict
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from .. import models
from ..core.deps import get_current_user
from ..db.session import get_db

router = APIRouter()


@router.get("/metrics")
def metrics(db: Session = Depends(get_db), user=Depends(get_current_user)):
    """Quality scores are stored 0-1 and returned here as 0-100."""
    scores = [r[0] for r in db.query(models.CQIScore.overall_score).join(models.SARReport).filter(models.SARReport.decision != "replaced")]

    cutoff = datetime.utcnow() - timedelta(days=60)
    daily = defaultdict(list)
    for score, created in (
        db.query(models.CQIScore.overall_score, models.SARReport.created_at)
        .join(models.SARReport, models.CQIScore.sar_id == models.SARReport.id)
        .filter(models.SARReport.created_at >= cutoff, models.SARReport.decision != "replaced")
    ):
        daily[created.date()].append(score)

    return {
        "sar_volume": db.query(models.SARReport).filter(models.SARReport.decision != "replaced").count(),
        "pending_sars": db.query(models.SARReport).filter(models.SARReport.decision == "pending").count(),
        "open_cases": db.query(models.Case).filter(models.Case.status != models.CaseStatus.closed).count(),
        "average_cqi": round(sum(scores) / len(scores) * 100, 1) if scores else 0.0,
        "risk_score_trend": [
            {"date": f"{day:%b %d}", "score": round(sum(v) / len(v) * 100, 1)} for day, v in sorted(daily.items())
        ],
    }
