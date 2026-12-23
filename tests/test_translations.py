"""Every text a user can see exists in every language."""

import json
import re
from pathlib import Path

import pytest

from custom_components.intelligent_shopping_list.const import LANGUAGES

ROOT = Path(__file__).parent.parent / "custom_components/intelligent_shopping_list"
CARD = (ROOT / "lovelace/intelligent-shopping-list.js").read_text(encoding="utf-8")
# Names, and words that are the same in both languages.
SAME = {
    "Intelligent Shopping List", "OpenRouter AI", "OpenRouter", "Model", "Dansk",
    "English", "Accent", "Indigo", "Cyan", "Lime", "Orange",
}  # fmt: skip


def flatten(data: dict, prefix: str = "") -> dict[str, str]:
    out = {}
    for key, value in data.items():
        if isinstance(value, dict):
            out |= flatten(value, f"{prefix}{key}.")
        else:
            out[prefix + key] = value
    return out


def backend_texts(lang: str) -> dict[str, str]:
    path = ROOT / f"translations/{lang}.json"
    return flatten(json.loads(path.read_text(encoding="utf-8")))


def card_texts(lang: str) -> dict[str, str]:
    block = re.search(rf"^  {lang}: {{\n(.*?)^  }},$", CARD, re.M | re.S)[1]
    pairs = re.findall(r'^    "?([\w-]+)"?: ("(?:[^"\\]|\\.)*"),$', block, re.M)
    lines = [x for x in block.splitlines() if x.strip() and "//" not in x[:7]]
    assert len(pairs) == len(lines), "a line the test can't read"
    assert len(pairs) == len(dict(pairs)), "a key is there twice"
    return {key: json.loads(text) for key, text in pairs}


@pytest.mark.parametrize("texts", [backend_texts, card_texts])
def test_languages_match(texts) -> None:
    english = texts("en")
    for lang in set(LANGUAGES) - {"auto", "en"}:
        other = texts(lang)
        assert other.keys() == english.keys()
        for key, text in english.items():
            assert set(re.findall(r"{\w+}", text)) == set(
                re.findall(r"{\w+}", other[key])
            ), key
            assert other[key] != text or text in SAME or not re.search(
                r"[a-z]{3}", re.sub(r"{\w+}", "", text)
            ), f"{key} is not translated"


def test_card_only_uses_texts_that_exist() -> None:
    code = CARD.split("\n};\n", 1)[1]
    known = card_texts("en")
    used = set(re.findall(r'(?:_t|_group)\(\s*"(\w+)"', code))
    fields = re.findall(r'_f(?:Text|Icon|Bool|Color|Select)\("(\w+)"', code)
    used |= {f"ed_{name}" for name in fields}
    used |= set(re.findall(r'(?:label|help): "(\w+)"', code))
    colors = re.search(r"COLOR_CHOICES = \[(.*?)\]", CARD, re.S)[1]
    used |= {f"color_{c}" for c in re.findall(r'"([\w-]+)"', colors)}
    assert len(used) > 100
    # The list field is labelled "List", not after its option name.
    assert used - known.keys() == {"ed_list_id"}


def test_ai_errors_have_a_text() -> None:
    source = (ROOT / "ai.py").read_text() + (ROOT / "__init__.py").read_text()
    codes = set(re.findall(r'AiSortError\(\s*"(\w+)"', source))
    assert len(codes) > 8
    assert {f"ai_err_{c}" for c in codes} <= card_texts("en").keys()
