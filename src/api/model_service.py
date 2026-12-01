"""Loads M2 preprocessing/vectorizer and M3's trained classifier.

Expected files:
  src/nlp/preprocess.py       (M2)
  models/vectorizer.pkl       (M2)
  models/spam_model.joblib    (M3; filename can be overridden by env var)

No training happens here. The loaded estimator is read-only during requests.
"""
import os
from pathlib import Path
import joblib

ROOT = Path(__file__).resolve().parents[2]
VECTORIZER_PATH = Path(os.getenv("SMS_VECTORIZER_PATH", ROOT / "models" / "vectorizer.pkl"))
MODEL_PATH = Path(os.getenv("SMS_MODEL_PATH", ROOT / "models" / "spam_model.joblib"))

_vectorizer = None
_model = None
_preprocess = None
_load_error = None

def load_artifacts():
    global _vectorizer, _model, _preprocess, _load_error
    try:
        from src.nlp.preprocess import preprocess
        if not VECTORIZER_PATH.is_file():
            raise FileNotFoundError(f"Vectorizer not found: {VECTORIZER_PATH}")
        if not MODEL_PATH.is_file():
            raise FileNotFoundError(f"Trained model not found: {MODEL_PATH}")
        vectorizer = joblib.load(VECTORIZER_PATH)
        model = joblib.load(MODEL_PATH)
        if not callable(getattr(vectorizer, "transform", None)):
            raise TypeError("Loaded vectorizer does not provide transform().")
        if not callable(getattr(model, "predict", None)):
            raise TypeError("Loaded model does not provide predict().")
        _vectorizer, _model, _preprocess = vectorizer, model, preprocess
        _load_error = None
    except Exception as exc:
        _vectorizer = _model = _preprocess = None
        _load_error = str(exc)
        raise

def model_ready():
    return _model is not None and _vectorizer is not None and _preprocess is not None

def model_status():
    return {
        "model_loaded": model_ready(),
        "model_name": type(_model).__name__ if _model is not None else None,
        "error": _load_error,
    }

def predict_text(original_text):
    if not model_ready():
        raise RuntimeError(_load_error or "Model artifacts are not loaded.")
    cleaned = _preprocess(original_text)
    features = _vectorizer.transform([cleaned])
    prediction = int(_model.predict(features)[0])
    if prediction not in (0, 1):
        raise ValueError(f"Unexpected model class: {prediction!r}; expected 0 or 1.")
    label = "SPAM" if prediction == 1 else "HAM"

    probabilities = None
    confidence = None
    if callable(getattr(_model, "predict_proba", None)):
        raw = _model.predict_proba(features)[0]
        classes = list(getattr(_model, "classes_", []))
        probabilities = {}
        for class_value, probability in zip(classes, raw):
            key = "spam" if int(class_value) == 1 else "ham" if int(class_value) == 0 else str(class_value)
            probabilities[key] = round(float(probability), 6)
        confidence = round(float(max(raw)), 6)
    return {
        "original_text": original_text,
        "cleaned_text": cleaned,
        "label": label,
        "confidence": confidence,
        "probabilities": probabilities,
    }
