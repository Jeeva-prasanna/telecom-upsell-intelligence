"""Dataset validation and data-quality profiling (spec sections 17 & 18)."""

from __future__ import annotations

import numpy as np
import pandas as pd

from ml.config import REQUIRED_COLUMNS
from ml.preprocessing.feature_engineering import BASE_FEATURES, normalise_columns

# Plausible ranges. Values outside these are flagged as invalid, not silently kept.
VALID_RANGES = {
    "account_length": (0, 300),
    "vmail_message": (0, 100),
    "day_mins": (0, 500), "day_calls": (0, 250), "day_charge": (0, 100),
    "eve_mins": (0, 500), "eve_calls": (0, 250), "eve_charge": (0, 100),
    "night_mins": (0, 500), "night_calls": (0, 250), "night_charge": (0, 100),
    "intl_mins": (0, 60), "intl_calls": (0, 50), "intl_charge": (0, 20),
    "custserv_calls": (0, 20),
    "area_code": (100, 999),
    "international_plan": (0, 1),
    "voice_mail_plan": (0, 1),
}

# The customer table stores usage counters accumulated across uploads.  Those
# totals must remain non-negative, but single-file upper bounds (for example
# 500 day minutes) do not apply after several billing periods are combined.
# State fields retain their natural bounds.
CUMULATIVE_VALID_RANGES = {
    "account_length": (0, None),
    "vmail_message": (0, None),
    "day_mins": (0, None), "day_calls": (0, None), "day_charge": (0, None),
    "eve_mins": (0, None), "eve_calls": (0, None), "eve_charge": (0, None),
    "night_mins": (0, None), "night_calls": (0, None), "night_charge": (0, None),
    "intl_mins": (0, None), "intl_calls": (0, None), "intl_charge": (0, None),
    "custserv_calls": (0, None),
    "area_code": (100, 999),
    "international_plan": (0, 1),
    "voice_mail_plan": (0, 1),
}

_REQUIRED_SNAKE = [c.lower().replace(" ", "_") for c in REQUIRED_COLUMNS]
_SNAKE_TO_HUMAN = dict(zip(_REQUIRED_SNAKE, REQUIRED_COLUMNS))


def check_columns(df: pd.DataFrame) -> tuple[bool, list[str]]:
    """Return (ok, missing_human_readable_column_names)."""
    d = normalise_columns(df)
    missing = [_SNAKE_TO_HUMAN[c] for c in _REQUIRED_SNAKE if c not in d.columns]
    return (len(missing) == 0), missing


