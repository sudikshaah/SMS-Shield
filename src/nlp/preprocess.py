"""Reusable SMS text cleaning and preprocessing pipeline.

This module provides deterministic, beginner-readable preprocessing shared
identically across dataset analytics, model training, and live inference.
It uses Python's standard library and Scikit-learn's built-in English
stopword list (with negations explicitly preserved) so no runtime NLTK data
downloads are required.
"""

from __future__ import annotations

import html
import re
from typing import Iterable

from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS

# Negation terms alter sentence polarity ("not free" vs "free") and must be
# kept even when common English stopwords are filtered.
NEGATION_WORDS: frozenset[str] = frozenset(
    {
        "no",
        "not",
        "nor",
        "neither",
        "never",
        "none",
        "nobody",
        "nothing",
        "nowhere",
        "cannot",
        "without",
    }
)

STOP_WORDS: frozenset[str] = frozenset(ENGLISH_STOP_WORDS) - NEGATION_WORDS

# Boilerplate URL components excluded when extracting safe domain/path words.
_URL_NOISE_PARTS: frozenset[str] = frozenset(
    {
        "http",
        "https",
        "www",
        "com",
        "org",
        "net",
        "in",
        "co",
        "uk",
        "io",
        "html",
        "htm",
        "php",
        "asp",
        "aspx",
    }
)

# Precompiled regex patterns ordered from most specific to most general.
_URL_RE = re.compile(r"(?:https?://\S+|www\.\S+)", re.IGNORECASE)
_EMAIL_RE = re.compile(r"\b[\w.\-+]+@[\w\-]+\.[\w.\-]+\b", re.IGNORECASE)
_DATE_RE = re.compile(
    r"\b(?:\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\d{4}[/-]\d{1,2}[/-]\d{1,2}|"
    r"\d{1,2}[\-\s](?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)"
    r"[a-z]*[\-\s]?\d{2,4})\b",
    re.IGNORECASE,
)
_CURRENCY_RE = re.compile(r"(?:[£$€₹]|(?<!\w)(?:rs\.?|inr)(?!\w))", re.IGNORECASE)
# Match realistic phone numbers (+country, 0-prefixed/1800, hyphen/space groups,
# or 10-digit mobile numbers) WITHOUT absorbing 5-6 digit OTPs or folio IDs.
_PHONE_RE = re.compile(
    r"(?<!\w)(?:\+\d[\d\-\s()]{7,}\d|\b0\d{2,4}[\-\s]\d{3,4}[\-\s]?\d{3,4}\b|"
    r"\b0\d{9,10}\b|\b1800\d{6,7}\b|\b[6-9]\d{9}\b)"
)
# Match Indian/international comma-grouped numbers (e.g., 5,00,000 or 1,450.00)
# and decimals as a single numeric token.
_NUMBER_RE = re.compile(r"\b\d{1,3}(?:,\d{2,3})+(?:\.\d+)?\b|\b\d+(?:\.\d+)?\b")
_NEGATION_CONTRACTION_RE = re.compile(
    r"\b(can|wo|sha|do|does|did|is|are|was|were|have|has|had|"
    r"should|would|could|must|need)n['’]t\b"
)
# Keep semantic placeholder tokens (<url>, <email>, <date>, <curr>, <phone>, <num>)
# and alphanumeric word characters; strip all other punctuation/emojis.
_PLACEHOLDER_GROUP = r"url|email|date|curr|phone|num"
_NON_TOKEN_RE = re.compile(rf"(?!<(?:{_PLACEHOLDER_GROUP})>)[^\w\s<>]|_")
_ANGLE_NOISE_RE = re.compile(rf"(<(?:{_PLACEHOLDER_GROUP})>)|[<>]")
_WHITESPACE_RE = re.compile(r"\s+")

_CONTRACTION_ROOT_MAP = {
    "can": "can",
    "wo": "will",
    "sha": "shall",
}


def _expand_negation_contraction(match: re.Match[str]) -> str:
    stem = match.group(1)
    expanded_stem = _CONTRACTION_ROOT_MAP.get(stem, stem)
    return f"{expanded_stem} not"


