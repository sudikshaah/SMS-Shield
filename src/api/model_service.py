"""Loads the unified SMS Shield ML pipeline and training metadata.

Uses ``src.predict`` (``models/spam_pipeline.joblib`` and
``models/metrics_summary.json``). Paths may be overridden with
``SMS_MODEL_PATH`` and ``SMS_METRICS_PATH`` environment variables.

No training happens here; the loaded pipeline is read-only during requests.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Sequence

from src.models.predict import (
    DEFAULT_METRICS_PATH,
    DEFAULT_PIPELINE_PATH,
    load_model,
    load_model_metadata,
    predict_batch,
    predict_sms,
)

MODEL_PATH = Path(os.getenv("SMS_MODEL_PATH", DEFAULT_PIPELINE_PATH))
METRICS_PATH = Path(os.getenv("SMS_METRICS_PATH", DEFAULT_METRICS_PATH))

_pipeline: Any = None
_metadata: dict[str, Any] | None = None
_load_error: str | None = None


def load_artifacts() -> None:
    """Load the persisted Scikit-learn pipeline and metadata JSON into memory."""
    global _pipeline, _metadata, _load_error
    try:
        pipeline = load_model(MODEL_PATH)
        metadata: dict[str, Any] | None = None
        if METRICS_PATH.is_file():
            metadata = load_model_metadata(METRICS_PATH)
        _pipeline = pipeline
        _metadata = metadata
        _load_error = None
    except Exception as exc:
        _pipeline = None
        _metadata = None
        _load_error = str(exc)
        raise


def model_ready() -> bool:
    """Return True when the inference pipeline is loaded in memory."""
    return _pipeline is not None


def _resolve_model_name() -> str | None:
    if _pipeline is None:
        return None
    if _metadata and _metadata.get("selected_model"):
        return str(_metadata["selected_model"])
    named_steps = getattr(_pipeline, "named_steps", None)
    if isinstance(named_steps, dict) and "classifier" in named_steps:
        return type(named_steps["classifier"]).__name__
    return type(_pipeline).__name__


def model_status() -> dict[str, Any]:
    """Return health status details for ``GET /api/health``."""
    return {
        "model_loaded": model_ready(),
        "model_name": _resolve_model_name(),
        "error": _load_error,
    }


def model_info() -> dict[str, Any]:
    """Return model configuration and evaluation metrics for ``GET /api/model-info``."""
    if not model_ready():
        raise RuntimeError(_load_error or "Model pipeline is not loaded.")
    meta = dict(_metadata) if _metadata else {}
    return {
        "model": meta.get("selected_model") or _resolve_model_name(),
        "classifier_class": meta.get("classifier_class"),
        "vectorizer": meta.get("vectorizer", "TfidfVectorizer"),
        "dataset": meta.get("dataset", "UCI SMS Spam Collection"),
        "test_split": meta.get("test_split", "80% train / 20% stratified test"),
        "trained_at": meta.get("trained_at"),
        "pipeline_version": meta.get("pipeline_version", "1.0.0"),
        "metrics": meta.get("metrics", {}),
        "model_comparison": meta.get("model_comparison", []),
    }


def predict_text(original_text: str) -> dict[str, Any]:
    """Classify a single SMS text using the preloaded pipeline."""
    if not model_ready():
        raise RuntimeError(_load_error or "Model artifacts are not loaded.")
    result = predict_sms(original_text, model=_pipeline)
    if _metadata and _metadata.get("selected_model"):
        result["model"] = _metadata["selected_model"]
    return result


def predict_texts_batch(messages: Sequence[object]) -> list[dict[str, Any]]:
    """Classify a batch of SMS messages in one vectorized inference call."""
    if not model_ready():
        raise RuntimeError(_load_error or "Model artifacts are not loaded.")
    results = predict_batch(messages, model=_pipeline)
    selected_name = _metadata.get("selected_model") if _metadata else None
    if selected_name:
        for row in results:
            row["model"] = selected_name
    return results
