"""ORM models. Portable across SQLite and Postgres (JSON → JSONB on Postgres).

Separate from domain entities: repositories map between the two (skill rule). Codes (status,
loan_type, ...) are plain strings validated in the domain, so adding a code needs no migration.
"""

from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    BigInteger,
    Date,
    DateTime,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    MetaData,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

# Named constraints: Alembic needs names to alter tables on SQLite (batch mode) and to diff reliably.
NAMING = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

Json = JSON().with_variant(JSONB(), "postgresql")


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING)
    type_annotation_map = {dict[str, Any]: Json, list[Any]: Json}


def _now() -> Any:
    return mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class ApplicantModel(Base):
    __tablename__ = "applicants"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    last_name: Mapped[str] = mapped_column(String(100))
    first_name: Mapped[str] = mapped_column(String(100))
    # Full register: Fernet-encrypted. Lookup goes through the HMAC hash; the masked form is for display.
    register_token: Mapped[str] = mapped_column(Text)
    register_hash: Mapped[str] = mapped_column(String(64), unique=True)
    register_masked: Mapped[str] = mapped_column(String(16))
    phone: Mapped[str] = mapped_column(String(20))
    employment_type: Mapped[str] = mapped_column(String(20))
    monthly_income: Mapped[int] = mapped_column(BigInteger)
    customer_since: Mapped[date] = mapped_column(Date)
    active_loans: Mapped[int] = mapped_column(Integer, default=0)
    overdue_loans: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = _now()

    applications: Mapped[list["ApplicationModel"]] = relationship(back_populates="applicant")


class ApplicationModel(Base):
    __tablename__ = "applications"
    __table_args__ = (Index("ix_applications_status_submitted", "status", "submitted_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    applicant_id: Mapped[int] = mapped_column(ForeignKey("applicants.id"), index=True)
    loan_type: Mapped[str] = mapped_column(String(20))
    amount: Mapped[int] = mapped_column(BigInteger)
    term_months: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), default="new")
    employment_type: Mapped[str] = mapped_column(String(20))
    monthly_income: Mapped[int] = mapped_column(BigInteger)
    submitted_at: Mapped[date] = mapped_column(Date)
    disbursed_at: Mapped[date | None] = mapped_column(Date)  # portfolio stats
    created_at: Mapped[datetime] = _now()

    applicant: Mapped[ApplicantModel] = relationship(back_populates="applications")


class CaseProgressModel(Base):
    __tablename__ = "case_progress"

    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), primary_key=True)
    current_step: Mapped[str] = mapped_column(String(20))
    state: Mapped[str] = mapped_column(String(20))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    events: Mapped[list["CaseProgressEventModel"]] = relationship(
        order_by="CaseProgressEventModel.position", cascade="all, delete-orphan"
    )


class CaseProgressEventModel(Base):
    __tablename__ = "case_progress_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    application_id: Mapped[int] = mapped_column(
        ForeignKey("case_progress.application_id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int] = mapped_column(Integer)
    step: Mapped[str] = mapped_column(String(20))
    date: Mapped[str | None] = mapped_column(String(10))
    note: Mapped[str | None] = mapped_column(Text)


class InfoPullModel(Base):
    """Every ЗМС / ХУР pull saved on a case; the latest per source is the current one."""

    __tablename__ = "info_pulls"
    __table_args__ = (Index("ix_info_pulls_case_source", "application_id", "source", "id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"))
    source: Mapped[str] = mapped_column(String(20))
    fetched_at: Mapped[str] = mapped_column(String(32))
    payload: Mapped[dict[str, Any]] = mapped_column(Json)  # InfoFetchResult (masked register only)
    created_at: Mapped[datetime] = _now()


class StatementModel(Base):
    __tablename__ = "statements"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    application_id: Mapped[int | None] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), index=True)
    bank: Mapped[str] = mapped_column(String(20))
    file_name: Mapped[str] = mapped_column(String(255))
    period_from: Mapped[str] = mapped_column(String(10))
    period_to: Mapped[str] = mapped_column(String(10))
    # Aggregates (avg_*, salary, loan_payments, monthly, balance_trend, *_by_*, flags): read together, never queried.
    aggregates: Mapped[dict[str, Any]] = mapped_column(Json)
    created_at: Mapped[datetime] = _now()

    transactions: Mapped[list["StatementTransactionModel"]] = relationship(
        order_by="StatementTransactionModel.position", cascade="all, delete-orphan"
    )


