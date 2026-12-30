from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import or_
from sqlalchemy.orm import Session

from .. import models
from ..db.session import get_db
from .config import settings
from .security import decode_access_token, password_stamp

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")


TWO_STEP_FIRST = "Set up two-step sign-in to continue"


def get_signed_in(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)):
    try:
        claims = decode_access_token(token)
        user_id = int(claims["user_id"])
    except Exception:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid auth token")
    user = db.get(models.User, user_id)
    # checked on every request, so deactivation takes effect on existing tokens
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Account not found or deactivated")
    if claims.get("stamp") != password_stamp(user):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Your sign-in details have changed. Sign in again")
    return user


def get_current_user(user=Depends(get_signed_in)):
    if settings.REQUIRE_TWO_STEP and not user.two_step_on:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=TWO_STEP_FIRST)
    return user


def require_role(role: str):
    """Allow the given role; admins are always allowed."""
    def role_checker(user=Depends(get_current_user)):
        if user.role.value not in (role, "admin"):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=f"This needs the {role} role")
        return user
    return role_checker


def visible_cases(db: Session, user: models.User):
    """Cases this user may see: analysts get their own and open ones, others all."""
    query = db.query(models.Case)
    if user.role == models.RoleEnum.analyst:
        query = query.filter(or_(models.Case.assigned_to == user.id, models.Case.status == models.CaseStatus.open))
    return query


def visible_sars(db: Session, user: models.User):
    """SARs this user may see: analysts get those they wrote or whose case they can see."""
    query = db.query(models.SARReport)
    if user.role == models.RoleEnum.analyst:
        case_ids = visible_cases(db, user).with_entities(models.Case.id)
        query = query.filter(or_(models.SARReport.created_by == user.id, models.SARReport.case_id.in_(case_ids)))
    return query
