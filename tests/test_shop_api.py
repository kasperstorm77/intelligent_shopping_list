"""Shops changed over WebSocket, as an app does that keeps a copy of them."""

import pytest

from .test_ai import open_ai
from .test_lists import L
from .test_sections import SHOP, add, answers, placed, shop  # noqa: F401
from .test_shop_setup import edit_shop, fill, rows, snapshot


def answer(res) -> dict:
    """The result; the rev in it is tested on its own."""
    return {k: v for k, v in res["result"].items() if k != "shops_rev"}


async def test_add(hass, shop, ws) -> None:
    new = {"name": " Fish  market ", "sections": ["Fish", "fish", "Bread"]}
    for _ in range(2):
        res = await ws("shop/add", **new)
        assert answer(res) == {"key": "Fish market", "sections": ["Fish", "Bread"]}
    assert list(snapshot(hass)["sections"]) == ["Shop", "Other shop", "Fish market"]
    # There already, in another case and with other sections: as it is here.
    res = await ws("shop/add", name="SHOP", sections=["x"])
    assert answer(res) == {"key": "Shop", "sections": ["Veg", "Dairy"]}
    assert len(snapshot(hass)["sections"]) == 3


async def test_rename(hass, shop, ws) -> None:
    (milk,) = await add(ws, "Milk")
    await ws("move", uid=milk, **SHOP, section="Dairy", **L)
    await ws("shop_setup/update", shop="Shop", **L)
    for _ in range(2):
        assert answer(await ws("shop/rename", key="Shop", name="Market")) == {"key": "Market"}
    snap = snapshot(hass)
    assert list(snap["sections"]) == ["Market", "Other shop"]
    assert snap["shop_setup"]["shop"] == "Market"
    assert snap["shops_renamed"] == {"Shop": "Market"}
    assert placed(hass) == {"Milk": {"Market": "Dairy"}}
    # Only the case.
    assert answer(await ws("shop/rename", key="Market", name="MARKET")) == {"key": "MARKET"}
    assert placed(hass) == {"Milk": {"MARKET": "Dairy"}}


async def test_old_names_lead_to_the_new_one(hass, shop, ws) -> None:
    await ws("shop/rename", key="Shop", name="B")
    await fill(hass, await edit_shop(hass, shop, "B"), name="C", sections=rows("Veg"), delete=False)
    assert snapshot(hass)["shops_renamed"] == {"Shop": "C", "B": "C"}
    # Back to a name it had, and a name that is given to another shop.
    await ws("shop/rename", key="C", name="B")
    assert snapshot(hass)["shops_renamed"] == {"Shop": "B", "C": "B"}
    await ws("shop/add", name="Shop", sections=["x"])
    assert snapshot(hass)["shops_renamed"] == {"C": "B"}
    await ws("shop/remove", key="B")
    assert snapshot(hass)["shops_renamed"] == {}
    # Kept when something else in the settings is saved.
    await ws("shop/rename", key="Shop", name="D")
    form = await open_ai(hass, shop, "pick_list")
    await fill(hass, form, shop="D", ai_sort=True)
    assert snapshot(hass)["shops_renamed"] == {"Shop": "D"}


async def test_remove(hass, shop, ws) -> None:
    (milk,) = await add(ws, "Milk")
    await ws("move", uid=milk, **SHOP, section="Dairy", **L)
    await ws("shop_setup/update", shop="Shop", **L)
    for _ in range(2):
        assert (await ws("shop/remove", key="Shop"))["success"]
    assert snapshot(hass)["shop_setup"]["shop"] == ""
    assert list(snapshot(hass)["sections"]) == ["Other shop"]
    assert placed(hass) == {"Milk": None}
    # Added again: the list still knows where things belong.
    await ws("shop/add", name="Shop", sections=["Dairy"])
    assert placed(hass) == {"Milk": {"Shop": "Dairy"}}


