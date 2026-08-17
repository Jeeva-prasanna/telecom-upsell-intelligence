"""
Business-rule recommendation engine (spec section 7).

Explicitly NOT the ML model. The classifier was trained to answer one question -
"is this a high-potential upsell candidate?" - and it has never seen an offer
catalogue. Pretending it can choose a product would be dishonest and unauditable.

Instead every recommendation is produced by ordered, readable rules, and each
one carries the reason it fired so an employee can justify it on a call.
"""

from __future__ import annotations

from ml.config import OFFERS


class RecommendationEngine:
    def __init__(self, offers: dict | None = None):
        self.offers = offers or OFFERS

    def recommend(self, row: dict, probability: float, priority: str,
                  retention: dict) -> dict:
        """Rules are evaluated in priority order; the first match wins."""

        # ---- 1. Relationship risk always outranks revenue ------------------
        if retention.get("block_upsell"):
            return self._build(
                "RETENTION",
                action="Do Not Upsell Yet - Focus on Retention",
                reason=("This customer shows strong dissatisfaction signals. "
                        + " ".join(retention.get("reasons", [])[:2])
                        + " Resolve the issue first; an upsell attempt now is likely "
                          "to be rejected and may accelerate churn."),
                alternatives=["NO_ACTION"],
            )

        total_mins = row.get("total_mins", 0.0) or 0.0
        intl_mins = row.get("intl_mins", 0.0) or 0.0
        intl_ratio = row.get("intl_usage_ratio", 0.0) or 0.0
        total_calls = row.get("total_calls", 0) or 0
        tenure = row.get("account_length", 0) or 0
        night_mins = row.get("night_mins", 0.0) or 0.0

        # ---- 2. Unmet international demand --------------------------------
        if intl_mins >= 13.0 and not row.get("international_plan"):
            return self._build(
                "INTL_PACK",
                action="Offer International Calling Pack",
                reason=(f"{intl_mins:.1f} international minutes a month at pay-as-you-go "
                        f"rates ({intl_ratio:.1%} of total usage) with no international "
                        f"plan on the account. The pack pays for itself at this volume."),
                alternatives=["PREMIUM_DATA"],
            )

        # ---- 3. Over base-plan headroom -----------------------------------
        if total_mins >= 715:
            if total_calls >= 300 and tenure >= 100:
                return self._build(
                    "FAMILY_PLAN",
                    action="Offer Family Share Plan",
                    reason=(f"{total_mins:.0f} minutes across {total_calls} calls and "
                            f"{tenure} months of tenure - a usage pattern consistent "
                            f"with multiple people on one line. A shared bundle is "
                            f"cheaper for them and higher revenue for us."),
                    alternatives=["PREMIUM_DATA"],
                )
            return self._build(
                "PREMIUM_DATA",
                action="Offer Premium Data Plan",
                reason=(f"Monthly usage of {total_mins:.0f} minutes is well beyond the "
                        f"base-plan allowance. Upgrading reduces this customer's "
                        f"per-minute cost and raises their plan tier."),
                alternatives=["FAMILY_PLAN"],
            )

        # ---- 4. Proven add-on buyers --------------------------------------
        if row.get("voice_mail_plan") and (row.get("vmail_message", 0) or 0) > 30:
            return self._build(
                "VOICE_BUNDLE",
                action="Offer Premium Voicemail & Messaging Bundle",
                reason=(f"{row.get('vmail_message', 0)} voicemail messages a month on an "
                        f"existing paid add-on. This customer already buys extras and "
                        f"uses them heavily."),
                alternatives=["PREMIUM_DATA"],
            )

        # ---- 5. Mid-tier / behavioural fits -------------------------------
        if total_mins >= 600:
            if night_mins >= 250:
                return self._build(
                    "NIGHT_SAVER",
                    action="Offer Night Saver Booster",
                    reason=(f"{night_mins:.0f} night-time minutes make up the bulk of "
                            f"this customer's usage. A night bundle is the cheapest "
                            f"upgrade that will feel worthwhile to them."),
                    alternatives=["PREMIUM_DATA"],
                )
            return self._build(
                "PREMIUM_DATA",
                action="Offer Premium Data Plan",
                reason=(f"Usage of {total_mins:.0f} minutes is approaching the premium "
                        f"tier. Worth a conversation now, before the next bill cycle."),
                alternatives=["LOYALTY_UPGRADE"],
            )

        if tenure >= 150:
            return self._build(
                "LOYALTY_UPGRADE",
                action="Offer Loyalty Tier Upgrade",
                reason=(f"{tenure} months on the network with a clean service record. "
                        f"Usage alone does not justify a premium plan, but a loyalty "
                        f"upgrade recognises the relationship."),
                alternatives=["NO_ACTION"],
            )

        # ---- 6. Nothing worth pitching ------------------------------------
        return self._build(
            "NO_ACTION",
            action="Do Not Upsell Yet - Monitor",
            reason=(f"Monthly usage of {total_mins:.0f} minutes sits comfortably inside "
                    f"the current plan. There is no saving to offer, so a call now "
                    f"would be an interruption rather than a service."),
            alternatives=[],
        )

    # ------------------------------------------------------------------ util
    def _build(self, code: str, action: str, reason: str,
               alternatives: list[str] | None = None) -> dict:
        offer = self.offers.get(code, {})
        return {
            "offer_code": code,
            "recommended_offer": offer.get("name", code),
            "offer_category": offer.get("category", ""),
            "offer_description": offer.get("description", ""),
            "monthly_price": offer.get("monthly_price", 0),
            "recommended_action": action,
            "recommendation_reason": reason,
            "alternatives": [
                {"offer_code": c,
                 "name": self.offers.get(c, {}).get("name", c),
                 "category": self.offers.get(c, {}).get("category", "")}
                for c in (alternatives or [])
            ],
        }
