"""
SQLAlchemy ORM models (spec section 31).

Indexes are declared on customer_id, priority, upsell_probability, segment,
outreach_status and created_at as required.
"""

from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import (
    Boolean, Date, DateTime, Float, ForeignKey, Index, Integer, JSON,
    String, Text, UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


# ===========================================================================
# Identity & access
# ===========================================================================
class Role(Base):
    __tablename__ = "roles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    description: Mapped[str] = mapped_column(String(255), default="")
    permissions: Mapped[dict] = mapped_column(JSON, default=dict)

    users: Mapped[list["User"]] = relationship(back_populates="role")


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    email: Mapped[str] = mapped_column(String(160), unique=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), default="")
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    role_id: Mapped[int] = mapped_column(ForeignKey("roles.id"), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    manager_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    last_login: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)

    role: Mapped["Role"] = relationship(back_populates="users")

    @property
    def role_name(self) -> str:
        return self.role.name if self.role else "unknown"


# ===========================================================================
# Customers & scoring
# ===========================================================================
class Customer(Base):
    __tablename__ = "customers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    customer_id: Mapped[str] = mapped_column(String(24), unique=True, nullable=False, index=True)
    # Normalized operational identity. Nullable only for legacy rows created
    # before migration 003; every new/upserted row receives this value.
    phone_number: Mapped[str | None] = mapped_column(
        String(32), unique=True, nullable=True, index=True)
    # Masked display value plus keyed hash retained for legacy lookup.
    phone_masked: Mapped[str] = mapped_column(String(16), default="")
    phone_lookup_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)

    account_length: Mapped[int] = mapped_column(Integer, default=0)
    area_code: Mapped[int] = mapped_column(Integer, default=0)
    international_plan: Mapped[int] = mapped_column(Integer, default=0)
    voice_mail_plan: Mapped[int] = mapped_column(Integer, default=0)
    vmail_message: Mapped[int] = mapped_column(Integer, default=0)

    day_mins: Mapped[float] = mapped_column(Float, default=0.0)
    day_calls: Mapped[int] = mapped_column(Integer, default=0)
    day_charge: Mapped[float] = mapped_column(Float, default=0.0)
    eve_mins: Mapped[float] = mapped_column(Float, default=0.0)
    eve_calls: Mapped[int] = mapped_column(Integer, default=0)
    eve_charge: Mapped[float] = mapped_column(Float, default=0.0)
    night_mins: Mapped[float] = mapped_column(Float, default=0.0)
    night_calls: Mapped[int] = mapped_column(Integer, default=0)
    night_charge: Mapped[float] = mapped_column(Float, default=0.0)
    intl_mins: Mapped[float] = mapped_column(Float, default=0.0)
    intl_calls: Mapped[int] = mapped_column(Integer, default=0)
    intl_charge: Mapped[float] = mapped_column(Float, default=0.0)
    custserv_calls: Mapped[int] = mapped_column(Integer, default=0)

    total_mins: Mapped[float] = mapped_column(Float, default=0.0)
    total_calls: Mapped[int] = mapped_column(Integer, default=0)
    total_charge: Mapped[float] = mapped_column(Float, default=0.0)
    avg_mins_per_call: Mapped[float] = mapped_column(Float, default=0.0)
    intl_usage_ratio: Mapped[float] = mapped_column(Float, default=0.0)
    service_call_ratio: Mapped[float] = mapped_column(Float, default=0.0)

    # Observed historical outcome. Label of the retention model only - never an
    # upsell feature (spec section 40).
    churn: Mapped[int] = mapped_column(Integer, default=0)

    segment: Mapped[str] = mapped_column(String(64), default="", index=True)
    upload_batch_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    upload_date: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    assigned_to: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    predictions: Mapped[list["CustomerPrediction"]] = relationship(
        back_populates="customer", cascade="all, delete-orphan")
    prediction_outputs: Mapped[list["PredictionOutput"]] = relationship(
        back_populates="customer")
    outreach: Mapped[list["OutreachRecord"]] = relationship(
        back_populates="customer", cascade="all, delete-orphan")
    contact_state: Mapped["ContactState | None"] = relationship(
        back_populates="customer", uselist=False, cascade="all, delete-orphan")

    __table_args__ = (
        Index("ix_customers_segment_area", "segment", "area_code"),
        Index("ix_customers_total_charge", "total_charge"),
    )


