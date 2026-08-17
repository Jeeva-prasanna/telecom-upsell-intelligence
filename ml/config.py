"""
Single source of truth for scoring rules, thresholds and feature contracts.

IMPORTANT
---------
Everything the business can tune lives here, NOT in the React UI.
The backend loads these defaults at startup and then overlays any overrides
stored in the `business_rules` table, so an administrator can change weights
at runtime without a redeploy (spec section 6).
"""

from __future__ import annotations

# --------------------------------------------------------------------------
# Column contract
# --------------------------------------------------------------------------

# Raw columns expected in an uploaded dataset (canonical CSV header names).
RAW_COLUMNS = [
    "Phone Number", "Account Length", "VMail Message",
    "Day Mins", "Day Calls", "Day Charge",
    "Eve Mins", "Eve Calls", "Eve Charge",
    "Night Mins", "Night Calls", "Night Charge",
    "Intl Mins", "Intl Calls", "Intl Charge",
    "CustServ Calls", "Area Code", "International Plan", "Voice Mail Plan",
]

# Columns required for a prediction (Phone Number is optional / PII).
REQUIRED_COLUMNS = [c for c in RAW_COLUMNS if c != "Phone Number"]

# Snake_case names used internally by the model and the API.
COLUMN_MAP = {
    "Phone Number": "phone_number",
    "Account Length": "account_length",
    "VMail Message": "vmail_message",
    "Day Mins": "day_mins", "Day Calls": "day_calls", "Day Charge": "day_charge",
    "Eve Mins": "eve_mins", "Eve Calls": "eve_calls", "Eve Charge": "eve_charge",
    "Night Mins": "night_mins", "Night Calls": "night_calls", "Night Charge": "night_charge",
    "Intl Mins": "intl_mins", "Intl Calls": "intl_calls", "Intl Charge": "intl_charge",
    "CustServ Calls": "custserv_calls",
    "Area Code": "area_code",
    "International Plan": "international_plan",
    "Voice Mail Plan": "voice_mail_plan",
    "Churn": "churn",
}

# --------------------------------------------------------------------------
# Fields deliberately EXCLUDED from model features (spec section 40)
# --------------------------------------------------------------------------
LEAKAGE_EXCLUSIONS = {
    "upsell_score": "Deterministic function of the target rule - direct label leakage.",
    "upsell_category": "This IS the target label.",
    "churn": "Outcome field observed after the upsell window; used only as the "
             "label of the separate retention model, never as an upsell feature.",
    "phone_number": "Personal identifier, carries no predictive signal and is PII.",
}

# --------------------------------------------------------------------------
# Business rule: Upsell Score  (verbatim from the specification)
# --------------------------------------------------------------------------
#   Total Mins  = Day + Eve + Night + Intl   (Intl INCLUDED - see docs/ml.md)
#   Base Score  = 80 if TotalMins >= 715 else 35 if >= 600 else 25 if >= 500 else 10
#   Feature Bonus = 20 if (VoiceMailPlan == 1 and VMailMessage > 30) else 0
#   Upsell Score  = 75 if (CustServCalls >= 4 and Base+Bonus >= 80) else Base+Bonus
#   Category      = High if >= 75, Medium if >= 45, else Low
UPSELL_RULE = {
    "mins_bands": [(715, 80), (600, 35), (500, 25)],
    "base_floor": 10,
    "vmail_bonus": 20,
    "vmail_min_messages": 30,
    "custserv_penalty_threshold": 4,
    "custserv_capped_score": 75,
    "custserv_applies_at_or_above": 80,
    "category_high": 75,
    "category_medium": 45,
}

# --------------------------------------------------------------------------
# Customer Opportunity Score (spec section 6) - configurable weights
#   Score = w1*ModelProbability + w2*CustomerValue + w3*Engagement
#         + w4*ProductAffinity + w5*BusinessPriority        -> normalised 0-100
# --------------------------------------------------------------------------
OPPORTUNITY_WEIGHTS = {
    "model_probability": 0.40,
    "customer_value": 0.20,
    "engagement": 0.15,
    "product_affinity": 0.15,
    "business_priority": 0.10,
}

# Penalty applied to the final opportunity score when retention risk is high.
RETENTION_PENALTY = {
    "high": 25.0,
    "medium": 10.0,
    "low": 0.0,
}

PRIORITY_THRESHOLDS = {"high": 75, "medium": 45}

CONFIDENCE_THRESHOLDS = {"high": 0.80, "medium": 0.60}

