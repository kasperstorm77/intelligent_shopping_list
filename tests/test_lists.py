"""Lists: the WebSocket API, undo, storage and the dashboard resource."""

import json
import re
from datetime import timedelta
from pathlib import Path

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.data_entry_flow import InvalidData
from homeassistant.helpers import issue_registry as ir
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import async_fire_time_changed

from custom_components import intelligent_shopping_list as integration
from custom_components.intelligent_shopping_list.const import (
    CARD_FILENAME,
    CARD_RESOURCE_URL,
    CARD_VERSION,
    COLOR_CHOICES,
    DOMAIN,
    ISSUE_CARD_COPY,
)

L = {"list_id": "groceries"}


def stored(hass, key="groceries"):
    path = Path(hass.config.path(f".storage/{DOMAIN}.{key}.json"))
    return json.loads(path.read_text(encoding="utf-8"))


def without_revs(items: list[dict]) -> list[dict]:
    return [{k: v for k, v in i.items() if k != "rev"} for i in items]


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


async def test_move_several_as_one(hass, make_list, ws) -> None:
    await make_list()
    a, b, c, d = [
        (await ws("add", summary=n, **L))["result"]["uid"] for n in "abcd"
    ]
    await ws("move", uid=[c, a], before_uid=None, **L)
    assert names(hass) == ["b", "d", "a", "c"]
    await ws("move", uid=[a, d], before_uid=b, **L)
    assert names(hass) == ["d", "a", "b", "c"]
    assert (await ws("move", uid=[], **L))["error"]["code"] == "not_found"
    assert (await ws("move", uid=[a, "x"], before_uid=a, **L))["success"]
    assert names(hass) == ["d", "a", "b", "c"]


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


async def test_fields_follow_the_text(hass, make_list, ws) -> None:
    await make_list()
    item = (await ws("add", summary="5 dl milk (cold)", **L))["result"]
    fields = {"name": "milk", "amount": 5, "unit": "dl", "note": "cold"}
    assert without_revs([item])[0] == {"uid": item["uid"], "summary": "5 dl milk (cold)", "status": "needs_action", **fields}
    assert stored(hass)["items"] == [item]
    await ws("update", uid=item["uid"], summary="Milk", **L)
    renamed = {"uid": item["uid"], "summary": "Milk", "status": "needs_action", "name": "Milk"}
    assert without_revs(stored(hass)["items"]) == [renamed]
    await ws("undo", **L)
    assert without_revs(stored(hass)["items"]) == without_revs([item])


async def test_older_lists_get_the_fields(hass, make_list, ws) -> None:
    path = Path(hass.config.path(f".storage/{DOMAIN}.groceries.json"))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('{"items": [{"uid": "a", "summary": "2× Milk", "status": "needs_action"}]}')
    await make_list()
    await ws("add", summary="Eggs", **L)
    assert without_revs(stored(hass)["items"])[0] == {
        "uid": "a", "summary": "2× Milk", "status": "needs_action", "name": "Milk", "amount": 2,
    }  # fmt: skip


async def test_recipe_amounts_are_not_duplicates(hass, make_list, ws) -> None:
    await make_list()
    for _ in range(2):
        await ws("add_many", summaries=["5 dl milk", "Salt"], label="Pancakes", **L)
    assert names(hass) == ["5 dl milk", "Salt", "5 dl milk"]
    await ws("undo", **L)  # takes off what the second one added
    assert names(hass) == ["5 dl milk", "Salt"]
    await ws("add", summary="1 tsp pepper", **L)
    assert (await ws("add_many", summaries=["Pepper"], **L))["result"]["count"] == 0


