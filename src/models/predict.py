"""Reusable inference module for SMS Shield.

Loads the persisted Scikit-learn pipeline once and serves deterministic
single-message and vectorized batch predictions without retraining.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Sequence

import joblib

from src.nlp.preprocess import clean_text

ROOT_DIR = Path(__file__).resolve().parents[2]
DEFAULT_PIPELINE_PATH = ROOT_DIR / "models" / "spam_pipeline.joblib"
DEFAULT_METRICS_PATH = ROOT_DIR / "models" / "metrics_summary.json"


def load_model(model_path: str | Path = DEFAULT_PIPELINE_PATH) -> Any:
    """Load the saved Scikit-learn inference pipeline from disk."""
    path = Path(model_path)
    if not path.is_file():
        raise FileNotFoundError(f"Saved pipeline artifact not found: {path}")

    pipeline = joblib.load(path)
    if not callable(getattr(pipeline, "predict", None)):
        raise TypeError("Loaded artifact does not implement predict().")
    return pipeline


def load_model_metadata(metrics_path: str | Path = DEFAULT_METRICS_PATH) -> dict[str, Any]:
    """Load training metadata and evaluation metrics JSON if present."""
    path = Path(metrics_path)
    if not path.is_file():
        raise FileNotFoundError(f"Model metrics metadata not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def _extract_model_name(pipeline: Any) -> str:
    named_steps = getattr(pipeline, "named_steps", None)
    if isinstance(named_steps, dict) and "classifier" in named_steps:
        return type(named_steps["classifier"]).__name__
    return type(pipeline).__name__


def _format_prediction(
    original_text: str,
    pred_class: int,
    proba_row: Sequence[float] | None,
    classes: Sequence[int] | None,
    model_name: str,
) -> dict[str, Any]:
    if pred_class not in (0, 1):
        raise ValueError(f"Unexpected predicted class {pred_class!r}; expected 0 or 1.")

    prediction = "spam" if pred_class == 1 else "ham"
    label = prediction.upper()

    probabilities: dict[str, float] | None = None
    confidence: float | None = None
    if proba_row is not None and classes is not None:
        probabilities = {}
        for cls_val, prob in zip(classes, proba_row):
            key = "spam" if int(cls_val) == 1 else "ham"
            probabilities[key] = round(float(prob), 6)
        confidence = round(float(max(proba_row)), 6)

    return {
        "prediction": prediction,
        "label": label,
        "confidence": confidence,
        "probabilities": probabilities,
        "original_text": original_text,
        "cleaned_text": clean_text(original_text),
        "model": model_name,
    }


def predict_sms(message: str, model: Any = None) -> dict[str, Any]:
    """Classify a single SMS message using the fitted pipeline.

    Args:
        message: Raw SMS message string.
        model: Preloaded pipeline (loads default artifact if ``None``).

    Returns:
        Dictionary containing ``prediction`` (``"ham"``/``"spam"``),
        ``label`` (``"HAM"``/``"SPAM"``), ``confidence``, ``probabilities``,
        ``original_text``, ``cleaned_text``, and ``model``.
    """
    if not isinstance(message, str) or not message.strip():
        raise ValueError("Input message must be a non-empty string.")

    pipeline = model if model is not None else load_model()
    model_name = _extract_model_name(pipeline)

    pred_class = int(pipeline.predict([message])[0])
    proba_row = None
    classes = None
    if callable(getattr(pipeline, "predict_proba", None)):
        proba_row = pipeline.predict_proba([message])[0]
        classes = list(getattr(pipeline, "classes_", [0, 1]))

    return _format_prediction(
        original_text=message,
        pred_class=pred_class,
        proba_row=proba_row,
        classes=classes,
        model_name=model_name,
    )


def predict_batch(messages: Sequence[object], model: Any = None) -> list[dict[str, Any]]:
    """Classify a batch of SMS messages in one vectorized inference pass.

    Invalid or empty rows are retained in-order with ``prediction="invalid"``
    instead of being silently discarded.
    """
    if messages is None:
        return []
    items = list(messages)
    if not items:
        return []

    pipeline = model if model is not None else load_model()
    model_name = _extract_model_name(pipeline)

    valid_indices: list[int] = []
    valid_texts: list[str] = []
    for idx, item in enumerate(items):
        if isinstance(item, str) and item.strip():
            valid_indices.append(idx)
            valid_texts.append(item)

    results: list[dict[str, Any] | None] = [None] * len(items)

    if valid_texts:
        preds = pipeline.predict(valid_texts)
        has_proba = callable(getattr(pipeline, "predict_proba", None))
        probas = pipeline.predict_proba(valid_texts) if has_proba else None
        classes = list(getattr(pipeline, "classes_", [0, 1])) if has_proba else None

        for pos, orig_idx in enumerate(valid_indices):
            results[orig_idx] = _format_prediction(
                original_text=valid_texts[pos],
                pred_class=int(preds[pos]),
                proba_row=probas[pos] if probas is not None else None,
                classes=classes,
                model_name=model_name,
            )

    for idx, item in enumerate(items):
        if results[idx] is None:
            safe_original = "" if item is None else str(item)
            results[idx] = {
                "prediction": "invalid",
                "label": "INVALID",
                "confidence": None,
                "probabilities": None,
                "original_text": safe_original,
                "cleaned_text": "",
                "model": model_name,
                "error": "Empty or non-string SMS message.",
            }

    return [r for r in results if r is not None]