async def test_choose_the_shop_of_a_list(hass, make_list, shop, ws) -> None:
    await make_list("stock", "Stock")
    res = await ws("shop_setup/update", shop="Shop", show_sections=False, **L)
    assert res["result"] == {"shop": "Shop", "ai_sort": True, "show_sections": False}
    # What is left out stays as it was.
    await ws("shop_setup/update", shop="Other shop", **L)
    await hass.async_block_till_done()
    rev = snapshot(hass)["rev"]
    res = await ws("shop_setup/update", shop="Other shop", **L)
    assert res["result"] == {"shop": "Other shop", "ai_sort": True, "show_sections": False}
    await hass.async_block_till_done()
    assert snapshot(hass)["rev"] == rev  # the second time changes nothing
    assert snapshot(hass, "stock")["shop_setup"] is None
    res = await ws("shop_setup/update", shop="", **L)
    assert res["result"]["shop"] == ""


@pytest.mark.parametrize(
    ("command", "data", "code"),
    [
        ("shop/add", {"name": "a|b", "sections": ["x"]}, "invalid_shop"),
        ("shop/add", {"name": "New", "sections": [" "]}, "invalid_sections"),
        ("shop/add", {"name": "New", "sections": ["a, b"]}, "invalid_sections"),
        ("shop/rename", {"key": "Shop", "name": " "}, "invalid_shop"),
        ("shop/rename", {"key": "Shop", "name": "other SHOP"}, "duplicate_shop"),
        ("shop/rename", {"key": "X", "name": "Y"}, "unknown_key"),
        # Not the same shop under a new name.
        ("shop/rename", {"key": "X", "name": "Shop"}, "unknown_key"),
        ("shop_setup/update", {"shop": "X", **L}, "unknown_key"),
        ("shop_setup/update", {"shop": "Shop", "list_id": "x"}, "not_found"),
    ],
)
async def test_what_is_refused(hass, shop, ws, command, data, code) -> None:
    before = dict(shop.options)
    assert (await ws(command, **data))["error"]["code"] == code
    assert dict(shop.options) == before


async def test_without_openrouter(hass, make_list, ws) -> None:
    await make_list()
    for command, data in {
        "shop/add": {"name": "New", "sections": ["x"]},
        "shop/rename": {"key": "Shop", "name": "New"},
        "shop/remove": {"key": "Shop"},
        "shop_setup/update": {"shop": "", **L},
    }.items():
        assert (await ws(command, **data))["error"]["code"] == "not_configured"


async def test_shops_rev_grows_with_every_change_of_a_shop(hass, make_list, shop, ws) -> None:
    await make_list("stock", "Stock")
    rev = snapshot(hass)["shops_rev"]
    for command, data in (
        ("shop/add", {"name": "New", "sections": ["a", "b"]}),
        ("shop/rename", {"key": "New", "name": "Newer"}),
        ("sections/update", {"key": "Newer", "sections": ["b", "a"]}),
        ("shop/remove", {"key": "Newer"}),
    ):
        first = (await ws(command, **data))["result"]["shops_rev"]
        assert first > rev, command
        # Repeated: nothing changes, so neither does the rev.
        assert (await ws(command, **data))["result"]["shops_rev"] == first, command
        rev = first
        # One number for all lists.
        assert snapshot(hass)["shops_rev"] == snapshot(hass, "stock")["shops_rev"] == rev
    # In the settings too, but not by what isn't about a shop.
    await fill(hass, await open_ai(hass, shop, "new_shop"), name="X", sections=rows("x"))
    assert snapshot(hass)["shops_rev"] > rev
    rev = snapshot(hass)["shops_rev"]
    await ws("shop_setup/update", shop="X", **L)
    await add(ws, "Milk")
    assert snapshot(hass)["shops_rev"] == rev


async def test_a_clock_that_was_put_back(hass, shop, ws) -> None:
    future = 9_999_999_999_999
    hass.config_entries.async_update_entry(shop, options={**shop.options, "shops_rev": future})
    res = await ws("shop/add", name="New", sections=["a"])
    assert res["result"]["shops_rev"] == future + 1


async def test_a_change_for_older_shops_is_refused(hass, shop, ws) -> None:
    rev = (await ws("sections/update", **SHOP, sections=["Veg"]))["result"]["shops_rev"]
    late = {"if_rev": rev - 1}
    before = dict(shop.options)
    for command, data in (
        ("sections/update", {**SHOP, "sections": ["Dairy"]}),
        ("shop/rename", {**SHOP, "name": "New"}),
        ("shop/remove", SHOP),
    ):
        assert (await ws(command, **data, **late))["error"]["code"] == "changed"
        assert dict(shop.options) == before
    # The answer to the first call got lost: it is not refused.
    assert (await ws("sections/update", **SHOP, sections=["Veg"], **late))["success"]
    res = await ws("shop/rename", **SHOP, name="New", if_rev=rev)
    assert res["result"]["shops_rev"] > rev
    assert (await ws("shop/rename", **SHOP, name="New", if_rev=rev))["success"]