async def test_replace_gives_a_row_a_new_total(hass, make_list, ws) -> None:
    await make_list()
    texts = ["12 dl milk", "Bread", "12 dl milk", "Milk", "Eggs"]
    uids = [(await ws("add", summary=t, **L))["result"]["uid"] for t in texts]
    before = without_revs(stored(hass)["items"])
    row = {"uids": [uids[0], uids[2], uids[3]], "label": "2.4 l + 1× milk", **L}
    assert (await ws("replace", summary="3 l + 2× milk", **row))["result"] == {"count": 2}
    assert names(hass) == ["3 l milk", "2× milk", "Bread", "Eggs"]
    assert stored(hass)["items"][0]["uid"] == uids[0]
    undone = (await ws("undo", **L))["result"]["undone"]
    assert undone == {"action": "rename", "name": "2.4 l + 1× milk", "new_name": "3 l + 2× milk"}
    assert without_revs(stored(hass)["items"]) == before
    assert (await ws("replace", summary="1 l milk", **row))["result"] == {"count": 1}
    assert names(hass) == ["1 l milk", "Bread", "Eggs"]
    assert (await ws("replace", summary=" ", **row))["error"]["code"] == "invalid_summary"
    gone = {**row, "uids": ["gone"]}
    assert (await ws("replace", summary="x", **gone))["error"]["code"] == "not_found"


async def test_update_many_is_one_undo_step(hass, make_list, ws) -> None:
    await make_list()
    uids = [(await ws("add", summary=s, **L))["result"]["uid"] for s in ("5 dl milk", "Milk")]
    await ws("add", summary="Eggs", **L)
    many = {"uids": [*uids, "gone"], "status": "completed", "label": "5 dl + 1× milk", **L}
    assert (await ws("update_many", **many))["result"] == {"count": 2}
    assert [i["status"] for i in stored(hass)["items"]] == ["completed"] * 2 + ["needs_action"]
    batches = [i.get("batch") for i in stored(hass)["items"]]
    assert batches[0] and batches == [batches[0], batches[0], None]
    assert (await ws("update_many", **many))["result"] == {"count": 0}  # no undo step
    undone = (await ws("undo", **L))["result"]
    assert undone == {"undone": {"action": "complete", "name": "5 dl + 1× milk"}, "applied": 2}
    assert {i["status"] for i in stored(hass)["items"]} == {"needs_action"}
    assert not any("batch" in i for i in stored(hass)["items"])
    # Bringing them back, and undoing that, keeps them together.
    await ws("update_many", **many)
    before = without_revs(stored(hass)["items"])
    await ws("update_many", **{**many, "status": "needs_action"})
    assert not any("batch" in i for i in stored(hass)["items"])
    await ws("undo", **L)
    assert without_revs(stored(hass)["items"]) == before


async def test_tiles_and_recipes(hass, make_list, ws) -> None:
    await make_list()
    tile = (await ws("quick_add/create", name="Milk", icon="mdi:cup", **L))["result"]
    await ws("quick_add/update", uid=tile["uid"], name="Oat milk", icon="", **L)
    assert stored(hass)["quick_add"] == [{"uid": tile["uid"], "name": "Oat milk"}]
    rec = (await ws("recipe/create", name="Soup", ingredients=["Leek", " "], **L))["result"]
    assert rec["ingredients"] == ["Leek"]
    await ws("recipe/remove", uid=rec["uid"], **L)
    await ws("quick_add/remove", uid=tile["uid"], **L)
    left = stored(hass)
    assert (left["items"], left["quick_add"], left["recipes"]) == ([], [], [])


