"""Contact fatigue protection (spec section 10)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.models.entities import ContactState
from ml.config import CONTACT_FATIGUE

# Outcome -> how long before this customer may be approached again.
COOLDOWN_BY_OUTCOME = {
    "Rejected": CONTACT_FATIGUE["cooldown_days_after_reject"],
    "Not Eligible": CONTACT_FATIGUE["cooldown_days_after_reject"],
    "Already Has Similar Plan": CONTACT_FATIGUE["cooldown_days_after_reject"],
    "Not Reachable": CONTACT_FATIGUE["cooldown_days_after_not_reachable"],
    "Call Back Later": CONTACT_FATIGUE["cooldown_days_after_callback"],
    "Retention Required": CONTACT_FATIGUE["cooldown_days_after_reject"],
    "Interested": CONTACT_FATIGUE["cooldown_days_default"],
    "Accepted": 90,
}

# Outcome -> the status shown in the queue.
STATUS_BY_OUTCOME = {
    "Interested": "INTERESTED",
    "Accepted": "INTERESTED",
    "Rejected": "REJECTED",
    "Not Reachable": "CONTACTED",
    "Call Back Later": "CONTACTED",
    "Already Has Similar Plan": "REJECTED",
    "Not Eligible": "REJECTED",
    "Retention Required": "CONTACTED",
}


def _aware(dt: datetime | None) -> datetime | None:
    """SQLite hands back naive datetimes; normalise so comparisons are safe."""
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def get_state(db: Session, customer_id: str) -> ContactState:
    state = db.query(ContactState).filter(
        ContactState.customer_id == customer_id).first()
    if state is None:
        state = ContactState(customer_id=customer_id, contact_count=0,
                             outreach_status="PENDING")
        db.add(state)
        db.flush()
    return state


def contact_status(state: ContactState | None) -> dict:
    """The 'Contact Safe' / 'Contact Cooldown' badge the employee sees."""
    now = datetime.now(timezone.utc)
    if state is None or state.last_contact_date is None:
        return {
            "can_contact": True,
            "state": "Contact Safe",
            "message": "This customer has not been contacted yet.",
            "last_contact_date": None,
            "contact_count": 0,
            "last_contact_result": "",
            "next_allowed_contact_date": None,
            "days_remaining": 0,
        }

    last = _aware(state.last_contact_date)
    next_allowed = _aware(state.next_allowed_contact_date)
    days_since = (now - last).days

    if next_allowed and next_allowed > now:
        remaining = max((next_allowed - now).days, 1)
        return {
            "can_contact": False,
            "state": "Contact Cooldown",
            "message": (f"Customer contacted {days_since} day"
                        f"{'s' if days_since != 1 else ''} ago "
                        f"({state.last_contact_result or 'no outcome recorded'}). "
                        f"Next recommended contact in {remaining} day"
                        f"{'s' if remaining != 1 else ''}."),
            "last_contact_date": state.last_contact_date,
            "contact_count": state.contact_count,
            "last_contact_result": state.last_contact_result,
            "next_allowed_contact_date": state.next_allowed_contact_date,
            "days_remaining": remaining,
        }

    if state.contact_count >= CONTACT_FATIGUE["max_contacts_per_quarter"]:
        return {
            "can_contact": False,
            "state": "Contact Cooldown",
            "message": (f"This customer has already been contacted "
                        f"{state.contact_count} times. Further outreach needs "
                        f"manager approval."),
            "last_contact_date": state.last_contact_date,
            "contact_count": state.contact_count,
            "last_contact_result": state.last_contact_result,
            "next_allowed_contact_date": state.next_allowed_contact_date,
            "days_remaining": 0,
        }

    return {
        "can_contact": True,
        "state": "Contact Safe",
        "message": (f"Last contacted {days_since} day"
                    f"{'s' if days_since != 1 else ''} ago. Safe to contact."),
        "last_contact_date": state.last_contact_date,
        "contact_count": state.contact_count,
        "last_contact_result": state.last_contact_result,
        "next_allowed_contact_date": state.next_allowed_contact_date,
        "days_remaining": 0,
    }


def register_contact(db: Session, customer_id: str, outcome: str) -> ContactState:
    """Advance the fatigue counters after an outreach is recorded."""
    state = get_state(db, customer_id)
    now = datetime.now(timezone.utc)
    cooldown = COOLDOWN_BY_OUTCOME.get(outcome, CONTACT_FATIGUE["cooldown_days_default"])

    state.last_contact_date = now
    state.contact_count = (state.contact_count or 0) + 1
    state.last_contact_result = outcome
    state.next_allowed_contact_date = now + timedelta(days=cooldown)
    state.outreach_status = STATUS_BY_OUTCOME.get(outcome, "CONTACTED")
    db.flush()
    return state
