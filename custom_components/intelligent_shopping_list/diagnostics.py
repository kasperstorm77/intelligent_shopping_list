"""Diagnostics for Intelligent Shopping List.

A list's diagnostics hold counts and settings only: no item, tile or recipe
names. The OpenRouter AI entry has its own, with the API key redacted.
"""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from . import IntelligentShoppingListConfigEntry
from .ai import async_get_ai_settings, is_ai_entry
from .const import CONF_AI_API_KEY

TO_REDACT = {CONF_AI_API_KEY}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: IntelligentShoppingListConfigEntry
) -> dict[str, Any]:
    info = {
        "entry": {
            "title": entry.title,
            "version": f"{entry.version}.{entry.minor_version}",
            "data": async_redact_data(dict(entry.data), TO_REDACT),
            "options": dict(entry.options),
        }
    }
    if is_ai_entry(entry):
        settings = async_get_ai_settings(hass)
        return {
            **info,
            "ai": {"configured": settings.configured, "keys": list(settings.groups)},
        }

    manager = entry.runtime_data.manager
    items = manager.items
    return {
        **info,
        "list": {
            "items": len(items),
            "open": sum(1 for i in items if i.get("status") != "completed"),
            "quick_add": len(manager.quick_add),
            "recipes": len(manager.recipes),
            "subscribers": len(manager.subscribers),
            "undo": {
                "count": len(manager.undo_stack),
                "limit": manager.undo_limit,
                "actions": [e["info"].get("action") for e in manager.undo_stack],
            },
            "ai_busy": manager.ai_busy,
        },
    }
