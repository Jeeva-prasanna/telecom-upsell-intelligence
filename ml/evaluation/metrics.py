"""Honest, complete evaluation metrics (spec section 4)."""

from __future__ import annotations

import numpy as np
from sklearn.metrics import (
    accuracy_score, average_precision_score, confusion_matrix, f1_score,
    precision_recall_curve, precision_score, recall_score, roc_auc_score, roc_curve,
)


def evaluate(y_true, y_prob, threshold: float = 0.5) -> dict:
    """
    Full metric bundle. PR-AUC (average precision) is reported alongside ROC-AUC
    because it is the metric that actually degrades when the positive class is
    small - see docs/ml.md.
    """
    y_true = np.asarray(y_true).astype(int)
    y_prob = np.asarray(y_prob, dtype=float)
    y_pred = (y_prob >= threshold).astype(int)

    tn, fp, fn, tp = confusion_matrix(y_true, y_pred, labels=[0, 1]).ravel()
    positives = int(y_true.sum())
    prevalence = float(y_true.mean()) if len(y_true) else 0.0

    single_class = len(np.unique(y_true)) < 2
    return {
        "threshold": threshold,
        "n_samples": int(len(y_true)),
        "n_positive": positives,
        "positive_rate": round(prevalence, 4),
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
        "f1": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
        "roc_auc": None if single_class else round(float(roc_auc_score(y_true, y_prob)), 4),
        "pr_auc": None if single_class else round(float(average_precision_score(y_true, y_prob)), 4),
        # A PR-AUC is only impressive relative to the base rate a random model gets.
        "pr_auc_baseline": round(prevalence, 4),
        "confusion_matrix": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)},
    }


def curve_points(y_true, y_prob, max_points: int = 120) -> dict:
    """Down-sampled ROC and PR curves, small enough to ship over JSON."""
    y_true = np.asarray(y_true).astype(int)
    y_prob = np.asarray(y_prob, dtype=float)
    if len(np.unique(y_true)) < 2:
        return {"roc": [], "pr": []}

    def thin(arrays, n):
        length = len(arrays[0])
        idx = np.unique(np.linspace(0, length - 1, min(n, length)).astype(int))
        return [a[idx] for a in arrays]

    fpr, tpr, _ = roc_curve(y_true, y_prob)
    fpr, tpr = thin([fpr, tpr], max_points)

    precision, recall, _ = precision_recall_curve(y_true, y_prob)
    precision, recall = thin([precision, recall], max_points)

    return {
        "roc": [{"fpr": round(float(a), 4), "tpr": round(float(b), 4)}
                for a, b in zip(fpr, tpr)],
        "pr": [{"recall": round(float(a), 4), "precision": round(float(b), 4)}
               for a, b in zip(recall, precision)],
    }


def find_best_f1_threshold(y_true, y_prob) -> tuple[float, float]:
    """Threshold maximising F1 on the validation split - reported, not silently applied."""
    y_true = np.asarray(y_true).astype(int)
    y_prob = np.asarray(y_prob, dtype=float)
    if len(np.unique(y_true)) < 2:
        return 0.5, 0.0
    precision, recall, thresholds = precision_recall_curve(y_true, y_prob)
    f1 = np.divide(2 * precision * recall, precision + recall,
                   out=np.zeros_like(precision), where=(precision + recall) > 0)
    best = int(np.nanargmax(f1[:-1])) if len(thresholds) else 0
    return float(thresholds[best]) if len(thresholds) else 0.5, float(f1[best])
