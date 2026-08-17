"""
Feature engineering + the deterministic Upsell Score rule.

This module is imported by BOTH the offline training pipeline and the online
FastAPI service, which guarantees train/serve parity: there is exactly one
implementation of every derived column.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from ml.config import COLUMN_MAP, UPSELL_RULE

# Order matters - this is the exact feature vector the model consumes.
BASE_FEATURES = [
    "account_length", "vmail_message",
    "day_mins", "day_calls", "day_charge",
    "eve_mins", "eve_calls", "eve_charge",
    "night_mins", "night_calls", "night_charge",
    "intl_mins", "intl_calls", "intl_charge",
    "custserv_calls", "area_code",
    "international_plan", "voice_mail_plan",
]

ENGINEERED_FEATURES = [
    "total_mins", "total_calls", "total_charge",
    "avg_mins_per_call", "intl_usage_ratio", "service_call_ratio",
    "day_mins_share", "intl_charge_per_call", "vmail_intensity",
    "charge_per_min", "high_usage_flag", "tenure_years",
]

FEATURE_COLUMNS = BASE_FEATURES + ENGINEERED_FEATURES

CATEGORICAL_FEATURES = ["area_code", "international_plan", "voice_mail_plan", "high_usage_flag"]


def normalise_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Rename human CSV headers to internal snake_case names (idempotent)."""
    out = df.copy()
    out.columns = [str(c).strip() for c in out.columns]
    rename = {k: v for k, v in COLUMN_MAP.items() if k in out.columns}
    out = out.rename(columns=rename)

    # Tolerate common header variants people actually upload.
    aliases = {
        "customer_id": "customer_id", "customerid": "customer_id",
        "phone": "phone_number", "phone_no": "phone_number",
        "intl_plan": "international_plan", "vmail_plan": "voice_mail_plan",
        "custserv": "custserv_calls", "cust_serv_calls": "custserv_calls",
    }
    out = out.rename(columns={c: aliases[c.lower()] for c in out.columns
                              if c.lower() in aliases})
    out.columns = [c.lower().replace(" ", "_") for c in out.columns]
    return out


def _to_binary(series: pd.Series) -> pd.Series:
    """Accept 1/0, yes/no, true/false for the two plan flags."""
    if series.dtype == object:
        return (series.astype(str).str.strip().str.lower()
                .map({"yes": 1, "no": 0, "true": 1, "false": 0, "1": 1, "0": 0})
                .fillna(0).astype(int))
    return series.fillna(0).astype(int)


def engineer_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    Add every derived column. Safe against divide-by-zero.

    NOTE ON `total_mins`
    --------------------
    The specification defines Total Mins = Day + Eve + Night + Intl.
    The supplied CSV shipped a `Total Mins` column that EXCLUDED Intl Mins and
    an `Upsell Score` column that could not be reproduced by the documented
    rule. We therefore recompute all derived columns here and overwrite any
    stale values that arrive in an upload. See docs/ml.md.
    """
    d = df.copy()

    for col in ["international_plan", "voice_mail_plan"]:
        if col in d.columns:
            d[col] = _to_binary(d[col])

    numeric = [c for c in BASE_FEATURES if c in d.columns]
    for c in numeric:
        d[c] = pd.to_numeric(d[c], errors="coerce")

    # --- Specification formulas (recomputed, never trusted from the file) ---
    d["total_mins"] = d["day_mins"] + d["eve_mins"] + d["night_mins"] + d["intl_mins"]
    d["total_calls"] = d["day_calls"] + d["eve_calls"] + d["night_calls"] + d["intl_calls"]
    d["total_charge"] = d["day_charge"] + d["eve_charge"] + d["night_charge"] + d["intl_charge"]

    safe_calls = d["total_calls"].replace(0, np.nan)
    safe_mins = d["total_mins"].replace(0, np.nan)

    d["avg_mins_per_call"] = (d["total_mins"] / safe_calls).fillna(0.0)
    d["intl_usage_ratio"] = (d["intl_mins"] / safe_mins).fillna(0.0)
    d["service_call_ratio"] = (d["custserv_calls"] / safe_calls).fillna(0.0)

    # --- Additional engineered signal ---
    d["day_mins_share"] = (d["day_mins"] / safe_mins).fillna(0.0)
    d["intl_charge_per_call"] = (d["intl_charge"] / d["intl_calls"].replace(0, np.nan)).fillna(0.0)
    d["vmail_intensity"] = d["vmail_message"] * d["voice_mail_plan"]
    d["charge_per_min"] = (d["total_charge"] / safe_mins).fillna(0.0)
    d["high_usage_flag"] = (d["total_mins"] >= UPSELL_RULE["mins_bands"][0][0]).astype(int)
    d["tenure_years"] = (d["account_length"] / 12.0).round(2)

    return d


def compute_upsell_score(df: pd.DataFrame, rule: dict | None = None) -> pd.DataFrame:
    """
    Apply the specification's Upsell Score rule. Adds `upsell_score`,
    `upsell_category` and the binary training target `upsell_label`.
    """
    r = {**UPSELL_RULE, **(rule or {})}
    d = df.copy()
    tm = d["total_mins"]

    base = pd.Series(r["base_floor"], index=d.index, dtype=float)
    for threshold, score in sorted(r["mins_bands"], key=lambda x: x[0]):
        base = np.where(tm >= threshold, score, base)
    base = pd.Series(base, index=d.index, dtype=float)

    bonus = np.where(
        (d["voice_mail_plan"] == 1) & (d["vmail_message"] > r["vmail_min_messages"]),
        r["vmail_bonus"], 0.0,
    )
    raw = base + bonus

    capped = (d["custserv_calls"] >= r["custserv_penalty_threshold"]) & \
             (raw >= r["custserv_applies_at_or_above"])
    score = np.where(capped, r["custserv_capped_score"], raw)

    d["upsell_score"] = score.astype(int)
    d["upsell_category"] = np.where(
        d["upsell_score"] >= r["category_high"], "High",
        np.where(d["upsell_score"] >= r["category_medium"], "Medium", "Low"),
    )
    # Binary ML target: is this customer a High-potential upsell opportunity?
    d["upsell_label"] = (d["upsell_category"] == "High").astype(int)
    return d


def build_feature_frame(df: pd.DataFrame) -> pd.DataFrame:
    """Full pipeline: normalise -> engineer -> score. Returns the enriched frame."""
    return compute_upsell_score(engineer_features(normalise_columns(df)))


def select_features(df: pd.DataFrame) -> pd.DataFrame:
    """Return only the model input matrix, in the exact trained column order."""
    missing = [c for c in FEATURE_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"Missing engineered features: {missing}")
    return df[FEATURE_COLUMNS].astype(float)
