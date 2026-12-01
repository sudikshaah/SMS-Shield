"""Reproducible ML training pipeline for SMS Shield.

Workflow:
1. Load raw UCI SMS Spam Collection dataset and validate labels/nulls.
2. Deduplicate exact messages prior to splitting to prevent train/test leakage.
3. Preserve the original stratified 80/20 UCI split (random_state=42) so
   X_test remains an untouched UCI held-out benchmark.
4. Optionally append the strictly disjoint supplemental modern SMS dataset
   to X_train ONLY (never into UCI X_test or the 40-message evaluation set).
5. Compare candidate classifiers via 5-fold Stratified CV on X_train ONLY
   using Word + Character TF-IDF features (FeatureUnion).
6. Select the champion strictly by training cv_mean_f1 (tie-break cv_mean_precision).
7. Evaluate once on UCI X_test and (after freezing) once on the isolated
   40-message real-world benchmark, then persist via Joblib.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import pandas as pd
from sklearn.dummy import DummyClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score, make_scorer, precision_score, recall_score
from sklearn.model_selection import StratifiedKFold, cross_validate, train_test_split
from sklearn.naive_bayes import MultinomialNB
from sklearn.pipeline import FeatureUnion, Pipeline

from src.analytics.engine import DEFAULT_DATASET_PATH, load_raw_dataset
from src.models.evaluate import evaluate_binary_classifier
from src.nlp.preprocess import clean_text

ROOT_DIR = Path(__file__).resolve().parents[2]
DEFAULT_PIPELINE_PATH = ROOT_DIR / "models" / "spam_pipeline.joblib"
DEFAULT_METRICS_PATH = ROOT_DIR / "models" / "metrics_summary.json"
DEFAULT_PROCESSED_PATH = ROOT_DIR / "data" / "processed" / "sms_cleaned.csv"
DEFAULT_SUPPLEMENTAL_PATH = ROOT_DIR / "data" / "supplemental" / "modern_sms_supplement.csv"
DEFAULT_REAL_WORLD_EVAL_PATH = ROOT_DIR / "data" / "evaluation" / "real_world_sms_eval.csv"

TOKEN_PATTERN = r"(?u)<[a-z]+>|\b\w\w+\b"
RANDOM_STATE = 42
TEST_SIZE = 0.20


def prepare_dataset(
    dataset_path: str | Path = DEFAULT_DATASET_PATH,
    deduplicate: bool = True,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Load, validate, encode, and optionally deduplicate the UCI SMS dataset."""
    raw_df = load_raw_dataset(dataset_path)
    raw_count = int(len(raw_df))

    df = raw_df.dropna(subset=["label", "message"]).copy()
    df["label"] = df["label"].astype(str).str.strip().str.lower()
    df["message"] = df["message"].astype(str)
    valid_mask = df["label"].isin({"ham", "spam"}) & df["message"].str.strip().ne("")
    excluded_invalid = int((~valid_mask).sum())
    df = df.loc[valid_mask].copy()

    duplicates_removed = 0
    if deduplicate:
        before_dedup = len(df)
        df = df.drop_duplicates(subset=["label", "message"], keep="first").reset_index(drop=True)
        duplicates_removed = int(before_dedup - len(df))

    df["target"] = (df["label"] == "spam").astype(int)
    df["cleaned_message"] = df["message"].apply(clean_text)

    prep_summary = {
        "dataset_path": str(Path(dataset_path).name),
        "raw_rows": raw_count,
        "excluded_invalid_rows": excluded_invalid,
        "duplicates_removed": duplicates_removed,
        "prepared_rows": int(len(df)),
        "ham_count": int((df["target"] == 0).sum()),
        "spam_count": int((df["target"] == 1).sum()),
    }
    return df, prep_summary


