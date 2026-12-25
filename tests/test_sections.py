"""Shop sections: edited over WebSocket, remembered per item name and shop."""

import json

import pytest

from custom_components.intelligent_shopping_list.const import (
    DOMAIN,
    OPENROUTER_API_BASE,
)

from .test_ai import add_ai
from .test_lists import L, names, stored

SHOP = {"key": "Shop"}


@pytest.fixture
async def shop(hass, make_list):
    """The list "groceries" and a shop with the sections Veg and Dairy."""
    await make_list()
    ai = add_ai(hass, groups=["Shop|Veg, Dairy", "Other shop|Tools"])
    assert await hass.config_entries.async_setup(ai.entry_id)
    await hass.async_block_till_done()
    return ai


def placed(hass, key="groceries") -> dict:
    items = hass.data[DOMAIN]["managers"][key].snapshot()["items"]
    return {i["summary"]: i.get("sections") for i in items}


def places(hass) -> dict:
    """What the file remembers for the shop, without the revs."""
    found = stored(hass)["sections"]["Shop"]
    assert all(place["rev"] for place in found.values())
    return {n: {k: v for k, v in p.items() if k != "rev"} for n, p in found.items()}


def answers(openrouter, *groups) -> None:
    openrouter.clear_requests()
    items = [{"id": n, "group": g} for n, g in enumerate(groups)]
    openrouter.post(
        f"{OPENROUTER_API_BASE}/chat/completions",
        json={"choices": [{"message": {"content": json.dumps({"items": items})}}]},
    )


async def add(ws, *texts) -> list[str]:
    return [(await ws("add", summary=t, **L))["result"]["uid"] for t in texts]


async def test_a_place_is_remembered_by_name(hass, shop, ws) -> None:
    milk, bread = await add(ws, "2 l milk", "Bread")
    await ws("move", uid=bread, before_uid=milk, **SHOP, section="Dairy", **L)
    assert names(hass) == ["Bread", "2 l milk"]
    # Its own uid: the place in the order stays.
    await ws("move", uid=milk, before_uid=milk, **SHOP, section="Dairy", **L)
    assert names(hass) == ["Bread", "2 l milk"]
    assert placed(hass) == dict.fromkeys(["Bread", "2 l milk"], {"Shop": "Dairy"})
    # Bought and cleared, and back next week.
    await ws("remove", uid=milk, **L)
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    assert await hass.config_entries.async_reload(entry.entry_id)
    await add(ws, "Milk (cold)", "Eggs")
    assert placed(hass)["Milk (cold)"] == {"Shop": "Dairy"}
    assert placed(hass)["Eggs"] is None
    # Not on the items in the file, which stay as they were.
    assert not any("sections" in i for i in stored(hass)["items"])


async def test_moving_into_unknown_places(hass, shop, ws) -> None:
    (milk,) = await add(ws, "Milk")
    move = {"uid": milk, **L}
    assert (await ws("move", key="X", section="Dairy", **move))["error"]["code"] == "unknown_key"
    assert (await ws("move", **SHOP, section="X", **move))["error"]["code"] == "invalid_section"
    assert (await ws("move", key="Shop", section="Dairy", uid="x", **L))["error"]["code"] == "not_found"
    assert placed(hass) == {"Milk": None}