@pytest.mark.parametrize(
    ("command", "key"), [("quick_add", "quick_add"), ("recipe", "recipes")]
)
async def test_tiles_can_be_moved(hass, make_list, ws, command, key) -> None:
    entry = await make_list()
    a, b, c = [
        (await ws(f"{command}/create", name=n, **L))["result"]["uid"] for n in "abc"
    ]

    def order() -> list[str]:
        return [t["uid"] for t in stored(hass)[key]]

    await ws(f"{command}/move", uid=c, before_uid=a, **L)
    assert order() == [c, a, b]
    await ws(f"{command}/move", uid=c, before_uid=None, **L)
    assert order() == [a, b, c]
    assert (await ws(f"{command}/move", uid=a, before_uid=a, **L))["success"]
    assert (await ws(f"{command}/move", uid="x", **L))["error"]["code"] == "not_found"
    await ws(f"{command}/move", uid=a, before_uid=c, **L)
    assert await hass.config_entries.async_reload(entry.entry_id)
    assert order() == [b, a, c]
    # Like moving an item, it is not an undo step.
    assert (await ws("undo", **L))["error"]["code"] == "nothing_to_undo"


async def test_tiles_and_ingredients_come_split(hass, make_list, hass_ws_client, ws) -> None:
    await make_list()
    await ws("quick_add/create", name="1 l Milk", **L)
    await ws("recipe/create", name="Pancakes", ingredients=["5 dl milk", "Salt"], **L)
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": f"{DOMAIN}/subscribe", **L})
    messages = [await client.receive_json() for _ in range(2)]
    snap = next(m["event"] for m in messages if m["type"] == "event")
    assert snap["quick_add"][0]["name"] == "1 l Milk"
    assert snap["quick_add"][0]["item"] == {"name": "Milk", "amount": 1, "unit": "l"}
    assert snap["recipes"][0]["ingredients"] == ["5 dl milk", "Salt"]
    assert snap["recipes"][0]["items"] == [
        {"summary": "5 dl milk", "name": "milk", "amount": 5, "unit": "dl"},
        {"summary": "Salt", "name": "Salt"},
    ]
    # Only the text is stored.
    assert stored(hass)["quick_add"][0].keys() == {"uid", "name"}
    assert stored(hass)["recipes"][0].keys() == {"uid", "name", "ingredients"}


async def test_split_reads_a_line_without_saving(hass, make_list, ws) -> None:
    await make_list()
    result = (await ws("split", text="100 g + 2 onions", **L))["result"]
    assert [i["summary"] for i in result["items"]] == ["100 g onions", "2 onions"]
    assert names(hass) == []


@pytest.fixture
def at_noon(freezer):
    """Start at noon in the tests' time zone, so the first night is tomorrow's.

    Listed before the other fixtures: the login must be from the same time.
    """
    freezer.move_to("2026-12-25 20:00:00+00:00")
    return freezer


async def nights(hass, freezer, count: int) -> None:
    """Pass `count` nights at 4 o'clock."""
    for _ in range(count):
        now = dt_util.now()
        night = now.replace(hour=4, minute=0, second=0, microsecond=0)
        if night <= now:
            night += timedelta(days=1)
        freezer.move_to(night)
        async_fire_time_changed(hass, night)
        await hass.async_block_till_done(wait_background_tasks=True)


async def add_completed(ws, *texts: str) -> None:
    for text in texts:
        uid = (await ws("add", summary=text, **L))["result"]["uid"]
        await ws("update", uid=uid, status="completed", **L)


async def test_completed_items_go_every_five_days_by_default(at_noon, hass, make_list, ws, freezer) -> None:
    entry = await make_list()
    await add_completed(ws, "Milk", "Eggs")
    await ws("add", summary="Bread", **L)
    assert names(hass) == ["Milk", "Eggs", "Bread"]
    await nights(hass, freezer, 4)
    assert names(hass) == ["Milk", "Eggs", "Bread"]
    await nights(hass, freezer, 1)
    assert names(hass) == ["Bread"]
    # The WebSocket connection does not outlive the jump in time.
    manager = entry.runtime_data.manager
    butter = await manager.add_item("Butter")
    await manager.update_item(butter["uid"], status="completed")
    await nights(hass, freezer, 4)
    assert names(hass) == ["Bread", "Butter"]
    await nights(hass, freezer, 1)
    assert names(hass) == ["Bread"]


