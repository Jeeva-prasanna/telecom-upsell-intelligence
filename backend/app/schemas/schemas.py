"""Pydantic request/response contracts (spec section 30)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


# ===========================================================================
# Auth
# ===========================================================================
class LoginRequest(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    password: str = Field(min_length=4, max_length=128)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    username: str
    email: str
    full_name: str
    role: str
    is_active: bool
    last_login: datetime | None = None


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut
    permissions: list[str]
    navigation: list[str]


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    email: EmailStr
    full_name: str = ""
    password: str = Field(min_length=8, max_length=128)
    role: Literal["admin", "analyst", "employee", "manager"]

    @field_validator("password")
    @classmethod
    def strong_enough(cls, v: str) -> str:
        if v.isalpha() or v.isdigit():
            raise ValueError("Password must mix letters with numbers or symbols.")
        return v


# ===========================================================================
# Prediction
# ===========================================================================
class CustomerFeatures(BaseModel):
    """Manual prediction form payload (spec section 16). Validated server-side."""

    model_config = ConfigDict(populate_by_name=True)

    customer_id: str | None = Field(default=None, max_length=24)
    account_length: int = Field(ge=0, le=300, description="Months on the network")
    area_code: int = Field(ge=100, le=999)
    international_plan: int = Field(ge=0, le=1)
    voice_mail_plan: int = Field(ge=0, le=1)
    vmail_message: int = Field(ge=0, le=100)

    day_mins: float = Field(ge=0, le=500)
    day_calls: int = Field(ge=0, le=250)
    day_charge: float = Field(ge=0, le=100)
    eve_mins: float = Field(ge=0, le=500)
    eve_calls: int = Field(ge=0, le=250)
    eve_charge: float = Field(ge=0, le=100)
    night_mins: float = Field(ge=0, le=500)
    night_calls: int = Field(ge=0, le=250)
    night_charge: float = Field(ge=0, le=100)
    intl_mins: float = Field(ge=0, le=60)
    intl_calls: int = Field(ge=0, le=50)
    intl_charge: float = Field(ge=0, le=20)
    custserv_calls: int = Field(ge=0, le=20)

    @field_validator("vmail_message")
    @classmethod
    def vmail_consistency(cls, v: int, info) -> int:
        if v > 0 and info.data.get("voice_mail_plan") == 0:
            raise ValueError(
                "Voicemail messages cannot be greater than zero when the customer "
                "has no voicemail plan.")
        return v


class TopFactor(BaseModel):
    feature: str
    label: str
    impact: Literal["positive", "negative"]
    explanation: str
    value: float
    display_value: str
    weight: float
    raw_value: float


class OfferAlternative(BaseModel):
    offer_code: str
    name: str
    category: str


class PredictionResult(BaseModel):
    customer_id: str
    prediction: str
    probability: float
    probability_is_calibrated: bool = False
    confidence: str
    rule_upsell_score: int
    rule_upsell_category: str
    opportunity_score: float
    priority: str
    score_components: dict[str, Any]
    top_factors: list[TopFactor]
    retention_status: str
    retention_reasons: list[str]
    churn_probability: float | None
    offer_code: str
    recommended_offer: str
    offer_category: str
    offer_description: str
    monthly_price: float
    recommended_action: str
    recommendation_reason: str
    alternatives: list[OfferAlternative]
    model_version: str


class SimulationRequest(BaseModel):
    """What-if analysis (spec section 11)."""
    customer_id: str | None = None
    base: CustomerFeatures | None = None
    overrides: dict[str, float] = Field(default_factory=dict)

    @field_validator("overrides")
    @classmethod
    def known_fields(cls, v: dict[str, float]) -> dict[str, float]:
        allowed = set(CustomerFeatures.model_fields) - {"customer_id"}
        unknown = set(v) - allowed
        if unknown:
            raise ValueError(f"Cannot simulate unknown fields: {', '.join(sorted(unknown))}")
        return v


# ===========================================================================
# Customers
# ===========================================================================
class CustomerListItem(BaseModel):
    customer_id: str
    phone_masked: str
    segment: str
    account_length: int
    total_mins: float
    total_charge: float
    custserv_calls: int
    upsell_probability: float
    probability_is_calibrated: bool = False
    opportunity_score: float
    priority: str
    prediction_label: str
    top_reason: str
    recommended_action: str
    recommended_offer: str
    retention_status: str
    outreach_status: str
    last_contact: datetime | None
    contact_count: int
    assigned_to: int | None = None
    # Populated only by the Contact Priority Queue, which ranks 1..N.
    rank: int | None = None


class PaginatedCustomers(BaseModel):
    items: list[CustomerListItem]
    total: int
    page: int
    page_size: int
    pages: int


class CustomerStatusUpdate(BaseModel):
    """Operational state change made from a customer/queue action."""
    outreach_status: Literal["PENDING", "CONTACTED", "INTERESTED", "REJECTED"]


class ContactStatus(BaseModel):
    can_contact: bool
    state: str                       # "Contact Safe" | "Contact Cooldown"
    message: str
    last_contact_date: datetime | None
    contact_count: int
    last_contact_result: str
    next_allowed_contact_date: datetime | None
    days_remaining: int


class OutreachEvent(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    status: str
    outcome: str
    channel: str
    offer_presented: str
    notes: str
    employee: str = ""
    contacted_at: datetime | None
    created_at: datetime


class FollowUpItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    customer_id: str
    due_date: date
    reason: str
    completed: bool
    overdue: bool = False


class CustomerDetail(BaseModel):
    profile: dict[str, Any]
    prediction: PredictionResult | None
    contact: ContactStatus
    outreach_history: list[OutreachEvent]
    followups: list[FollowUpItem]
    usage_breakdown: list[dict[str, Any]]
    peer_comparison: list[dict[str, Any]]


# ===========================================================================
# Outreach
# ===========================================================================
OUTCOMES = Literal[
    "Interested", "Accepted", "Rejected", "Not Reachable", "Call Back Later",
    "Already Has Similar Plan", "Not Eligible", "Retention Required",
]


class OutreachCreate(BaseModel):
    customer_id: str
    outcome: OUTCOMES
    channel: Literal["Call", "SMS", "Email", "WhatsApp", "In-Store"] = "Call"
    offer_presented: str = ""
    notes: str = Field(default="", max_length=2000)
    followup_date: date | None = None
    override_cooldown: bool = False


class AssignRequest(BaseModel):
    customer_ids: list[str] = Field(min_length=1, max_length=500)
    employee_id: int


class BatchAssignmentRequest(BaseModel):
    upload_batch_id: str = Field(min_length=1, max_length=64)
    employee_ids: list[int] = Field(min_length=1, max_length=50)


class FairAssignmentRequest(BaseModel):
    """Employees who should share the complete pending workload."""
    employee_ids: list[int] = Field(min_length=1, max_length=50)


# ===========================================================================
# Dashboard / reports
# ===========================================================================
class DashboardSummary(BaseModel):
    total_customers: int
    upsell_opportunities: int
    high_priority: int
    medium_priority: int
    low_priority: int
    average_upsell_probability: float
    outreach_completed: int
    interested: int
    accepted_offers: int
    rejected_offers: int
    followups_due: int
    retention_risk: int
    uncontacted_high_value: int
    conversion_rate: float


class BusinessRuleUpdate(BaseModel):
    key: str
    value: dict[str, Any]


class ReportRequest(BaseModel):
    title: str = "Weekly Upsell Intelligence Report"
    report_type: Literal["upsell_summary", "outreach_performance", "model_health"] = "upsell_summary"
    period_start: date | None = None
    period_end: date | None = None


class AuditOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    username: str
    action: str
    entity_type: str
    entity_id: str
    detail: dict[str, Any]
    created_at: datetime


class MessageResponse(BaseModel):
    message: str
    detail: dict[str, Any] | None = None
