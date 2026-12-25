"""Splitting an item's text, and how the list card adds up and shows it."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from custom_components.intelligent_shopping_list.amounts import UNITS, split_item, split_total

CARD = (
    Path(__file__).parent.parent
    / "custom_components/intelligent_shopping_list/lovelace/intelligent-shopping-list.js"
).read_text(encoding="utf-8")
NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="Node.js is not installed")


@pytest.mark.parametrize(
    ("text", "fields"),
    [
        ("2 dl fløde (kold)", {"name": "fløde", "amount": 2, "unit": "dl", "note": "kold"}),
        ("2-3 dl fløde", {"name": "fløde", "amount": 2, "amount_max": 3, "unit": "dl"}),
        ("12 dl sødmælk", {"name": "sødmælk", "amount": 12, "unit": "dl"}),
        ("10DL. mælk", {"name": "mælk", "amount": 10, "unit": "dl"}),
        ("mælk 10 dl", {"name": "mælk", "amount": 10, "unit": "dl"}),
        ("mælk, 5 dl", {"name": "mælk", "amount": 5, "unit": "dl"}),
        ("kartofler min 2 kg", {"name": "kartofler min", "amount": 2, "unit": "kg"}),
        ("bacon ×2", {"name": "bacon", "amount": 2}),
        ("2 dåser tomat 400 g", {"name": "tomat 400 g", "amount": 2, "unit": "can"}),
        ("4 poser nødder", {"name": "nødder", "amount": 4, "unit": "bag"}),
        ("2 cans beans", {"name": "beans", "amount": 2, "unit": "can"}),
        ("1,5 l mælk", {"name": "mælk", "amount": 1.5, "unit": "l"}),
        ("1.5 l mælk", {"name": "mælk", "amount": 1.5, "unit": "l"}),
        ("1/2 L limesaft", {"name": "limesaft", "amount": 0.5, "unit": "l"}),
        ("1 1/2 dl olie", {"name": "olie", "amount": 1.5, "unit": "dl"}),
        ("2½ dl olie", {"name": "olie", "amount": 2.5, "unit": "dl"}),
        ("3–4× æg", {"name": "æg", "amount": 3, "amount_max": 4}),
        ("½ agurk", {"name": "agurk", "amount": 0.5}),
        ("6 æg", {"name": "æg", "amount": 6}),
        ("2× Mælk", {"name": "Mælk", "amount": 2}),
        ("2 x ost", {"name": "ost", "amount": 2}),
        ("Bacon x 2", {"name": "Bacon", "amount": 2}),
        ("tomat x 80 (lager)", {"name": "tomat", "amount": 80, "note": "lager"}),
        ("2× 5 dl fløde", {"name": "fløde", "amount": 10, "unit": "dl"}),
    ],
)
def test_split(text, fields) -> None:
    assert split_item(text) == fields


@pytest.mark.parametrize(
    "text",
    [
        "Mælk", "salt + peber", "3 + 100 g løg", "2 poser", "5 dl", "7-up",
        "70% chokolade", "1.000 g mel", "10/0 dl mælk", "3-2 dl mælk",
        "ærter 500g+", "vitamin B 12", "WD 40", "mel type 00", "kartofler min. 2 kg", "ca. 2 kg", "(kold)", "",
    ],
)  # fmt: skip
def test_not_split(text) -> None:
    assert split_item(text) == {"name": text}


ROWS = [
    # One item: the larger unit from 1000 g or ml on, never a smaller one.
    (["10 dl mælk"], ["mælk: 1 l"]),
    (["1500 g mel"], ["mel: 1,5 kg"]),
    (["100 cl vand"], ["vand: 1 l"]),
    (["12340 g mel"], ["mel: 12,3 kg"]),
    (["8-12 dl mælk"], ["mælk: 0,8–1,2 l"]),
    (["9 dl mælk"], ["mælk: 9 dl"]),
    (["10 ml rom"], ["rom: 10 ml"]),
    (["0,5 l mælk"], ["mælk: 0,5 l"]),
    (["20 spsk olie"], ["olie: 20 spsk"]),
    (["1½ dl olie"], ["olie: 1½ dl"]),
    (["½ agurk"], ["agurk: ½"]),
    (["1 pose nødder"], ["nødder: 1 pose"]),
    (["Mælk"], ["Mælk: "]),
    # Added up.
    (["5 dl mælk", "1 l mælk"], ["mælk: 1,5 l"]),
    (["800 g mel", "0,5 kg mel"], ["mel: 1,3 kg"]),
    (["600 g mel", "600 g mel"], ["mel: 1,2 kg"]),
    (["2 spsk olie", "1 dl olie"], ["olie: 1,3 dl"]),
    (["1 tsk salt", "1 tsp salt"], ["salt: 2 tsk"]),
    (["2-3 æg", "1 æg"], ["æg: 3–4×"]),
    (["2 løg", "100 g løg"], ["løg: 100 g + 2×"]),
    (["1/3 dl olie"] * 3, ["olie: 1 dl"]),
    (["10 ml rom", "2 cl rom"], ["rom: 30 ml"]),
    (["4 poser nødder", "1 pose nødder"], ["nødder: 5 poser"]),
    (["2× 5 dl fløde", "5 dl fløde"], ["fløde: 1,5 l"]),
    # Without an amount an item counts as one, like a quick-add tile.
    (["12 dl sødmælk", "12 dl sødmælk", "Sødmælk"], ["sødmælk: 2,4 l + 1×"]),
    (["Mælk", "2× mælk"], ["Mælk: 3×"]),
    # The first one's place; other names stay on their own.
    (["Mælk", "Brød", "Mælk"], ["Mælk: 2×", "Brød: "]),
    (["Mælk", "Skummetmælk"], ["Mælk: ", "Skummetmælk: "]),
]


def card(expression: str):
    """Evaluate `expression` next to the card's amount functions."""
    block = re.search(r"^/\* --- Amounts.*?(?=^const sortItems)", CARD, re.M | re.S)[0]
    script = f"{block}\nconsole.log(JSON.stringify({expression}));"
    out = subprocess.run(
        [NODE, "-"], input=script, capture_output=True, text=True, check=True
    )
    return json.loads(out.stdout)


