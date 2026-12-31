"""OpenRouter AI: its own entry, the import from 3.7.0, and AI sort."""

import json

import pytest
from homeassistant.config_entries import SOURCE_USER
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.components.diagnostics import (
    get_diagnostics_for_config_entry,
)

from custom_components.intelligent_shopping_list import ai
from custom_components.intelligent_shopping_list.const import (
    DEFAULT_AI_INSTRUCTION,
    DEFAULT_AI_MODEL,
    DOMAIN,
    ENTRY_TYPE_AI,
    LEGACY_AI_STORAGE_KEY,
    OPENROUTER_API_BASE,
)

L = {"list_id": "groceries"}
LEGACY = {
    "api_key": "sk-legacy-1234",
    "model": "a/b",
    "instruction": "Sort for {key}: {values}",
    "groups": ["Shop|Veg, Dairy"],
}


def ai_entries(hass):
    return [
        e
        for e in hass.config_entries.async_entries(DOMAIN)
        if e.data.get("entry_type") == ENTRY_TYPE_AI
    ]


def add_ai(hass, **data):
    values = {**LEGACY, **data}
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="OpenRouter AI",
        unique_id=ENTRY_TYPE_AI,
        data={"entry_type": ENTRY_TYPE_AI, "api_key": values.pop("api_key")},
        options=values,
        version=1,
        minor_version=2,
    )
    entry.add_to_hass(hass)
    return entry


async def open_ai(hass, entry, step):
    """Open the settings of OpenRouter AI and choose `step` in the menu."""
    menu = await hass.config_entries.options.async_init(entry.entry_id)
    assert menu["type"] is FlowResultType.MENU
    assert step in menu["menu_options"]
    return await hass.config_entries.options.async_configure(
        menu["flow_id"], {"next_step_id": step}
    )


async def test_legacy_settings_become_an_entry(hass, hass_storage, make_list, ws) -> None:
    hass_storage[LEGACY_AI_STORAGE_KEY] = {
        "version": 1,
        "minor_version": 1,
        "key": LEGACY_AI_STORAGE_KEY,
        "data": LEGACY,
    }
    entry = await make_list()
    before = (dict(entry.data), dict(entry.options), entry.minor_version)

    (ai,) = ai_entries(hass)
    assert {**ai.options, "api_key": ai.data["api_key"]} == {**LEGACY, "lists": {}, "renamed": {}, "removed": {}, "shops_rev": ai.options["shops_rev"], "removed_from": ai.options["shops_rev"]}
    assert (dict(entry.data), dict(entry.options), entry.minor_version) == before
    # Kept until the entry has survived a restart.
    assert LEGACY_AI_STORAGE_KEY in hass_storage
    assert (await ws("ai/config"))["result"] == {
        "configured": True,
        "model": "a/b",
        "keys": ["Shop"],
        "groups": {"Shop": ["Veg", "Dairy"]},
    }
    await hass.config_entries.async_remove(ai.entry_id)
    assert LEGACY_AI_STORAGE_KEY not in hass_storage
    assert (await ws("ai/config"))["result"]["configured"] is False


async def test_legacy_file_is_dropped_on_the_next_start(hass, hass_storage, make_list) -> None:
    hass_storage[LEGACY_AI_STORAGE_KEY] = {
        "version": 1,
        "key": LEGACY_AI_STORAGE_KEY,
        "data": {**LEGACY, "api_key": "old"},
    }
    add_ai(hass)
    await make_list()
    assert LEGACY_AI_STORAGE_KEY not in hass_storage
    assert [e.data["api_key"] for e in ai_entries(hass)] == ["sk-legacy-1234"]


async def test_lists_need_no_ai(hass, make_list, ws) -> None:
    await make_list()
    assert ai_entries(hass) == []
    await ws("add", summary="Milk", **L)
    res = await ws("ai_sort", key="Shop", **L)
    assert res["error"]["code"] == "not_configured"


async def test_add_flow(hass, make_list, openrouter) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.MENU
    assert result["menu_options"] == ["list", ENTRY_TYPE_AI]
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": ENTRY_TYPE_AI}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"api_key": "sk-1", "model": "no/such"}
    )
    assert result["errors"] == {"model": "unknown_model"}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"api_key": "sk-1", "model": DEFAULT_AI_MODEL},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {"entry_type": ENTRY_TYPE_AI, "api_key": "sk-1"}
    assert result["options"]["instruction"] == DEFAULT_AI_INSTRUCTION
    assert result["options"]["shops_rev"] > 1e12  # not less than before a removal

    # From now on "Add" means a list: there can be only one OpenRouter AI.
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert (result["type"], result["step_id"]) == (FlowResultType.FORM, "list")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"name": "Weekly shop", "language": "en"}
    )
    assert result["data"] == {"name": "Weekly shop", "storage_key": "weekly_shop"}


