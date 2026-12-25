"""JSON-backed storage for an Intelligent Shopping List.

Schema (v2):
    {
      "items":      [ {uid, summary, status, name, amount?, amount_max?, unit?,
                       note?, batch?, rev}, ... ],
                      # name … note: see amounts.py.
                      # rev: when summary or status last changed.
                      # batch: shared by items checked off as one row.
      "quick_add":  [ {uid, name, icon, color}, ... ],
      "recipes":    [ {uid, name, icon, color, ingredients: [...]}, ... ],
      "cleared":    "2026-12-25",  # when completed items were last cleared
      "sections":   { shop: { item name: {section, manual?, rev} } }
                      # where in a shop an item belongs, by its name in lower
                      # case, so it is remembered for next time. manual: put
                      # there by hand; AI sort leaves it alone. rev: when
                      # the section last changed.
      "rev":        1798210000000, # grows with every change: ms since 1970
      "removed":    { uid: {rev, done} },  # no longer on the list; done: it
                      # was checked off. Limited, see const.py.
      "removed_from": 1798210000000  # newer removals than this are all kept
    }

Older files written by v1 only contain `items`; missing keys are filled in.
"""

from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path
from typing import Any

from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)

EMPTY_DATA: dict[str, Any] = {"items": [], "quick_add": [], "recipes": []}


class IntelligentShoppingListStore:
    """Atomic JSON store for one shopping list."""

    def __init__(self, hass: HomeAssistant, path: Path) -> None:
        self._hass = hass
        self._path = path
        self._lock = asyncio.Lock()

    async def async_load(self) -> dict[str, Any]:
        async with self._lock:
            return await self._hass.async_add_executor_job(self._load)

    def _load(self) -> dict[str, Any]:
        if not self._path.exists():
            return {k: list(v) for k, v in EMPTY_DATA.items()}
        raw = self._path.read_bytes()  # an OSError makes the setup try again
        try:
            data = json.loads(raw) if raw.strip() else {}
            if not isinstance(data, dict):
                raise ValueError("not a list file")
        except ValueError as err:
            # It is written again right away, so keep what is there.
            kept = self._path.with_suffix(".json.damaged")
            kept.write_bytes(raw)
            _LOGGER.error(
                "Could not read %s: %s. Starting empty; the file was kept as %s",
                self._path, err, kept.name,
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
            "cleared": data.get("cleared"),
            "sections": {
                shop: places
                for shop, places in (data.get("sections") or {}).items()
                if isinstance(places, dict)
            },
            "rev": data.get("rev"),
            "removed": dict(data.get("removed") or {}),
            "removed_from": data.get("removed_from"),
        }

    async def async_save(self, data: dict[str, Any]) -> None:
        payload = {
            "items": list(data.get("items", [])),
            "quick_add": list(data.get("quick_add", [])),
            "recipes": list(data.get("recipes", [])),
            "cleared": data.get("cleared"),
            "sections": dict(data.get("sections") or {}),
            "rev": data.get("rev"),
            "removed": dict(data.get("removed") or {}),
            "removed_from": data.get("removed_from"),
        }
        # Written out here, not in the thread: the list may change meanwhile.
        text = json.dumps(payload, ensure_ascii=False, indent=2)
        async with self._lock:
            await self._hass.async_add_executor_job(self._save, text)

    def _save(self, text: str) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._path.with_suffix(self._path.suffix + ".tmp")
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(self._path)
