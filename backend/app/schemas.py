from pydantic import BaseModel, EmailStr, Field
from typing import Literal, Optional
from datetime import datetime
from enum import Enum


class Role(str, Enum):
    analyst = "analyst"
    admin = "admin"
    auditor = "auditor"


class UserCreate(BaseModel):
    username: str = Field(..., min_length=3)
    email: EmailStr
    full_name: Optional[str] = None
    password: str = Field(..., min_length=8)
    role: Optional[Role] = Role.analyst


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class TokenData(BaseModel):
    username: Optional[str] = None
    user_id: Optional[int] = None
    role: Optional[Role] = None


class UserRead(BaseModel):
    id: int
    username: str
    email: EmailStr
    full_name: Optional[str]
    role: Role
    is_active: bool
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
    customer_id: Optional[int] = None


class CaseRead(BaseModel):
    id: int
    case_ref: str
    title: str
    description: Optional[str]
    status: str
    customer_id: Optional[int]
    customer: Optional[CustomerRead] = None
    assigned_to: Optional[int]
    created_at: datetime

    class Config:
        from_attributes = True


# SAR schemas
class SARGenerateRequest(BaseModel):
    case_id: int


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
    action: str
    entity_type: Optional[str]
    entity_id: Optional[str]
    meta_data: Optional[str]  # Renamed from 'metadata' (SQLAlchemy reserved word)
    timestamp: datetime

    class Config:
        from_attributes = True
