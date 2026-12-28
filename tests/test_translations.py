"""Tests for the translation files."""

import json
import re
from pathlib import Path

PATH = Path(__file__).parents[1] / "custom_components/hoerspielbox/translations"


def _flatten(data: dict, prefix: str = "") -> dict[str, str]:
    result = {}
    for key, value in data.items():
        if isinstance(value, dict):
            result |= _flatten(value, f"{prefix}{key}.")
        else:
            result[prefix + key] = value
    return result


def test_languages_match() -> None:
    """German and English have the same keys and placeholders."""
    german, english = (
        _flatten(json.loads((PATH / f"{language}.json").read_text("utf-8")))
        for language in ("de", "en")
    )
    assert german.keys() == english.keys()
    for key, text in german.items():
        assert set(re.findall(r"{\w+}", text)) == set(
            re.findall(r"{\w+}", english[key])
        ), key
