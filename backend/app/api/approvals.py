"""What the approver sees: reports to decide on, dismissals to spot-check, and whether the pipeline is running."""
import json
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import models
from ..core.config import settings
from ..core.deps import require_role
from ..db.session import get_db
from ..schemas import Id, PendingApproval, ScreeningRead, SanctionsDecision, SpotCheckRequest
from ..services import detection_model
from ..services.pipeline import REVIEW_DAYS, open_case
from ..services.sanctions import confirmed_findings

router = APIRouter()


@router.get("/")
def inbox(db: Session = Depends(get_db), user=Depends(require_role("admin"))):
    pending = db.query(models.SARReport).filter_by(decision="pending").order_by(models.SARReport.created_at).all()
    checks = db.query(models.Screening).filter_by(spot_check=True, checked_at=None).order_by(models.Screening.created_at).all()
    state = db.get(models.PipelineState, 1)
    names = db.query(models.SanctionsMatch).filter_by(decision="pending").order_by(models.SanctionsMatch.score.desc()).all()
    return {
        "sanctions": [{"id": m.id, "customer_id": m.customer_id, "customer": m.customer.name, "name": m.name, "is_customer": m.is_customer, "source": m.source,
                       "ref": m.ref, "listed_name": m.listed_name, "details": m.details, "score": m.score} for m in names],
        "sanctions_lists": [{"source": s.source, "names": s.names, "fetched_at": s.fetched_at} for s in db.query(models.SanctionsList).order_by(models.SanctionsList.source)],
        "pending": [PendingApproval.model_validate(s) for s in pending],
        "spot_checks": [ScreeningRead.model_validate(s) for s in checks],
        "overdue_after": settings.ESCALATE_AFTER_REMINDERS,
        "email_reminders": bool(settings.SMTP_HOST),
        "pipeline": {
            "last_run_at": state and state.last_run_at,
            "running": bool(state and state.last_run_at and (datetime.utcnow() - state.last_run_at).total_seconds() < 600),
            "last_error": state and state.last_error,
            "model": detection_model.info()["version"],
        },
    }


@router.post("/clear-error")
def clear_error(db: Session = Depends(get_db), user=Depends(require_role("admin"))):
    state = db.get(models.PipelineState, 1)
    if state and state.last_error:
        db.add(models.AuditLog(user_id=user.id, action="PIPELINE_ERROR_CLEARED", meta_data=state.last_error))
        state.last_error = None
        db.commit()
    return {"ok": True}


@router.post("/spot-checks/{screening_id}")
def answer_spot_check(screening_id: Id, payload: SpotCheckRequest, db: Session = Depends(get_db), user=Depends(require_role("admin"))):
    changed = db.query(models.Screening).filter_by(id=screening_id, spot_check=True, checked_at=None).update(
        {"checked_by": user.id, "checked_at": datetime.utcnow()}, synchronize_session=False)
    if not changed:
        raise HTTPException(status_code=404, detail="This check was already answered or doesn't exist")
    screening = db.get(models.Screening, screening_id)
    db.add(models.AuditLog(user_id=user.id, action="DISMISSAL_CONFIRMED" if payload.agree else "DISMISSAL_OVERTURNED",
                           entity_type="Screening", entity_id=str(screening_id), meta_data=f"customer={screening.customer.customer_id}"))
    if not payload.agree:
        latest = max(t.timestamp for a in screening.customer.accounts for t in a.transactions)
        screening.case_id = open_case(db, screening.customer, json.loads(screening.findings), latest - timedelta(days=REVIEW_DAYS)).id
    db.commit()
    return {"ok": True, "case_id": screening.case_id}


@router.post("/sanctions")
def decide_sanctions(payload: SanctionsDecision, db: Session = Depends(get_db), user=Depends(require_role("admin"))):
    """Is this the listed party? A yes opens a case and drafts a report; a no is remembered."""
    waiting = db.query(models.SanctionsMatch).filter(models.SanctionsMatch.id.in_(payload.ids), models.SanctionsMatch.decision == "pending")
    matches = waiting.all()
    changed = waiting.update({"decision": "same" if payload.same else "different", "decided_by": user.id, "decided_at": datetime.utcnow()}, synchronize_session=False)
    if not changed or changed != len(set(payload.ids)) or len({m.customer_id for m in matches}) != 1:
        db.rollback()
        raise HTTPException(status_code=409, detail="Someone has already answered this. The page now shows what is left")
    for m in matches:
        db.refresh(m)
        db.add(models.AuditLog(user_id=user.id, action="SANCTIONS_MATCH_CONFIRMED" if payload.same else "SANCTIONS_MATCH_DISMISSED", entity_type="SanctionsMatch",
                               entity_id=str(m.id), meta_data=f"list={m.source}, reference={m.ref}, similarity={m.score}"))
    case_id = None
    if payload.same:
        customer = matches[0].customer
        db.refresh(customer)
        txs = [t for a in customer.accounts for t in a.transactions]
        found = confirmed_findings(matches, txs)
        named = {i for f in found for i in f["transactions"]}
        latest = max((t.timestamp for t in txs), default=datetime.utcnow())
        since = min([latest - timedelta(days=REVIEW_DAYS)] + [t.timestamp for t in txs if t.txn_id in named])
        case_id = open_case(db, customer, found, since).id
        for m in matches:
            m.case_id = case_id
    db.commit()
    return {"ok": True, "case_id": case_id}