class CustomerPrediction(Base):
    """One row per scoring event - this is the audit trail (spec section 37)."""

    __tablename__ = "customer_predictions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    customer_id: Mapped[str] = mapped_column(
        ForeignKey("customers.customer_id", ondelete="CASCADE"), nullable=False, index=True)
    model_version: Mapped[str] = mapped_column(String(32), nullable=False, index=True)

    upsell_probability: Mapped[float] = mapped_column(Float, default=0.0, index=True)
    # True only for a model trained and calibrated on observed offer outcomes.
    probability_is_calibrated: Mapped[bool] = mapped_column(Boolean, default=False)
    prediction_label: Mapped[str] = mapped_column(String(24), default="No Upsell")
    confidence: Mapped[str] = mapped_column(String(16), default="Low")

    rule_upsell_score: Mapped[int] = mapped_column(Integer, default=0)
    rule_upsell_category: Mapped[str] = mapped_column(String(16), default="Low")

    opportunity_score: Mapped[float] = mapped_column(Float, default=0.0, index=True)
    priority: Mapped[str] = mapped_column(String(16), default="Low", index=True)
    score_components: Mapped[dict] = mapped_column(JSON, default=dict)

    churn_probability: Mapped[float] = mapped_column(Float, default=0.0)
    retention_status: Mapped[str] = mapped_column(String(24), default="Low Risk", index=True)
    retention_reasons: Mapped[list] = mapped_column(JSON, default=list)

    top_factors: Mapped[list] = mapped_column(JSON, default=list)
    recommended_offer: Mapped[str] = mapped_column(String(120), default="")
    recommended_action: Mapped[str] = mapped_column(String(160), default="")
    recommendation_reason: Mapped[str] = mapped_column(Text, default="")

    # Deliberately NOT indexed on its own: is_current is true for ~every row, so
    # a standalone index is useless AND harmful - SQLite's planner picked it for
    # the dashboard join and turned a 7k-row aggregate into a 50M-row nested
    # loop (~60s). It only ever appears alongside customer_id or a sort column,
    # so it lives in the composite indexes below instead.
    is_current: Mapped[bool] = mapped_column(Boolean, default=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    source: Mapped[str] = mapped_column(String(24), default="batch")  # batch|manual|bulk
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)

    customer: Mapped["Customer"] = relationship(back_populates="predictions")

    __table_args__ = (
        # Leading customer_id keeps the "current prediction for this customer"
        # join (used by every list page) an index seek rather than a scan.
        Index("ix_pred_customer_current", "customer_id", "is_current"),
        Index("ix_pred_priority_prob", "priority", "upsell_probability"),
        Index("ix_pred_current_opp", "is_current", "opportunity_score"),
        Index("ix_pred_current_priority", "is_current", "priority"),
    )


class PredictionOutput(Base):
    """Immutable bulk-score result; JSON fields use MySQL 8 native JSON."""

    __tablename__ = "prediction_outputs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    upload_id: Mapped[int] = mapped_column(ForeignKey("data_uploads.id", ondelete="CASCADE"), index=True)
    customer_db_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id", ondelete="SET NULL"), nullable=True, index=True)
    customer_id: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    prediction_label: Mapped[str] = mapped_column(String(24), nullable=False)
    upsell_probability: Mapped[float] = mapped_column(Float, nullable=False)
    opportunity_score: Mapped[float] = mapped_column(Float, nullable=False)
    priority: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    shap_explanation: Mapped[list] = mapped_column(JSON, default=list)
    score_components: Mapped[dict] = mapped_column(JSON, default=dict)
    retention_context: Mapped[dict] = mapped_column(JSON, default=dict)
    recommendation: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)

    customer: Mapped["Customer | None"] = relationship(back_populates="prediction_outputs")