# Reference points used to normalise raw usage into 0-100 sub-scores.
# Derived from the training dataset distribution (see model_metadata.json).
VALUE_REFERENCE = {
    "charge_p10": 45.0, "charge_p90": 75.0,
    "tenure_p10": 45.0, "tenure_p90": 185.0,
    "calls_p10": 200.0, "calls_p90": 315.0,
    "mins_p10": 520.0, "mins_p90": 780.0,
}

# --------------------------------------------------------------------------
# Retention risk rules (spec section 29)
# --------------------------------------------------------------------------
RETENTION_RULES = {
    "custserv_high": 4,        # >= 4 service calls -> strong dissatisfaction signal
    "custserv_medium": 3,
    "churn_prob_high": 0.50,
    "churn_prob_medium": 0.30,
    "intl_plan_heavy_charge": 3.5,
}

# --------------------------------------------------------------------------
# Contact fatigue protection (spec section 10)
# --------------------------------------------------------------------------
CONTACT_FATIGUE = {
    "cooldown_days_default": 7,
    "cooldown_days_after_reject": 30,
    "cooldown_days_after_not_reachable": 3,
    "cooldown_days_after_callback": 2,
    "max_contacts_per_quarter": 4,
}

# --------------------------------------------------------------------------
# Offer catalogue used by the business-rule recommendation engine (section 7)
# --------------------------------------------------------------------------
OFFERS = {
    "PREMIUM_DATA": {
        "name": "Premium Unlimited Plan",
        "category": "Premium Plan",
        "monthly_price": 899,
        "description": "Unlimited day/evening minutes with priority network access.",
    },
    "INTL_PACK": {
        "name": "International Calling Pack",
        "category": "Add-on",
        "monthly_price": 349,
        "description": "500 international minutes at a flat monthly rate.",
    },
    "FAMILY_PLAN": {
        "name": "Family Share Plan",
        "category": "Premium Plan",
        "monthly_price": 1299,
        "description": "Up to 4 connections sharing a pooled minute and data bundle.",
    },
    "VOICE_BUNDLE": {
        "name": "Premium Voicemail & Messaging Bundle",
        "category": "Add-on",
        "monthly_price": 199,
        "description": "Visual voicemail, transcription and unlimited messaging.",
    },
    "NIGHT_SAVER": {
        "name": "Night Saver Booster",
        "category": "Add-on",
        "monthly_price": 149,
        "description": "Discounted night-time minutes for late-hours callers.",
    },
    "LOYALTY_UPGRADE": {
        "name": "Loyalty Tier Upgrade",
        "category": "Premium Plan",
        "monthly_price": 649,
        "description": "Long-tenure reward plan with bonus minutes and priority support.",
    },
    "RETENTION": {
        "name": "Retention & Service Recovery",
        "category": "Retention",
        "monthly_price": 0,
        "description": "Resolve open service issues and stabilise the relationship "
                       "before any upsell attempt.",
    },
    "NO_ACTION": {
        "name": "Do Not Upsell Yet",
        "category": "Monitor",
        "monthly_price": 0,
        "description": "Usage does not yet justify an upgrade. Keep monitoring.",
    },
}

# --------------------------------------------------------------------------
# Plain-language SHAP dictionary (spec sections 5 & 33)
# Maps model features to sentences a non-technical employee can read.
# --------------------------------------------------------------------------
FEATURE_LABELS = {
    "account_length":     "Customer Tenure",
    "vmail_message":      "Voicemail Activity",
    "day_mins":           "Daytime Usage",
    "day_calls":          "Daytime Call Volume",
    "day_charge":         "Daytime Spend",
    "eve_mins":           "Evening Usage",
    "eve_calls":          "Evening Call Volume",
    "eve_charge":         "Evening Spend",
    "night_mins":         "Night Usage",
    "night_calls":        "Night Call Volume",
    "night_charge":       "Night Spend",
    "intl_mins":          "International Usage",
    "intl_calls":         "International Call Volume",
    "intl_charge":        "International Spend",
    "custserv_calls":     "Service Complaints",
    "area_code":          "Region",
    "international_plan": "International Plan",
    "voice_mail_plan":    "Voicemail Plan",
    "total_mins":         "Total Monthly Usage",
    "total_calls":        "Total Call Volume",
    "total_charge":       "Total Monthly Spend",
    "avg_mins_per_call":  "Average Call Length",
    "intl_usage_ratio":   "Share of International Calling",
    "service_call_ratio": "Complaint Rate",
}

