from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import models
from ..core.deps import require_role
from ..db.session import get_db
from ..schemas import UserRead

router = APIRouter()


@router.get("/users", response_model=List[UserRead])
def list_users(db: Session = Depends(get_db), current=Depends(require_role("admin"))):
    return db.query(models.User).order_by(models.User.id).all()


def _set_active(db, current, user_id, active):
    user = db.get(models.User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if user.id == current.id:
        raise HTTPException(status_code=400, detail="You can't change your own account status")
    user.is_active = active
    db.add(models.AuditLog(user_id=current.id, action="USER_ACTIVATED" if active else "USER_DEACTIVATED",
                           entity_type="User", entity_id=str(user.id), meta_data=f"username={user.username}"))
    db.commit()
    return {"ok": True}


@router.post("/users/{user_id}/deactivate")
def deactivate_user(user_id: int, db: Session = Depends(get_db), current=Depends(require_role("admin"))):
    return _set_active(db, current, user_id, False)


@router.post("/users/{user_id}/activate")
def activate_user(user_id: int, db: Session = Depends(get_db), current=Depends(require_role("admin"))):
    return _set_active(db, current, user_id, True)
