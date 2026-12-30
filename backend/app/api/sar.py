from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import models
from ..core.deps import get_current_user, require_role, visible_cases, visible_sars
from ..db.session import get_db
from ..schemas import SARDetail, SARGenerateRequest, SARRead
from ..services.ai_service import generate_sar
from ..services.cqi_service import calculate_cqi
from ..services.llm_service import LLMError
from ..services.typology_service import detect_typologies

router = APIRouter()


def _get_visible(db, user, sar_id):
    sar = visible_sars(db, user).filter(models.SARReport.id == sar_id).first()
    if not sar:
        raise HTTPException(status_code=404, detail="SAR not found")
    return sar


@router.post("/generate", response_model=SARRead)
def generate(payload: SARGenerateRequest, db: Session = Depends(get_db), user=Depends(require_role("analyst"))):
    if not visible_cases(db, user).filter(models.Case.id == payload.case_id).first():
        raise HTTPException(status_code=404, detail="Case not found")
    try:
        sar = generate_sar(db, payload.case_id, user.id)
    except LLMError as e:
        raise HTTPException(status_code=502, detail=str(e))
    calculate_cqi(db, sar.id)
    detect_typologies(db, sar.id)
    return sar


@router.get("/", response_model=list[SARRead])
def list_sars(db: Session = Depends(get_db), user=Depends(get_current_user)):
    return visible_sars(db, user).order_by(models.SARReport.created_at.desc()).all()


@router.get("/{sar_id}", response_model=SARDetail)
def get_sar(sar_id: int, db: Session = Depends(get_db), user=Depends(get_current_user)):
    return _get_visible(db, user, sar_id)


@router.post("/{sar_id}/approve")
def approve_sar(sar_id: int, db: Session = Depends(get_db), user=Depends(require_role("admin"))):
    sar = _get_visible(db, user, sar_id)
    if sar.created_by == user.id:
        raise HTTPException(status_code=403, detail="You wrote this report, so someone else has to approve it")
    if sar.approved:
        raise HTTPException(status_code=409, detail="This report is already approved")
    sar.approved = True
    sar.updated_at = datetime.utcnow()
    db.add(models.AuditLog(user_id=user.id, action="SAR_APPROVED", entity_type="SARReport", entity_id=str(sar.id),
                           meta_data=f"sar_ref={sar.sar_ref}, approved_by={user.username}"))
    db.commit()
    return {"ok": True}
