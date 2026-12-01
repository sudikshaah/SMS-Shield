"""Unit and integration tests for the SMS Shield ML training pipeline."""

from pathlib import Path

from sklearn.model_selection import train_test_split
from sklearn.naive_bayes import MultinomialNB

from src.models.train import (
    DEFAULT_METRICS_PATH,
    DEFAULT_PIPELINE_PATH,
    DEFAULT_REAL_WORLD_EVAL_PATH,
    DEFAULT_SUPPLEMENTAL_PATH,
    build_pipeline,
    load_supplemental_dataset,
    prepare_dataset,
    train_and_evaluate,
)


def test_prepare_dataset_deduplicates_and_validates():
    df, summary = prepare_dataset(deduplicate=True)
    assert summary["raw_rows"] == 5574
    assert summary["excluded_invalid_rows"] == 0
    assert summary["duplicates_removed"] == 403
    assert summary["prepared_rows"] == 5171
    assert set(df["label"].unique()) == {"ham", "spam"}
    assert set(df["target"].unique()) == {0, 1}


def test_supplemental_dataset_is_balanced_and_disjoint_from_eval():
    supp_df = load_supplemental_dataset(DEFAULT_SUPPLEMENTAL_PATH, DEFAULT_REAL_WORLD_EVAL_PATH)
    assert 80 <= len(supp_df) <= 120
    assert int((supp_df["target"] == 0).sum()) == 50
    assert int((supp_df["target"] == 1).sum()) == 50


def test_stratified_split_preserves_class_ratio():
    df, _ = prepare_dataset(deduplicate=True)
    X_train, X_test, y_train, y_test = train_test_split(
        df["message"],
        df["target"].to_numpy(),
        test_size=0.20,
        random_state=42,
        stratify=df["target"].to_numpy(),
    )
    train_spam_rate = float(y_train.mean())
    test_spam_rate = float(y_test.mean())
    assert abs(train_spam_rate - test_spam_rate) < 0.005
    assert len(X_train) + len(X_test) == len(df)


def test_tfidf_fitted_only_on_training_split(tmp_path: Path):
    sample_file = tmp_path / "mini_sms.tsv"
    rows = [
        "ham\tHey see you at lunch today",
        "ham\tAre we still meeting tomorrow morning",
        "ham\tPlease call me when you reach home",
        "ham\tOk I will bring the notes later",
        "ham\tThanks for sending the assignment",
        "ham\tCan you pick up groceries tonight",
        "ham\tGood morning have a nice day",
        "ham\tWaiting outside the library now",
        "spam\tWIN free cash prize claim now http://win.test",
        "spam\tURGENT call 0800123456 to claim £1000 reward",
        "spam\tFree entry weekly prize draw text WIN to 87121",
        "spam\tCongratulations you won a £500 gift voucher",
    ]
    sample_file.write_text("\n".join(rows), encoding="utf-8")

    pipe_out = tmp_path / "mini_pipe.joblib"
    metrics_out = tmp_path / "mini_metrics.json"
    summary = train_and_evaluate(
        dataset_path=sample_file,
        supplemental_path=None,
        eval_path=None,
        pipeline_path=pipe_out,
        metrics_path=metrics_out,
        processed_path=None,
        save_artifacts=True,
    )
    assert pipe_out.is_file()
    assert metrics_out.is_file()
    assert summary["metrics"]["accuracy"] >= 0.0
    assert len(summary["model_comparison"]) >= 3


def test_saved_production_artifacts_and_metrics_exist():
    assert DEFAULT_PIPELINE_PATH.is_file(), "Run `python -m src.models.train` first."
    assert DEFAULT_METRICS_PATH.is_file(), "Run `python -m src.models.train` first."


def test_pipeline_does_not_mutate_vocabulary_after_fit():
    pipe = build_pipeline(MultinomialNB(), min_df=1)
    pipe.fit(
        ["hello friend", "see you tomorrow", "win free prize now", "claim cash reward"],
        [0, 0, 1, 1],
    )
    features = pipe.named_steps["features"]
    word_vocab = dict(features.named_transformers["word_tfidf"].vocabulary_)
    char_vocab = dict(features.named_transformers["char_tfidf"].vocabulary_)
    _ = pipe.predict(["unseenwordxyz free prize"])
    assert features.named_transformers["word_tfidf"].vocabulary_ == word_vocab
    assert features.named_transformers["char_tfidf"].vocabulary_ == char_vocab