async def test_days_between_clearings(at_noon, hass, make_list, ws, freezer) -> None:
    entry = await make_list(auto_clear=True, auto_clear_days=3)
    await add_completed(ws, "Milk")
    await nights(hass, freezer, 2)
    # A reload (or restart) does not start the count again.
    assert await hass.config_entries.async_reload(entry.entry_id)
    assert names(hass) == ["Milk"]
    await nights(hass, freezer, 1)
    assert names(hass) == []


async def test_automatic_clearing_can_be_turned_off(hass, make_list, ws, freezer) -> None:
    entry = await make_list()
    form = await hass.config_entries.options.async_init(entry.entry_id)
    defaults = {str(k): k.default() for k in form["data_schema"].schema}
    assert (defaults["auto_clear"], defaults["auto_clear_days"]) == (True, 5)
    await hass.config_entries.options.async_configure(
        form["flow_id"], {**defaults, "auto_clear": False, "auto_clear_days": 7.0}
    )
    await hass.async_block_till_done()
    assert (entry.options["auto_clear"], entry.options["auto_clear_days"]) == (False, 7)
    await add_completed(ws, "Milk")
    await nights(hass, freezer, 9)
    assert names(hass) == ["Milk"]


async def test_what_cards_show_of_completed_items(hass, make_list, ws) -> None:
    entry = await make_list()

    def shown():
        snap = entry.runtime_data.manager.snapshot()
        return snap["show_completed"], snap["completed_limit"]

    assert shown() == (False, 5)  # also for lists that never saved this setting
    form = await hass.config_entries.options.async_init(entry.entry_id)
    defaults = {str(k): k.default() for k in form["data_schema"].schema}
    assert (defaults["show_completed"], defaults["completed_limit"]) == (False, 5)
    await hass.config_entries.options.async_configure(
        form["flow_id"], {**defaults, "show_completed": True, "completed_limit": 8.0}
    )
    await hass.async_block_till_done()
    assert shown() == (True, 8)
    assert isinstance(entry.options["completed_limit"], int)

    form = await hass.config_entries.options.async_init(entry.entry_id)
    for wrong in (0, 101):
        with pytest.raises(InvalidData):
            await hass.config_entries.options.async_configure(
                form["flow_id"], {**defaults, "completed_limit": wrong}
            )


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


async def test_other_copies_of_the_card_are_left_alone(hass, make_list) -> None:
    assert await async_setup_component(hass, "lovelace", {})
    resources = hass.data["lovelace"].resources
    await resources.async_get_info()
    copy = "/local/intelligent-shopping-list.js?v=1"
    item = await resources.async_create_item({"res_type": "module", "url": copy})
    own = f"{CARD_RESOURCE_URL}?v={CARD_VERSION}"

    def urls():
        return [i["url"] for i in resources.async_items()]

    entry = await make_list()
    assert urls() == [copy, own]
    issue = ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_CARD_COPY)
    assert issue.translation_placeholders == {"urls": copy}

    # Gone once the user has removed the copy.
    await resources.async_delete_item(item["id"])
    assert await hass.config_entries.async_reload(entry.entry_id)
    assert urls() == [own]
    assert ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_CARD_COPY) is None


@pytest.mark.parametrize("kind", ["quick_add", "recipe"])
async def test_only_colours_the_card_has(hass, make_list, ws, kind) -> None:
    await make_list()
    bad = 'red"><img src=x onerror=alert(1)>'
    res = await ws(f"{kind}/create", name="Tea", color=bad, **L)
    assert res["error"]["code"] == "invalid_format"
    await ws(f"{kind}/create", name="Tea", color="red", **L)
    key = {"quick_add": "quick_add", "recipe": "recipes"}[kind]
    (tile,) = stored(hass)[key]
    res = await ws(f"{kind}/update", uid=tile["uid"], color=bad, **L)
    assert res["error"]["code"] == "invalid_format"
    assert stored(hass)[key][0]["color"] == "red"
    await ws(f"{kind}/update", uid=tile["uid"], color="", **L)
    assert "color" not in stored(hass)[key][0]