# Sentence templates: (feature, direction) -> business explanation.
# {v} is substituted with the customer's actual value.
FEATURE_NARRATIVES = {
    "total_mins": {
        "high": "Total monthly usage of {v} is well above the base-plan "
                "allowance, so an upgrade would save this customer money.",
        "low":  "Total monthly usage of {v} is comfortably inside the "
                "current plan, so there is little pressure to upgrade.",
    },
    "total_charge": {
        "high": "A monthly bill of {v} puts this customer in the high-spend tier.",
        "low":  "A monthly bill of {v} is below the typical upgrade threshold.",
    },
    "day_mins": {
        "high": "Heavy daytime calling ({v}) is the most expensive usage "
                "band and the clearest case for a premium plan.",
        "low":  "Light daytime calling ({v}) reduces the value of a premium plan.",
    },
    "eve_mins": {
        "high": "Strong evening usage ({v}) suggests personal-use headroom.",
        "low":  "Limited evening usage ({v}).",
    },
    "night_mins": {
        "high": "High night-time usage ({v}) fits a discounted night bundle.",
        "low":  "Low night-time usage ({v}).",
    },
    "intl_mins": {
        "high": "International calling of {v} a month is a strong signal "
                "for an international pack.",
        "low":  "Very little international calling ({v}).",
    },
    "intl_usage_ratio": {
        "high": "International calls make up {v} of this customer's usage.",
        "low":  "International calls are a negligible share of usage ({v}).",
    },
    "vmail_message": {
        "high": "Active voicemail use ({v} messages) shows the customer engages "
                "with paid features.",
        "low":  "Voicemail is barely used ({v} messages).",
    },
    "voice_mail_plan": {
        "high": "The customer already pays for a voicemail add-on, so they are "
                "comfortable buying extras.",
        "low":  "No voicemail add-on today - less evidence of add-on appetite.",
    },
    "international_plan": {
        "high": "The customer already holds an international plan.",
        "low":  "No international plan on the account yet.",
    },
    "custserv_calls": {
        "high": "{v} calls to customer service signal an unresolved problem - "
                "push the relationship, not the sale.",
        "low":  "Only {v} service calls, so the relationship looks healthy.",
    },
    "service_call_ratio": {
        "high": "Complaints make up an unusually large share of this customer's contacts.",
        "low":  "A very low complaint rate points to a satisfied customer.",
    },
    "account_length": {
        "high": "{v} months of tenure means a proven, loyal customer.",
        "low":  "Only {v} months on the network - still early in the relationship.",
    },
    "total_calls": {
        "high": "{v} calls a month makes this a highly active line.",
        "low":  "{v} calls a month is relatively light activity.",
    },
    "avg_mins_per_call": {
        "high": "Long average calls ({v} per call) indicate heavy voice reliance.",
        "low":  "Short average calls ({v} per call).",
    },
    "day_charge": {
        "high": "Daytime spend of {v} a month is the most profitable part of this bill.",
        "low":  "Daytime spend is only {v} a month.",
    },
    "eve_charge": {
        "high": "Evening spend of {v} a month adds meaningful revenue.",
        "low":  "Evening spend is only {v} a month.",
    },
    "night_charge": {
        "high": "Night-time spend of {v} a month suggests a night bundle would suit them.",
        "low":  "Night-time spend is only {v} a month.",
    },
    "intl_charge": {
        "high": "International spend of {v} a month is being paid at pay-as-you-go rates.",
        "low":  "International spend is negligible at {v} a month.",
    },
    "day_mins_share": {
        "high": "{v} of this customer's calling happens during peak daytime hours.",
        "low":  "Only {v} of calling happens during peak daytime hours.",
    },
    "total_calls": {
        "high": "{v} calls a month makes this a highly active line.",
        "low":  "{v} calls a month is relatively light activity.",
    },
    "day_calls": {
        "high": "{v} daytime calls a month.",
        "low":  "Only {v} daytime calls a month.",
    },
    "eve_calls": {
        "high": "{v} evening calls a month.",
        "low":  "Only {v} evening calls a month.",
    },
    "night_calls": {
        "high": "{v} night-time calls a month.",
        "low":  "Only {v} night-time calls a month.",
    },
    "intl_calls": {
        "high": "{v} international calls a month.",
        "low":  "Only {v} international calls a month.",
    },
}


def default_business_rules() -> dict:
    """Serialisable snapshot of every tunable rule, seeded into `business_rules`."""
    return {
        "opportunity_weights": OPPORTUNITY_WEIGHTS,
        "priority_thresholds": PRIORITY_THRESHOLDS,
        "confidence_thresholds": CONFIDENCE_THRESHOLDS,
        "retention_penalty": RETENTION_PENALTY,
        "retention_rules": RETENTION_RULES,
        "contact_fatigue": CONTACT_FATIGUE,
        "upsell_rule": UPSELL_RULE,
        "value_reference": VALUE_REFERENCE,
    }
