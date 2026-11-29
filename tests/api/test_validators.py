from src.api.validators import validate_text, find_text_column

def test_valid_text():
    assert validate_text("hello")[0] is True

def test_empty_text_rejected():
    assert validate_text("   ")[0] is False

def test_non_string_rejected():
    assert validate_text(123)[0] is False

def test_too_long_text_rejected():
    assert validate_text("x" * 1001)[0] is False

def test_find_text_column_case_insensitive():
    assert find_text_column(["Label", "Message"]) == "Message"
