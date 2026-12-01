"""Model evaluation helpers for binary SMS spam classification."""

from __future__ import annotations

from typing import Any

import numpy as np
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)


def evaluate_binary_classifier(
    y_true: np.ndarray | list[int],
    y_pred: np.ndarray | list[int],
    model_name: str,
) -> dict[str, Any]:
    """Compute comprehensive binary classification metrics (1 = spam, 0 = ham).

    Accuracy alone can mislead on imbalanced SMS corpora (~87% ham vs ~13% spam),
    so Precision, Recall, F1-Score, and the explicit confusion matrix are reported.
    """
    cm = confusion_matrix(y_true, y_pred, labels=[0, 1])
    tn, fp, fn, tp = [int(v) for v in cm.ravel()]

    return {
        "model_name": model_name,
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "precision": round(float(precision_score(y_true, y_pred, pos_label=1, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, y_pred, pos_label=1, zero_division=0)), 4),
        "f1_score": round(float(f1_score(y_true, y_pred, pos_label=1, zero_division=0)), 4),
        "confusion_matrix": {
            "tn": tn,
            "fp": fp,
            "fn": fn,
            "tp": tp,
        },
        "classification_report": classification_report(
            y_true,
            y_pred,
            labels=[0, 1],
            target_names=["ham", "spam"],
            output_dict=True,
            zero_division=0,
        ),
    }
