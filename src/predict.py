"""Top-level backend handover entry point for SMS Shield predictions.

Re-exports ``load_model``, ``load_model_metadata``, ``predict_sms``, and
``predict_batch`` from ``src.models.predict`` so callers can import cleanly
from either ``src.predict`` or ``src.models.predict``.
"""

from src.models.predict import (
    DEFAULT_METRICS_PATH,
    DEFAULT_PIPELINE_PATH,
    load_model,
    load_model_metadata,
    predict_batch,
    predict_sms,
)

__all__ = [
    "DEFAULT_METRICS_PATH",
    "DEFAULT_PIPELINE_PATH",
    "load_model",
    "load_model_metadata",
    "predict_batch",
    "predict_sms",
]