class CustomerSegment(Base):
    __tablename__ = "customer_segments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    description: Mapped[str] = mapped_column(String(255), default="")
    rule_summary: Mapped[str] = mapped_column(String(255), default="")
    customer_count: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class Recommendation(Base):
    """Offer catalogue driving the business-rule recommendation engine."""

    __tablename__ = "recommendations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    category: Mapped[str] = mapped_column(String(48), default="")
    description: Mapped[str] = mapped_column(String(255), default="")
    monthly_price: Mapped[float] = mapped_column(Float, default=0.0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


# ===========================================================================
# Outreach workflow
# ===========================================================================
class OutreachRecord(Base):
    __tablename__ = "outreach_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    customer_id: Mapped[str] = mapped_column(
        ForeignKey("customers.customer_id", ondelete="CASCADE"), nullable=False, index=True)
    employee_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)

    status: Mapped[str] = mapped_column(String(32), default="Pending", index=True)
    outcome: Mapped[str] = mapped_column(String(48), default="")
    channel: Mapped[str] = mapped_column(String(24), default="Call")
    offer_presented: Mapped[str] = mapped_column(String(120), default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    # Point-in-time data for a future real-outcome training set. Customer data
    # can change after a call, so retraining must use what was known then.
    feature_snapshot: Mapped[dict] = mapped_column(JSON, default=dict)
    prediction_snapshot: Mapped[dict] = mapped_column(JSON, default=dict)

    contacted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)

    customer: Mapped["Customer"] = relationship(back_populates="outreach")

    __table_args__ = (Index("ix_outreach_status_created", "status", "created_at"),)


class FollowUp(Base):
    __tablename__ = "followups"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    customer_id: Mapped[str] = mapped_column(
        ForeignKey("customers.customer_id", ondelete="CASCADE"), nullable=False, index=True)
    employee_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    due_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    reason: Mapped[str] = mapped_column(String(255), default="")
    completed: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class ContactState(Base):
    """Contact fatigue protection (spec section 10)."""

    __tablename__ = "contact_state"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    customer_id: Mapped[str] = mapped_column(
        ForeignKey("customers.customer_id", ondelete="CASCADE"),
        unique=True, nullable=False, index=True)
    last_contact_date: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    contact_count: Mapped[int] = mapped_column(Integer, default=0)
    last_contact_result: Mapped[str] = mapped_column(String(48), default="")
    next_allowed_contact_date: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    outreach_status: Mapped[str] = mapped_column(String(32), default="PENDING", index=True)

    customer: Mapped["Customer"] = relationship(back_populates="contact_state")


# ===========================================================================
# Model governance
# ===========================================================================
class ModelVersion(Base):
    __tablename__ = "model_versions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    model_id: Mapped[str] = mapped_column(String(48), nullable=False)
    version: Mapped[str] = mapped_column(String(24), nullable=False)
    algorithm: Mapped[str] = mapped_column(String(64), default="LightGBM")
    training_date: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    dataset_version: Mapped[str] = mapped_column(String(64), default="")
    training_rows: Mapped[int] = mapped_column(Integer, default=0)
    validation_rows: Mapped[int] = mapped_column(Integer, default=0)
    test_rows: Mapped[int] = mapped_column(Integer, default=0)
    feature_count: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(16), default="active", index=True)
    created_by: Mapped[str] = mapped_column(String(64), default="training-pipeline")
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)

    metrics: Mapped[list["ModelMetric"]] = relationship(
        back_populates="model_version", cascade="all, delete-orphan")

    __table_args__ = (UniqueConstraint("model_id", "version", name="uq_model_version"),)


