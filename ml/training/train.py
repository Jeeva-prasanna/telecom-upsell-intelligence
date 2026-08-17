"""
Reproducible LightGBM training pipeline (spec section 39).

    Load -> Validate -> Dedupe -> Impute -> Engineer -> Split
         -> Train -> Evaluate -> SHAP -> Save artifacts -> Register version

Run:  python -m ml.training.train --data data/sample/final_cleaned_dataset.csv

Two models are trained:

  1. upsell   - target derived from the business rule in ml/config.py.
                Because the label is a deterministic function of a subset of
                the features, the model reproduces the rule almost exactly.
                We report that honestly rather than presenting near-perfect
                scores as evidence of predictive skill (spec section 4).

  2. retention - target is the observed `Churn` column. This is a genuinely
                hard problem with a ~23% positive rate, so its metrics are the
                meaningful ones and PR-AUC is the headline number.
"""

from __future__ import annotations

import argparse
import json
import sys
import warnings
from datetime import datetime, timezone
from pathlib import Path

import joblib
import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ml.config import LEAKAGE_EXCLUSIONS, default_business_rules  # noqa: E402
from ml.evaluation.metrics import (  # noqa: E402
    curve_points, evaluate, find_best_f1_threshold,
)
from ml.explainability.shap_explainer import UpsellExplainer  # noqa: E402
from ml.preprocessing.feature_engineering import (  # noqa: E402
    CATEGORICAL_FEATURES, FEATURE_COLUMNS, compute_upsell_score,
    engineer_features, normalise_columns, select_features,
)
from ml.preprocessing.validation import clean_dataset, profile_dataset  # noqa: E402

MODEL_DIR = ROOT / "ml" / "models"
MODEL_VERSION = "1.1.0"
RANDOM_STATE = 42

# A true upsell model must learn from an observed offer outcome, not from a
# business score calculated from its own inputs. Any of these normalized CSV
# column names is accepted for backwards-compatible weekly extracts.
OBSERVED_UPSELL_TARGETS = ("accepted_upsell", "upsell_accepted", "offer_accepted")

LGB_PARAMS = {
    "objective": "binary",
    "boosting_type": "gbdt",
    "learning_rate": 0.05,
    "num_leaves": 31,
    "max_depth": -1,
    "min_child_samples": 25,
    "subsample": 0.9,
    "subsample_freq": 1,
    "colsample_bytree": 0.9,
    "reg_alpha": 0.1,
    "reg_lambda": 0.1,
    "n_estimators": 600,
    "random_state": RANDOM_STATE,
    "n_jobs": -1,
    "verbose": -1,
}


def log(msg: str) -> None:
    print(f"[train] {msg}", flush=True)


def observed_upsell_target(df: pd.DataFrame) -> tuple[pd.Series | None, str | None]:
    """Return a validated real acceptance target when one is present."""
    for column in OBSERVED_UPSELL_TARGETS:
        if column not in df.columns:
            continue
        values = (df[column].astype(str).str.strip().str.lower().map({
            "1": 1, "true": 1, "yes": 1, "accepted": 1,
            "0": 0, "false": 0, "no": 0, "rejected": 0, "not_accepted": 0,
        }))
        if values.isna().any() or values.nunique() < 2:
            raise SystemExit(
                f"{column} must contain both 0/1 (or accepted/not_accepted) outcomes.")
        return values.astype(int), column
    return None, None


def _train_one(X_tr, y_tr, X_va, y_va, name: str, scale_pos: bool) -> lgb.LGBMClassifier:
    """
    Early stopping is driven by binary_logloss, NOT average_precision.

    The upsell target is a deterministic rule, so ranking metrics such as AP and
    AUC hit 1.0 after a single tree. Early-stopping on AP therefore halts at
    iteration 1 with badly uncalibrated probabilities - every customer scores
    below 0.5 and precision/recall collapse to zero despite a perfect AUC.
    Logloss keeps improving while the probabilities calibrate, which is what the
    opportunity score and the confidence bands actually depend on.
    """
    params = dict(LGB_PARAMS)
    if scale_pos:
        pos = max(int(y_tr.sum()), 1)
        params["scale_pos_weight"] = float((len(y_tr) - pos) / pos)
    model = lgb.LGBMClassifier(**params)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        model.fit(
            X_tr, y_tr,
            eval_set=[(X_va, y_va)],
            eval_metric="binary_logloss",
            callbacks=[lgb.early_stopping(80, verbose=False, first_metric_only=True),
                       lgb.log_evaluation(0)],
        )
    log(f"{name}: best iteration = {model.best_iteration_}")
    return model


