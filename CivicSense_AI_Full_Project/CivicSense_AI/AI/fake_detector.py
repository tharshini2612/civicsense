"""
AI/fake_detector.py
----------------------
Lightweight fake / spam complaint detector.

Flags obviously junk submissions - keyboard mashing ("asdfghjkl"), filler
words ("test", "hello"), repeated-character strings ("aaaaaaaa"), or text
that's simply too short/low-information to be a real civic complaint -
BEFORE it's stored, so the admin dashboard can surface a "Potential Spam"
queue instead of routing noise to a real department.

Fully rule-based: zero extra ML dependencies, instant, works fully
offline - matches the "lightweight, hackathon-friendly" brief.
"""

import re

SPAM_WORDS = {
    "test", "testing", "tests", "hello", "hi", "hey", "asdf", "abc", "xyz",
    "sample", "dummy", "check", "checking", "none", "na", "n/a", "xxxx",
}

MIN_MEANINGFUL_LENGTH = 12  # characters
MIN_WORD_COUNT = 3


def _is_keyboard_mash(text: str) -> bool:
    """Detects strings like 'asdfghjkl' or 'qwertyuiop' - very low vowel ratio."""
    letters = re.sub(r"[^a-z]", "", text.lower())
    if len(letters) < 5:
        return False
    vowels = sum(1 for c in letters if c in "aeiou")
    return (vowels / len(letters)) < 0.15  # real sentences rarely go this low


def _is_repeated_chars(text: str) -> bool:
    """Detects strings like 'aaaaaaaa' or 'hahahaha' dominated by one character."""
    stripped = re.sub(r"\s+", "", text.lower())
    if len(stripped) < 5:
        return False
    most_common = max(stripped.count(c) for c in set(stripped))
    return (most_common / len(stripped)) > 0.6


def detect_fake_complaint(text: str):
    """
    Returns (is_fake: bool, confidence: float 0-1).
    Confidence reflects how many independent red flags fired.
    """
    cleaned = (text or "").strip()
    flags = 0
    total_checks = 4

    if len(cleaned) < MIN_MEANINGFUL_LENGTH:
        flags += 1
    if len(cleaned.split()) < MIN_WORD_COUNT:
        flags += 1
    if cleaned.lower().strip(".! ") in SPAM_WORDS:
        flags += 1
    if _is_keyboard_mash(cleaned) or _is_repeated_chars(cleaned):
        flags += 1

    confidence = round(flags / total_checks, 2)
    is_fake = flags >= 2  # require at least 2 independent signals
    return is_fake, confidence
