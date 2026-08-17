"""
Prediction service - loaded ONCE at application startup (spec section 39).

    Customer Data -> Validation -> Preprocessing -> Feature Engineering
      -> LightGBM -> Upsell Probability -> Business Priority Score
      -> SHAP Explanation -> Recommended Action

Never trains on a request. If artifacts are missing the service reports
`ready = False` and the API returns 503 rather than silently faking results.
"""

from __future__ import annotations

import json
import logging
import sys
import threading
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from app.config import settings

PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ml.explainability.shap_explainer import UpsellExplainer  # noqa: E402
from ml.preprocessing.feature_engineering import (  # noqa: E402
    FEATURE_COLUMNS, compute_upsell_score, engineer_features, normalise_columns,
)
from app.ml.recommender import RecommendationEngine  # noqa: E402
from app.ml.retention import RetentionEngine  # noqa: E402
from app.ml.scoring import OpportunityScorer  # noqa: E402

logger = logging.getLogger(__name__)

SEGMENT_RULES = [
    ("Premium Subscribers", "Total usage >= 715 mins and already on a paid add-on"),
    ("High-Value Customers", "Monthly spend in the top usage tier"),
    ("International Users", "International calling above 2% of total usage"),
    ("Long-Tenure Customers", "150+ months on the network"),
    ("High Usage / Low Plan", "600+ mins with no paid add-on attached"),
    ("Retention Risk", "4 or more customer-service calls"),
    ("Standard Customers", "No distinguishing high-value signal"),
]


