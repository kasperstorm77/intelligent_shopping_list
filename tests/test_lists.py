"""Lists: the WebSocket API, undo, storage and the dashboard resource."""

import json
from pathlib import Path

from homeassistant.config_entries import ConfigEntryState

from custom_components.intelligent_shopping_list.const import (
    CARD_RESOURCE_URL,
    CARD_VERSION,
    DOMAIN,
)

L = {"list_id": "groceries"}


def stored(hass, key="groceries"):
    path = Path(hass.config.path(f".storage/{DOMAIN}.{key}.json"))
    return json.loads(path.read_text(encoding="utf-8"))


def names(hass):
    return [i["summary"] for i in stored(hass)["items"]]


async def test_items(hass, make_list, ws) -> None:
    await make_list()
    a = (await ws("add", summary=" Milk ", **L))["result"]
    b = (await ws("add", summary="Eggs", **L))["result"]
    assert names(hass) == ["Milk", "Eggs"]
    await ws("move", uid=b["uid"], before_uid=a["uid"], **L)
    assert names(hass) == ["Eggs", "Milk"]
    await ws("update", uid=a["uid"], status="completed", **L)
    assert (await ws("clear_completed", **L))["result"] == {"removed": 1}
    await ws("remove", uid=b["uid"], **L)
    assert names(hass) == []
    assert (await ws("add", summary="  ", **L))["error"]["code"] == "invalid_summary"
    assert (await ws("add", summary="x", list_id="nope"))["error"]["code"] == "not_found"


async def test_quick_add_counts_and_undo(hass, make_list, ws) -> None:
    await make_list()
    for _ in range(3):
        await ws("add_or_increment", summary="Milk", **L)
    assert names(hass) == ["3× Milk"]
    await ws("undo", **L)
    assert names(hass) == ["2× Milk"]
    await ws("undo", **L)
    await ws("undo", **L)
    assert names(hass) == []
    assert (await ws("undo", **L))["error"]["code"] == "nothing_to_undo"


async def test_recipe_skips_duplicates_and_undoes_as_one(hass, make_list, ws) -> None:
    await make_list()
    await ws("add", summary="Eggs", **L)
    res = await ws("add_many", summaries=["eggs", "Bacon", "Pasta"], label="Carbonara", **L)
    assert res["result"]["count"] == 2
    undone = (await ws("undo", **L))["result"]
    assert undone["undone"] == {"action": "recipe", "label": "Carbonara", "count": 2}
    assert names(hass) == ["Eggs"]


async def test_tiles_and_recipes(hass, make_list, ws) -> None:
    await make_list()
    tile = (await ws("quick_add/create", name="Milk", icon="mdi:cup", **L))["result"]
    await ws("quick_add/update", uid=tile["uid"], name="Oat milk", icon="", **L)
    assert stored(hass)["quick_add"] == [{"uid": tile["uid"], "name": "Oat milk"}]
    rec = (await ws("recipe/create", name="Soup", ingredients=["Leek", " "], **L))["result"]
    assert rec["ingredients"] == ["Leek"]
    await ws("recipe/remove", uid=rec["uid"], **L)
    await ws("quick_add/remove", uid=tile["uid"], **L)
    assert stored(hass) == {"items": [], "quick_add": [], "recipes": []}


async def test_undo_and_subscribers_survive_reload(hass, make_list, ws) -> None:
    entry = await make_list()
    await ws("add_or_increment", summary="Milk", **L)
    assert await hass.config_entries.async_reload(entry.entry_id)
    assert (await ws("undo", **L))["result"]["applied"] == 1


async def test_lists_are_independent(hass, make_list, ws) -> None:
    await make_list()
    await make_list("stock", "Stock")
    await ws("add", summary="Milk", **L)
    assert stored(hass, "stock")["items"] == []
    assert [(r["list_id"], r["count"]) for r in (await ws("lists"))["result"]] == [
        ("groceries", 1),
        ("stock", 0),
    ]


async def test_resource_follows_the_lists(hass, make_list) -> None:
    first = await make_list()
    second = await make_list("stock", "Stock")
    resources = hass.data["lovelace"].resources

    def urls():
        return [i["url"] for i in resources.async_items()]

    assert urls() == [f"{CARD_RESOURCE_URL}?v={CARD_VERSION}"]
    await hass.config_entries.async_remove(first.entry_id)
    assert len(urls()) == 1
    await hass.config_entries.async_remove(second.entry_id)
    assert urls() == []


async def test_unload(hass, make_list, ws) -> None:
    entry = await make_list()
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED
    assert (await ws("add", summary="x", **L))["error"]["code"] == "not_found"
