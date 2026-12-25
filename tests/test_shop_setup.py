"""The shops, and which one each list is sorted for, in the integration's settings."""

import pytest
from homeassistant.data_entry_flow import FlowResultType

from custom_components.intelligent_shopping_list.const import DOMAIN

from .test_ai import open_ai
from .test_lists import L
from .test_sections import shop, snapshot  # noqa: F401


async def fill(hass, form, **values):
    result = await hass.config_entries.options.async_configure(form["flow_id"], values)
    await hass.async_block_till_done()
    return result


def rows(*names) -> list[dict]:
    """Rows as the browser returns them."""
    return [{"name": name} for name in names]


async def edit_shop(hass, entry, name="Shop"):
    return await fill(hass, await open_ai(hass, entry, "pick_shop"), shop=name)


async def test_a_list_gets_a_shop(hass, shop, hass_ws_client) -> None:
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": f"{DOMAIN}/subscribe", **L})
    await client.receive_json()
    first = (await client.receive_json())["event"]
    # Not set up yet: a card from before 3.9.0 goes on with its own settings.
    assert first["shop_setup"] is None

    form = await open_ai(hass, shop, "pick_list")  # there is only one list
    assert form["step_id"] == "list_setup"
    done = await fill(hass, form, shop="Shop", ai_sort=True)
    assert done["type"] is FlowResultType.CREATE_ENTRY
    setup = {"shop": "Shop", "ai_sort": True}
    event = (await client.receive_json())["event"]
    assert event["shop_setup"] == setup
    assert event["rev"] > first["rev"]
    # The rest of the settings is as it was.
    assert shop.options["groups"] == ["Shop|Veg, Dairy", "Other shop|Tools"]
    assert shop.options["model"] == "a/b"

    # Emptied: a plain list, which is not the same as never set up.
    form = await open_ai(hass, shop, "pick_list")
    await fill(hass, form, ai_sort=True)
    assert snapshot(hass)["shop_setup"]["shop"] == ""


async def test_each_list_has_its_own_setup(hass, make_list, shop) -> None:
    stock = await make_list("stock", "Stock")
    form = await open_ai(hass, shop, "pick_list")
    assert form["step_id"] == "pick_list"
    form = await fill(hass, form, list="stock")
    assert form["description_placeholders"] == {"list": "Stock"}
    await fill(hass, form, shop="Other shop", ai_sort=False)
    assert snapshot(hass, "stock")["shop_setup"]["shop"] == "Other shop"
    assert snapshot(hass)["shop_setup"] is None
    # Gone with the list, so that a new one with this name starts afresh.
    await hass.config_entries.async_remove(stock.entry_id)
    assert shop.options["lists"] == {}


async def test_sections_are_edited(hass, shop, ws) -> None:
    # Dragged, renamed and added at once.
    form = await edit_shop(hass, shop)
    wanted = rows("Milk  & cheese", "Frozen, Drinks", "Veg")
    await fill(hass, form, name="Shop", sections=wanted, delete=False)
    assert snapshot(hass)["sections"]["Shop"] == ["Milk & cheese", "Frozen", "Drinks", "Veg"]
    # One is deleted, another added: that is not a new name for it.
    form = await edit_shop(hass, shop)
    await fill(hass, form, name="Shop", sections=rows("Milk & cheese", "Pets"), delete=False)


async def test_two_sections_become_one(hass, shop, ws) -> None:
    form = await edit_shop(hass, shop)
    await fill(hass, form, name="Shop", sections=rows("Veg", "veg"), delete=False)
    assert snapshot(hass)["sections"]["Shop"] == ["Veg"]


async def test_a_shop_is_renamed_and_deleted(hass, shop, ws) -> None:
    form = await open_ai(hass, shop, "pick_list")
    await fill(hass, form, shop="Shop", ai_sort=True)

    form = await edit_shop(hass, shop)
    await fill(hass, form, name="Market", sections=rows("Veg", "Dairy"), delete=False)
    assert list(snapshot(hass)["sections"]) == ["Market", "Other shop"]
    assert snapshot(hass)["shop_setup"]["shop"] == "Market"

    form = await edit_shop(hass, shop, "Market")
    await fill(hass, form, name="Market", sections=rows("Veg"), delete=True)
    assert list(snapshot(hass)["sections"]) == ["Other shop"]
    assert snapshot(hass)["shop_setup"]["shop"] == ""


async def test_a_shop_is_added(hass, shop) -> None:
    form = await open_ai(hass, shop, "new_shop")
    form = await fill(hass, form, name="Market", sections=rows("Fish, Bread"))
    assert form["type"] is FlowResultType.CREATE_ENTRY
    assert snapshot(hass)["sections"]["Market"] == ["Fish", "Bread"]
    assert snapshot(hass)["sections"]["Shop"] == ["Veg", "Dairy"]


@pytest.mark.parametrize(
    ("name", "sections", "errors"),
    [
        ("other SHOP", ["a"], {"name": "duplicate_shop"}),
        ("a|b", ["a"], {"name": "invalid_shop"}),
        (" ", [], {"name": "invalid_shop", "sections": "no_sections"}),
        ("New", [" , "], {"sections": "no_sections"}),
    ],
)
async def test_shops_that_are_refused(hass, shop, name, sections, errors) -> None:
    before = dict(shop.options)
    form = await open_ai(hass, shop, "new_shop")
    form = await fill(hass, form, name=name, sections=rows(*sections))
    assert form["errors"] == errors
    assert dict(shop.options) == before


async def test_the_menu_without_shops_or_lists(hass, shop) -> None:
    for name in ("Shop", "Other shop"):
        menu = await open_ai(hass, shop, "pick_shop")
        if menu["step_id"] == "pick_shop":
            menu = await fill(hass, menu, shop=name)
        await fill(hass, menu, name=name, sections=rows("x"), delete=True)
    menu = await hass.config_entries.options.async_init(shop.entry_id)
    assert menu["menu_options"] == ["new_shop", "openrouter_ai"]
