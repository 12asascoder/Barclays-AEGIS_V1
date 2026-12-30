from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import models
from ..core.deps import get_current_user, require_role, visible_cases
from ..db.session import get_db
from ..schemas import Id, CaseCreate, CaseRead, CustomerRead

router = APIRouter()


@router.get("/", response_model=List[CaseRead])
def list_cases(db: Session = Depends(get_db), user=Depends(get_current_user)):
    return visible_cases(db, user).order_by(models.Case.created_at.desc()).all()


@router.get("/customers", response_model=List[CustomerRead])
def list_customers(db: Session = Depends(get_db), user=Depends(require_role("analyst"))):
    return db.query(models.Customer).order_by(models.Customer.name).all()


@router.post("/", response_model=CaseRead, status_code=201)
def create_case(payload: CaseCreate, db: Session = Depends(get_db), user=Depends(require_role("analyst"))):
    if payload.customer_id is not None and not db.get(models.Customer, payload.customer_id):
        raise HTTPException(status_code=400, detail="Customer not found")
    case = models.Case(**payload.model_dump())
    db.add(case)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="A case with this reference already exists")
    db.add(models.AuditLog(user_id=user.id, action="CASE_CREATED", entity_type="Case", entity_id=str(case.id),
                           meta_data=f"case_ref={case.case_ref}"))
    db.commit()
    db.refresh(case)
    return case


@router.post("/{case_id}/take", response_model=CaseRead)
def take_case(case_id: Id, db: Session = Depends(get_db), user=Depends(require_role("analyst"))):
    # One conditional update, so two people can't both take it
    changed = visible_cases(db, user).filter(models.Case.id == case_id, models.Case.assigned_to.is_(None), models.Case.status != models.CaseStatus.closed).update(
        {"assigned_to": user.id, "status": models.CaseStatus.assigned}, synchronize_session=False)
    if not changed:
        raise HTTPException(status_code=409, detail="Someone already has this case, or it is closed")
    db.add(models.AuditLog(user_id=user.id, action="CASE_TAKEN", entity_type="Case", entity_id=str(case_id)))
    db.commit()
    return db.get(models.Case, case_id)


@router.get("/{case_id}", response_model=CaseRead)
def get_case(case_id: Id, db: Session = Depends(get_db), user=Depends(get_current_user)):
    case = visible_cases(db, user).filter(models.Case.id == case_id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")
    return case
