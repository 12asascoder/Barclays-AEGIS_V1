import json
import re
from urllib.parse import quote

from fastapi import APIRouter, Depends, Form, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.exc import IntegrityError
from .. import schemas, models
from ..db.session import get_db
from ..core import security
from ..core.config import settings
from ..core.deps import get_signed_in, require_role
from sqlalchemy.orm import Session
from ..schemas import PasswordChange, Token, TwoStepCode, TwoStepOff, TwoStepPassword, UserCreate, UserRead
from datetime import datetime, timedelta

router = APIRouter()

LOCKOUT, MAX_PER_NAME, MAX_PER_USER, MAX_PER_IP = timedelta(minutes=15), 5, 10, 50
NOBODY = security.hash_password("no such user")


@router.post("/register", response_model=UserRead)
def register(user_in: UserCreate, db: Session = Depends(get_db), current=Depends(require_role("admin"))):
    """Admins create accounts; there is no public sign-up."""
    # check existing
    existing = db.query(models.User).filter((models.User.username == user_in.username) | (models.User.email == user_in.email)).first()
    if existing:
        raise HTTPException(status_code=400, detail="User already exists")
    user = models.User(
        username=user_in.username,
        email=user_in.email,
        full_name=user_in.full_name,
        hashed_password=security.hash_password(user_in.password),
        role=user_in.role,
    )
    db.add(user)
    try:
        db.commit()
        db.refresh(user)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=400, detail="Could not create user")
    
    # Audit log the registration
    audit = models.AuditLog(
        user_id=current.id,
        action="USER_REGISTERED",
        entity_type="User",
        entity_id=str(user.id),
        meta_data=f"username={user.username}, role={user.role.value}",
        timestamp=datetime.utcnow()
    )
    db.add(audit)
    db.commit()
    
    return user


def _client(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _stop_guessing(db, who: str, ip: str, user=None):
    recent = db.query(models.AuditLog).filter(models.AuditLog.action == "LOGIN_FAILED", models.AuditLog.timestamp > datetime.utcnow() - LOCKOUT)
    if (recent.filter(models.AuditLog.entity_id == who).count() >= MAX_PER_NAME or recent.filter(models.AuditLog.meta_data == f"ip={ip}").count() >= MAX_PER_IP
            # Someone who knows the password gets few tries at the code, from however many addresses
            or user and recent.filter(models.AuditLog.user_id == user.id).count() >= MAX_PER_USER):
        raise HTTPException(status_code=429, detail="Too many failed sign-ins. Wait 15 minutes and try again", headers={"Retry-After": "900"})


def _failed(db, who: str, ip: str, user=None):
    db.add(models.AuditLog(user_id=user and user.id, action="LOGIN_FAILED", entity_type="Login", entity_id=who, meta_data=f"ip={ip}"))
    db.commit()


def _use_code(db, user, code: str) -> bool:
    """Accept an app code or a backup code, once. The conditions in the updates stop two requests sharing one."""
    code = re.sub(r"[\s-]", "", code).upper()
    me = db.query(models.User).filter(models.User.id == user.id)
    if re.fullmatch(r"[0-9]{6}", code):
        step = security.matching_step(user.two_step_secret, code)
        return bool(step and me.filter(models.User.two_step_last < step).update({"two_step_last": step}))
    left = security.without_backup_code(user.backup_codes, code)
    if left is None or not me.filter(models.User.backup_codes == user.backup_codes).update({"backup_codes": left}):
        return False
    db.add(models.AuditLog(user_id=user.id, action="BACKUP_CODE_USED", entity_type="User", entity_id=str(user.id)))
    return True


def _confirm(db, request, user, password: str, code: str | None = None):
    """Ask again before a change to sign-in, so a borrowed session can't make it"""
    ip, who = _client(request), f"user {user.id}"
    _stop_guessing(db, who, ip, user)
    if not security.verify_password(password, user.hashed_password) or code is not None and not _use_code(db, user, code):
        db.rollback()
        _failed(db, who, ip, user)
        raise HTTPException(status_code=400, detail="That password is not right" if code is None else "That password or code is not right")


def _token(user) -> str:
    return security.create_access_token({"user_id": user.id, "username": user.username, "role": user.role.value, "stamp": security.password_stamp(user)})


@router.post("/login", response_model=Token)
def login(request: Request, form_data: OAuth2PasswordRequestForm = Depends(), code: str = Form("", max_length=40), db: Session = Depends(get_db)):
    ip = _client(request)
    who = f"{form_data.username.strip().lower()[:60]} from {ip}"[:100]
    _stop_guessing(db, who, ip)
    user = db.query(models.User).filter(
        (models.User.username == form_data.username) | (models.User.email == form_data.username)
    ).first()

    # Check a password either way, so the timing doesn't reveal which usernames exist
    if not security.verify_password(form_data.password[:200], user.hashed_password if user else NOBODY) or not user:
        _failed(db, who, ip)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Incorrect username or password", headers={"WWW-Authenticate": "Bearer"})
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User account is deactivated")
    if user.two_step_on:
        if not code.strip():
            return {"two_step_required": True}
        _stop_guessing(db, who, ip, user)
        if not _use_code(db, user, code):
            db.rollback()
            _failed(db, who, ip, user)
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="That code is not right, or it was already used. Wait for the next one")

    db.add(models.AuditLog(user_id=user.id, action="USER_LOGIN", entity_type="User", entity_id=str(user.id), meta_data=f"username={user.username}"))
    db.commit()
    return {"access_token": _token(user)}