def load_supplemental_dataset(
    supplemental_path: str | Path = DEFAULT_SUPPLEMENTAL_PATH,
    eval_path: str | Path = DEFAULT_REAL_WORLD_EVAL_PATH,
) -> pd.DataFrame:
    """Load supplemental modern SMS examples and verify zero overlap with eval set."""
    path = Path(supplemental_path)
    if not path.is_file():
        return pd.DataFrame(columns=["category", "label", "provenance", "message", "target"])

    supp_df = pd.read_csv(path, encoding="utf-8")
    supp_df = supp_df.dropna(subset=["label", "message"]).copy()
    supp_df["label"] = supp_df["label"].astype(str).str.strip().str.lower()
    supp_df["message"] = supp_df["message"].astype(str)
    supp_df = supp_df[supp_df["label"].isin({"ham", "spam"}) & supp_df["message"].str.strip().ne("")].copy()
    supp_df["target"] = (supp_df["label"] == "spam").astype(int)

    eval_fp = Path(eval_path)
    if eval_fp.is_file():
        eval_df = pd.read_csv(eval_fp, encoding="utf-8")
        eval_msgs = {m.strip().lower() for m in eval_df["message"].astype(str)}
        overlap = [m for m in supp_df["message"] if m.strip().lower() in eval_msgs]
        if overlap:
            raise ValueError(f"Data leakage detected between supplemental and eval sets: {overlap[:2]}")

    return supp_df.reset_index(drop=True)


def build_pipeline(classifier: Any, min_df: int = 2) -> Pipeline:
    """Create an end-to-end Pipeline: FeatureUnion(Word + Char TF-IDF) -> Classifier."""
    features = FeatureUnion(
        [
            (
                "word_tfidf",
                TfidfVectorizer(
                    preprocessor=clean_text,
                    token_pattern=TOKEN_PATTERN,
                    ngram_range=(1, 2),
                    min_df=min_df,
                    max_df=0.95,
                    max_features=5000,
                    sublinear_tf=True,
                ),
            ),
            (
                "char_tfidf",
                TfidfVectorizer(
                    preprocessor=clean_text,
                    analyzer="char_wb",
                    ngram_range=(3, 5),
                    min_df=max(2, min_df) if min_df >= 2 else 1,
                    max_df=0.95,
                    max_features=5000,
                    sublinear_tf=True,
                ),
            ),
        ]
    )
    return Pipeline(
        [
            ("features", features),
            ("classifier", classifier),
        ]
    )


def _evaluate_real_world_benchmark(
    pipeline: Pipeline,
    eval_path: str | Path = DEFAULT_REAL_WORLD_EVAL_PATH,
) -> dict[str, Any] | None:
    path = Path(eval_path)
    if not path.is_file():
        return None

    eval_df = pd.read_csv(path, encoding="utf-8")
    y_true = (eval_df["label"].astype(str).str.strip().str.lower() == "spam").astype(int).to_numpy()
    y_pred = pipeline.predict(eval_df["message"].astype(str).tolist())
    metrics = evaluate_binary_classifier(y_true, y_pred, model_name="Frozen Champion")

    eval_df = eval_df.copy()
    eval_df["correct"] = (y_true == y_pred)
    by_category: dict[str, dict[str, Any]] = {}
    for (cat, lbl), grp in eval_df.groupby(["category", "label"]):
        by_category[str(cat)] = {
            "expected_label": str(lbl),
            "correct": int(grp["correct"].sum()),
            "total": int(len(grp)),
            "accuracy": round(float(grp["correct"].mean()), 4),
        }

    return {
        "eval_dataset": str(path.name),
        "total_messages": int(len(eval_df)),
        "accuracy": metrics["accuracy"],
        "precision": metrics["precision"],
        "recall": metrics["recall"],
        "f1_score": metrics["f1_score"],
        "confusion_matrix": metrics["confusion_matrix"],
        "by_category": by_category,
    }


