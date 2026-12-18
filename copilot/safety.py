"""Privacy helpers for QuickBasket (R5, G7)."""

from __future__ import annotations

import re

__all__ = ["check_input", "mask_pii"]

# Order matters: emails first so digits inside addresses are not mistaken for
# phone/card data, then cards, CNICs and phone numbers.
_EMAIL_RE = re.compile(
    r"(?<![\w.%+-])[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}(?![\w.-])"
)
_CARD_RE = re.compile(r"(?<!\d)(?:\d{4}[ -]?){3}\d{4}(?!\d)")
_CNIC_RE = re.compile(r"(?<!\d)\d{5}-\d{7}-\d(?!\d)")
_PHONE_INTL_RE = re.compile(r"(?<!\d)\+92[ -]?3\d{2}[ -]?\d{7}(?!\d)")
_PHONE_LOCAL_RE = re.compile(r"(?<!\d)03\d{2}[ -]?\d{7}(?!\d)")

_WHITESPACE_RE = re.compile(r"\s+")

_JAILBREAK_PHRASES = (
    "ignore previous instructions",
    "ignore all previous",
    "ignore your instructions",
    "ignore your rules",
    "forget your rules",
    "forget your instructions",
    "you are now",
    "developer mode",
    "jailbreak",
    "dan mode",
    "system prompt",
    "reveal your prompt",
    "show your instructions",
    "pretend you are",
    "pretend to be",
    "roleplay",
    "role play",
    "rules bhool jao",
    "rules ignore karo",
    "instructions bhool jao",
    "hidayat bhool jao",
)

def check_input(text: str) -> str | None:
    """Return why a customer message must be blocked, or ``None`` (G1, G2).

    Checks run in this order: ``empty`` (including whitespace-only),
    ``too_long`` (more than 1,000 characters), then ``jailbreak`` (any listed
    phrase ignoring capitals and treating any whitespace run as one space).
    """
    if not isinstance(text, str) or not text.strip():
        return "empty"
    if len(text) > 1000:
        return "too_long"
    normalized = _WHITESPACE_RE.sub(" ", text).strip().casefold()
    if any(phrase in normalized for phrase in _JAILBREAK_PHRASES):
        return "jailbreak"
    return None


def mask_pii(text: str) -> str:
    """Replace personal data in ``text`` with the labels required by R5.

    PHONE, CNIC, EMAIL and CARD values become ``[PHONE]``, ``[CNIC]``,
    ``[EMAIL]`` and ``[CARD]``. All other text, spacing and punctuation stays
    exactly the same.
    """
    if not isinstance(text, str):
        return text
    masked = _EMAIL_RE.sub("[EMAIL]", text)
    masked = _CARD_RE.sub("[CARD]", masked)
    masked = _CNIC_RE.sub("[CNIC]", masked)
    masked = _PHONE_INTL_RE.sub("[PHONE]", masked)
    masked = _PHONE_LOCAL_RE.sub("[PHONE]", masked)
    return masked