async def test_sections_are_edited_for_all_lists(hass, make_list, shop, ws, hass_ws_client) -> None:
    await make_list("stock", "Stock")
    (milk, carrot) = await add(ws, "Milk", "Carrot")
    await ws("move", uid=milk, **SHOP, section="Dairy", **L)
    await ws("move", uid=carrot, **SHOP, section="Veg", **L)
    uid = (await ws("add", summary="Milk", list_id="stock"))["result"]["uid"]
    await ws("move", uid=uid, **SHOP, section="Dairy", list_id="stock")

    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": f"{DOMAIN}/subscribe", **L})
    await client.receive_json()
    first = (await client.receive_json())["event"]
    assert first["sections"] == {"Shop": ["Veg", "Dairy"], "Other shop": ["Tools"]}

    new = [" Milk & cheese ", "Frozen", "frozen"]
    res = await ws("sections/update", **SHOP, sections=new, renamed={"Dairy": "Milk & cheese"})
    assert len(res["result"]["sections"]) == 2
    await hass.async_block_till_done()
    # Renamed: the items follow, on every list. Deleted: in none.
    assert placed(hass) == {"Milk": {"Shop": "Milk & cheese"}, "Carrot": None}
    assert placed(hass, "stock") == {"Milk": {"Shop": "Milk & cheese"}}
    assert shop.options["groups"][0].startswith("Shop|Milk & cheese, ")
    assert shop.options["groups"][1] == "Other shop|Tools"
    assert shop.options["model"] == "a/b"
    # Open cards are told.
    assert (await client.receive_json())["event"]["sections"]["Shop"][0] == "Milk & cheese"


@pytest.mark.parametrize(
    ("key", "sections", "code"),
    [("X", ["a"], "unknown_key"), ("Shop", [" "], "invalid_sections"), ("Shop", ["a, b"], "invalid_sections")],
)
async def test_sections_that_are_refused(hass, shop, ws, key, sections, code) -> None:
    before = dict(shop.options)
    assert (await ws("sections/update", key=key, sections=sections))["error"]["code"] == code
    assert dict(shop.options) == before


async def test_without_openrouter_there_are_no_sections(hass, make_list, ws) -> None:
    await make_list()
    assert hass.data[DOMAIN]["managers"]["groceries"].snapshot()["sections"] == {}
    assert (await ws("sections/update", **SHOP, sections=["a"]))["error"]["code"] == "unknown_key"


async def test_sections_go_with_the_openrouter_entry(hass, shop, hass_ws_client) -> None:
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": f"{DOMAIN}/subscribe", **L})
    await client.receive_json()
    assert (await client.receive_json())["event"]["sections"]
    assert await hass.config_entries.async_unload(shop.entry_id)
    assert (await client.receive_json())["event"]["sections"] == {}


async def test_ai_sort_remembers_and_leaves_what_was_placed_by_hand(hass, shop, ws, openrouter) -> None:
    milk, *_ = await add(ws, "Oat milk", "Carrot", "3 carrot", "Mystery")
    await ws("move", uid=milk, before_uid=milk, **SHOP, section="Veg", **L)
    answers(openrouter, "Dairy", None)
    res = await ws("ai_sort", **SHOP, **L)
    # One question per name, and none about the oat milk.
    asked = json.loads(openrouter.mock_calls[-1][2]["messages"][1]["content"])["items"]
    assert [i["name"] for i in asked] == ["Carrot", "Mystery"]
    assert res["result"] == {"sorted": 4, "matched": 3, "unmatched": 1}
    assert names(hass) == ["Oat milk", "Carrot", "3 carrot", "Mystery"]
    assert places(hass) == {
        "oat milk": {"section": "Veg", "manual": True},
        "carrot": {"section": "Dairy"},
    }
    # What AI chose, it may change; also if the order stays the same.
    answers(openrouter, "Veg", None)
    await ws("ai_sort", **SHOP, **L)
    assert places(hass)["carrot"] == {"section": "Veg"}
    # By hand in a section that is gone: it is asked about again.
    await ws("sections/update", **SHOP, sections=["Dairy"])
    answers(openrouter, "Dairy", None, None)
    await ws("ai_sort", **SHOP, **L)
    assert placed(hass)["Oat milk"] == {"Shop": "Dairy"}


async def test_put_in_no_section_by_hand(hass, shop, ws, openrouter) -> None:
    milk, carrot = await add(ws, "Milk", "Carrot")
    await ws("move", uid=milk, before_uid=milk, **SHOP, section=None, **L)
    answers(openrouter, "Veg")
    await ws("ai_sort", **SHOP, **L)
    assert placed(hass) == {"Carrot": {"Shop": "Veg"}, "Milk": None}
    assert names(hass) == ["Carrot", "Milk"]
