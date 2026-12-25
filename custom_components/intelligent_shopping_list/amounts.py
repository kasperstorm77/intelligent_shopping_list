"""Split an item's text into its name, amount, unit and note.

The text itself (`summary`) stays as it was typed; the fields stand beside it:

    "2-3 dl cream (cold)" -> name "cream", amount 2, amount_max 3, unit "dl",
                             note "cold"

Fields that are unknown are left out. An amount without a `unit` counts
pieces. This is the only place that reads amounts: the card adds them up and
shows them from the fields.
"""

from __future__ import annotations

import math
import re
from typing import Any

FIELDS = ("name", "amount", "amount_max", "unit", "note")

# Unit -> its names in Danish and English. All are read, whatever the list's
# language. The card has the same units, with their sizes.
UNITS: dict[str, tuple[str, ...]] = {
    "g": ("g",),
    "kg": ("kg",),
    "ml": ("ml",),
    "cl": ("cl",),
    "dl": ("dl",),
    "l": ("l",),
    "tsp": ("tsk", "tsp"),
    "tbsp": ("spsk", "tbsp"),
    "clove": ("fed", "clove", "cloves"),
    "can": ("dåse", "dåser", "can", "cans"),
    "pack": ("pakke", "pakker", "pack", "packs"),
    "jar": ("glas", "jar", "jars"),
    "bottle": ("flaske", "flasker", "bottle", "bottles"),
    "bag": ("pose", "poser", "bag", "bags"),
    "tray": ("bakke", "bakker", "tray", "trays"),
    "bunch": ("bundt", "bundter", "bunch", "bunches"),
    "slice": ("skive", "skiver", "slice", "slices"),
    "handful": ("håndfuld", "håndfulde", "handful", "handfuls"),
    "sprig": ("kvist", "kviste", "sprig", "sprigs"),
    "leaf": ("blad", "blade", "leaf", "leaves"),
    "pinch": ("knivspids", "knivspidser", "pinch", "pinches"),
    "drop": ("dråbe", "dråber", "drop", "drops"),
    "stalk": ("stilk", "stilke", "stalk", "stalks"),
}
_UNIT_IDS = {name: unit for unit, names in UNITS.items() for name in names}
_FRACTIONS = {"¼": 1 / 4, "⅓": 1 / 3, "½": 1 / 2, "⅔": 2 / 3, "¾": 3 / 4}

_NUMBER = r"[0-9]+\s+[0-9]+/[0-9]+|[0-9]+/[0-9]+|[0-9]+(?:[.,][0-9]+)?[¼⅓½⅔¾]?|[¼⅓½⅔¾]"
_NUMBERS = rf"(?P<min>{_NUMBER})(?:\s*[-–]\s*(?P<max>{_NUMBER}))?"
_UNIT = rf"(?P<unit>{'|'.join(sorted(_UNIT_IDS, key=len, reverse=True))})\.?"

# "2× Milk" is also what repeated quick-adds make of "Milk".
_COUNT_FIRST = re.compile(r"^\s*([0-9]+)\s*[×x]\s+(.+)$", re.IGNORECASE)
_COUNT_LAST = re.compile(r"^(.+?)\s+[×x]\s*([0-9]+)$", re.IGNORECASE)
_NOTE = re.compile(r"^(?P<rest>\S.*?)\s*\((?P<note>[^()]+)\)$")
_READINGS = [
    re.compile(rf"^{_NUMBERS}\s*{_UNIT}\s+(?P<name>\S.*)$", re.IGNORECASE),
    # "potatoes min. 2 kg" is not two kilos of "potatoes min.": after a full
    # stop the amount is left alone. No word list, so it works in any language.
    re.compile(rf"^(?P<name>\S.*?)(?<![.+])\s+{_NUMBERS}\s*{_UNIT}$", re.IGNORECASE),
    # "3 + 100 g onions" is two amounts, which one item can't hold.
    re.compile(rf"^{_NUMBERS}(?:\s*[×x])?\s+(?P<name>[^\s+].*)$", re.IGNORECASE),
]
_ONE_AMOUNT = re.sub(r"\?P<\w+>", "?:", rf"{_NUMBERS}(?:\s*(?:{_UNIT}|[×x])(?=\s))?")
_SEVERAL = re.compile(
    rf"^(?P<amounts>{_ONE_AMOUNT}(?:\s+\+\s+{_ONE_AMOUNT})+)\s+(?P<name>[^\s+].*)$",
    re.IGNORECASE,
)


def split_count(summary: str) -> tuple[int, str]:
    """Split `'2× Mælk'` → `(2, 'Mælk')`. Returns `(1, summary)` if no prefix."""
    if m := _COUNT_FIRST.match(summary or ""):
        return int(m[1]), m[2].strip()
    return 1, (summary or "").strip()


def _number(text: str) -> float | None:
    """Read "1,5", "1/2", "1 1/2" or "2½"; None if it is ambiguous."""
    if re.search(r"[.,][0-9]{3}$", text):
        return None  # "1.000": one or a thousand?
    text = text.replace(",", ".")
    if text[-1] in _FRACTIONS:
        return float(text[:-1] or 0) + _FRACTIONS[text[-1]]
    total = 0.0
    for part in text.split():
        top, _, bottom = part.partition("/")
        if bottom and not int(bottom):
            return None
        total += float(top) / float(bottom or 1)
    return total if math.isfinite(total) else None


def _plain(value: float) -> int | float:
    return int(value) if value == int(value) else value


def split_item(summary: str) -> dict[str, Any]:
    """The fields of an item's text; `name` is always there."""
    whole = (summary or "").strip()
    rest, note = whole, None
    if m := _NOTE.match(rest):
        rest, note = m["rest"], m["note"].strip()
    times, rest = split_count(rest)
    counted = rest != (m["rest"] if m else whole)
    if not counted and (m := _COUNT_LAST.match(rest)):
        times, rest, counted = int(m[2]), m[1].rstrip(","), True

    fields: dict[str, Any] = {"name": rest}
    if counted:
        fields["amount"] = times
    for reading in _READINGS:
        if not (m := reading.match(rest)):
            continue
        name = m["name"].strip().rstrip(",")  # "milk, 5 dl"
        unit = m.groupdict().get("unit")
        # "2 bags" alone names nothing to buy.
        if not unit and name.lower().rstrip(".") in _UNIT_IDS:
            break
        low = _number(m["min"])
        high = _number(m["max"]) if m["max"] else low
        if low is None or high is None or low > high:
            break
        fields = {"name": name, "amount": _plain(low * times)}
        if high != low:
            fields["amount_max"] = _plain(high * times)
        if unit:
            fields["unit"] = _UNIT_IDS[unit.lower()]
        break
    if note:
        fields["note"] = note
    return fields


def split_total(text: str) -> list[str]:
    """`'2,4 l + 1× milk'` -> `['2,4 l milk', '1× milk']`; else the text itself."""
    text = (text or "").strip()
    if not (m := _SEVERAL.match(text)):
        return [text]
    return [f"{amount} {m['name']}" for amount in re.split(r"\s+\+\s+", m["amounts"])]


def set_summary(item: dict[str, Any], summary: str) -> dict[str, Any]:
    """Give `item` this text and the fields that belong to it."""
    for key in FIELDS:
        item.pop(key, None)
    item["summary"] = summary
    item.update(split_item(summary))
    return item
