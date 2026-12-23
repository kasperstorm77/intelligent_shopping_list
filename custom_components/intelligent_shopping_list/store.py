"""JSON-backed storage for an Intelligent Shopping List.

Schema (v2):
    {
      "items":      [ {uid, summary, status}, ... ],
      "quick_add":  [ {uid, name, icon, color}, ... ],
      "recipes":    [ {uid, name, icon, color, ingredients: [...]}, ... ]
    }

Older files written by v1 only contain `items`; missing keys are filled in.
"""

from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path

from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)

EMPTY_DATA: dict[str, list] = {"items": [], "quick_add": [], "recipes": []}


class IntelligentShoppingListStore:
    """Atomic JSON store for one shopping list."""

    def __init__(self, hass: HomeAssistant, path: Path) -> None:
        self._hass = hass
        self._path = path
        self._lock = asyncio.Lock()

    async def async_load(self) -> dict[str, list]:
        async with self._lock:
            return await self._hass.async_add_executor_job(self._load)

    def _load(self) -> dict[str, list]:
        if not self._path.exists():
            return {k: list(v) for k, v in EMPTY_DATA.items()}
        try:
            raw = self._path.read_text(encoding="utf-8")
            data = json.loads(raw) if raw.strip() else {}
            if not isinstance(data, dict):
                data = {}
        except (OSError, json.JSONDecodeError) as err:
            _LOGGER.warning(
                "Could not read %s: %s — starting empty", self._path, err
            )
            data = {}
        return {
            "items": [i for i in data.get("items", []) if isinstance(i, dict)],
            "quick_add": [
                i for i in data.get("quick_add", []) if isinstance(i, dict)
            ],
            "recipes": [
                i for i in data.get("recipes", []) if isinstance(i, dict)
            ],
        }

    async def async_save(self, data: dict[str, list]) -> None:
        async with self._lock:
            await self._hass.async_add_executor_job(self._save, data)

    def _save(self, data: dict[str, list]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._path.with_suffix(self._path.suffix + ".tmp")
        payload = {
            "items": list(data.get("items", [])),
            "quick_add": list(data.get("quick_add", [])),
            "recipes": list(data.get("recipes", [])),
        }
        tmp.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        tmp.replace(self._path)
