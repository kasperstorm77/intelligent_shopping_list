"""Shop sections: edited over WebSocket, and the order AI sort makes of them."""

import json
from pathlib import Path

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


def answers(openrouter, *groups) -> None:
    openrouter.clear_requests()
    items = [{"id": n, "group": g} for n, g in enumerate(groups)]
    openrouter.post(
        f"{OPENROUTER_API_BASE}/chat/completions",
        json={"choices": [{"message": {"content": json.dumps({"items": items})}}]},
    )


def snapshot(hass, key="groceries") -> dict:
    return hass.data[DOMAIN]["managers"][key].snapshot()


async def add(ws, *texts) -> list[str]:
    return [(await ws("add", summary=t, **L))["result"]["uid"] for t in texts]


async def test_an_item_has_no_section(hass, shop, ws, openrouter) -> None:
    """AI sort only leaves an order, which can then be changed by hand."""
    milk, carrot = await add(ws, "Milk", "Carrot")
    before = {i["uid"]: i for i in snapshot(hass)["items"]}
    answers(openrouter, "Dairy", "Veg")
    await ws("ai_sort", **SHOP, **L)
    assert names(hass) == ["Carrot", "Milk"]
    assert {i["uid"]: i for i in snapshot(hass)["items"]} == before
    assert "sections" not in stored(hass)
    await ws("move", uid=milk, before_uid=carrot, **L)
    assert names(hass) == ["Milk", "Carrot"]
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    assert await hass.config_entries.async_reload(entry.entry_id)
    assert names(hass) == ["Milk", "Carrot"]


@pytest.mark.parametrize("data", [SHOP, {"section": "Dairy"}, {**SHOP, "section": None}])
async def test_move_takes_no_section(hass, shop, ws, data) -> None:
    milk, _ = await add(ws, "Milk", "Carrot")
    assert (await ws("move", uid=milk, **data, **L))["error"]["code"] == "invalid_format"
    assert names(hass) == ["Milk", "Carrot"]


async def test_sections_are_edited_for_all_lists(hass, make_list, shop, ws, hass_ws_client) -> None:
    await make_list("stock", "Stock")
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": f"{DOMAIN}/subscribe", **L})
    await client.receive_json()
    first = (await client.receive_json())["event"]
    assert first["sections"] == {"Shop": ["Veg", "Dairy"], "Other shop": ["Tools"]}

    new = [" Milk & cheese ", "Frozen", "frozen"]
    res = await ws("sections/update", **SHOP, sections=new, renamed={"Dairy": "Milk & cheese"})
    assert len(res["result"]["sections"]) == 2
    await hass.async_block_till_done()
    for key in ("groceries", "stock"):
        assert snapshot(hass, key)["sections"]["Shop"] == ["Milk & cheese", "Frozen"]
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


async def test_ai_sort_asks_about_a_name_once(hass, shop, ws, openrouter) -> None:
    await add(ws, "Oat milk", "Mystery", "Carrot", "3 carrot")
    answers(openrouter, "Dairy", None, "Veg")
    res = await ws("ai_sort", **SHOP, **L)
    asked = json.loads(openrouter.mock_calls[-1][2]["messages"][1]["content"])["items"]
    assert [i["name"] for i in asked] == ["Oat milk", "Mystery", "Carrot"]
    assert res["result"] == {"sorted": 4, "matched": 3, "unmatched": 1}
    assert names(hass) == ["Carrot", "3 carrot", "Oat milk", "Mystery"]
    # Sorted again from scratch, also what was moved by hand.
    uid = snapshot(hass)["items"][3]["uid"]
    await ws("move", uid=uid, before_uid=snapshot(hass)["items"][0]["uid"], **L)
    answers(openrouter, None, "Veg", "Dairy")
    await ws("ai_sort", **SHOP, **L)
    assert names(hass) == ["Carrot", "3 carrot", "Oat milk", "Mystery"]


async def test_a_file_that_still_has_places(hass, shop, ws) -> None:
    """The unreleased 3.9.0 kept them; the rest of the file is as it was."""
    await add(ws, "Milk", "Carrot")
    before = stored(hass)
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    assert await hass.config_entries.async_unload(entry.entry_id)
    file = Path(hass.config.path(".storage", "intelligent_shopping_list.groceries.json"))
    places = {"Shop": {"milk": {"section": "Dairy", "manual": True, "rev": 5}}}
    file.write_text(json.dumps({**before, "sections": places}))
    assert await hass.config_entries.async_setup(entry.entry_id)
    await add(ws, "Bread")
    after = stored(hass)
    assert "sections" not in after
    assert after["items"][:2] == before["items"]