def _normalize_url(match: re.Match[str]) -> str:
    """Replace URL with <url> plus safe domain/path words (stripping query params)."""
    raw = match.group(0).rstrip(".,;:!?)")
    # Remove scheme and query/fragment parameters so sensitive tokens are never kept.
    without_scheme = re.sub(r"^(?:https?://)?(?:www\.)?", "", raw, flags=re.IGNORECASE)
    core = without_scheme.split("?", 1)[0].split("#", 1)[0]

    words: list[str] = []
    for part in re.findall(r"[a-z]{2,}", core):
        if part not in _URL_NOISE_PARTS and part not in words:
            words.append(part)

    suffix = " ".join(words[:6])
    return f" <url> {suffix} " if suffix else " <url> "


def clean_text(text: object, remove_stopwords: bool = True) -> str:
    """Clean and normalize a single raw SMS message.

    Steps:
        1. Guard against None, NaN, and unexpected non-string inputs.
        2. Unescape HTML entities (e.g., ``&amp;``, ``&lt;#&gt;``).
        3. Convert to lowercase and expand negation contractions (``don't`` -> ``do not``).
        4. Mask URLs (``<url>`` + safe domain/path words, query params stripped) and emails (``<email>``).
        5. Normalize dates (``<date>``), currency symbols/``Rs.``/``INR`` (``<curr>``),
           phone numbers (``<phone>``), and comma-grouped/standalone numbers (``<num>``),
           keeping 5-6 digit OTPs distinct from ``<phone>``.
        6. Remove residual punctuation, emojis, and extra whitespace.
        7. Optionally remove English stopwords while preserving negations and domain words
           (e.g., ``otp``, ``verification``, ``cashback``, ``recharge``, ``delivery``).

    Args:
        text: Raw SMS input (expected ``str``; non-strings safely yield ``""``).
        remove_stopwords: Whether to strip non-negation English stopwords.

    Returns:
        Normalized, space-separated cleaned text string.
    """
    if not isinstance(text, str):
        return ""

    cleaned = html.unescape(text).strip().lower()
    if not cleaned:
        return ""

    cleaned = _URL_RE.sub(_normalize_url, cleaned)
    cleaned = _EMAIL_RE.sub(" <email> ", cleaned)
    cleaned = _DATE_RE.sub(" <date> ", cleaned)
    cleaned = _CURRENCY_RE.sub(" <curr> ", cleaned)
    cleaned = _PHONE_RE.sub(" <phone> ", cleaned)
    cleaned = _NUMBER_RE.sub(" <num> ", cleaned)
    cleaned = _NEGATION_CONTRACTION_RE.sub(_expand_negation_contraction, cleaned)

    # Remove apostrophes inside remaining contractions (e.g. "i'm" -> "im")
    cleaned = re.sub(r"['’]", "", cleaned)
    cleaned = _NON_TOKEN_RE.sub(" ", cleaned)
    cleaned = _ANGLE_NOISE_RE.sub(lambda m: m.group(1) or " ", cleaned)
    cleaned = _WHITESPACE_RE.sub(" ", cleaned).strip()

    if not cleaned:
        return ""

    tokens = cleaned.split()
    if remove_stopwords:
        tokens = [tok for tok in tokens if tok not in STOP_WORDS]

    return " ".join(tokens)


def preprocess(text: object) -> str:
    """Default preprocessing entry point used by model training and inference."""
    return clean_text(text, remove_stopwords=True)


def tokenize(text: object, remove_stopwords: bool = True) -> list[str]:
    """Clean an SMS message and return its list of normalized tokens."""
    cleaned = clean_text(text, remove_stopwords=remove_stopwords)
    return cleaned.split() if cleaned else []


def batch_clean(texts: Iterable[object], remove_stopwords: bool = True) -> list[str]:
    """Apply ``clean_text`` consistently across an iterable of SMS messages."""
    return [clean_text(item, remove_stopwords=remove_stopwords) for item in texts]
