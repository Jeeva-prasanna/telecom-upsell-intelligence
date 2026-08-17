"""
SHAP -> plain business language (spec sections 5 & 33).

The employee never sees a raw SHAP value as the primary explanation. They see
a ranked list of readable sentences plus a normalised bar length for the chart.
The raw value is still returned (as `raw_value`) so an analyst or auditor can
inspect it, but the UI treats it as secondary detail.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import shap

from ml.config import FEATURE_LABELS, FEATURE_NARRATIVES

# Features that are informative to the model but meaningless to an employee.
_SUPPRESSED = {"area_code", "tenure_years", "charge_per_min", "high_usage_flag"}

_UNIT_FMT = {
    "total_mins": "{:.0f} mins", "day_mins": "{:.0f} mins", "eve_mins": "{:.0f} mins",
    "night_mins": "{:.0f} mins", "intl_mins": "{:.1f} mins",
    "total_charge": "Rs {:.2f}", "day_charge": "Rs {:.2f}", "eve_charge": "Rs {:.2f}",
    "night_charge": "Rs {:.2f}", "intl_charge": "Rs {:.2f}",
    "charge_per_min": "Rs {:.2f}", "intl_charge_per_call": "Rs {:.2f}",
    "intl_usage_ratio": "{:.1%}", "service_call_ratio": "{:.1%}",
    "day_mins_share": "{:.1%}",
    "account_length": "{:.0f}", "custserv_calls": "{:.0f}",
    "total_calls": "{:.0f}", "day_calls": "{:.0f}", "eve_calls": "{:.0f}",
    "night_calls": "{:.0f}", "intl_calls": "{:.0f}",
    "vmail_message": "{:.0f}", "vmail_intensity": "{:.0f}",
    "avg_mins_per_call": "{:.1f} mins",
}


def _format_value(feature: str, value: float) -> str:
    fmt = _UNIT_FMT.get(feature)
    try:
        return fmt.format(value) if fmt else f"{value:g}"
    except (ValueError, TypeError):
        return str(value)


class UpsellExplainer:
    """Wraps shap.TreeExplainer and converts contributions into business text."""

    def __init__(self, model, feature_columns: list[str], background: pd.DataFrame | None = None):
        self.model = model
        self.feature_columns = feature_columns
        self.explainer = shap.TreeExplainer(model)
        self.background = background
        # Population medians let us say "above/below typical" rather than guessing.
        self.medians = (background[feature_columns].median().to_dict()
                        if background is not None else {})

    # ---------------------------------------------------------------- core
    def shap_values(self, X: pd.DataFrame) -> np.ndarray:
        """Return a (n_rows, n_features) matrix of contributions to the positive class."""
        values = self.explainer.shap_values(X[self.feature_columns])
        if isinstance(values, list):           # older SHAP: one array per class
            values = values[1] if len(values) > 1 else values[0]
        values = np.asarray(values)
        if values.ndim == 3:                   # newer SHAP: (rows, features, classes)
            values = values[:, :, 1] if values.shape[2] > 1 else values[:, :, 0]
        return values

    def base_value(self) -> float:
        bv = self.explainer.expected_value
        if isinstance(bv, (list, np.ndarray)):
            bv = np.asarray(bv).ravel()
            return float(bv[1] if bv.size > 1 else bv[0])
        return float(bv)

    # ------------------------------------------------------- per customer
    def explain_row(self, row: pd.Series, shap_row: np.ndarray, top_n: int = 6) -> list[dict]:
        """Ranked, human-readable drivers for one customer."""
        pairs = [
            (f, float(v), float(row.get(f, 0.0)))
            for f, v in zip(self.feature_columns, shap_row)
            if f not in _SUPPRESSED
        ]
        pairs.sort(key=lambda t: abs(t[1]), reverse=True)
        top = pairs[:top_n]
        scale = max((abs(v) for _, v, _ in top), default=1.0) or 1.0

        out = []
        for feature, contribution, value in top:
            if abs(contribution) < 1e-6:
                continue
            direction = "high" if value >= self.medians.get(feature, value) else "low"
            template = FEATURE_NARRATIVES.get(feature, {}).get(direction)
            if template:
                explanation = template.format(v=_format_value(feature, value))
            else:
                label = FEATURE_LABELS.get(feature, feature.replace("_", " ").title())
                explanation = (f"{label} of {_format_value(feature, value)} "
                               f"{'increases' if contribution > 0 else 'reduces'} "
                               f"upsell potential.")
            out.append({
                "feature": feature,
                "label": FEATURE_LABELS.get(feature, feature.replace("_", " ").title()),
                "impact": "positive" if contribution > 0 else "negative",
                "explanation": explanation,
                "value": round(value, 3),
                "display_value": _format_value(feature, value),
                # 0-100 bar length for the horizontal contribution chart.
                "weight": round(100 * abs(contribution) / scale, 1),
                "raw_value": round(contribution, 4),
            })
        return out

    def explain_frame(self, X: pd.DataFrame, top_n: int = 6) -> list[list[dict]]:
        values = self.shap_values(X)
        return [self.explain_row(X.iloc[i], values[i], top_n) for i in range(len(X))]

    # ------------------------------------------------------- global view
    def global_importance(self, X: pd.DataFrame, top_n: int = 15) -> list[dict]:
        """Mean |SHAP| per feature - powers the SHAP summary chart."""
        values = np.abs(self.shap_values(X)).mean(axis=0)
        rows = [
            {
                "feature": f,
                "label": FEATURE_LABELS.get(f, f.replace("_", " ").title()),
                "importance": round(float(v), 5),
            }
            for f, v in zip(self.feature_columns, values)
        ]
        rows.sort(key=lambda r: r["importance"], reverse=True)
        top = rows[:top_n]
        peak = max((r["importance"] for r in top), default=1.0) or 1.0
        for r in top:
            r["weight"] = round(100 * r["importance"] / peak, 1)
        return top
