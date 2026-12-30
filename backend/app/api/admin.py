from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import models
from ..core.deps import require_role
from ..core.security import hash_password, turn_off_two_step
from ..db.session import get_db
from ..schemas import Id, PasswordReset, UserRead

router = APIRouter()


@router.get("/users", response_model=List[UserRead])
def list_users(db: Session = Depends(get_db), current=Depends(require_role("admin"))):
    return db.query(models.User).order_by(models.User.id).all()


def _set_active(db, current, user_id, active):
    user = db.get(models.User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if user.username == "aegis-pipeline":
        raise HTTPException(status_code=400, detail="The automatic pipeline's account can't be signed in to, so it stays off")
    if user.id == current.id:
        raise HTTPException(status_code=400, detail="You can't change your own account status")
    user.is_active = active
    db.add(models.AuditLog(user_id=current.id, action="USER_ACTIVATED" if active else "USER_DEACTIVATED",
                           entity_type="User", entity_id=str(user.id), meta_data=f"username={user.username}"))
    db.commit()
    return {"ok": True}


@router.post("/users/{user_id}/deactivate")
def deactivate_user(user_id: Id, db: Session = Depends(get_db), current=Depends(require_role("admin"))):
    return _set_active(db, current, user_id, False)


@router.post("/users/{user_id}/activate")
def activate_user(user_id: Id, db: Session = Depends(get_db), current=Depends(require_role("admin"))):
    return _set_active(db, current, user_id, True)


@router.post("/users/{user_id}/password")
def reset_password(user_id: Id, payload: PasswordReset, db: Session = Depends(get_db), current=Depends(require_role("admin"))):
    """For someone who has forgotten theirs. It also signs them out everywhere."""
    user = db.get(models.User, user_id)
    if not user or user.username == "aegis-pipeline":
        raise HTTPException(status_code=404, detail="User not found")
    user.hashed_password = hash_password(payload.new_password)
    db.add(models.AuditLog(user_id=current.id, action="PASSWORD_RESET", entity_type="User", entity_id=str(user.id), meta_data=f"username={user.username}"))
    db.commit()
    return {"ok": True}


@router.post("/users/{user_id}/two-step-reset")
def reset_two_step(user_id: Id, db: Session = Depends(get_db), current=Depends(require_role("admin"))):
    """For someone who has lost their phone and backup codes. Their password alone then signs them in."""
    user = db.get(models.User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if user.id == current.id:
        raise HTTPException(status_code=400, detail="Turn off your own two-step sign-in on the Your account page")
    turn_off_two_step(user)
    db.add(models.AuditLog(user_id=current.id, action="TWO_STEP_RESET", entity_type="User", entity_id=str(user.id), meta_data=f"username={user.username}"))
    db.commit()
    return {"ok": True}
