from sqlalchemy import Column, Integer, String, DateTime, Float, Boolean, ForeignKey, Enum, Text, false
from sqlalchemy.orm import relationship
from datetime import datetime
import enum

from .db.base import Base


class RoleEnum(str, enum.Enum):
    analyst = "analyst"
    admin = "admin"
    auditor = "auditor"


class CaseStatus(str, enum.Enum):
    open = "open"
    assigned = "assigned"
    in_review = "in_review"
    closed = "closed"
    escalated = "escalated"


class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(100), unique=True, nullable=False, index=True)
    full_name = Column(String(200), nullable=True)
    email = Column(String(200), unique=True, nullable=False, index=True)
    hashed_password = Column(String(512), nullable=False)
    role = Column(Enum(RoleEnum), default=RoleEnum.analyst)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    two_step_on = Column(Boolean, nullable=False, default=False, server_default=false())
    two_step_secret = Column(String(300), nullable=True)  # encrypted
    two_step_last = Column(Integer, nullable=False, default=0, server_default="0")  # so no code works twice
    backup_codes = Column(Text, nullable=True)  # JSON list of hashes

    cases = relationship("Case", back_populates="assigned_to_user")
    ai_invocations = relationship("AIInvocation", back_populates="user")
    audit_logs = relationship("AuditLog", back_populates="user")


class Customer(Base):
    __tablename__ = "customers"
    id = Column(Integer, primary_key=True, index=True)
    customer_id = Column(String(100), unique=True, nullable=False, index=True)
    name = Column(String(256), nullable=False)
    risk_rating = Column(Integer, default=3)
    kyc = Column(Text, nullable=True)
    expected_monthly_volume = Column(Float, nullable=True)  # what the customer said to expect
    created_at = Column(DateTime, default=datetime.utcnow)

    sanctions_version = Column(String(64), nullable=True)  # the lists this name was last compared with
    sanctions_matches = relationship("SanctionsMatch")
    accounts = relationship("Account", back_populates="customer")
    cases = relationship("Case", back_populates="customer")


class Account(Base):
    __tablename__ = "accounts"
    id = Column(Integer, primary_key=True, index=True)
    account_id = Column(String(100), unique=True, nullable=False, index=True)
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=False)
    account_type = Column(String(50), nullable=True)
    balance = Column(Float, default=0.0)
    created_at = Column(DateTime, default=datetime.utcnow)

    customer = relationship("Customer", back_populates="accounts")
    transactions = relationship("Transaction", back_populates="account")


class Transaction(Base):
    __tablename__ = "transactions"
    id = Column(Integer, primary_key=True, index=True)
    txn_id = Column(String(150), unique=True, nullable=False, index=True)
    amount = Column(Float, nullable=False)
    txn_type = Column(String(50), nullable=False)
    account_id = Column(Integer, ForeignKey("accounts.id"), nullable=False)
    timestamp = Column(DateTime, default=datetime.utcnow)
    meta_data = Column(Text, nullable=True)  # Renamed from 'metadata' to avoid SQLAlchemy reserved word
    direction = Column(String(3), nullable=True)  # "in" or "out"; empty when the source didn't say
    counterparty = Column(String(200), nullable=True)
    country = Column(String(100), nullable=True)
    screened_at = Column(DateTime, nullable=True, index=True)  # empty until the pipeline has checked it

    sanctions_version = Column(String(64), nullable=True)
    account = relationship("Account", back_populates="transactions")


class Case(Base):
    __tablename__ = "cases"
    id = Column(Integer, primary_key=True, index=True)
    case_ref = Column(String(150), unique=True, nullable=False, index=True)
    title = Column(String(300), nullable=False)
    description = Column(Text, nullable=True)
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=True)
    assigned_to = Column(Integer, ForeignKey("users.id"), nullable=True)
    status = Column(Enum(CaseStatus), default=CaseStatus.open)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow)

    customer = relationship("Customer", back_populates="cases")
    assigned_to_user = relationship("User", back_populates="cases")

    @property
    def assignee(self):
        return self.assigned_to_user and (self.assigned_to_user.full_name or self.assigned_to_user.username)

    sars = relationship("SARReport", back_populates="case")


