"""
Retention risk (spec section 29).

    Upsell Opportunity + Customer Relationship Risk = Recommended Business Action

Two signals are combined:
  * the churn model's probability (trained on observed churn outcomes), and
  * explicit business rules an employee can read and argue with.

Rules are included on purpose. A pure model score gives an employee nothing to
say on a call; "4 unresolved service calls" does.
"""

from __future__ import annotations

from ml.config import RETENTION_RULES


class RetentionEngine:
    def __init__(self, rules: dict | None = None):
        self.rules = {**RETENTION_RULES, **((rules or {}).get("retention_rules") or {})}

    def assess(self, row: dict, churn_probability: float | None = None) -> dict:
        reasons: list[str] = []
        risk_points = 0

        service_calls = row.get("custserv_calls", 0) or 0
        if service_calls >= self.rules["custserv_high"]:
            risk_points += 3
            reasons.append(
                f"{service_calls} customer-service calls - this customer has an "
                f"unresolved problem.")
        elif service_calls >= self.rules["custserv_medium"]:
            risk_points += 2
            reasons.append(f"{service_calls} customer-service calls in the period.")

        if churn_probability is not None:
            if churn_probability >= self.rules["churn_prob_high"]:
                risk_points += 3
                reasons.append(
                    f"Retention model puts leaving risk at {churn_probability:.0%}.")
            elif churn_probability >= self.rules["churn_prob_medium"]:
                risk_points += 1
                reasons.append(
                    f"Retention model puts leaving risk at {churn_probability:.0%}.")

        if row.get("international_plan") and \
                row.get("intl_charge", 0.0) >= self.rules["intl_plan_heavy_charge"]:
            risk_points += 1
            reasons.append(
                "High international spend on an existing plan - bill shock is a "
                "common reason these customers leave.")

        if row.get("total_mins", 0.0) < 400 and (row.get("account_length", 0) or 0) > 90:
            risk_points += 1
            reasons.append(
                "Long-tenure customer whose usage has dropped to a low level.")

        if risk_points >= 4:
            status, action = "High Risk", "Retention First"
        elif risk_points >= 2:
            status, action = "Medium Risk", "Proceed With Care"
        else:
            status, action = "Low Risk", "Safe To Upsell"
            if not reasons:
                reasons.append("No service complaints or churn signals on this account.")

        return {
            "retention_status": status,
            "retention_action": action,
            "risk_points": risk_points,
            "churn_probability": round(float(churn_probability), 4)
            if churn_probability is not None else None,
            "reasons": reasons,
            "block_upsell": status == "High Risk",
        }