def test_the_card_has_the_same_colours() -> None:
    card = Path(integration.__file__).parent / "lovelace" / CARD_FILENAME
    code = card.read_text(encoding="utf-8")
    block = re.search(r"const COLOR_CHOICES = \[(.*?)\];", code, re.S)[1]
    assert re.findall(r'"([\w-]+)"', block) == COLOR_CHOICES
    assert "var(--${tileColor(tile.color, cfg.default_color)}-color" in code


async def test_unload(hass, make_list, ws) -> None:
    entry = await make_list()
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED
    assert (await ws("add", summary="x", **L))["error"]["code"] == "not_found"


async def test_name_follows_a_rename(hass, make_list) -> None:
    """The card shows the list's name, also after a rename in Home Assistant."""
    entry = await make_list(name="Weekly shop")
    managers = hass.data[DOMAIN]["managers"]
    assert [m.snapshot()["name"] for m in managers.values()] == ["Weekly shop"]
    hass.config_entries.async_update_entry(entry, title="Summer house")
    await hass.async_block_till_done()
    assert [m.snapshot()["name"] for m in managers.values()] == ["Summer house"]


async def test_undo_puts_back_what_was_removed(hass, make_list, ws) -> None:
    await make_list()
    uids = [(await ws("add", summary=s, **L))["result"]["uid"] for s in ("1 l milk", "Bread", "5 dl milk (cold)", "Eggs")]  # fmt: skip
    tile = (await ws("quick_add/create", name="Tea", icon="mdi:tea", color="red", **L))["result"]
    recipe = (await ws("recipe/create", name="Soup", ingredients=["1 onion"], **L))["result"]
    await ws("recipe/create", name="Cake", **L)
    data = stored(hass)
    before = {k: data[k] for k in ("quick_add", "recipes")}
    items = names(hass)
    old = [{k: v for k, v in i.items() if k != "rev"} for i in data["items"]]

    # A row of several items is one step.
    res = await ws("remove", uid=[uids[0], uids[2]], label="1.5 l milk", **L)
    assert res["result"]["rev"] and names(hass) == ["Bread", "Eggs"]
    first = (await ws("quick_add/remove", uid=tile["uid"], **L))["result"]["undo_id"]
    await ws("recipe/remove", uid=recipe["uid"], **L)
    undone = (await ws("undo", **L))["result"]
    assert undone == {"undone": {"action": "remove_recipe", "name": "Soup"}, "applied": 1}
    # One that isn't the newest; the second time it is gone.
    await ws("update", uid=uids[1], status="completed", **L)
    undone = (await ws("undo", undo_id=first, **L))["result"]
    assert undone == {"undone": {"action": "remove_quick_add", "name": "Tea"}, "applied": 1}
    res = await ws("undo", undo_id=first, **L)
    assert res["error"]["code"] == "nothing_to_undo"
    await ws("undo", **L)
    undone = (await ws("undo", **L))["result"]
    assert undone == {"undone": {"action": "remove", "name": "1.5 l milk"}, "applied": 2}
    data = stored(hass)
    assert names(hass) == items
    assert [{k: v for k, v in i.items() if k != "rev"} for i in data["items"]] == old
    assert {k: data[k] for k in before} == before
    assert data["removed"] == {}
    # Its place is gone: at the end.
    for uid in (uids[3], uids[2], uids[1]):
        await ws("remove", uid=uid, **L)
    step = hass.data[DOMAIN]["managers"]["groceries"].undo_stack[-3]["id"]
    await ws("undo", undo_id=step, **L)
    assert names(hass) == ["1 l milk", "Eggs"]
    assert (await ws("remove", uid="gone", **L))["error"]["code"] == "not_found"