async def test_no_shops_rev_without_openrouter(hass, shop) -> None:
    """As while Home Assistant starts: not to be taken for deleted shops."""
    assert snapshot(hass)["shops_rev"] is not None
    assert await hass.config_entries.async_unload(shop.entry_id)
    assert snapshot(hass)["shops_rev"] is None


async def test_sections_rev_of_an_item(hass, shop, ws, openrouter) -> None:
    def revs() -> dict:
        return {i["name"]: (i["rev"], i.get("sections_rev")) for i in snapshot(hass)["items"]}

    milk, carrot = await add(ws, "Milk", "Carrot")
    first = revs()
    assert [r[1] for r in first.values()] == [None, None]

    await ws("move", uid=milk, before_uid=milk, **SHOP, section="Dairy", **L)
    second = revs()
    assert second["Milk"][1] > first["Milk"][0]
    assert second["Carrot"] == first["Carrot"]
    # The item itself did not change: ticking it off with `if_rev` still works.
    assert second["Milk"][0] == first["Milk"][0]

    # AI sort: only what it puts in another section than before.
    answers(openrouter, "Veg")
    await ws("ai_sort", **SHOP, **L)
    third = revs()
    assert third["Carrot"][1] > second["Milk"][1]
    assert third["Milk"] == second["Milk"]
    answers(openrouter, "Veg")
    await ws("ai_sort", **SHOP, **L)
    assert revs() == third

    await ws("sections/update", **SHOP, sections=["Veg", "Milk"], renamed={"Dairy": "Milk"})
    fourth = revs()
    assert fourth["Milk"][1] > third["Milk"][1]
    assert fourth["Carrot"] == third["Carrot"]
    # Kept over a restart.
    entry = hass.config_entries.async_entries("intelligent_shopping_list")[0]
    assert await hass.config_entries.async_reload(entry.entry_id)
    assert revs() == fourth


async def test_removed_shops_are_told(hass, shop, ws) -> None:
    def told() -> tuple[dict, int]:
        snap = snapshot(hass)
        return snap["shops_removed"], snap["shops_removed_from"]

    begin = snapshot(hass)["shops_rev"]
    assert told() == ({}, begin) and begin  # nothing is known from before
    await ws("shop/rename", key="Shop", name="Market")
    assert told() == ({}, begin)
    # Also under the name it had before, for who was offline since then.
    rev = (await ws("shop/remove", key="Market"))["result"]["shops_rev"]
    assert told() == ({"Market": rev, "Shop": rev}, begin)
    # In the settings too.
    await fill(hass, await open_ai(hass, shop, "pick_shop"), name="Other shop",
               sections=rows("Tools"), delete=True)  # fmt: skip
    assert told()[0]["Other shop"] == snapshot(hass)["shops_rev"] > rev
    # In use again, in another case, and by a rename.
    await ws("shop/add", name="MARKET", sections=["a"])
    assert set(told()[0]) == {"Shop", "Other shop"}
    await ws("shop/rename", key="MARKET", name="Shop")
    assert set(told()[0]) == {"Other shop"}
    # What isn't about a shop leaves it.
    await ws("shop_setup/update", shop="Shop", **L)
    assert set(told()[0]) == {"Other shop"}
    assert await hass.config_entries.async_reload(shop.entry_id)
    assert set(told()[0]) == {"Other shop"} and told()[1] == begin
    assert await hass.config_entries.async_unload(shop.entry_id)
    assert told() == ({}, None)


async def test_the_oldest_removed_shops_are_forgotten(hass, shop, ws, monkeypatch) -> None:
    monkeypatch.setattr("custom_components.intelligent_shopping_list.ai.REMOVED_SHOPS_MAX", 1)
    first = (await ws("shop/remove", key="Shop"))["result"]["shops_rev"]
    second = (await ws("shop/remove", key="Other shop"))["result"]["shops_rev"]
    snap = snapshot(hass)
    assert (snap["shops_removed"], snap["shops_removed_from"]) == ({"Other shop": second}, first)
