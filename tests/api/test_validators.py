"""Unit tests for API input and CSV column validators."""

from src.api.validators import extract_single_message, find_text_column, validate_text


def test_valid_text():
    assert validate_text("hello")[0] is True


def test_empty_text_rejected():
    assert validate_text("   ")[0] is False


def test_non_string_rejected():
    assert validate_text(123)[0] is False


def test_too_long_text_rejected():
    assert validate_text("x" * 1001)[0] is False


def test_extract_single_message_prefers_message_and_supports_text():
    assert extract_single_message({"message": "hi"}) == "hi"
    assert extract_single_message({"text": "legacy"}) == "legacy"


def test_find_text_column_case_insensitive_and_explicit():
    assert find_text_column(["Label", "Message"]) == "Message"
    assert find_text_column(["id", "body"], requested_column="BODY") == "body"
    assert find_text_column(["id", "body"], requested_column="missing") is None
