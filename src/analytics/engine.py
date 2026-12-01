"""Data analytics engine for SMS Shield.

Strictly separates:
1. Training dataset analytics (computed from ``data/raw/SMSSpamCollection``).
2. Runtime prediction statistics (computed solely from actual user predictions).
Model evaluation metrics live separately in ``models/metrics_summary.json``.
"""

from __future__ import annotations

import csv
from collections import Counter
from functools import lru_cache
from pathlib import Path
from threading import Lock
from typing import Any

import pandas as pd

from src.nlp.preprocess import clean_text

ROOT_DIR = Path(__file__).resolve().parents[2]
DEFAULT_DATASET_PATH = ROOT_DIR / "data" / "raw" / "SMSSpamCollection"

_STATS_LOCK = Lock()
_RUNTIME_PREDICTION_STATS: dict[str, int] = {
    "total_predicted": 0,
    "ham_predicted": 0,
    "spam_predicted": 0,
}

# Semantic placeholder tokens are kept for classification features, but excluded
# from the human-facing "frequent words" chart so real vocabulary is displayed.
_PLACEHOLDER_TOKENS = frozenset({"<url>", "<email>", "<curr>", "<phone>", "<num>"})


def load_raw_dataset(dataset_path: str | Path = DEFAULT_DATASET_PATH) -> pd.DataFrame:
    """Load the tab-separated UCI SMS Spam Collection without quote mangling.

    Passing ``quoting=csv.QUOTE_NONE`` is essential because two messages in the
    raw UCI file contain unmatched double-quote characters; default CSV quoting
    merges lines and drops 2 rows (5572 instead of 5574).
    """
    path = Path(dataset_path)
    if not path.is_file():
        raise FileNotFoundError(f"Dataset file not found: {path}")

    df = pd.read_csv(
        path,
        sep="\t",
        header=None,
        names=["label", "message"],
        encoding="utf-8",
        quoting=csv.QUOTE_NONE,
    )
    df["label"] = df["label"].astype(str).str.strip().str.lower()
    return df


def _top_terms(messages: pd.Series, limit: int = 12) -> list[dict[str, Any]]:
    counter: Counter[str] = Counter()
    for msg in messages:
        tokens = [
            tok for tok in clean_text(msg).split() if tok not in _PLACEHOLDER_TOKENS
        ]
        counter.update(tokens)
    return [{"term": term, "count": int(count)} for term, count in counter.most_common(limit)]


def _length_bins(char_lengths: pd.Series) -> dict[str, list[Any]]:
    bins = [0, 40, 80, 120, 160, 10000]
    labels = ["0-40", "41-80", "81-120", "121-160", "161+"]
    bucketed = pd.cut(char_lengths, bins=bins, labels=labels, include_lowest=True)
    counts = bucketed.value_counts().reindex(labels, fill_value=0)
    return {
        "labels": labels,
        "values": [int(v) for v in counts.tolist()],
    }


@lru_cache(maxsize=2)
def get_dataset_statistics(dataset_path: str | Path = DEFAULT_DATASET_PATH) -> dict[str, Any]:
    """Compute exploratory statistics from the training dataset on disk."""
    df = load_raw_dataset(dataset_path)

    total_messages = int(len(df))
    label_counts = df["label"].value_counts().to_dict()
    ham_count = int(label_counts.get("ham", 0))
    spam_count = int(label_counts.get("spam", 0))
    spam_percentage = round((spam_count / total_messages) * 100, 2) if total_messages else 0.0

    char_lengths = df["message"].fillna("").astype(str).str.len()
    word_counts = df["message"].fillna("").astype(str).str.split().str.len()

    ham_mask = df["label"] == "ham"
    spam_mask = df["label"] == "spam"

    duplicate_rows = int(df.duplicated().sum())
    missing_values = {k: int(v) for k, v in df.isnull().sum().to_dict().items()}

    return {
        "source": "UCI SMS Spam Collection (data/raw/SMSSpamCollection)",
        "dataset_name": "UCI SMS Spam Collection",
        "total_messages": total_messages,
        "ham_count": ham_count,
        "spam_count": spam_count,
        "spam_percentage": spam_percentage,
        "duplicate_rows": duplicate_rows,
        "unique_messages": int(df["message"].nunique()),
        "missing_values": missing_values,
        "avg_ham_length": round(float(char_lengths[ham_mask].mean()), 2) if ham_mask.any() else 0.0,
        "avg_spam_length": round(float(char_lengths[spam_mask].mean()), 2) if spam_mask.any() else 0.0,
        "avg_ham_words": round(float(word_counts[ham_mask].mean()), 2) if ham_mask.any() else 0.0,
        "avg_spam_words": round(float(word_counts[spam_mask].mean()), 2) if spam_mask.any() else 0.0,
        # Frontend Chart.js structures
        "class_distribution": {
            "labels": ["Ham", "Spam"],
            "values": [ham_count, spam_count],
        },
        "frequent_terms": _top_terms(df["message"], limit=12),
        "frequent_spam_terms": _top_terms(df.loc[spam_mask, "message"], limit=10),
        "frequent_ham_terms": _top_terms(df.loc[ham_mask, "message"], limit=10),
        "message_lengths": _length_bins(char_lengths),
    }


def record_predictions(labels: list[str]) -> None:
    """Update in-memory runtime prediction counters from actual user inference."""
    with _STATS_LOCK:
        for lbl in labels:
            normalized = str(lbl).strip().lower()
            if normalized == "spam":
                _RUNTIME_PREDICTION_STATS["spam_predicted"] += 1
                _RUNTIME_PREDICTION_STATS["total_predicted"] += 1
            elif normalized == "ham":
                _RUNTIME_PREDICTION_STATS["ham_predicted"] += 1
                _RUNTIME_PREDICTION_STATS["total_predicted"] += 1


def get_prediction_summary() -> dict[str, Any]:
    """Return runtime user prediction statistics (separate from dataset analytics)."""
    with _STATS_LOCK:
        total = _RUNTIME_PREDICTION_STATS["total_predicted"]
        ham = _RUNTIME_PREDICTION_STATS["ham_predicted"]
        spam = _RUNTIME_PREDICTION_STATS["spam_predicted"]
    return {
        "total_predicted": total,
        "ham_predicted": ham,
        "spam_predicted": spam,
        "spam_percentage": round((spam / total) * 100, 2) if total else 0.0,
    }


def compute_bulk_prediction_summary(results: list[dict[str, Any]]) -> dict[str, Any]:
    """Summarize a single bulk CSV classification run."""
    total = len(results)
    spam_count = sum(1 for r in results if str(r.get("prediction", "")).lower() == "spam")
    ham_count = sum(1 for r in results if str(r.get("prediction", "")).lower() == "ham")
    invalid_count = total - spam_count - ham_count
    valid_count = spam_count + ham_count
    return {
        "total_rows": total,
        "valid_processed": valid_count,
        "invalid_rows": invalid_count,
        "ham_count": ham_count,
        "spam_count": spam_count,
        "spam_percentage": round((spam_count / valid_count) * 100, 2) if valid_count else 0.0,
    }
