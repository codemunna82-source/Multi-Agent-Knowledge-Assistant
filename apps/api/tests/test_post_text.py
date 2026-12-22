import pytest

from app.core.errors import AppError
from app.modules.posts import text as t


def test_hashtags_support_hindi_with_vowel_signs_and_dedupe_case_insensitively():
    tags = t.extract_hashtags("सड़क बनाओ #मरकच्चो #FixRoads #fixroads और #KodermaWaterIssue")
    assert [d for _, d in tags] == ["मरकच्चो", "FixRoads", "KodermaWaterIssue"]
    assert dict(tags)["fixroads"] == "FixRoads"


@pytest.mark.parametrize(
    "body", ["see http://x.com/page#section", "number #12345 only", "a&#38; entity", "price#tag", "# alone", "#a"]
)
def test_things_that_are_not_hashtags(body):
    assert t.extract_hashtags(body) == []


def test_too_many_hashtags_is_rejected():
    with pytest.raises(AppError) as e:
        t.extract_hashtags(" ".join(f"#tag{i}" for i in range(11)))
    assert e.value.code == "too_many_hashtags"


def test_mentions_ignore_emails_and_lowercase():
    assert t.extract_mentions("hi @Asha_K and me@example.com and @asha_k again @ab") == ["asha_k"]


def test_body_normalisation_strips_control_and_bidi_tricks():
    raw = "  Hello\x00 wor\u202eld\r\n\r\n\r\n\r\nbye  "
    assert t.normalize_body(raw) == "Hello world\n\nbye"
    assert t.normalize_body("e\u0301") == "\u00e9"  # NFC


def test_language_detection():
    assert t.detect_language("सड़क का काम महीनों से रुका है") == "hi"
    assert t.detect_language("The road work has stopped") == "en"
    assert t.detect_language("12345 !!!") == "en"
    assert t.detect_language("Road सड़क") in {"hi", "en"}
