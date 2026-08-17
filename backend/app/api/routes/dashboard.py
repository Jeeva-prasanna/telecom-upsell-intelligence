"""/api/dashboard - every KPI and chart is computed from the database."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import case, func
from sqlalchemy.orm import Session

from app.auth.deps import require_permissions
from app.database.session import get_db
from app.models.entities import (
    ContactState, Customer, CustomerPrediction, FollowUp, OutreachRecord, User,
)
from app.schemas.schemas import DashboardSummary

router = APIRouter(prefix="/dashboard", tags=["dashboard"])

_current = CustomerPrediction.is_current.is_(True)


@router.get("/summary", response_model=DashboardSummary)
def summary(db: Session = Depends(get_db),
            _: User = Depends(require_permissions("dashboard:view"))):
    total_customers = db.query(func.count(Customer.id)).scalar() or 0

    # Executive dashboard cards describe the entire scored customer book.
    # Pending-only filtering is applied in the operational queue, not here;
    # otherwise every weekly upload would appear to replace historical totals.
    agg = db.query(
        func.count(CustomerPrediction.id),
        func.avg(CustomerPrediction.upsell_probability),
        func.sum(case((CustomerPrediction.prediction_label == "Upsell", 1), else_=0)),
        func.sum(case((CustomerPrediction.priority == "High", 1), else_=0)),
        func.sum(case((CustomerPrediction.priority == "Medium", 1), else_=0)),
        func.sum(case((CustomerPrediction.priority == "Low", 1), else_=0)),
        func.sum(case((CustomerPrediction.retention_status == "High Risk", 1), else_=0)),
    ).filter(_current).first()

    _, avg_prob, upsell, high, medium, low, retention = agg or (0, 0, 0, 0, 0, 0, 0)

    status_rows = dict(
        db.query(ContactState.outreach_status, func.count())
        .group_by(ContactState.outreach_status).all())

    contacted = int(db.query(func.count(ContactState.id))
                    .filter(ContactState.contact_count > 0).scalar() or 0)
    interested = int(status_rows.get("INTERESTED", 0) + status_rows.get("Interested", 0))
    accepted = int(status_rows.get("ACCEPTED", 0) + status_rows.get("Accepted", 0))
    rejected = int(status_rows.get("REJECTED", 0) + status_rows.get("Rejected", 0))

    followups_due = int(
        db.query(func.count(FollowUp.id))
        .filter(FollowUp.completed.is_(False),
                FollowUp.due_date <= date.today()).scalar() or 0)

    uncontacted_high = int(
        db.query(func.count(CustomerPrediction.id))
        .outerjoin(ContactState,
                   ContactState.customer_id == CustomerPrediction.customer_id)
        .filter(_current, CustomerPrediction.priority == "High",
                (ContactState.contact_count.is_(None)) | (ContactState.contact_count == 0))
        .scalar() or 0)

    return DashboardSummary(
        total_customers=int(total_customers),
        upsell_opportunities=int(upsell or 0),
        high_priority=int(high or 0),
        medium_priority=int(medium or 0),
        low_priority=int(low or 0),
        average_upsell_probability=round(float(avg_prob or 0.0), 4),
        outreach_completed=contacted,
        interested=interested,
        accepted_offers=accepted,
        rejected_offers=rejected,
        followups_due=followups_due,
        retention_risk=int(retention or 0),
        uncontacted_high_value=uncontacted_high,
        conversion_rate=round(100.0 * accepted / contacted, 2) if contacted else 0.0,
    )


@router.get("/priority-distribution")
def priority_distribution(db: Session = Depends(get_db),
                          _: User = Depends(require_permissions("dashboard:view"))):
    """Donut: upsell vs non-upsell, plus the priority split."""
    rows = (db.query(CustomerPrediction.priority, func.count())
            .filter(_current).group_by(CustomerPrediction.priority).all())
    label_rows = (db.query(CustomerPrediction.prediction_label, func.count())
                  .filter(_current).group_by(CustomerPrediction.prediction_label).all())
    return {
        "priority": [{"name": p, "value": int(n)} for p, n in rows],
        "prediction": [{"name": p, "value": int(n)} for p, n in label_rows],
    }


@router.get("/probability-distribution")
def probability_distribution(bins: int = 10, db: Session = Depends(get_db),
                             _: User = Depends(require_permissions("dashboard:view"))):
    """Histogram of upsell probability, bucketed in SQL-friendly ranges."""
    bins = max(4, min(bins, 20))
    width = 1.0 / bins
    out = []
    for i in range(bins):
        lo, hi = i * width, (i + 1) * width
        q = db.query(func.count(CustomerPrediction.id)).filter(
            _current, CustomerPrediction.upsell_probability >= lo)
        q = q.filter(CustomerPrediction.upsell_probability <= hi) if i == bins - 1 \
            else q.filter(CustomerPrediction.upsell_probability < hi)
        out.append({"range": f"{int(lo * 100)}-{int(hi * 100)}%",
                    "bucket_start": round(lo, 2), "count": int(q.scalar() or 0)})
    return {"bins": out}


@router.get("/segments")
def segments(db: Session = Depends(get_db),
             _: User = Depends(require_permissions("dashboard:view"))):
    rows = (db.query(Customer.segment, func.count(Customer.id),
                     func.avg(CustomerPrediction.opportunity_score),
                     func.avg(CustomerPrediction.upsell_probability))
            .outerjoin(CustomerPrediction,
                       (CustomerPrediction.customer_id == Customer.customer_id)
                       & CustomerPrediction.is_current.is_(True))
            .group_by(Customer.segment)
            .order_by(func.count(Customer.id).desc()).all())
    return {"segments": [
        {"segment": s or "Unclassified", "count": int(n),
         "avg_opportunity": round(float(o or 0), 1),
         "avg_probability": round(float(p or 0), 4)}
        for s, n, o, p in rows]}


@router.get("/engagement-track")
def engagement_track(db: Session = Depends(get_db),
                     _: User = Depends(require_permissions("dashboard:view"))):
    """
    Three actionable tracks (spec section 12):
      Win-Now Upsell  - high opportunity, relationship healthy -> call today
      Steady Growth   - real potential, not urgent -> nurture
      Retention First - do not sell, fix the relationship
    """
    win_now = (db.query(func.count(CustomerPrediction.id)).filter(
        _current, CustomerPrediction.priority == "High",
        CustomerPrediction.retention_status != "High Risk").scalar() or 0)
    retention_first = (db.query(func.count(CustomerPrediction.id)).filter(
        _current, CustomerPrediction.retention_status == "High Risk").scalar() or 0)
    steady = (db.query(func.count(CustomerPrediction.id)).filter(
        _current, CustomerPrediction.priority == "Medium",
        CustomerPrediction.retention_status != "High Risk").scalar() or 0)
    monitor = (db.query(func.count(CustomerPrediction.id)).filter(
        _current, CustomerPrediction.priority == "Low",
        CustomerPrediction.retention_status != "High Risk").scalar() or 0)
    return {"tracks": [
        {"track": "Win-Now Upsell", "count": int(win_now),
         "description": "High opportunity with a healthy relationship - contact first.",
         "filter": {"priority": "High", "retention": "Low Risk"}},
        {"track": "Steady Growth", "count": int(steady),
         "description": "Genuine potential, no urgency - nurture over the quarter.",
         "filter": {"priority": "Medium"}},
        {"track": "Retention First", "count": int(retention_first),
         "description": "Do not upsell. Resolve the service issue first.",
         "filter": {"retention": "High Risk"}},
        {"track": "Monitor", "count": int(monitor),
         "description": "Usage does not justify an offer yet.",
         "filter": {"priority": "Low"}},
    ]}


@router.get("/offers")
def offers(db: Session = Depends(get_db),
           _: User = Depends(require_permissions("dashboard:view"))):
    rows = (db.query(CustomerPrediction.recommended_offer, func.count(),
                     func.avg(CustomerPrediction.opportunity_score))
            .filter(_current)
            .group_by(CustomerPrediction.recommended_offer)
            .order_by(func.count().desc()).all())
    return {"offers": [
        {"offer": o or "Unassigned", "count": int(n),
         "avg_opportunity": round(float(a or 0), 1)} for o, n, a in rows]}


@router.get("/outreach-status")
def outreach_status(db: Session = Depends(get_db),
                    _: User = Depends(require_permissions("dashboard:view"))):
    total = db.query(func.count(Customer.id)).scalar() or 0
    rows = dict(db.query(ContactState.outreach_status, func.count())
                .group_by(ContactState.outreach_status).all())
    tracked = sum(int(v) for k, v in rows.items() if k and k != "New")
    buckets = ["Pending", "Contacted", "Interested", "Accepted", "Rejected", "Follow-up"]
    out = [{"status": "Pending", "count": int(total - tracked)}]
    out += [{"status": b, "count": int(rows.get(b, 0))} for b in buckets[1:]]
    return {"statuses": out}


@router.get("/activity")
def activity(days: int = 30, db: Session = Depends(get_db),
             _: User = Depends(require_permissions("dashboard:view"))):
    """Outreach volume over time for the trend chart."""
    days = max(7, min(days, 120))
    since = datetime.now(timezone.utc) - timedelta(days=days)
    rows = (db.query(func.date(OutreachRecord.created_at), OutreachRecord.status,
                     func.count())
            .filter(OutreachRecord.created_at >= since)
            .group_by(func.date(OutreachRecord.created_at), OutreachRecord.status)
            .all())
    by_day: dict[str, dict] = {}
    for day, status_value, count in rows:
        key = str(day)
        entry = by_day.setdefault(key, {"date": key, "total": 0, "Accepted": 0,
                                        "Interested": 0, "Rejected": 0})
        entry["total"] += int(count)
        if status_value in entry:
            entry[status_value] += int(count)
    return {"activity": sorted(by_day.values(), key=lambda r: r["date"])}