@router.post("/password")
def change_password(payload: PasswordChange, db: Session = Depends(get_db), user=Depends(get_signed_in)):
    if not security.verify_password(payload.current_password[:200], user.hashed_password):
        raise HTTPException(status_code=400, detail="Your current password is not right")
    user.hashed_password = security.hash_password(payload.new_password)
    db.add(models.AuditLog(user_id=user.id, action="PASSWORD_CHANGED", entity_type="User", entity_id=str(user.id)))
    db.commit()
    return {"ok": True}


@router.get("/two-step")
def two_step(user=Depends(get_signed_in)):
    return {"on": user.two_step_on, "required": settings.REQUIRE_TWO_STEP, "backup_codes_left": len(json.loads(user.backup_codes or "[]"))}


@router.post("/two-step/setup")
def set_up_two_step(payload: TwoStepPassword, request: Request, db: Session = Depends(get_db), user=Depends(get_signed_in)):
    """Gives a key for the authenticator app. Nothing changes until a code from the app is confirmed."""
    if user.two_step_on:
        raise HTTPException(status_code=400, detail="Two-step sign-in is already on")
    if "JWT_SECRET" not in settings.model_fields_set:
        raise HTTPException(status_code=400, detail="Set JWT_SECRET in .env first. Without it, codes would stop working after a restart")
    _confirm(db, request, user, payload.password)
    key, user.two_step_secret = security.new_two_step_secret()
    db.commit()
    return {"key": key, "link": f"otpauth://totp/AEGIS:{quote(user.username)}?secret={key}&issuer=AEGIS"}


@router.post("/two-step/on")
def turn_on_two_step(payload: TwoStepCode, db: Session = Depends(get_db), user=Depends(get_signed_in)):
    if user.two_step_on or not user.two_step_secret:
        raise HTTPException(status_code=400, detail="Two-step sign-in is already on" if user.two_step_on else "Start the setup again")
    step = security.matching_step(user.two_step_secret, re.sub(r"\s", "", payload.code))
    if not step:
        raise HTTPException(status_code=400, detail="That code is not right. Check that your phone sets its time automatically, then try the next code")
    codes, user.backup_codes = security.new_backup_codes()
    user.two_step_on, user.two_step_last = True, step
    db.add(models.AuditLog(user_id=user.id, action="TWO_STEP_ON", entity_type="User", entity_id=str(user.id)))
    db.commit()
    return {"backup_codes": codes, "access_token": _token(user)}  # every other session has just ended


@router.post("/two-step/off")
def switch_off_two_step(payload: TwoStepOff, request: Request, db: Session = Depends(get_db), user=Depends(get_signed_in)):
    if settings.REQUIRE_TWO_STEP:
        raise HTTPException(status_code=403, detail="Two-step sign-in is required here, so it can't be turned off")
    if not user.two_step_on:
        raise HTTPException(status_code=400, detail="Two-step sign-in is already off")
    _confirm(db, request, user, payload.password, payload.code)
    security.turn_off_two_step(user)
    db.add(models.AuditLog(user_id=user.id, action="TWO_STEP_OFF", entity_type="User", entity_id=str(user.id)))
    db.commit()
    return {"access_token": _token(user)}