def _ablation(df: pd.DataFrame, y: pd.Series) -> dict:
    """
    Honesty check: retrain on ONLY the features the scoring rule does not use.
    If performance collapses, that confirms the primary model is reproducing the
    rule rather than discovering independent signal. Reported in the model card.
    """
    rule_driven = {"total_mins", "day_mins", "eve_mins", "night_mins", "intl_mins",
                   "high_usage_flag", "voice_mail_plan", "vmail_message",
                   "vmail_intensity", "custserv_calls", "total_charge",
                   "day_charge", "eve_charge", "night_charge", "intl_charge",
                   "charge_per_min", "day_mins_share", "avg_mins_per_call"}
    cols = [c for c in FEATURE_COLUMNS if c not in rule_driven]
    X = df[cols].astype(float)
    X_tr, X_te, y_tr, y_te = train_test_split(
        X, y, test_size=0.2, stratify=y, random_state=RANDOM_STATE)
    m = lgb.LGBMClassifier(**{**LGB_PARAMS, "n_estimators": 300})
    m.fit(X_tr, y_tr)
    res = evaluate(y_te, m.predict_proba(X_te)[:, 1])
    return {"features_used": cols, "n_features": len(cols),
            "pr_auc": res["pr_auc"], "roc_auc": res["roc_auc"], "f1": res["f1"]}


