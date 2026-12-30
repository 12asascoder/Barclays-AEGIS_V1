import csv
import hashlib
import io
import json
import zipfile
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from .. import models
from ..core.deps import get_current_user, require_role, visible_cases, visible_sars
from ..db.session import get_db
from ..schemas import Id, DecisionRequest, RevisionRequest, SARDetail, SARGenerateRequest, SARRead
from ..services.ai_service import generate_sar, revise_sar

router = APIRouter()


def _get_visible(db, user, sar_id):
    sar = visible_sars(db, user).filter(models.SARReport.id == sar_id).first()
    if not sar:
        raise HTTPException(status_code=404, detail="SAR not found")
    return sar


@router.post("/generate", response_model=SARRead)
def generate(payload: SARGenerateRequest, db: Session = Depends(get_db), user=Depends(require_role("analyst"))):
    case = visible_cases(db, user).filter(models.Case.id == payload.case_id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")
    if case.status == models.CaseStatus.closed:
        raise HTTPException(status_code=409, detail="This case is closed. Open a new case for new activity")
    case.assigned_to = case.assigned_to or user.id
    return generate_sar(db, payload.case_id, user.id)


@router.post("/{sar_id}/revise", response_model=SARRead)
def revise(sar_id: Id, payload: RevisionRequest, db: Session = Depends(get_db), user=Depends(require_role("analyst"))):
    """Save an edited version. The editor becomes its author, so someone else has to approve it."""
    sar = _get_visible(db, user, sar_id)
    if sar.decision not in ("pending", "returned"):
        raise HTTPException(status_code=409, detail="Only a report that is waiting or was sent back can be edited")
    if sar.id != max(s.id for s in sar.case.sars):
        raise HTTPException(status_code=409, detail="There is a newer version of this report")
    sar.case.assigned_to = sar.case.assigned_to or user.id
    try:
        return revise_sar(db, sar, user.id, payload.narrative.strip())
    except ValueError as e:
        raise HTTPException(status_code=422, detail=f"Not saved, because a cited transaction is wrong. {e}")


@router.get("/", response_model=list[SARRead])
def list_sars(db: Session = Depends(get_db), user=Depends(get_current_user)):
    return visible_sars(db, user).order_by(models.SARReport.created_at.desc()).all()


@router.get("/{sar_id}", response_model=SARDetail)
def get_sar(sar_id: Id, db: Session = Depends(get_db), user=Depends(get_current_user)):
    return _get_visible(db, user, sar_id)


def _decide(db, user, sar_id, decision, note=None):
    sar = _get_visible(db, user, sar_id)
    if sar.created_by == user.id:
        raise HTTPException(status_code=403, detail="You wrote this report, so someone else has to decide on it")
    if decision != "approved" and not (note or "").strip():
        raise HTTPException(status_code=400, detail="Say why, so the record is complete")
    # One conditional update, so two people deciding at once can't both succeed
    now = datetime.utcnow()
    changed = db.query(models.SARReport).filter(models.SARReport.id == sar_id, models.SARReport.decision == "pending").update(
        {"decision": decision, "approved": decision == "approved", "decided_by": user.id, "decided_at": now, "updated_at": now,
         "decision_note": (note or "").strip() or None}, synchronize_session=False)
    if not changed:
        db.rollback()
        raise HTTPException(status_code=409, detail="This report has already been decided or replaced")
    if decision == "returned":
        sar.case.status = models.CaseStatus.open  # any analyst can pick it up
        sar.case.assigned_to = None
    else:
        sar.case.status = models.CaseStatus.closed
    db.add(models.AuditLog(user_id=user.id, action=f"SAR_{decision.upper()}", entity_type="SARReport", entity_id=str(sar_id),
                           meta_data=f"sar_ref={sar.sar_ref}, by={user.username}, note={note or ''}"))
    db.commit()
    return {"ok": True}


@router.post("/{sar_id}/approve")
def approve_sar(sar_id: Id, db: Session = Depends(get_db), user=Depends(require_role("admin"))):
    return _decide(db, user, sar_id, "approved")


@router.post("/{sar_id}/decision")
def decide(sar_id: Id, payload: DecisionRequest, db: Session = Depends(get_db), user=Depends(require_role("admin"))):
    return _decide(db, user, sar_id, payload.decision, payload.note)


@router.get("/{sar_id}/package")
def filing_package(sar_id: Id, db: Session = Depends(get_db), user=Depends(require_role("admin"))):
    """Everything needed to file an approved report by hand."""
    sar = _get_visible(db, user, sar_id)
    if not sar.approved:
        raise HTTPException(status_code=409, detail="Only approved reports have a filing package")
    customer = sar.customer
    table = io.StringIO()
    writer = csv.writer(table)
    writer.writerow(["txn_id", "account_id", "timestamp", "type", "direction", "amount", "counterparty", "country"])
    rows = [t for a in customer.accounts for t in a.transactions if t.timestamp <= sar.created_at] if customer else []
    for t in sorted(rows, key=lambda t: t.timestamp):
        writer.writerow([_plain(v) for v in (t.txn_id, t.account.account_id, t.timestamp.isoformat(), t.txn_type, t.direction, t.amount, t.counterparty, t.country)])
    files = {
        "report.txt": sar.narrative or "",
        "transactions.csv": table.getvalue(),
        "decision.json": json.dumps({
            "report": sar.sar_ref, "case": sar.case_ref, "subject": customer and {"reference": customer.customer_id, "name": customer.name},
            "drafted_by": sar.author_name, "drafted_at": sar.created_at.isoformat() + "Z", "decision": sar.decision,
            "approved_by": sar.decided_by_name, "approved_at": sar.decided_at and sar.decided_at.isoformat() + "Z", "note": sar.decision_note}, indent=2),
    }
    files["sha256.txt"] = "".join(f"{hashlib.sha256(body.encode()).hexdigest()}  {name}\n" for name, body in files.items())
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, body in files.items():
            z.writestr(name, body)
    db.add(models.AuditLog(user_id=user.id, action="SAR_PACKAGE_DOWNLOADED", entity_type="SARReport", entity_id=str(sar.id), meta_data=f"sar_ref={sar.sar_ref}"))
    db.commit()
    return Response(out.getvalue(), media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="report-{sar.id}.zip"'})


def _plain(value):
    """Stop a spreadsheet from running text that came from a bank feed as a formula."""
    return "'" + value if isinstance(value, str) and value[:1] in ("=", "+", "-", "@") else value