class ModelMetric(Base):
    __tablename__ = "model_metrics"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    model_version_id: Mapped[int] = mapped_column(
        ForeignKey("model_versions.id", ondelete="CASCADE"), nullable=False, index=True)
    split: Mapped[str] = mapped_column(String(16), default="test")
    target: Mapped[str] = mapped_column(String(24), default="upsell")
    accuracy: Mapped[float] = mapped_column(Float, default=0.0)
    precision: Mapped[float] = mapped_column(Float, default=0.0)
    recall: Mapped[float] = mapped_column(Float, default=0.0)
    f1: Mapped[float] = mapped_column(Float, default=0.0)
    roc_auc: Mapped[float] = mapped_column(Float, default=0.0)
    pr_auc: Mapped[float] = mapped_column(Float, default=0.0)
    pr_auc_baseline: Mapped[float] = mapped_column(Float, default=0.0)
    confusion_matrix: Mapped[dict] = mapped_column(JSON, default=dict)
    curves: Mapped[dict] = mapped_column(JSON, default=dict)
    extra: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    model_version: Mapped["ModelVersion"] = relationship(back_populates="metrics")


# ===========================================================================
# Data operations
# ===========================================================================
class DataUpload(Base):
    __tablename__ = "data_uploads"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    uploaded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    rows_uploaded: Mapped[int] = mapped_column(Integer, default=0)
    valid_rows: Mapped[int] = mapped_column(Integer, default=0)
    invalid_rows: Mapped[int] = mapped_column(Integer, default=0)
    duplicates: Mapped[int] = mapped_column(Integer, default=0)
    predicted_upsell: Mapped[int] = mapped_column(Integer, default=0)
    predicted_non_upsell: Mapped[int] = mapped_column(Integer, default=0)
    high_opportunities: Mapped[int] = mapped_column(Integer, default=0)
    medium_opportunities: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(24), default="queued", index=True)
    celery_task_id: Mapped[str] = mapped_column(String(64), default="", index=True)
    result_file: Mapped[str] = mapped_column(String(255), default="")
    result_summary: Mapped[dict] = mapped_column(JSON, default=dict)
    result_preview: Mapped[list] = mapped_column(JSON, default=list)
    failure_reason: Mapped[str] = mapped_column(Text, default="")
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)


class DataQualityReport(Base):
    __tablename__ = "data_quality_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    upload_id: Mapped[int | None] = mapped_column(
        ForeignKey("data_uploads.id", ondelete="SET NULL"), nullable=True)
    source: Mapped[str] = mapped_column(String(64), default="dataset")
    total_records: Mapped[int] = mapped_column(Integer, default=0)
    valid_records: Mapped[int] = mapped_column(Integer, default=0)
    duplicate_records: Mapped[int] = mapped_column(Integer, default=0)
    missing_values: Mapped[int] = mapped_column(Integer, default=0)
    invalid_values: Mapped[int] = mapped_column(Integer, default=0)
    quality_score: Mapped[float] = mapped_column(Float, default=0.0)
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    username: Mapped[str] = mapped_column(String(64), default="")
    action: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(String(48), default="")
    entity_id: Mapped[str] = mapped_column(String(64), default="", index=True)
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    ip_address: Mapped[str] = mapped_column(String(64), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)


class BusinessRule(Base):
    """Runtime-tunable scoring configuration (spec section 6)."""

    __tablename__ = "business_rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    key: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    value: Mapped[dict] = mapped_column(JSON, default=dict)
    description: Mapped[str] = mapped_column(String(255), default="")
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class Report(Base):
    __tablename__ = "reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    report_type: Mapped[str] = mapped_column(String(48), default="upsell_summary")
    period_start: Mapped[date | None] = mapped_column(Date, nullable=True)
    period_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    generated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