class SARReport(Base):
    __tablename__ = "sar_reports"
    id = Column(Integer, primary_key=True, index=True)
    sar_ref = Column(String(150), unique=True, nullable=False, index=True)
    case_id = Column(Integer, ForeignKey("cases.id"), nullable=False)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    narrative = Column(Text, nullable=True)
    approved = Column(Boolean, default=False)
    # pending, approved, returned, rejected, or replaced (by a newer automatic draft)
    decision = Column(String(20), nullable=False, default="pending", server_default="pending", index=True)
    decided_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    decided_at = Column(DateTime, nullable=True)
    decision_note = Column(Text, nullable=True)
    reminders_sent = Column(Integer, nullable=False, default=0, server_default="0")
    last_reminded_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow)

    case = relationship("Case", back_populates="sars")
    cqi = relationship("CQIScore", back_populates="sar", uselist=False)
    author = relationship("User", foreign_keys=[created_by])
    decider = relationship("User", foreign_keys=[decided_by])
    typologies = relationship("TypologyDetection")

    @property
    def case_ref(self):
        return self.case.case_ref

    @property
    def case_title(self):
        return self.case.title

    @property
    def customer(self):
        return self.case.customer

    @property
    def author_name(self):
        return self.author.full_name or self.author.username

    @property
    def decided_by_name(self):
        return self.decider and (self.decider.full_name or self.decider.username)


class CQIScore(Base):
    __tablename__ = "cqi_scores"
    id = Column(Integer, primary_key=True, index=True)
    sar_id = Column(Integer, ForeignKey("sar_reports.id"), nullable=False, unique=True)
    evidence_coverage = Column(Float, default=0.0)
    completeness = Column(Float, default=0.0)
    confidence = Column(Float, default=0.0)
    traceability = Column(Float, default=0.0)
    overall_score = Column(Float, default=0.0)
    calculated_at = Column(DateTime, default=datetime.utcnow)

    sar = relationship("SARReport", back_populates="cqi")


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    action = Column(String(200), nullable=False)
    entity_type = Column(String(100), nullable=True)
    entity_id = Column(String(100), nullable=True)
    meta_data = Column(Text, nullable=True)  # Renamed from 'metadata' (SQLAlchemy reserved word)
    timestamp = Column(DateTime, default=datetime.utcnow, index=True)

    user = relationship("User", back_populates="audit_logs")

    @property
    def username(self):
        return self.user and self.user.username


class TypologyDetection(Base):
    __tablename__ = "typology_detections"
    id = Column(Integer, primary_key=True, index=True)
    sar_id = Column(Integer, ForeignKey("sar_reports.id"), nullable=True)
    detection_type = Column(String(100), nullable=False)
    score = Column(Float, default=0.0)
    details = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class AIInvocation(Base):
    __tablename__ = "ai_invocations"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    sar_id = Column(Integer, ForeignKey("sar_reports.id"), nullable=True)
    prompt = Column(Text, nullable=True)
    response = Column(Text, nullable=True)
    model = Column(String(100), nullable=True)
    tokens = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="ai_invocations")


class Screening(Base):
    """One automatic check of one customer's new transactions, kept whether or not it raised a case."""
    __tablename__ = "screenings"
    id = Column(Integer, primary_key=True, index=True)
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=False, index=True)
    case_id = Column(Integer, ForeignKey("cases.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    transactions = Column(Integer, nullable=False)
    model_score = Column(Float, nullable=True)  # rank among ordinary accounts, 0-1; empty with too few transactions
    model_version = Column(String(20), nullable=True)
    findings = Column(Text, nullable=False)  # JSON list
    spot_check = Column(Boolean, nullable=False, default=False)  # dismissed, but chosen for a person to check
    checked_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    checked_at = Column(DateTime, nullable=True)

    customer = relationship("Customer")


class PipelineState(Base):
    """A single row that shows whether the automatic pipeline is alive."""
    __tablename__ = "pipeline_state"
    id = Column(Integer, primary_key=True)
    last_run_at = Column(DateTime, nullable=True)
    last_error = Column(Text, nullable=True)


class SanctionsList(Base):
    __tablename__ = "sanctions_lists"
    source = Column(String(10), primary_key=True)
    published = Column(String(40), nullable=True)
    fetched_at = Column(DateTime, nullable=False)
    names = Column(Integer, nullable=False)
    version = Column(String(64), nullable=False)


class SanctionedName(Base):
    __tablename__ = "sanctioned_names"
    id = Column(Integer, primary_key=True)
    source = Column(String(10), nullable=False, index=True)
    ref = Column(String(100), nullable=False)
    name = Column(String(500), nullable=False)
    details = Column(String(500), nullable=True)


class SanctionsMatch(Base):
    """A name that resembles a listed one, and what a person decided about it"""
    __tablename__ = "sanctions_matches"
    id = Column(Integer, primary_key=True)
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=False, index=True)
    name = Column(String(300), nullable=False)
    is_customer = Column(Boolean, nullable=False)  # otherwise someone the customer deals with
    source = Column(String(10), nullable=False)
    ref = Column(String(100), nullable=False)
    listed_name = Column(String(500), nullable=False)
    details = Column(String(500), nullable=True)
    score = Column(Float, nullable=False)
    decision = Column(String(10), nullable=False, default="pending", index=True)  # pending, same, different
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    decided_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    decided_at = Column(DateTime, nullable=True)
    case_id = Column(Integer, ForeignKey("cases.id"), nullable=True)

    customer = relationship("Customer", overlaps="sanctions_matches")
