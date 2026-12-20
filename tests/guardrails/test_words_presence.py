import sys
import types

import pytest

from evidently.guardrails import WordsPresence
from evidently.guardrails.core import GuardException


@pytest.mark.parametrize(
    "data,words,presence_mode,search_mode,lemmatize,expected",
    [
        ("Some words", ["some"], "includes", "all", False, "pass"),
        ("Some words", ["any"], "includes", "all", False, "fail"),
        ("Some words", ["some", "any"], "includes", "any", False, "pass"),
        ("Some words", ["another", "any"], "includes", "any", False, "fail"),
        ("Some words", ["some"], "excludes", "all", False, "fail"),
        ("Some words", ["any"], "excludes", "all", False, "pass"),
        ("Some words", ["some", "any"], "excludes", "any", False, "pass"),
        ("Some words", ["another", "any"], "excludes", "any", False, "pass"),
        ("Some words", ["word"], "includes", "all", True, "pass"),
        # Case-insensitive matching for mixed-case / uppercase configured words
        ("Some words", ["Some"], "includes", "all", False, "pass"),
        ("contains secret token", ["SECRET"], "excludes", "all", False, "fail"),
        # Non-space separators (newlines, tabs, hyphens, punctuation) must not merge tokens
        ("hello\nsecret", ["secret"], "excludes", "all", False, "fail"),
        ("hello\tsecret", ["secret"], "excludes", "all", False, "fail"),
        ("foo-secret", ["secret"], "excludes", "all", False, "fail"),
        ("foo,secret", ["secret"], "includes", "all", False, "pass"),
        # Missing/NaN data should raise GuardException for includes and pass for excludes
        (None, ["some"], "includes", "all", False, "fail"),
        (float("nan"), ["some"], "includes", "any", False, "fail"),
        (None, ["secret"], "excludes", "all", False, "pass"),
    ],
)
def test_words_presence_guards_passed(data, words, presence_mode, search_mode, lemmatize, expected):
    if expected == "pass":
        assert WordsPresence(words, presence_mode, search_mode, lemmatize).validate(data) is None
    if expected == "fail":
        with pytest.raises(GuardException):
            WordsPresence(words, presence_mode, search_mode, lemmatize).validate(data)


def test_words_presence_lemmatizes_configured_words(monkeypatch):
    class _StubLemmatizer:
        def lemmatize(self, word: str) -> str:
            return word[:-1] if word.endswith("s") and len(word) > 1 else word

    nltk_mod = types.ModuleType("nltk")
    stem_mod = types.ModuleType("nltk.stem")
    stem_mod.WordNetLemmatizer = _StubLemmatizer  # type: ignore[attr-defined]
    nltk_mod.stem = stem_mod  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "nltk", nltk_mod)
    monkeypatch.setitem(sys.modules, "nltk.stem", stem_mod)

    WordsPresence(["Words"], "includes", "all", lemmatize=True).validate("Some word")
    with pytest.raises(GuardException):
        WordsPresence(["Secrets"], "excludes", "all", lemmatize=True).validate("a secret")
