import re
import unicodedata

from app.core.errors import AppError

# Devanagari block included explicitly: Python's \w does not match vowel signs (matras), which would cut Hindi tags short.
_TAG_RE = re.compile(r"(?<![\w#&/])#([\w\u0900-\u097F]{2,50})")
_MENTION_RE = re.compile(r"(?<![\w@])@([A-Za-z0-9_]{3,30})")
_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u202a-\u202e\u2066-\u2069]")  # control chars and bidi overrides
MAX_TAGS = 10


def normalize_body(raw: str) -> str:
    s = unicodedata.normalize("NFC", raw).replace("\r\n", "\n").replace("\r", "\n")
    s = _CTRL_RE.sub("", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()


def normalize_tag(tag: str) -> str:
    return unicodedata.normalize("NFC", tag).casefold()


def extract_hashtags(body: str) -> list[tuple[str, str]]:
    """Returns [(normalised, display)] in order of first use, without duplicates."""
    seen: dict[str, str] = {}
    for m in _TAG_RE.finditer(body):
        raw = m.group(1)
        if raw.isdigit():
            continue
        seen.setdefault(normalize_tag(raw), unicodedata.normalize("NFC", raw))
    if len(seen) > MAX_TAGS:
        raise AppError("too_many_hashtags", f"Use at most {MAX_TAGS} hashtags", 422, {"body": "Too many hashtags"})
    return list(seen.items())


def extract_mentions(body: str) -> list[str]:
    return list(dict.fromkeys(m.group(1).lower() for m in _MENTION_RE.finditer(body)))[:10]


def detect_language(body: str) -> str:
    letters = [c for c in body if c.isalpha()]
    if not letters:
        return "en"
    deva = sum(1 for c in letters if "\u0900" <= c <= "\u097f")
    return "hi" if deva / len(letters) >= 0.3 else "en"
