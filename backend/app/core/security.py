from passlib.context import CryptContext
from datetime import datetime, timedelta
from jose import jwt
import base64
import hashlib
import hmac
import json
import secrets
import struct
import time
from typing import Optional
from cryptography.fernet import Fernet, InvalidToken
from .config import settings

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


def create_access_token(subject: str | dict, expires_delta: Optional[timedelta] = None) -> str:
    to_encode = subject if isinstance(subject, dict) else {"sub": subject}
    expire = datetime.utcnow() + (expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES))
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)
    return encoded_jwt


def decode_access_token(token: str) -> dict:
    return jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])


def password_stamp(user) -> str:
    """Goes into each token, so changing the password or two-step sign-in ends every earlier session."""
    return hashlib.sha256((user.hashed_password + (user.two_step_secret if user.two_step_on else "")).encode()).hexdigest()[:16]


# Two-step sign-in: the codes authenticator apps show (RFC 6238)

def _vault() -> Fernet:
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(b"two-step:" + settings.JWT_SECRET.encode()).digest()))


def new_two_step_secret() -> tuple[str, str]:
    """The key to show once, and the encrypted form to store"""
    key = base64.b32encode(secrets.token_bytes(20)).decode()
    return key, _vault().encrypt(key.encode()).decode()


def totp(key: str, step: int) -> str:
    digest = hmac.new(base64.b32decode(key), struct.pack(">Q", step), "sha1").digest()
    at = digest[-1] & 15
    return f"{(struct.unpack('>I', digest[at:at + 4])[0] & 0x7FFFFFFF) % 1_000_000:06d}"


def matching_step(stored: str, code: str) -> int | None:
    """Which 30-second step the code belongs to, allowing for a clock up to 30 seconds out"""
    try:
        key = _vault().decrypt(stored.encode()).decode()
    except InvalidToken:  # JWT_SECRET has changed; an admin has to reset two-step sign-in
        return None
    now = int(time.time()) // 30
    return next((s for s in (now, now - 1, now + 1) if hmac.compare_digest(totp(key, s).encode(), code.encode())), None)


def _hash_backup(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()  # the codes are random, so a slow hash adds nothing


def new_backup_codes() -> tuple[list[str], str]:
    codes = [base64.b32encode(secrets.token_bytes(10)).decode() for _ in range(10)]
    return ["-".join(c[i:i + 4] for i in range(0, 16, 4)) for c in codes], json.dumps([_hash_backup(c) for c in codes])


def without_backup_code(stored: str | None, code: str) -> str | None:
    """The stored list with this code used up, or None if it isn't one of them"""
    left, used = json.loads(stored or "[]"), _hash_backup(code)
    return json.dumps([h for h in left if h != used]) if used in left else None


def turn_off_two_step(user):
    user.two_step_on, user.two_step_secret, user.backup_codes = False, None, None
