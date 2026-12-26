"""What devices need that sync with a list: uids, revs and removals."""

import json
from datetime import timedelta
from pathlib import Path

import pytest

from custom_components.intelligent_shopping_list.const import DOMAIN, REMOVED_KEEP_MAX

from .test_ai import add_ai
from .test_lists import L, names, stored


@pytest.fixture
def subscribe(hass, hass_ws_client):
    """Open a subscription; returns a function that waits for a snapshot."""

    async def _open(**extra):
        client = await hass_ws_client(hass)
        await client.send_json_auto_id({"type": f"{DOMAIN}/subscribe", **L, **extra})
        assert (await client.receive_json())["success"]

        async def _next():
            return (await client.receive_json())["event"]

        return _next

    return _open


def path(hass) -> Path:
    return Path(hass.config.path(f".storage/{DOMAIN}.groceries.json"))


async def test_an_add_can_be_repeated(hass, make_list, ws) -> None:
    await make_list()
    add = {"uid": "phone-1", "summary": "2 l milk", **L}
    first = (await ws("add", **add))["result"]
    assert (first["uid"], first["amount"]) == ("phone-1", 2)
    changed = (await ws("update", uid="phone-1", summary="3 l milk", **L))["result"]["rev"]
    again = (await ws("add", **add))["result"]
    assert (again["summary"], again["rev"]) == ("3 l milk", changed)
    assert names(hass) == ["3 l milk"]
    # Repeated after somebody took it off: it stays off.
    await ws("remove", uid="phone-1", **L)
    assert (await ws("add", **add))["error"]["code"] == "removed"
    assert names(hass) == []
    for uid in ("", "x" * 65):
        assert (await ws("add", **{**add, "uid": uid}))["error"]["code"] == "invalid_format"


async def test_an_item_has_a_rev_for_its_text_and_status(hass, make_list, ws) -> None:
    await make_list()
    a = (await ws("add", summary="a", **L))["result"]
    b = (await ws("add", summary="b", **L))["result"]
    assert b["rev"] > a["rev"]
    top = stored(hass)["rev"]
    await ws("move", uid=b["uid"], before_uid=a["uid"], **L)
    assert {i["uid"]: i["rev"] for i in stored(hass)["items"]} == {a["uid"]: a["rev"], b["uid"]: b["rev"]}
    assert stored(hass)["rev"] > top
    # The same text again is no change; ticking is, and so is undoing it.
    assert (await ws("update", uid=a["uid"], summary="a", **L))["result"] == {"rev": a["rev"]}
    done = (await ws("update", uid=a["uid"], status="completed", **L))["result"]["rev"]
    assert done > a["rev"]
    await ws("undo", **L)
    assert stored(hass)["items"][1]["rev"] > done
    assert (await ws("add_or_increment", summary="b", **L))["result"]["rev"] > b["rev"]


async def test_an_item_keeps_a_rev_when_its_row_is_shortened_to_its_own_text(
    hass, make_list, ws
) -> None:
    entry = await make_list()
    a, b = [(await ws("add", summary=s, **L))["result"] for s in ("3 l milk", "milk")]
    await ws("replace", uids=[a["uid"], b["uid"]], summary="3 l milk", **L)
    (item,) = stored(hass)["items"]
    assert item["rev"] > b["rev"]
    done = await ws("update", uid=a["uid"], status="completed", if_rev=item["rev"], **L)
    assert done["result"]["rev"] > item["rev"]

    # A version before 3.10.1 left such an item without one in the file.
    data = stored(hass)
    del data["items"][0]["rev"]
    assert await hass.config_entries.async_unload(entry.entry_id)
    path(hass).write_text(json.dumps(data))
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert (await ws("update", uid=a["uid"], status="needs_action", **L))["result"]["rev"]


async def test_nothing_happens_to_a_newer_version(hass, make_list, ws) -> None:
    await make_list()
    item = (await ws("add", summary="milk", **L))["result"]
    old = {"uid": item["uid"], "if_rev": item["rev"], **L}
    new = (await ws("update", summary="oat milk", **old))["result"]["rev"]
    before = stored(hass)
    assert (await ws("update", summary="soy milk", **old))["error"]["code"] == "changed"
    assert (await ws("remove", **old))["error"]["code"] == "changed"
    assert stored(hass) == before
    removed = (await ws("remove", **{**old, "if_rev": new}))["result"]["rev"]
    assert stored(hass)["removed"] == {item["uid"]: {"rev": removed, "done": False}}
    assert (await ws("remove", **old))["error"]["code"] == "not_found"


async def test_what_was_removed(hass, make_list, ws, subscribe) -> None:
    await make_list()
    a, b, c = [(await ws("add", summary=s, **L))["result"]["uid"] for s in "abc"]
    plain = await (await subscribe())()
    assert plain["rev"] and not {"removed", "removed_from"} & plain.keys()

    await ws("update", uid=a, status="completed", **L)
    await ws("clear_completed", **L)
    since = stored(hass)["rev"]
    await ws("remove", uid=b, **L)
    full, late = await subscribe(since=0), await subscribe(since=since)
    snap = await full()
    assert {u: e["done"] for u, e in snap["removed"].items()} == {a: True, b: False}
    assert snap["removed_from"] < since
    assert list((await late())["removed"]) == [b]
    await ws("remove", uid=c, **L)
    assert list((await late())["removed"]) == [b, c]