class StatementTransactionModel(Base):
    __tablename__ = "statement_transactions"

    statement_id: Mapped[str] = mapped_column(ForeignKey("statements.id", ondelete="CASCADE"), primary_key=True)
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    position: Mapped[int] = mapped_column(Integer)
    date: Mapped[str] = mapped_column(String(10))
    description: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(64), index=True)
    amount: Mapped[int] = mapped_column(BigInteger)
    balance: Mapped[int] = mapped_column(BigInteger)


class AlertModel(Base):
    __tablename__ = "alerts"

    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), primary_key=True)
    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    severity: Mapped[str] = mapped_column(String(10))
    title: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(10))
    detail: Mapped[str | None] = mapped_column(Text)
    evidence: Mapped[list[Any]] = mapped_column(Json, default=list)
    focus: Mapped[dict[str, Any] | None] = mapped_column(Json)
    applicant_tab: Mapped[str | None] = mapped_column(String(10))
    created_at: Mapped[datetime] = _now()


class AlertResolutionModel(Base):
    """Append-only: the latest row per alert is its current resolution."""

    __tablename__ = "alert_resolutions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["application_id", "alert_id"],
            ["alerts.application_id", "alerts.id"],
            ondelete="CASCADE",
            name="fk_alert_resolutions_alert",
        ),
        Index("ix_alert_resolutions_alert", "application_id", "alert_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    application_id: Mapped[int] = mapped_column(Integer)
    alert_id: Mapped[str] = mapped_column(String(128))
    action: Mapped[str] = mapped_column(String(20))
    reason: Mapped[str] = mapped_column(Text)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class AssessmentModel(Base):
    """Every evaluation is kept; the latest per case is the current one."""

    __tablename__ = "assessments"
    __table_args__ = (Index("ix_assessments_case_generated", "application_id", "generated_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"))
    recommendation: Mapped[str] = mapped_column(String(20))
    score: Mapped[int] = mapped_column(Integer)
    risk_level: Mapped[str] = mapped_column(String(10))
    dti: Mapped[float] = mapped_column(Float)
    factors: Mapped[list[Any]] = mapped_column(Json)
    summary: Mapped[str] = mapped_column(Text)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    statement_ids: Mapped[list[Any] | None] = mapped_column(Json)
    alert_ids: Mapped[list[Any] | None] = mapped_column(Json)
    info_fetched: Mapped[dict[str, Any] | None] = mapped_column(Json)


class DecisionModel(Base):
    __tablename__ = "decisions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), unique=True)
    assessment_id: Mapped[int | None] = mapped_column(ForeignKey("assessments.id", ondelete="SET NULL"))
    decision: Mapped[str] = mapped_column(String(20))
    comment: Mapped[str | None] = mapped_column(Text)
    officer: Mapped[str | None] = mapped_column(String(100))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class AuditLogModel(Base):
    __tablename__ = "audit_log"
    __table_args__ = (Index("ix_audit_log_case_at", "application_id", "at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    application_id: Mapped[int | None] = mapped_column(Integer)  # no FK: the log outlives deleted cases
    action: Mapped[str] = mapped_column(String(64))
    actor: Mapped[str] = mapped_column(String(100))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    data: Mapped[dict[str, Any]] = mapped_column(Json, default=dict)


class PortfolioMonthModel(Base):
    """Monthly book figures (disbursed, count, NPL) from core banking; seeded with the demo's numbers.

    Applications in this system are only a slice of the bank's lending, so the dashboard reads these
    instead of summing `applications`.
    """

    __tablename__ = "portfolio_monthly"

    month: Mapped[str] = mapped_column(String(7), primary_key=True)  # YYYY-MM
    disbursed_mln: Mapped[float] = mapped_column(Float)
    count: Mapped[int] = mapped_column(Integer)
    npl_pct: Mapped[float] = mapped_column(Float)
    source: Mapped[str] = mapped_column(String(32), default="seed")  # seed | core_banking
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