def items(texts: list[str], status: str = "needs_action") -> list[dict]:
    return [
        {"uid": f"{status}{n}", "summary": t, "status": status, **split_item(t)}
        for n, t in enumerate(texts)
    ]


@needs_node
def test_rows() -> None:
    lists = json.dumps([items(texts) for texts, _ in ROWS])
    shown = card(f"{lists}.map((l) => groupItems('da', l).map((r) => `${{r.name}}: ${{r.amount}}`))")
    assert shown == [rows for _, rows in ROWS]


@needs_node
def test_rows_in_english_with_notes_and_completed_items() -> None:
    mixed = items(["1,5 l milk (cold)", "1 l milk (fresh)"]) + items(["Milk"] * 2, "completed")
    rows = card(f"groupItems('en', {json.dumps(mixed)})")
    assert [(r["amount"], r["note"]) for r in rows] == [("2.5 l", "cold, fresh"), ("", ""), ("", "")]


@needs_node
def test_card_and_backend_have_the_same_units() -> None:
    known = card("Object.entries(UNITS).map(([id, u]) => [id, [...(u.da || [id]), ...(u.en || [])]])")
    assert {unit: set(names) for unit, names in known} == {k: set(v) for k, v in UNITS.items()}


@pytest.mark.parametrize(
    ("text", "parts"),
    [
        ("2,4 l + 1× sødmælk", ["2,4 l sødmælk", "1× sødmælk"]),
        ("100 g + 3–4× løg (røde)", ["100 g løg (røde)", "3–4× løg (røde)"]),
        ("3 + 100 g løg", ["3 løg", "100 g løg"]),
        ("2 l mælk", ["2 l mælk"]),
        ("salt + peber", ["salt + peber"]),
        ("2 dl salt + peber", ["2 dl salt + peber"]),
    ],
)
def test_split_total(text, parts) -> None:
    assert split_total(text) == parts


@needs_node
def test_a_total_reads_back_as_the_same_total() -> None:
    for texts, _ in ROWS:
        before = card(f"groupItems('da', {json.dumps(items(texts))})")
        for row in before:
            again = items(split_total(row["text"]))
            after = card(f"groupItems('da', {json.dumps(again)})")
            assert [(r["name"], r["amount"]) for r in after] == [(row["name"], row["amount"])]


@needs_node
def test_a_tile_says_what_one_is() -> None:
    tiles = [{"item": split_item(t)} for t in ("1 l Sødmælk", "1 pakke Ris", "Agurk", "2-3 dl Vand")]

    def amounts(*texts: str) -> list[str]:
        rows = f"groupItems('da', {json.dumps(items(list(texts)))}, tileUnits({json.dumps(tiles)}))"
        return card(f"{rows}.map((r) => r.text)")

    assert amounts("12 dl sødmælk", "12 dl sødmælk", "Sødmælk") == ["3,4 l sødmælk"]
    assert amounts("12 dl sødmælk", "2× 1 l Sødmælk") == ["3,2 l sødmælk"]
    assert amounts("sødmælk") == ["1 l sødmælk"]
    assert amounts("3× Ris", "3 dl ris") == ["3 pakker + 3 dl Ris"]
    assert amounts("Agurk", "Vand", "2 vand") == ["Agurk", "3× Vand"]


@needs_node
def test_items_checked_off_together_stay_one_row() -> None:
    done = items(["5 dl mælk", "Mælk", "Mælk", "Mælk"], "completed")
    for item in done[:2]:
        item["batch"] = "b"
    rows = card(f"groupItems('da', {json.dumps(done)})")
    assert [(len(r["items"]), r["amount"]) for r in rows] == [(2, "5 dl + 1×"), (1, ""), (1, "")]