async def test_options_are_separate(hass, make_list, openrouter) -> None:
    entry = await make_list()
    ai = add_ai(hass)
    assert await hass.config_entries.async_setup(ai.entry_id)

    form = await hass.config_entries.options.async_init(entry.entry_id)
    assert (form["type"], form["step_id"]) == (FlowResultType.FORM, "init")
    assert [str(k) for k in form["data_schema"].schema] == [
        "language",
        "show_completed",
        "completed_limit",
        "undo_limit",
        "auto_clear",
        "auto_clear_days",
        "auto_register_resource",
    ]
    await hass.config_entries.options.async_configure(
        form["flow_id"],
        {"language": "en", "undo_limit": 5, "auto_register_resource": True},
    )
    assert entry.options["undo_limit"] == 5

    form = await open_ai(hass, ai, ENTRY_TYPE_AI)
    assert form["step_id"] == ENTRY_TYPE_AI
    assert LEGACY["api_key"] not in str(form["data_schema"].schema)
    # A blank key keeps the saved one; a blank instruction restores the default.
    await hass.config_entries.options.async_configure(
        form["flow_id"], {"model": DEFAULT_AI_MODEL}
    )
    assert ai.data["api_key"] == LEGACY["api_key"]
    assert ai.options["model"] == DEFAULT_AI_MODEL
    assert ai.options["groups"] == LEGACY["groups"]
    assert ai.options["instruction"] == DEFAULT_AI_INSTRUCTION


async def test_ai_sort_only_reorders(hass, make_list, ws, openrouter) -> None:
    await make_list()
    ai = add_ai(hass)
    assert await hass.config_entries.async_setup(ai.entry_id)
    for name in ("Milk", "Mystery", "2× Carrot"):
        await ws("add", summary=name, **L)
    answer = {"items": [{"id": 0, "group": "Dairy"}, {"id": 1, "group": None}, {"id": 2, "group": "veg"}]}
    openrouter.post(
        f"{OPENROUTER_API_BASE}/chat/completions",
        json={"choices": [{"message": {"content": json.dumps(answer)}}]},
    )
    res = await ws("ai_sort", key="Shop", **L)
    assert res["result"] == {"sorted": 3, "matched": 2, "unmatched": 1}
    sent = openrouter.mock_calls[-1][2]
    assert "Shop: Veg, Dairy" in sent["messages"][0]["content"]
    assert "2×" not in sent["messages"][1]["content"]
    manager = hass.data[DOMAIN]["managers"]["groceries"]
    assert [i["summary"] for i in manager.items] == ["2× Carrot", "Milk", "Mystery"]


@pytest.mark.parametrize(
    ("answers", "calls", "result"),
    [
        ([["none", "Veg"]], 1, {0: None, 1: 0}),
        ([[None, None], ["Dairy", "none"]], 2, {0: 1, 1: None}),
        ([["none", "none"], [None, None]], 2, {0: None, 1: None}),
        ([400, ["Dairy", "Veg"]], 2, {0: 1, 1: 0}),
        ([400, ["none", "none"], ["Dairy", "Veg"]], 3, {0: 1, 1: 0}),
    ],
)
async def test_ai_asks_again_when_nothing_was_placed(monkeypatch, answers, calls, result) -> None:
    sent = []

    async def chat(_hass, _key, payload):
        sent.append(payload)
        answer = answers[len(sent) - 1]
        if answer == 400:
            return 400, {"error": {"message": "unsupported"}}
        items = [{"id": n, "group": group} for n, group in enumerate(answer)]
        return 200, {"choices": [{"message": {"content": json.dumps({"items": items})}}]}

    monkeypatch.setattr(ai, "_async_chat", chat)
    settings = ai.AiSettings.from_mapping(LEGACY)
    assert await ai.async_classify(None, settings, "Shop", ["Milk", "Carrot"]) == result
    assert len(sent) == calls
    # Only the first request is structured once a provider has rejected that.
    assert ["response_format" in p for p in sent] == [answers[0] != 400 or n == 0 for n in range(calls)]


def test_every_instruction_says_how_to_answer_no_group() -> None:
    for instruction in (DEFAULT_AI_INSTRUCTION, "Sort for {key}: {values}", "Just sort"):
        text = ai.build_instruction(instruction, "Shop", ["Veg", "Dairy"])
        assert "Veg, Dairy" in text
        assert text.endswith('write "none" as the group, not null.\n')
    group = ai._RESPONSE_SCHEMA["json_schema"]["schema"]["properties"]["items"]["items"]["properties"]["group"]
    assert group == {"type": "string"}


async def test_diagnostics(hass, hass_client, make_list, ws) -> None:
    entry = await make_list()
    ai = add_ai(hass)
    assert await hass.config_entries.async_setup(ai.entry_id)
    await ws("add", summary="Secret item", **L)
    data = await get_diagnostics_for_config_entry(hass, hass_client, entry)
    assert data["list"]["items"] == 1
    assert "ai" not in data
    assert "Secret item" not in str(data)
    data = await get_diagnostics_for_config_entry(hass, hass_client, ai)
    assert data["ai"] == {"configured": True, "keys": ["Shop"]}
    assert LEGACY["api_key"] not in str(data)


async def test_openrouter_error_carries_its_detail(hass, make_list, ws, openrouter) -> None:
    add_ai(hass)
    await make_list()
    await ws("add", summary="Milk", **L)
    openrouter.post(
        f"{OPENROUTER_API_BASE}/chat/completions",
        status=503,
        json={"error": {"message": "overloaded"}},
    )
    error = (await ws("ai_sort", key="Shop", **L))["error"]
    assert error["code"] == "openrouter_error"
    assert error["translation_placeholders"] == {"detail": "HTTP 503: overloaded"}


async def test_options_point_out_a_model_that_is_gone(hass, make_list, openrouter) -> None:
    entry = add_ai(hass, model="no/longer-there")
    await make_list()
    result = await open_ai(hass, entry, ENTRY_TYPE_AI)
    assert result["errors"] == {"model": "unknown_model"}
