from pydantic import AfterValidator, BaseModel, EmailStr, Field
from typing import Annotated, Literal, Optional
from datetime import datetime
from enum import Enum


class Role(str, Enum):
    analyst = "analyst"
    admin = "admin"
    auditor = "auditor"


# What an ID column can hold. Larger numbers would crash the database driver
Id = Annotated[int, Field(ge=1, le=2**31 - 1)]


def _fits_bcrypt(value: str) -> str:
    if len(value.encode()) > 72:
        raise ValueError("use 72 characters or fewer")
    return value


NewPassword = Annotated[str, Field(min_length=8), AfterValidator(_fits_bcrypt)]


class SanctionsDecision(BaseModel):
    ids: list[Id] = Field(..., min_length=1, max_length=500)
    same: bool


class PasswordChange(BaseModel):
    current_password: str
    new_password: NewPassword


class TwoStepCode(BaseModel):
    code: str = Field(..., max_length=40)


class TwoStepPassword(BaseModel):
    password: str = Field(..., max_length=200)


class TwoStepOff(TwoStepCode, TwoStepPassword):
    pass


class PasswordReset(BaseModel):
    new_password: NewPassword


class UserCreate(BaseModel):
    username: str = Field(..., min_length=3, max_length=100)
    email: EmailStr
    full_name: Optional[str] = None
    password: NewPassword
    role: Optional[Role] = Role.analyst


class Token(BaseModel):
    access_token: Optional[str] = None
    token_type: str = "bearer"
    two_step_required: bool = False  # the password was right; send it again with a code


class TokenData(BaseModel):
    username: Optional[str] = None
    user_id: Optional[int] = None
    role: Optional[Role] = None


class UserRead(BaseModel):
    id: int
    username: str
    email: str  # already checked when it was saved
    full_name: Optional[str]
    role: Role
    is_active: bool
    two_step_on: bool
    created_at: datetime

    class Config:
        from_attributes = True


# Case schemas
class CustomerRead(BaseModel):
    id: int
    customer_id: str
    name: str
    risk_rating: Optional[int]

    class Config:
        from_attributes = True


class CaseCreate(BaseModel):
    case_ref: str = Field(..., min_length=3, max_length=150)
    title: str = Field(..., min_length=3, max_length=300)
    description: Optional[str] = None
    customer_id: Optional[Id] = None


class CaseRead(BaseModel):
    id: int
    case_ref: str
    title: str
    description: Optional[str]
    status: str
    customer_id: Optional[int]
    customer: Optional[CustomerRead] = None
    assigned_to: Optional[int]
    assignee: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


# SAR schemas
class SARGenerateRequest(BaseModel):
    case_id: Id


class SARRead(BaseModel):
    id: int
    sar_ref: str
    case_id: int
    created_by: int
    narrative: Optional[str]
    approved: bool
    decision: str
    created_at: datetime
    case_ref: Optional[str] = None
    case_title: Optional[str] = None

    class Config:
        from_attributes = True


class CQIRead(BaseModel):
    """All values are 0-1."""
    evidence_coverage: float
    completeness: float
    confidence: float
    traceability: float
    overall_score: float

    class Config:
        from_attributes = True


class TypologyRead(BaseModel):
    detection_type: str
    score: float
    details: Optional[str]

    class Config:
        from_attributes = True


class SARDetail(SARRead):
    decided_by_name: Optional[str] = None
    decided_at: Optional[datetime] = None
    decision_note: Optional[str] = None
    author_name: Optional[str] = None
    customer: Optional[CustomerRead] = None
    cqi: Optional[CQIRead] = None
    typologies: list[TypologyRead] = []


class RevisionRequest(BaseModel):
    narrative: str = Field(..., min_length=50, max_length=50_000)


class DecisionRequest(BaseModel):
    decision: Literal["approved", "returned", "rejected"]
    note: Optional[str] = Field(None, max_length=2000)


class PendingApproval(SARRead):
    customer: Optional[CustomerRead] = None
    author_name: Optional[str] = None
    typologies: list[TypologyRead] = []
    reminders_sent: int
    last_reminded_at: Optional[datetime] = None


class ScreeningRead(BaseModel):
    id: int
    customer: CustomerRead
    created_at: datetime
    transactions: int
    model_score: Optional[float]
    findings: str

    class Config:
        from_attributes = True


class SpotCheckRequest(BaseModel):
    agree: bool


# Audit
class AuditLogRead(BaseModel):
    id: int
    user_id: Optional[int]
    username: Optional[str] = None
    action: str
    entity_type: Optional[str]
    entity_id: Optional[str]
    meta_data: Optional[str]  # Renamed from 'metadata' (SQLAlchemy reserved word)
    timestamp: datetime

    class Config:
        from_attributes = True