def profile_dataset(
    df: pd.DataFrame,
    valid_ranges: dict[str, tuple[float, float | None]] | None = None,
) -> dict:
    """
    Build a full data-quality report used by both the Bulk Upload summary and
    the Data Quality page. Never mutates the input.
    """
    d = normalise_columns(df)
    ranges = VALID_RANGES if valid_ranges is None else valid_ranges
    total = int(len(d))
    ok, missing_cols = check_columns(df)

    # --- missing values, per column ---
    missing_by_col = {}
    for c in BASE_FEATURES:
        if c in d.columns:
            n = int(pd.to_numeric(d[c], errors="coerce").isna().sum())
            if n:
                missing_by_col[c] = {
                    "count": n, "percent": round(100 * n / total, 2) if total else 0.0
                }
    missing_total = sum(v["count"] for v in missing_by_col.values())

    # --- invalid / out-of-range values ---
    invalid_by_col = {}
    for c, (lo, hi) in ranges.items():
        if c in d.columns:
            s = pd.to_numeric(d[c], errors="coerce")
            outside = s < lo
            if hi is not None:
                outside |= s > hi
            n = int(outside.sum())
            if n:
                expected = f">= {lo}" if hi is None else f"{lo} - {hi}"
                invalid_by_col[c] = {
                    "count": n, "percent": round(100 * n / total, 2) if total else 0.0,
                    "expected_range": expected,
                }
    invalid_total = sum(v["count"] for v in invalid_by_col.values())

    # --- duplicates ---
    dup_rows = int(d.duplicated().sum())
    dup_ids = 0
    if "customer_id" in d.columns:
        dup_ids = int(d["customer_id"].duplicated().sum())
    elif "phone_number" in d.columns:
        dup_ids = int(d["phone_number"].duplicated().sum())

    invalid_phone = 0
    if "phone_number" in d.columns:
        invalid_phone = int((~d["phone_number"].astype(str)
                             .str.match(r"^\d{3}-?\d{4}$", na=False)).sum())

    bad_rows = set()
    for c in BASE_FEATURES:
        if c in d.columns:
            s = pd.to_numeric(d[c], errors="coerce")
            bad_rows |= set(d.index[s.isna()])
            if c in ranges:
                lo, hi = ranges[c]
                outside = s < lo
                if hi is not None:
                    outside |= s > hi
                bad_rows |= set(d.index[outside])
    valid_records = total - len(bad_rows)

    # --- 0-100 quality score ---
    if total == 0:
        score = 0.0
    else:
        cells = max(total * len([c for c in BASE_FEATURES if c in d.columns]), 1)
        score = 100.0
        score -= 100.0 * missing_total / cells * 3      # missing values weigh heaviest
        score -= 100.0 * invalid_total / cells * 3
        score -= 100.0 * dup_rows / total * 0.5
        score -= 0.0 if ok else 25.0                    # schema problems are severe
        score = float(np.clip(round(score, 1), 0, 100))

    issues = []
    if missing_cols:
        issues.append({"severity": "critical", "type": "Missing columns",
                       "detail": ", ".join(missing_cols)})
    for c, v in sorted(missing_by_col.items(), key=lambda x: -x[1]["count"])[:6]:
        issues.append({"severity": "warning" if v["percent"] < 5 else "critical",
                       "type": "Missing values", "field": c,
                       "detail": f"{v['count']} rows ({v['percent']}%)"})
    for c, v in sorted(invalid_by_col.items(), key=lambda x: -x[1]["count"])[:6]:
        issues.append({"severity": "warning", "type": "Out of range", "field": c,
                       "detail": f"{v['count']} rows outside {v['expected_range']}"})
    if dup_ids:
        issues.append({"severity": "warning", "type": "Duplicate customer IDs",
                       "detail": f"{dup_ids} repeated identifiers"})
    if invalid_phone:
        issues.append({"severity": "info", "type": "Invalid phone numbers",
                       "detail": f"{invalid_phone} malformed values"})

    return {
        "total_records": total,
        "valid_records": int(valid_records),
        "duplicate_rows": dup_rows,
        "duplicate_ids": dup_ids,
        "missing_values": int(missing_total),
        "invalid_values": int(invalid_total),
        "invalid_phone_numbers": invalid_phone,
        "quality_score": score,
        "schema_ok": ok,
        "missing_columns": missing_cols,
        "missing_by_column": missing_by_col,
        "invalid_by_column": invalid_by_col,
        "issues": issues,
    }


def clean_dataset(df: pd.DataFrame, dedupe_on_id: bool = False) -> tuple[pd.DataFrame, dict]:
    """
    Deduplicate, coerce types and impute missing values with the column median
    (medians are robust to the heavy tails in telecom usage data).

    `dedupe_on_id` defaults to False on purpose. In the supplied dataset 704
    rows share a phone number while every other attribute differs, so the phone
    number is a shared/reassigned line rather than a primary key. Dropping those
    rows would silently discard 10% of real customers. They are reported as a
    data-quality warning instead, and each row is given its own surrogate
    customer_id downstream.

    Returns (clean_frame, summary_of_what_changed).
    """
    d = normalise_columns(df)
    before = len(d)

    d = d.drop_duplicates()
    removed_dupes = before - len(d)

    id_col = "customer_id" if "customer_id" in d.columns else (
        "phone_number" if "phone_number" in d.columns else None)
    removed_dupe_ids = 0
    if dedupe_on_id and id_col:
        n = len(d)
        d = d.drop_duplicates(subset=[id_col], keep="first")
        removed_dupe_ids = n - len(d)

    imputed = {}
    for c in BASE_FEATURES:
        if c in d.columns:
            s = pd.to_numeric(d[c], errors="coerce")
            if c in VALID_RANGES:
                lo, hi = VALID_RANGES[c]
                s = s.mask((s < lo) | (s > hi))
            n_missing = int(s.isna().sum())
            if n_missing:
                fill = float(s.median()) if s.notna().any() else 0.0
                s = s.fillna(fill)
                imputed[c] = {"count": n_missing, "fill_value": round(fill, 2)}
            d[c] = s

    return d.reset_index(drop=True), {
        "rows_in": before,
        "rows_out": len(d),
        "duplicates_removed": removed_dupes,
        "duplicate_ids_removed": removed_dupe_ids,
        "imputed": imputed,
    }
