"""Unit tests for the SMS Shield prediction handover module."""

import pytest

from src.nlp.preprocess import clean_text
from src.predict import load_model, predict_batch, predict_sms


def test_load_model_missing_path_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_model(tmp_path / "missing_pipeline.joblib")


def test_saved_model_loads_and_predicts_single_sms():
    model = load_model()

    ham_res = predict_sms("Hey, are we still meeting at the library at 4 pm?", model)
    assert ham_res["prediction"] == "ham"
    assert ham_res["label"] == "HAM"
    assert 0.0 <= ham_res["confidence"] <= 1.0
    assert ham_res["cleaned_text"] == clean_text(ham_res["original_text"])

    spam_res = predict_sms(
        "URGENT! You have won £1000 cash prize. Call 08712345678 or click http://claim.example now!",
        model,
    )
    assert spam_res["prediction"] == "spam"
    assert spam_res["label"] == "SPAM"
    assert 0.0 <= spam_res["confidence"] <= 1.0
    assert spam_res["probabilities"]["spam"] + spam_res["probabilities"]["ham"] == pytest.approx(1.0, abs=1e-4)


@pytest.mark.parametrize("bad_input", ["", "   ", None, 123, ["sms"]])
def test_predict_sms_rejects_invalid_input(bad_input):
    model = load_model()
    with pytest.raises(ValueError):
        predict_sms(bad_input, model)


def test_predict_batch_preserves_order_and_handles_empty_or_invalid():
    model = load_model()
    assert predict_batch([], model) == []

    messages = [
        "Hi mom, I will reach home by 7.",
        "",
        "FREE entry! Win £500 cash! Text WIN to 87121 now!",
        None,
    ]
    results = predict_batch(messages, model)
    assert len(results) == 4
    assert results[0]["prediction"] in {"ham", "spam"}
    assert results[1]["prediction"] == "invalid"
    assert results[2]["prediction"] in {"ham", "spam"}
    assert results[3]["prediction"] == "invalid"


def test_inference_does_not_retrain_vectorizer():
    model = load_model()
    features = model.named_steps["features"]
    word_before = len(features.named_transformers["word_tfidf"].vocabulary_)
    char_before = len(features.named_transformers["char_tfidf"].vocabulary_)
    predict_sms("CompletelyNovelTokenXYZ12345 hello friend", model)
    assert len(features.named_transformers["word_tfidf"].vocabulary_) == word_before
    assert len(features.named_transformers["char_tfidf"].vocabulary_) == char_before
