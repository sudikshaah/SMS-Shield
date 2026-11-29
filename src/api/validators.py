MAX_TEXT_LENGTH = 1000
ALLOWED_TEXT_COLUMNS = ("message", "text", "sms", "original_text")

def validate_text(value):
    if not isinstance(value, str):
        return False, "The 'text' field must be a string."
    if not value.strip():
        return False, "The 'text' field cannot be empty."
    if len(value) > MAX_TEXT_LENGTH:
        return False, f"Text must not exceed {MAX_TEXT_LENGTH} characters."
    return True, None

def find_text_column(columns):
    normalized = {str(column).strip().lower(): column for column in columns}
    for candidate in ALLOWED_TEXT_COLUMNS:
        if candidate in normalized:
            return normalized[candidate]
    return None
