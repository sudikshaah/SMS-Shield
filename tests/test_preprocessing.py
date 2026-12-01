"""Unit tests for the SMS Shield NLP preprocessing module."""

import math

from src.nlp.preprocess import batch_clean, clean_text, preprocess, tokenize


def test_normal_text_lowercasing_and_stopwords():
    result = clean_text("Hey are we still meeting at the library at 4 pm?")
    assert "hey" in result
    assert "meeting" in result
    assert "library" in result
    assert "the" not in result.split()


def test_empty_and_whitespace_inputs():
    assert clean_text("") == ""
    assert clean_text("   \t\n  ") == ""
    assert tokenize("   ") == []


def test_null_and_non_string_inputs():
    assert clean_text(None) == ""
    assert clean_text(float("nan")) == ""
    assert clean_text(math.nan) == ""
    assert clean_text(12345) == ""
    assert clean_text(["hello"]) == ""
    assert clean_text({"text": "hello"}) == ""


def test_url_preserves_safe_domain_path_and_strips_query_params():
    text = "Recharge now https://i.airtel.in/upto300back_2?token=secret123&uid=999"
    result = clean_text(text)
    tokens = result.split()
    assert "<url>" in tokens
    assert "airtel" in tokens
    assert "upto" in tokens
    assert "secret123" not in result
    assert "uid" not in result

    promo_url = clean_text("Claim offer https://promo-deals.example/claim_reward?user=alice")
    assert "<url>" in promo_url.split()
    assert "promo" in promo_url.split()
    assert "claim" in promo_url.split()
    assert "alice" not in promo_url


def test_email_masking():
    result = clean_text("Contact support@promo-deals.org for help")
    assert "<email>" in result.split()


def test_otp_not_masked_as_phone_and_real_phones_masked():
    otp_text = "Your Zomato OTP is 482910. Valid for 10 minutes. Do not share."
    otp_cleaned = clean_text(otp_text)
    otp_tokens = otp_cleaned.split()
    assert "<phone>" not in otp_tokens
    assert "otp" in otp_tokens
    assert "<num>" in otp_tokens

    spam_phone_text = "URGENT! Call 08712345678 or +91-9988776655 or 18002586161 now!"
    phone_cleaned = clean_text(spam_phone_text)
    assert phone_cleaned.split().count("<phone>") == 3


def test_indian_and_global_currency_and_comma_numbers():
    text = "Debited by Rs. 1,450.00 and INR 25,000.00 or £1000 or Rs 5,00,000"
    cleaned = clean_text(text)
    tokens = cleaned.split()
    assert tokens.count("<curr>") == 4
    # Each formatted number becomes a single <num> token (not split at commas/decimals)
    assert tokens.count("<num>") == 4


def test_date_normalization():
    text = "Credited on 01/12/2026 and debited on 01-Dec-26"
    cleaned = clean_text(text)
    assert cleaned.split().count("<date>") == 2


def test_domain_context_words_and_negations_preserved():
    text = "No OTP verification cashback recharge transaction delivery not shared never expired"
    tokens = clean_text(text).split()
    for expected in [
        "no",
        "not",
        "never",
        "otp",
        "verification",
        "cashback",
        "recharge",
        "transaction",
        "delivery",
    ]:
        assert expected in tokens


def test_repeated_punctuation_and_emojis():
    text = "Win cash NOW!!! 🔥🔥🔥 Why wait???"
    result = clean_text(text)
    assert "win" in result.split()
    assert "cash" in result.split()
    assert "!" not in result
    assert "?" not in result
    assert "🔥" not in result


def test_html_entities_unescaped():
    text = "Sorry I'll call later &lt;#&gt; mins &amp; ok"
    result = clean_text(text)
    assert "lt" not in result.split()
    assert "gt" not in result.split()
    assert "amp" not in result.split()


def test_preprocess_alias_and_batch_clean_consistency():
    samples = ["Free prize http://x.co!", "I am not coming today"]
    assert [preprocess(s) for s in samples] == batch_clean(samples)