class PredictionService:
    """Thread-safe singleton wrapping the trained artifacts."""

    _instance: "PredictionService | None" = None
    _lock = threading.Lock()

    def __init__(self) -> None:
        self.ready = False
        self.load_error: str | None = None
        self.model = None
        self.churn_model = None
        self.explainer: UpsellExplainer | None = None
        self.metadata: dict = {}
        self.feature_columns: list[str] = FEATURE_COLUMNS
        self.model_version = "unknown"
        self.probability_is_calibrated = False
        self.business_rules: dict = {}
        self.scorer = OpportunityScorer()
        self.recommender = RecommendationEngine()
        self.retention = RetentionEngine()
        self._load()

    # ------------------------------------------------------------- singleton
    @classmethod
    def instance(cls) -> "PredictionService":
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = cls()
        return cls._instance

    # ------------------------------------------------------------- artifacts
    def _load(self) -> None:
        d = settings.model_dir
        try:
            self.model = joblib.load(d / "model.joblib")
            self.metadata = json.loads((d / "model_metadata.json").read_text())
            self.feature_columns = json.loads(
                (d / "feature_columns.json").read_text())["feature_columns"]
            self.model_version = self.metadata.get("version", "1.0.0")
            self.probability_is_calibrated = bool(
                self.metadata.get("upsell_metrics_valid_for_business_prediction", False)
                and self.metadata.get("probability_calibrated", False)
            )

            churn_path = d / "churn_model.joblib"
            if churn_path.exists():
                self.churn_model = joblib.load(churn_path)

            pre = joblib.load(d / "preprocessor.pkl")
            medians = pre.get("stats", {}).get("medians", {})
            background = pd.DataFrame([medians])[self.feature_columns] if medians else None
            self.explainer = UpsellExplainer(self.model, self.feature_columns,
                                             background=background)
            if medians:
                self.explainer.medians = medians

            self.apply_business_rules(self.metadata.get("business_rules", {}))
            self.ready = True
            logger.info("Model v%s loaded (%d features)",
                        self.model_version, len(self.feature_columns))
        except Exception as exc:  # noqa: BLE001 - surfaced via /api/model/status
            self.load_error = (
                f"{type(exc).__name__}: {exc}. Run `python -m ml.training.train` "
                f"from the project root to generate model artifacts."
            )
            logger.error("Model load failed: %s", self.load_error)

    def apply_business_rules(self, rules: dict) -> None:
        """Re-bind the scorers when an admin edits the configuration."""
        self.business_rules = rules or {}
        self.scorer = OpportunityScorer(self.business_rules)
        self.retention = RetentionEngine(self.business_rules)

    def reload(self) -> None:
        self._load()

    # -------------------------------------------------------------- scoring
    def prepare(self, records: list[dict] | pd.DataFrame) -> pd.DataFrame:
        """Validate + engineer. Raises ValueError with a readable message."""
        df = pd.DataFrame(records) if not isinstance(records, pd.DataFrame) else records.copy()
        if df.empty:
            raise ValueError("No records supplied.")
        df = normalise_columns(df)

        missing = [c for c in [
            "account_length", "vmail_message", "day_mins", "day_calls", "day_charge",
            "eve_mins", "eve_calls", "eve_charge", "night_mins", "night_calls",
            "night_charge", "intl_mins", "intl_calls", "intl_charge",
            "custserv_calls", "area_code", "international_plan", "voice_mail_plan",
        ] if c not in df.columns]
        if missing:
            raise ValueError(f"Missing required fields: {', '.join(missing)}")

        return compute_upsell_score(engineer_features(df))

    def predict_frame(self, df: pd.DataFrame, with_explanations: bool = True,
                      top_n: int = 6) -> list[dict]:
        """
        Score an already-engineered frame. Returns one full result per row.
        `df` may carry extra context columns (customer_id, contact_count,
        assigned_to) which feed the business layers but never the model.
        """
        if not self.ready:
            raise RuntimeError(self.load_error or "Model is not loaded.")

        X = df[self.feature_columns].astype(float)
        probabilities = self.model.predict_proba(X)[:, 1]

        churn_probs = (self.churn_model.predict_proba(X)[:, 1]
                       if self.churn_model is not None else np.full(len(X), None))

        explanations: list[list[dict]] = []
        if with_explanations and self.explainer is not None:
            try:
                shap_matrix = self.explainer.shap_values(X)
                explanations = [
                    self.explainer.explain_row(X.iloc[i], shap_matrix[i], top_n)
                    for i in range(len(X))
                ]
            except Exception as exc:  # noqa: BLE001
                logger.warning("SHAP failed, continuing without explanations: %s", exc)
                explanations = [[] for _ in range(len(X))]
        else:
            explanations = [[] for _ in range(len(X))]

        results = []
        for i in range(len(df)):
            row = df.iloc[i].to_dict()
            prob = float(probabilities[i])
            churn_p = None if churn_probs[i] is None else float(churn_probs[i])

            retention = self.retention.assess(row, churn_p)
            rule_score = int(row.get("upsell_score", 0))
            scored = self.scorer.score(row, prob, rule_score,
                                       retention["retention_status"])
            recommendation = self.recommender.recommend(
                row, prob, scored["priority"], retention)

            results.append({
                "customer_id": row.get("customer_id") or f"ROW{i + 1}",
                "prediction": "Upsell" if prob >= 0.5 else "No Upsell",
                "probability": round(prob, 4),
                "probability_is_calibrated": self.probability_is_calibrated,
                "confidence": self.scorer.confidence_of(prob),
                "rule_upsell_score": rule_score,
                "rule_upsell_category": row.get("upsell_category", "Low"),
                "opportunity_score": scored["opportunity_score"],
                "priority": scored["priority"],
                "score_components": scored["components"],
                "top_factors": explanations[i],
                "retention_status": retention["retention_status"],
                "retention_reasons": retention["reasons"],
                "churn_probability": retention["churn_probability"],
                "model_version": self.model_version,
                **recommendation,
            })
        return results

    def predict(self, records: list[dict], with_explanations: bool = True) -> list[dict]:
        return self.predict_frame(self.prepare(records), with_explanations)

    def predict_one(self, record: dict) -> dict:
        return self.predict([record])[0]

    # ------------------------------------------------------------ segmenting
    @staticmethod
    def assign_segment(row: dict) -> str:
        if (row.get("custserv_calls", 0) or 0) >= 4:
            return "Retention Risk"
        total_mins = row.get("total_mins", 0.0) or 0.0
        has_addon = bool(row.get("voice_mail_plan") or row.get("international_plan"))
        if total_mins >= 715 and has_addon:
            return "Premium Subscribers"
        if total_mins >= 715:
            return "High-Value Customers"
        if (row.get("intl_usage_ratio", 0.0) or 0.0) > 0.02:
            return "International Users"
        if (row.get("account_length", 0) or 0) >= 150:
            return "Long-Tenure Customers"
        if total_mins >= 600 and not has_addon:
            return "High Usage / Low Plan"
        return "Standard Customers"

    # ------------------------------------------------------------- what-if
    def simulate(self, base_record: dict, overrides: dict) -> dict:
        """
        Interactive what-if analysis (spec section 11).
        Returns before/after plus the deltas, so the UI can show what changed
        when e.g. service complaints drop from 3 to 0.
        """
        before = self.predict_one(base_record)
        modified = {**base_record, **{k: v for k, v in overrides.items() if v is not None}}
        after = self.predict_one(modified)

        def delta(key: str) -> float:
            return round(float(after.get(key, 0) or 0) - float(before.get(key, 0) or 0), 4)

        return {
            "before": before,
            "after": after,
            "changes": overrides,
            "delta": {
                "probability": delta("probability"),
                "opportunity_score": delta("opportunity_score"),
                "churn_probability": delta("churn_probability"),
                "priority_changed": before["priority"] != after["priority"],
                "recommendation_changed":
                    before["recommended_offer"] != after["recommended_offer"],
                "retention_changed":
                    before["retention_status"] != after["retention_status"],
            },
        }

    # ---------------------------------------------------------------- status
    def status(self) -> dict:
        ds = self.metadata.get("dataset", {})
        return {
            "ready": self.ready,
            "error": self.load_error,
            "model_id": self.metadata.get("model_id", "upsell-lgbm"),
            "model_name": self.metadata.get("model_name", "Telecom Upsell Classifier"),
            "version": self.model_version,
            "algorithm": self.metadata.get("algorithm", "LightGBM"),
            "status": self.metadata.get("status", "active"),
            "training_date": self.metadata.get("training_date"),
            "training_rows": ds.get("train_rows", 0),
            "validation_rows": ds.get("validation_rows", 0),
            "test_rows": ds.get("test_rows", 0),
            "dataset_size": ds.get("clean_rows", 0),
            "feature_count": len(self.feature_columns),
            "has_churn_model": self.churn_model is not None,
            "honesty_note": self.metadata.get("honesty_note", ""),
        }


def get_predictor() -> PredictionService:
    return PredictionService.instance()