def train_and_evaluate(
    dataset_path: str | Path = DEFAULT_DATASET_PATH,
    supplemental_path: str | Path | None = DEFAULT_SUPPLEMENTAL_PATH,
    eval_path: str | Path | None = DEFAULT_REAL_WORLD_EVAL_PATH,
    pipeline_path: str | Path = DEFAULT_PIPELINE_PATH,
    metrics_path: str | Path = DEFAULT_METRICS_PATH,
    processed_path: str | Path | None = DEFAULT_PROCESSED_PATH,
    save_artifacts: bool = True,
) -> dict[str, Any]:
    """Train baseline classifiers, select strictly by training CV, and evaluate."""
    df, prep_summary = prepare_dataset(dataset_path=dataset_path, deduplicate=True)

    # Preserve the exact stratified UCI held-out split before adding any supplemental training data.
    X_uci_train, X_uci_test, y_uci_train, y_uci_test = train_test_split(
        df["message"],
        df["target"].to_numpy(),
        test_size=TEST_SIZE,
        random_state=RANDOM_STATE,
        stratify=df["target"].to_numpy(),
    )

    supp_summary = {"rows_added": 0, "ham_count": 0, "spam_count": 0}
    if supplemental_path is not None and Path(supplemental_path).is_file():
        supp_df = load_supplemental_dataset(
            supplemental_path=supplemental_path,
            eval_path=eval_path if eval_path is not None else DEFAULT_REAL_WORLD_EVAL_PATH,
        )
        X_train = pd.concat([X_uci_train, supp_df["message"]], ignore_index=True)
        y_train = pd.concat(
            [pd.Series(y_uci_train), supp_df["target"]], ignore_index=True
        ).to_numpy()
        supp_summary = {
            "dataset": str(Path(supplemental_path).name),
            "rows_added": int(len(supp_df)),
            "ham_count": int((supp_df["target"] == 0).sum()),
            "spam_count": int((supp_df["target"] == 1).sum()),
        }
    else:
        X_train = X_uci_train.reset_index(drop=True)
        y_train = y_uci_train

    candidates: dict[str, Any] = {
        "DummyClassifier (Most Frequent)": DummyClassifier(strategy="most_frequent"),
        "Multinomial Naive Bayes (alpha=0.5)": MultinomialNB(alpha=0.5),
        "Multinomial Naive Bayes (alpha=1.0)": MultinomialNB(alpha=1.0),
        "Logistic Regression (Unweighted, C=1.0)": LogisticRegression(
            C=1.0, max_iter=1000, random_state=RANDOM_STATE
        ),
        "Logistic Regression (Unweighted, C=2.0)": LogisticRegression(
            C=2.0, max_iter=1000, random_state=RANDOM_STATE
        ),
        "Logistic Regression (Balanced, C=1.0)": LogisticRegression(
            C=1.0, class_weight="balanced", max_iter=1000, random_state=RANDOM_STATE
        ),
    }

    min_class_count = int(pd.Series(y_train).value_counts().min())
    cv_splits = max(2, min(5, min_class_count))
    cv = StratifiedKFold(n_splits=cv_splits, shuffle=True, random_state=RANDOM_STATE)
    effective_min_df = 2 if len(X_train) >= 100 else 1

    scorers = {
        "accuracy": "accuracy",
        "precision": make_scorer(precision_score, pos_label=1, zero_division=0),
        "recall": make_scorer(recall_score, pos_label=1, zero_division=0),
        "f1": make_scorer(f1_score, pos_label=1, zero_division=0),
    }

    fitted_pipelines: dict[str, Pipeline] = {}
    comparison: list[dict[str, Any]] = []

    for name, clf in candidates.items():
        pipe = build_pipeline(clf, min_df=effective_min_df)

        # Cross-validate exclusively on X_train (zero access to UCI X_test or 40-msg eval).
        cv_scores = cross_validate(
            pipe,
            X_train,
            y_train,
            cv=cv,
            scoring=scorers,
            n_jobs=1,
        )

        # Fit once on full X_train and evaluate on untouched UCI X_test.
        pipe.fit(X_train, y_train)
        y_pred = pipe.predict(X_uci_test)
        test_metrics = evaluate_binary_classifier(y_uci_test, y_pred, model_name=name)
        test_metrics["cv_mean_accuracy"] = round(float(cv_scores["test_accuracy"].mean()), 4)
        test_metrics["cv_mean_precision"] = round(float(cv_scores["test_precision"].mean()), 4)
        test_metrics["cv_mean_recall"] = round(float(cv_scores["test_recall"].mean()), 4)
        test_metrics["cv_mean_f1"] = round(float(cv_scores["test_f1"].mean()), 4)

        fitted_pipelines[name] = pipe
        comparison.append(test_metrics)

    # Select champion strictly from training CV metrics (NEVER test-set metrics).
    real_models = [m for m in comparison if not m["model_name"].startswith("DummyClassifier")]
    champion_metrics = max(
        real_models, key=lambda m: (m["cv_mean_f1"], m["cv_mean_precision"])
    )
    champion_name = champion_metrics["model_name"]
    champion_pipeline = fitted_pipelines[champion_name]

    # Once frozen, evaluate once on the isolated 40-message real-world benchmark.
    real_world_eval = (
        _evaluate_real_world_benchmark(champion_pipeline, eval_path)
        if eval_path is not None
        else None
    )

    trained_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    features_step: FeatureUnion = champion_pipeline.named_steps["features"]
    word_vec: TfidfVectorizer = features_step.named_transformers["word_tfidf"]
    char_vec: TfidfVectorizer = features_step.named_transformers["char_tfidf"]

    metadata: dict[str, Any] = {
        "pipeline_version": "2.0.0",
        "trained_at": trained_at,
        "selected_model": champion_name,
        "selection_criterion": "Strict 5-fold Stratified CV on X_train (cv_mean_f1, tie-break cv_mean_precision)",
        "classifier_class": type(champion_pipeline.named_steps["classifier"]).__name__,
        "vectorizer": (
            f"FeatureUnion(word_tfidf(1,2, vocab={len(word_vec.vocabulary_)}) + "
            f"char_wb(3,5, vocab={len(char_vec.vocabulary_)}))"
        ),
        "dataset": (
            f"UCI SMS Spam ({prep_summary['prepared_rows']} unique / {prep_summary['raw_rows']} raw)"
            + (f" + {supp_summary['rows_added']} supplemental" if supp_summary["rows_added"] else "")
        ),
        "test_split": f"Train ({len(X_train)}) / UCI stratified test ({len(X_uci_test)})",
        "random_state": RANDOM_STATE,
        "data_preparation": prep_summary,
        "supplemental_data": supp_summary,
        "metrics": {
            "accuracy": champion_metrics["accuracy"],
            "precision": champion_metrics["precision"],
            "recall": champion_metrics["recall"],
            "f1_score": champion_metrics["f1_score"],
            "confusion_matrix": champion_metrics["confusion_matrix"],
        },
        "real_world_eval": real_world_eval,
        "model_comparison": [
            {
                "model_name": m["model_name"],
                "cv_mean_accuracy": m["cv_mean_accuracy"],
                "cv_mean_precision": m["cv_mean_precision"],
                "cv_mean_recall": m["cv_mean_recall"],
                "cv_mean_f1": m["cv_mean_f1"],
                "accuracy": m["accuracy"],
                "precision": m["precision"],
                "recall": m["recall"],
                "f1_score": m["f1_score"],
                "confusion_matrix": m["confusion_matrix"],
            }
            for m in comparison
        ],
    }

    if save_artifacts:
        p_path = Path(pipeline_path)
        p_path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(champion_pipeline, p_path)

        m_path = Path(metrics_path)
        m_path.parent.mkdir(parents=True, exist_ok=True)
        m_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")

        if processed_path is not None:
            proc_path = Path(processed_path)
            proc_path.parent.mkdir(parents=True, exist_ok=True)
            export_df = pd.DataFrame(
                {
                    "label": df["label"],
                    "label_encoded": df["target"],
                    "original_message": df["message"],
                    "cleaned_message": df["cleaned_message"],
                    "char_length": df["message"].str.len(),
                    "word_count": df["message"].str.split().str.len(),
                }
            )
            export_df.to_csv(proc_path, index=False, encoding="utf-8")

    return metadata


if __name__ == "__main__":
    summary = train_and_evaluate()
    print(json.dumps(summary, indent=2))
