"""
Customer Opportunity Score (spec sections 6 & 28).

Deliberately separate from the model probability. The model answers
"how likely is this customer to be an upsell candidate?"; the opportunity score
answers "who should an employee call first?" - which also depends on how much
the customer is worth, how engaged they are, whether they fit a product we
actually sell, and whether we are about to annoy someone who is at risk of
leaving.

Every weight and threshold is loaded from the `business_rules` table, so an
administrator can retune the queue without a redeploy and without touching React.
"""

from __future__ import annotations

import numpy as np

from ml.config import (
    OPPORTUNITY_WEIGHTS, PRIORITY_THRESHOLDS, RETENTION_PENALTY,
    VALUE_REFERENCE, CONFIDENCE_THRESHOLDS,
)


def _scale(value: float, low: float, high: float) -> float:
    """Linear 0-100 scaling, clipped. `low`/`high` are population p10/p90."""
    if high <= low:
        return 50.0
    return float(np.clip(100.0 * (value - low) / (high - low), 0.0, 100.0))


class OpportunityScorer:
    def __init__(self, rules: dict | None = None):
        rules = rules or {}
        self.weights = {**OPPORTUNITY_WEIGHTS, **(rules.get("opportunity_weights") or {})}
        self.thresholds = {**PRIORITY_THRESHOLDS, **(rules.get("priority_thresholds") or {})}
        self.penalty = {**RETENTION_PENALTY, **(rules.get("retention_penalty") or {})}
        self.ref = {**VALUE_REFERENCE, **(rules.get("value_reference") or {})}
        self.confidence = {**CONFIDENCE_THRESHOLDS, **(rules.get("confidence_thresholds") or {})}

    # ------------------------------------------------------------ components
    def customer_value(self, row: dict) -> float:
        """Spend and tenure - what this relationship is worth today."""
        spend = _scale(row.get("total_charge", 0.0),
                       self.ref["charge_p10"], self.ref["charge_p90"])
        tenure = _scale(row.get("account_length", 0.0),
                        self.ref["tenure_p10"], self.ref["tenure_p90"])
        return round(0.7 * spend + 0.3 * tenure, 2)

    def engagement(self, row: dict) -> float:
        """
        How actively the customer uses the network. Complaints subtract, because
        a customer generating support tickets is engaged in the wrong direction.
        """
        calls = _scale(row.get("total_calls", 0.0),
                       self.ref["calls_p10"], self.ref["calls_p90"])
        mins = _scale(row.get("total_mins", 0.0),
                      self.ref["mins_p10"], self.ref["mins_p90"])
        vmail = 100.0 if row.get("voice_mail_plan") and row.get("vmail_message", 0) > 0 else 40.0
        complaints = min(row.get("custserv_calls", 0), 6) / 6.0
        base = 0.4 * calls + 0.4 * mins + 0.2 * vmail
        return round(float(np.clip(base * (1.0 - 0.35 * complaints), 0, 100)), 2)

    def product_affinity(self, row: dict) -> float:
        """
        Evidence that a product we actually sell fits this customer:
        unmet international demand, add-on buying behaviour, headroom pressure.
        """
        score = 25.0
        if row.get("intl_usage_ratio", 0.0) > 0.02 and not row.get("international_plan"):
            score += 30.0                       # heavy intl user with no pack
        elif row.get("international_plan"):
            score += 12.0
        if row.get("voice_mail_plan"):
            score += 15.0                       # proven add-on buyer
        if row.get("vmail_message", 0) > 30:
            score += 10.0
        if row.get("total_mins", 0.0) >= 715:
            score += 20.0                       # over base-plan headroom
        elif row.get("total_mins", 0.0) >= 600:
            score += 10.0
        if row.get("avg_mins_per_call", 0.0) > 3.0:
            score += 5.0
        return round(float(np.clip(score, 0, 100)), 2)

    def business_priority(self, row: dict, rule_score: int) -> float:
        """
        Weight from the documented Upsell Score rule, plus a contact-fatigue
        discount so recently-contacted customers drop down the queue.
        """
        score = float(np.clip(rule_score, 0, 100))
        contacts = row.get("contact_count", 0) or 0
        if contacts >= 3:
            score *= 0.70
        elif contacts == 2:
            score *= 0.85
        elif contacts == 1:
            score *= 0.95
        if row.get("assigned_to"):
            score = min(100.0, score + 5.0)     # already owned -> keep visible
        return round(float(np.clip(score, 0, 100)), 2)

    # ----------------------------------------------------------------- score
    def score(self, row: dict, probability: float, rule_score: int,
              retention_status: str = "Low Risk") -> dict:
        components = {
            "model_probability": round(float(np.clip(probability, 0, 1)) * 100, 2),
            "customer_value": self.customer_value(row),
            "engagement": self.engagement(row),
            "product_affinity": self.product_affinity(row),
            "business_priority": self.business_priority(row, rule_score),
        }
        weight_total = sum(self.weights.get(k, 0.0) for k in components) or 1.0
        weighted = sum(components[k] * self.weights.get(k, 0.0) for k in components)
        raw = weighted / weight_total

        penalty = self.penalty.get(_risk_key(retention_status), 0.0)
        final = float(np.clip(raw - penalty, 0.0, 100.0))

        return {
            "opportunity_score": round(final, 1),
            "priority": self.priority_of(final),
            "components": {
                **components,
                "weights": self.weights,
                "raw_before_penalty": round(raw, 2),
                "retention_penalty": penalty,
            },
        }

    def priority_of(self, score: float) -> str:
        if score >= self.thresholds.get("high", 75):
            return "High"
        if score >= self.thresholds.get("medium", 45):
            return "Medium"
        return "Low"

    def confidence_of(self, probability: float) -> str:
        """How sure the model is - distance from the 50/50 decision boundary."""
        certainty = max(probability, 1.0 - probability)
        if certainty >= self.confidence.get("high", 0.80):
            return "High"
        if certainty >= self.confidence.get("medium", 0.60):
            return "Medium"
        return "Low"


def _risk_key(status: str) -> str:
    s = (status or "").lower()
    if "high" in s:
        return "high"
    if "medium" in s or "moderate" in s:
        return "medium"
    return "low"