def main(data_path: str, out_dir: Path = MODEL_DIR) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    started = datetime.now(timezone.utc)

    # ---------------------------------------------------- 1. load + validate
    log(f"loading {data_path}")
    raw = pd.read_csv(data_path)
    quality = profile_dataset(raw)
    log(f"raw rows={quality['total_records']} quality_score={quality['quality_score']}")
    if not quality["schema_ok"]:
        raise SystemExit(f"Missing required columns: {quality['missing_columns']}")

    # ------------------------------------------- 2. clean (dedupe + impute)
    clean, clean_summary = clean_dataset(raw)
    log(f"cleaned rows={len(clean)} "
        f"dupes_removed={clean_summary['duplicates_removed']} "
        f"imputed_cols={len(clean_summary['imputed'])}")

    # ------------------------------- 3. engineer features + apply rule label
    df = engineer_features(normalise_columns(clean))
    df = compute_upsell_score(df)
    log("upsell categories: " + df["upsell_category"].value_counts().to_dict().__str__())

    # Drop leakage columns before building the matrix.
    dropped = [c for c in LEAKAGE_EXCLUSIONS if c in df.columns]
    log(f"excluded from features (leakage/PII): {dropped}")

    X = select_features(df)
    y_upsell, observed_target_column = observed_upsell_target(df)
    uses_observed_upsell_target = y_upsell is not None
    if y_upsell is None:
        # Retained only as an explicitly labelled rule-ranking fallback for
        # legacy files. It is not reported as real acceptance-model quality.
        y_upsell = df["upsell_label"].astype(int)
        log("WARNING: no accepted_upsell target found; training rule-reproduction fallback.")
    else:
        log(f"training upsell model on observed outcome column '{observed_target_column}'")
    has_churn = "churn" in df.columns
    y_churn = df["churn"].astype(int) if has_churn else None

    # -------------------------------- 4. stratified train / val / test split
    X_tmp, X_test, yu_tmp, yu_test = train_test_split(
        X, y_upsell, test_size=0.20, stratify=y_upsell, random_state=RANDOM_STATE)
    X_train, X_val, yu_train, yu_val = train_test_split(
        X_tmp, yu_tmp, test_size=0.20, stratify=yu_tmp, random_state=RANDOM_STATE)
    log(f"split train={len(X_train)} val={len(X_val)} test={len(X_test)}")

    # ------------------------------------------------- 5. train upsell model
    upsell_model = _train_one(X_train, yu_train, X_val, yu_val, "upsell", scale_pos=False)
    p_val = upsell_model.predict_proba(X_val)[:, 1]
    p_test = upsell_model.predict_proba(X_test)[:, 1]
    best_thr, best_f1 = find_best_f1_threshold(yu_val, p_val)

    upsell_metrics = {
        "validation": evaluate(yu_val, p_val),
        "test": evaluate(yu_test, p_test),
        "best_f1_threshold": round(best_thr, 4),
        "best_f1_at_threshold": round(best_f1, 4),
        "curves": curve_points(yu_test, p_test),
    }
    t = upsell_metrics["test"]
    log(f"UPSELL  test: acc={t['accuracy']} prec={t['precision']} rec={t['recall']} "
        f"f1={t['f1']} roc={t['roc_auc']} pr={t['pr_auc']} (baseline {t['pr_auc_baseline']})")

    ablation = _ablation(df, y_upsell)
    log(f"ablation (rule drivers removed, {ablation['n_features']} feats): "
        f"pr_auc={ablation['pr_auc']} roc_auc={ablation['roc_auc']}")

    # ---------------------------------------------- 6. train retention model
    churn_metrics, churn_model = None, None
    if has_churn:
        Xc_tmp, Xc_test, yc_tmp, yc_test = train_test_split(
            X, y_churn, test_size=0.20, stratify=y_churn, random_state=RANDOM_STATE)
        Xc_train, Xc_val, yc_train, yc_val = train_test_split(
            Xc_tmp, yc_tmp, test_size=0.20, stratify=yc_tmp, random_state=RANDOM_STATE)
        churn_model = _train_one(Xc_train, yc_train, Xc_val, yc_val,
                                 "retention", scale_pos=True)
        pc_val = churn_model.predict_proba(Xc_val)[:, 1]
        pc_test = churn_model.predict_proba(Xc_test)[:, 1]
        cthr, cf1 = find_best_f1_threshold(yc_val, pc_val)
        churn_metrics = {
            "validation": evaluate(yc_val, pc_val),
            "test": evaluate(yc_test, pc_test),
            "best_f1_threshold": round(cthr, 4),
            "best_f1_at_threshold": round(cf1, 4),
            "curves": curve_points(yc_test, pc_test),
        }
        ct = churn_metrics["test"]
        log(f"CHURN   test: acc={ct['accuracy']} prec={ct['precision']} "
            f"rec={ct['recall']} f1={ct['f1']} roc={ct['roc_auc']} "
            f"pr={ct['pr_auc']} (baseline {ct['pr_auc_baseline']})")

    # ------------------------------------------------------- 7. SHAP artifacts
    log("computing SHAP")
    background = X_train.sample(min(1200, len(X_train)), random_state=RANDOM_STATE)
    explainer = UpsellExplainer(upsell_model, FEATURE_COLUMNS, background=background)
    shap_summary = explainer.global_importance(background, top_n=len(FEATURE_COLUMNS))

    gain = upsell_model.booster_.feature_importance(importance_type="gain")
    peak = float(max(gain)) or 1.0
    feature_importance = sorted(
        [{"feature": f, "gain": round(float(g), 2),
          "weight": round(100 * float(g) / peak, 1)}
         for f, g in zip(FEATURE_COLUMNS, gain)],
        key=lambda r: r["gain"], reverse=True)

    # -------------------------------------------------------- 8. persist all
    joblib.dump(upsell_model, out_dir / "model.joblib")
    if churn_model is not None:
        joblib.dump(churn_model, out_dir / "churn_model.joblib")

    # The "preprocessor" is our deterministic, stateless feature builder plus
    # the population statistics needed to normalise business sub-scores.
    stats = {
        "medians": X_train.median().round(4).to_dict(),
        "quantiles": {
            c: {"p10": float(np.percentile(X_train[c], 10)),
                "p50": float(np.percentile(X_train[c], 50)),
                "p90": float(np.percentile(X_train[c], 90))}
            for c in ["total_charge", "total_mins", "total_calls",
                      "account_length", "intl_mins", "vmail_message"]
        },
    }
    joblib.dump({"feature_columns": FEATURE_COLUMNS,
                 "categorical": CATEGORICAL_FEATURES,
                 "stats": stats,
                 "pipeline": "ml.preprocessing.feature_engineering.build_feature_frame"},
                out_dir / "preprocessor.pkl")

    (out_dir / "feature_columns.json").write_text(json.dumps(
        {"feature_columns": FEATURE_COLUMNS,
         "categorical_features": CATEGORICAL_FEATURES,
         "excluded_for_leakage": LEAKAGE_EXCLUSIONS}, indent=2))

    metadata = {
        "model_id": "upsell-lgbm",
        "model_name": "Telecom Upsell Classifier",
        "version": MODEL_VERSION,
        "algorithm": "LightGBM (LGBMClassifier)",
        "status": "active",
        "created_by": "training-pipeline",
        "training_date": started.isoformat(),
        "training_duration_seconds": round(
            (datetime.now(timezone.utc) - started).total_seconds(), 1),
        "dataset": {
            "source_file": Path(data_path).name,
            "raw_rows": quality["total_records"],
            "clean_rows": int(len(df)),
            "train_rows": int(len(X_train)),
            "validation_rows": int(len(X_val)),
            "test_rows": int(len(X_test)),
            "duplicates_removed": clean_summary["duplicates_removed"],
            "imputed_columns": clean_summary["imputed"],
            "quality_score": quality["quality_score"],
        },
        "features": {
            "count": len(FEATURE_COLUMNS),
            "columns": FEATURE_COLUMNS,
            "excluded_for_leakage": LEAKAGE_EXCLUSIONS,
        },
        "label_definition": (
            f"Observed offer-acceptance target from '{observed_target_column}'."
            if uses_observed_upsell_target else
            "RULE FALLBACK: upsell_label = 1 when the rule-based Upsell Category is 'High'."
        ),
        "upsell_target_type": (
            "observed_offer_acceptance" if uses_observed_upsell_target else "rule_reproduction_fallback"
        ),
        "upsell_metrics_valid_for_business_prediction": uses_observed_upsell_target,
        "class_balance": {
            "high": int((df["upsell_category"] == "High").sum()),
            "medium": int((df["upsell_category"] == "Medium").sum()),
            "low": int((df["upsell_category"] == "Low").sum()),
            "positive_rate": round(float(y_upsell.mean()), 4),
        },
        "hyperparameters": LGB_PARAMS,
        "metrics": upsell_metrics,
        "churn_metrics": churn_metrics,
        "ablation": ablation,
        "shap_summary": shap_summary,
        "feature_importance": feature_importance,
        "business_rules": default_business_rules(),
        "honesty_note": (
            "Upsell metrics are evaluated against observed offer-acceptance outcomes."
            if uses_observed_upsell_target else
            "No observed offer-acceptance target was supplied. The upsell model is a "
            "rule-reproduction fallback, so its metrics must not be interpreted as "
            "real-world acceptance prediction quality. Supply accepted_upsell (0/1) "
            "to train a valid upsell model."
        ),
    }
    (out_dir / "model_metadata.json").write_text(json.dumps(metadata, indent=2, default=str))

    log(f"artifacts written to {out_dir}")
    return metadata


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Train the upsell + retention models.")
    ap.add_argument("--data", default=str(ROOT / "data" / "sample" / "final_cleaned_dataset.csv"))
    ap.add_argument("--out", default=str(MODEL_DIR))
    args = ap.parse_args()
    main(args.data, Path(args.out))
