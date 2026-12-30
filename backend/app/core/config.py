import os
import re
import secrets
from typing import List

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


class Settings(BaseSettings):
    PROJECT_NAME: str = "AEGIS"
    BACKEND_CORS_ORIGINS: List[str] = Field(default=["http://localhost:3000", "http://127.0.0.1:3000"])

    # SQLite needs no server. Set a postgresql:// URL to use Postgres instead.
    DATABASE_URL: str = Field(default=f"sqlite:///{BACKEND_DIR}/aegis.db")

    # Without a configured secret, each process gets its own (sign-ins end on restart).
    JWT_SECRET: str = Field(default_factory=lambda: secrets.token_urlsafe(32))
    JWT_ALGORITHM: str = Field(default="HS256")
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=60 * 24)

    # Everyone must set up two-step sign-in before they can do anything else
    REQUIRE_TWO_STEP: bool = False

    PDF_PASSWORD: str | None = None  # opens the test bank statement

    # Amounts just under this suggest structuring. Set it to your country's limit, in your currency.
    REPORTING_LIMIT: float = Field(default=10_000, gt=0)

    # Automatic pipeline (python manage.py work)
    INBOX_DIR: str = os.path.join(BACKEND_DIR, "..", "inbox")
    REMIND_EVERY_HOURS: float = 24
    ESCALATE_AFTER_REMINDERS: int = 3
    SANCTIONS_UPDATE_HOURS: float = Field(default=24, ge=0)  # 0 stops the daily downloads
    SPOT_CHECK_RATE: float = Field(default=0.05, ge=0, le=1)

    DESKTOP_REMINDERS: bool = False  # install.sh turns this on

    # Reminder emails, sent only when SMTP_HOST is set
    APP_URL: str = "http://localhost:3000"
    SMTP_HOST: str | None = None
    SMTP_PORT: int = 587
    SMTP_USER: str | None = None
    SMTP_PASSWORD: str | None = None
    SMTP_FROM: str = "aegis@localhost"
    ESCALATION_EMAIL: str | None = None

    @field_validator("DATABASE_URL")
    @classmethod
    def use_the_installed_driver(cls, value: str) -> str:
        # Plain postgresql:// means a different driver in each SQLAlchemy version. We install psycopg2.
        return re.sub(r"^postgres(ql)?://", "postgresql+psycopg2://", value)

    @field_validator("JWT_SECRET")
    @classmethod
    def secret_is_private(cls, value: str) -> str:
        if len(value) < 16 or value.startswith("changeme"):
            raise ValueError("JWT_SECRET must be a private value of at least 16 characters; run ./setup.sh or set one in .env")
        return value

    class Config:
        env_file = os.path.join(BACKEND_DIR, "..", ".env")
        env_file_encoding = "utf-8"
        extra = "ignore"


settings = Settings()