async def test_undo_takes_items_out_of_the_removed_ones(hass, make_list, ws) -> None:
    await make_list()
    a, b = [(await ws("add", summary=s, **L))["result"] for s in ("1 l milk", "2 l milk")]
    await ws("replace", uids=[a["uid"], b["uid"]], summary="5 l milk", **L)
    assert list(stored(hass)["removed"]) == [b["uid"]]
    await ws("undo", **L)
    data = stored(hass)
    assert data["removed"] == {}
    assert all(i["rev"] > b["rev"] for i in data["items"])


async def test_a_start_gives_the_list_a_new_rev(hass, make_list, ws) -> None:
    entry = await make_list()
    item = (await ws("add", summary="a", **L))["result"]
    gone = (await ws("add", summary="b", **L))["result"]["uid"]
    await ws("remove", uid=gone, **L)
    before = hass.data[DOMAIN]["managers"]["groceries"].snapshot()
    assert await hass.config_entries.async_reload(entry.entry_id)
    after = hass.data[DOMAIN]["managers"]["groceries"].snapshot()
    assert after["rev"] > before["rev"]
    assert after["items"][0]["rev"] == item["rev"]
    assert (after["removed"], after["removed_from"]) == (before["removed"], before["removed_from"])


async def test_a_file_from_an_older_version(hass, make_list) -> None:
    path(hass).parent.mkdir(exist_ok=True)
    path(hass).write_text(json.dumps({"items": [{"uid": "a", "summary": "Milk", "status": "needs_action", "rev": 5}, {"summary": "No uid", "status": "completed"}]}))
    await make_list()
    data = stored(hass)
    revs = {i["rev"] for i in data["items"]}
    assert len(revs) == 1 and revs == {data["removed_from"]}
    assert all(i["uid"] for i in data["items"])


async def test_the_clock_may_go_back(hass, make_list, ws, freezer) -> None:
    await make_list()
    a = (await ws("add", summary="a", **L))["result"]["rev"]
    freezer.tick(timedelta(days=-400))
    b = (await ws("add", summary="b", **L))["result"]["rev"]
    assert b == a + 1


async def test_removals_are_kept_for_a_while(hass, make_list, ws, freezer) -> None:
    await make_list()
    uid = (await ws("add", summary="a", **L))["result"]["uid"]
    gone = (await ws("remove", uid=uid, **L))["result"]["rev"]
    freezer.tick(timedelta(days=89))
    await ws("add", summary="b", **L)
    assert uid in stored(hass)["removed"]
    freezer.tick(timedelta(days=2))
    await ws("add", summary="c", **L)
    assert stored(hass)["removed"] == {}
    assert stored(hass)["removed_from"] == gone

    many = [f"n{n}" for n in range(REMOVED_KEEP_MAX + 5)]
    added = (await ws("add_many", summaries=many, **L))["result"]["added"]
    await ws("update_many", uids=[i["uid"] for i in added], status="completed", **L)
    await ws("clear_completed", **L)
    assert len(stored(hass)["removed"]) == REMOVED_KEEP_MAX


async def test_a_damaged_file_is_kept(hass, make_list) -> None:
    path(hass).parent.mkdir(exist_ok=True)
    path(hass).write_text('{"items": [{"uid": "a", ')
    await make_list()
    assert stored(hass)["items"] == []
    assert path(hass).with_suffix(".json.damaged").read_text() == '{"items": [{"uid": "a", '


async def test_an_unreadable_file_is_not_emptied(hass, make_list) -> None:
    path(hass).mkdir(parents=True)  # reading it is an OSError
    with pytest.raises(AssertionError):
        await make_list()
    assert path(hass).is_dir()


async def test_a_user_without_administrator_rights(
    hass, make_list, hass_ws_client, hass_admin_user, hass_access_token
) -> None:
    """What the README recommends for an app that signs in."""
    await make_list()
    assert await hass.config_entries.async_setup(add_ai(hass).entry_id)
    hass_admin_user.groups = [await hass.auth.async_get_group("system-users")]
    assert not hass_admin_user.is_admin
    client = await hass_ws_client(hass, hass_access_token)
    for command in (
        {"type": "subscribe", "since": 0},
        {"type": "add", "summary": "Milk", "uid": "a"},
        {"type": "update", "uid": "a", "status": "completed"},
        {"type": "quick_add/create", "name": "Milk"},
        {"type": "remove", "uid": "a"},
        {"type": "shop_setup/update", "shop": "Shop"},
    ):
        await client.send_json_auto_id({**L, **command, "type": f"{DOMAIN}/{command['type']}"})
        while (answer := await client.receive_json())["type"] != "result":
            pass
        assert answer["success"], command
