"""Fixtures: a writable config folder, one list, and a mocked OpenRouter."""

import pytest
from homeassistant.setup import async_setup_component
from pytest_homeassistant.common import MockConfigEntry

from custom_components.intelligent_shopping_list.const import (
    DEFAULT_AI_MODEL,
    DOMAIN,
    OPENROUTER_API_BASE,
)


@pytest.fixture
def hass_config_dir(hass_tmp_config_dir: str) -> str:
    """Lists write their own files, so every test gets its own folder."""
    return hass_tmp_config_dir


@pytest.fixture
def make_list(hass):
    """Set up a list entry shaped exactly like one created by 3.7.0."""

    async def _make(key="groceries", name="Groceries", **options):
        entry = MockConfigEntry(
            domain=DOMAIN,
            title=name,
            data={"name": name, "storage_key": key},
            options={
                "auto_register_resource": True,
                "language": "da",
                "undo_limit": 10,
                **options,
            },
            version=1,
            minor_version=2,
        )
        entry.add_to_hass(hass)
        assert await async_setup_component(hass, "lovelace", {})
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        return entry

    return _make


@pytest.fixture
def ws(hass, hass_ws_client):
    """Send a WebSocket command of the integration; returns the response."""
    client = None

    async def _send(command, **payload):
        nonlocal client
        client = client or await hass_ws_client(hass)
        await client.send_json_auto_id({"type": f"{DOMAIN}/{command}", **payload})
        return await client.receive_json()

    return _send


@pytest.fixture
def openrouter(aioclient_mock):
    """A reachable OpenRouter that accepts any key."""
    aioclient_mock.get(
        f"{OPENROUTER_API_BASE}/models",
        json={"data": [{"id": DEFAULT_AI_MODEL, "name": "Default"}, {"id": "a/b"}]},
    )
    aioclient_mock.get(f"{OPENROUTER_API_BASE}/key", json={"data": {}})
    return aioclient_mock
