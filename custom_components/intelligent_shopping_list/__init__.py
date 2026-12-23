"""The Intelligent Shopping List integration.

Self-contained backend for the Lovelace cards. Deliberately does NOT
register a `todo.*` entity, so its data is 100% separate from Home
Assistant's todo integration.

Each shopping list (one per config entry) holds three collections:
    * items      — the list itself (add/check/remove)
    * quick_add  — single-item tiles displayed on the quick-add card
    * recipes    — bundles of ingredients displayed on the recipes card

All three share one persistence file and one subscription stream so any
card pointed at the same `list_id` stays in sync.

Three Lovelace cards are bundled in `lovelace/`:
    * intelligent-shopping-list             — the list view
    * intelligent-shopping-list-quick-add   — quick-add tiles + creator
    * intelligent-shopping-list-recipes     — recipes + creator

Optional "AI sort" (see ai.py) groups a list's open items by a configured
key's values. Its OpenRouter settings are a config entry of their own, next to
the lists' entries: a list never holds AI settings, and works without them.

Per-list options (config entry): card language, undo history size, and
whether the card resource is auto-registered. Live subscribers and the undo
history are kept in `hass.data` per list, so reloading an entry (e.g. after
changing its options) neither drops open cards nor clears the history.
"""

from __future__ import annotations

import asyncio
import logging
import re
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.components.lovelace.resources import ResourceStorageCollection
from homeassistant.config_entries import SOURCE_IMPORT, ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers import config_validation as cv
from homeassistant.util import slugify

from .ai import (
    AiSortError,
    async_classify,
    async_get_ai_entry,
    async_get_ai_settings,
    is_ai_entry,
    legacy_ai_store,
)
from .const import (
    CARD_FILENAME,
    CARD_RESOURCE_URL,
    CARD_STATIC_URL_BASE,
    CARD_VERSION,
    CONF_AI_API_KEY,
    CONF_AUTO_REGISTER_RESOURCE,
    CONF_LANGUAGE,
    CONF_NAME,
    CONF_STORAGE_KEY,
    CONF_UNDO_LIMIT,
    CONFIG_ENTRY_MINOR_VERSION,
    DEFAULT_LANGUAGE,
    DEFAULT_UNDO_LIMIT,
    DOMAIN,
    LANGUAGES,
    MAX_UNDO_LIMIT,
    MIN_UNDO_LIMIT,
    STORAGE_PATH_TEMPLATE,
)
from .store import IntelligentShoppingListStore

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list = []  # No HA entities — fully separate from the todo platform.

# Set up from the UI only; no YAML configuration.
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

# Quick-add tiles enumerate repeats with a "Nx " / "N× " prefix on the
# matching list item. The regex matches both ASCII `x` and the U+00D7
# multiplication sign and is case-insensitive so the format remains stable
# even after a user renames an item.
_COUNT_PREFIX = re.compile(r"^\s*(\d+)\s*[×x]\s+(.+)$", re.IGNORECASE)


def _split_count(summary: str) -> tuple[int, str]:
    """Split `'2× Mælk'` → `(2, 'Mælk')`. Returns `(1, summary)` if no prefix."""
    m = _COUNT_PREFIX.match(summary or "")
    if m:
        return int(m.group(1)), m.group(2).strip()
    return 1, (summary or "").strip()


def _format_count(count: int, base: str) -> str:
    return base if count <= 1 else f"{count}× {base}"


def _undo_limit(value: Any) -> int:
    try:
        n = int(value)
    except (TypeError, ValueError):
        return DEFAULT_UNDO_LIMIT
    return max(MIN_UNDO_LIMIT, min(MAX_UNDO_LIMIT, n))


@dataclass
class ListManager:
    """Runtime state for one shopping list."""

    name: str
    storage_key: str
    store: IntelligentShoppingListStore
    items: list[dict[str, Any]] = field(default_factory=list)
    quick_add: list[dict[str, Any]] = field(default_factory=list)
    recipes: list[dict[str, Any]] = field(default_factory=list)
    subscribers: list[Callable[[dict[str, Any]], None]] = field(default_factory=list)
    ai_busy: bool = False
    # Newest last. Entries:
    #   {"kind": "restore", "uid", "fields": {summary/status: old value}, "info"}
    #   {"kind": "remove",  "uids": [...added uids], "info"}
    # `info` describes the action for the card, which words it in its own
    # language: {"action": complete|uncomplete|rename|edit|quick_add|
    # quick_add_increment|recipe|add_many, "name", "new_name", "label", "count"}.
    undo_stack: list[dict[str, Any]] = field(default_factory=list)
    undo_limit: int = DEFAULT_UNDO_LIMIT
    language: str = DEFAULT_LANGUAGE

    # ------------------------------------------------------------------
    # Snapshot / persistence / pub-sub
    # ------------------------------------------------------------------

    def snapshot(self) -> dict[str, Any]:
        return {
            "language": self.language,
            "undo": self.undo_info(),
            "items": [dict(i) for i in self.items],
            "quick_add": [dict(i) for i in self.quick_add],
            "recipes": [
                {**dict(r), "ingredients": list(r.get("ingredients") or [])}
                for r in self.recipes
            ],
        }

    def notify(self) -> None:
        snap = self.snapshot()
        for cb in list(self.subscribers):
            try:
                cb(snap)
            except Exception:  # noqa: BLE001
                _LOGGER.exception("Subscriber callback failed")

    async def _persist(self) -> None:
        await self.store.async_save(
            {
                "items": self.items,
                "quick_add": self.quick_add,
                "recipes": self.recipes,
            }
        )
        self.notify()

    # ------------------------------------------------------------------
    # Undo
    #
    # Recorded: completion toggles and renames (`update_item`), quick-add
    # (`add_or_increment`: removes a new item / restores the old count) and
    # recipe adds (`add_many`: removes exactly the items it added). Undo is
    # strictly last-in-first-out and only ever reverts what the recorded
    # action itself changed.
    # ------------------------------------------------------------------

    def _push_undo(self, entry: dict[str, Any]) -> None:
        self.undo_stack.append(entry)
        del self.undo_stack[: -self.undo_limit]

    def undo_info(self) -> dict[str, Any]:
        top = self.undo_stack[-1] if self.undo_stack else None
        return {
            "count": len(self.undo_stack),
            "limit": self.undo_limit,
            "next": dict(top["info"]) if top else None,
        }

    async def undo(self) -> dict[str, Any] | None:
        """Revert the newest recorded action; None if there is none."""
        if not self.undo_stack:
            return None
        entry = self.undo_stack.pop()
        applied = 0
        if entry["kind"] == "restore":
            item = next((i for i in self.items if i.get("uid") == entry["uid"]), None)
            if item is not None:
                item.update(entry["fields"])
                applied = 1
        elif entry["kind"] == "remove":
            uids = set(entry["uids"])
            before = len(self.items)
            self.items = [i for i in self.items if i.get("uid") not in uids]
            applied = before - len(self.items)
        # Persist/notify even if nothing applied: the history count changed.
        await self._persist()
        return {"undone": dict(entry["info"]), "applied": applied}

    # ------------------------------------------------------------------
    # Items (the list itself)
    # ------------------------------------------------------------------

    async def add_item(self, summary: str) -> dict[str, Any]:
        item = {
            "uid": uuid.uuid4().hex,
            "summary": summary,
            "status": "needs_action",
        }
        self.items.append(item)
        await self._persist()
        return item

    async def add_or_increment(self, summary: str) -> dict[str, Any]:
        """Add `summary`, or — if a non-completed item with the same base name
        already exists — bump its count prefix.

        ``Mælk`` -> tap quick-add ``Mælk`` -> ``2× Mælk`` -> ``3× Mælk``...
        Match is by the base name (count prefix stripped) and case-insensitive,
        so a manually-typed ``mælk`` and a quick-add ``Mælk`` collapse together.
        """
        _, base_in = _split_count(summary)
        if not base_in:
            raise ValueError("empty summary")
        base_lc = base_in.lower()
        for it in self.items:
            if it.get("status") == "completed":
                continue
            cur_count, cur_base = _split_count(it.get("summary") or "")
            if cur_base.lower() == base_lc:
                prev = it.get("summary") or ""
                it["summary"] = _format_count(cur_count + 1, cur_base)
                self._push_undo({
                    "kind": "restore",
                    "uid": it["uid"],
                    "fields": {"summary": prev},
                    "info": {
                        "action": "quick_add_increment",
                        "name": cur_base,
                        "new_name": it["summary"],
                    },
                })
                await self._persist()
                return it
        item = {
            "uid": uuid.uuid4().hex,
            "summary": _format_count(1, base_in),
            "status": "needs_action",
        }
        self.items.append(item)
        self._push_undo({
            "kind": "remove",
            "uids": [item["uid"]],
            "info": {"action": "quick_add", "name": base_in},
        })
        await self._persist()
        return item

    async def add_many(
        self,
        summaries: list[str],
        *,
        skip_duplicates: bool = True,
        label: str | None = None,
    ) -> list[dict[str, Any]]:
        existing = (
            {
                (i.get("summary") or "").strip().lower()
                for i in self.items
                if i.get("status") != "completed"
            }
            if skip_duplicates
            else set()
        )
        added: list[dict[str, Any]] = []
        for summary in summaries:
            s = (summary or "").strip()
            if not s:
                continue
            if skip_duplicates and s.lower() in existing:
                continue
            item = {
                "uid": uuid.uuid4().hex,
                "summary": s,
                "status": "needs_action",
            }
            self.items.append(item)
            existing.add(s.lower())
            added.append(item)
        if added:
            label = (label or "").strip()
            self._push_undo({
                "kind": "remove",
                "uids": [i["uid"] for i in added],
                "info": {
                    "action": "recipe" if label else "add_many",
                    "label": label,
                    "count": len(added),
                },
            })
            await self._persist()
        return added

    async def update_item(
        self,
        uid: str,
        *,
        summary: str | None = None,
        status: str | None = None,
    ) -> bool:
        for it in self.items:
            if it.get("uid") == uid:
                old_summary = it.get("summary") or ""
                fields: dict[str, Any] = {}
                if summary is not None and summary != it.get("summary"):
                    fields["summary"] = it.get("summary")
                    it["summary"] = summary
                if status is not None and status != it.get("status"):
                    fields["status"] = it.get("status")
                    it["status"] = status
                # Only real changes are recorded, so a repeated commit of the
                # same rename (Enter + blur) is one undo step, not two.
                if fields:
                    if "summary" in fields and "status" in fields:
                        action = "edit"
                    elif "summary" in fields:
                        action = "rename"
                    elif status == "completed":
                        action = "complete"
                    else:
                        action = "uncomplete"
                    info = {"action": action, "name": old_summary}
                    if "summary" in fields:
                        info["new_name"] = summary
                    self._push_undo(
                        {"kind": "restore", "uid": uid, "fields": fields, "info": info}
                    )
                await self._persist()
                return True
        return False

    async def move_item(self, uid: str, before_uid: str | None = None) -> bool:
        """Move item `uid` so it sits directly before `before_uid`.

        `before_uid=None` moves it to the end. Positioning relative to a
        neighbour (rather than an absolute index) stays correct when the
        card hides completed items or another client edits concurrently.
        """
        if uid == before_uid:
            return any(i.get("uid") == uid for i in self.items)
        moving = next((i for i in self.items if i.get("uid") == uid), None)
        if moving is None:
            return False
        rest = [i for i in self.items if i.get("uid") != uid]
        idx = next(
            (n for n, i in enumerate(rest) if i.get("uid") == before_uid),
            len(rest),
        )
        rest.insert(idx, moving)
        if [i.get("uid") for i in rest] != [i.get("uid") for i in self.items]:
            self.items = rest
            await self._persist()
        return True

    async def ai_sort(self, hass: HomeAssistant, key: str) -> dict[str, int]:
        """Group the open items by `key`'s values using the OpenRouter model.

        Only the order changes. The model classifies; the reorder itself is
        deterministic and verified before saving (see `_apply_group_order`).
        """
        if self.ai_busy:
            raise AiSortError("busy", "An AI sort is already running for this list")
        self.ai_busy = True
        try:
            settings = async_get_ai_settings(hass)
            active = [i for i in self.items if i.get("status") != "completed"]
            uids = [i.get("uid") for i in active]
            # The count prefix ("2× Mælk") is noise for classification.
            names = [_split_count(i.get("summary") or "")[1] for i in active]
            by_index = await async_classify(hass, settings, key, names)
            ranks = {uids[idx]: grp for idx, grp in by_index.items()}
            n_groups = len(settings.groups.get(key) or [])
            # The list may have changed during the call; apply to what's
            # there now (new items simply count as unmatched).
            return await self._apply_group_order(ranks, n_groups)
        finally:
            self.ai_busy = False

    async def _apply_group_order(
        self, ranks: dict[str, int | None], n_groups: int
    ) -> dict[str, int]:
        """Stable-sort open items by group rank; unmatched (None/missing) last.

        Completed items keep their exact slots; open items are re-poured
        into the open slots. Aborts without saving unless the result holds
        exactly the same items as before.
        """
        before = self.items
        active = [i for i in before if i.get("status") != "completed"]

        def rank(item: dict[str, Any]) -> int:
            r = ranks.get(item.get("uid"))
            return n_groups if r is None else r

        ordered = iter(sorted(active, key=rank))  # sorted() is stable
        after = [
            next(ordered) if i.get("status") != "completed" else i for i in before
        ]
        if len(after) != len(before) or sorted(
            map(id, after)
        ) != sorted(map(id, before)):
            _LOGGER.error("AI sort produced a different item set — not saved")
            raise AiSortError("integrity", "AI sort aborted: the list was not changed")

        matched = sum(1 for i in active if ranks.get(i.get("uid")) is not None)
        if [i.get("uid") for i in after] != [i.get("uid") for i in before]:
            self.items = after
            await self._persist()
        return {
            "sorted": len(active),
            "matched": matched,
            "unmatched": len(active) - matched,
        }

    async def remove_item(self, uid: str) -> bool:
        before = len(self.items)
        self.items = [i for i in self.items if i.get("uid") != uid]
        if len(self.items) != before:
            await self._persist()
            return True
        return False

    async def clear_completed(self) -> int:
        before = len(self.items)
        self.items = [i for i in self.items if i.get("status") != "completed"]
        removed = before - len(self.items)
        if removed:
            await self._persist()
        return removed

    # ------------------------------------------------------------------
    # Quick-add tiles
    # ------------------------------------------------------------------

    async def add_quick_add(
        self,
        *,
        name: str,
        icon: str | None = None,
        color: str | None = None,
    ) -> dict[str, Any]:
        tile = {"uid": uuid.uuid4().hex, "name": name}
        if icon:
            tile["icon"] = icon
        if color:
            tile["color"] = color
        self.quick_add.append(tile)
        await self._persist()
        return tile

    async def update_quick_add(self, uid: str, **patch: Any) -> bool:
        for tile in self.quick_add:
            if tile.get("uid") == uid:
                for k, v in patch.items():
                    if v is None:
                        continue
                    if v == "":
                        tile.pop(k, None)
                    else:
                        tile[k] = v
                await self._persist()
                return True
        return False

    async def remove_quick_add(self, uid: str) -> bool:
        before = len(self.quick_add)
        self.quick_add = [t for t in self.quick_add if t.get("uid") != uid]
        if len(self.quick_add) != before:
            await self._persist()
            return True
        return False

    # ------------------------------------------------------------------
    # Recipes
    # ------------------------------------------------------------------

    async def add_recipe(
        self,
        *,
        name: str,
        icon: str | None = None,
        color: str | None = None,
        ingredients: list[str] | None = None,
    ) -> dict[str, Any]:
        recipe = {
            "uid": uuid.uuid4().hex,
            "name": name,
            "ingredients": [
                str(s).strip()
                for s in (ingredients or [])
                if str(s).strip()
            ],
        }
        if icon:
            recipe["icon"] = icon
        if color:
            recipe["color"] = color
        self.recipes.append(recipe)
        await self._persist()
        return recipe

    async def update_recipe(self, uid: str, **patch: Any) -> bool:
        for recipe in self.recipes:
            if recipe.get("uid") == uid:
                for k, v in patch.items():
                    if v is None:
                        continue
                    if k == "ingredients":
                        recipe["ingredients"] = [
                            str(s).strip()
                            for s in (v or [])
                            if str(s).strip()
                        ]
                    elif v == "":
                        recipe.pop(k, None)
                    else:
                        recipe[k] = v
                await self._persist()
                return True
        return False

    async def remove_recipe(self, uid: str) -> bool:
        before = len(self.recipes)
        self.recipes = [r for r in self.recipes if r.get("uid") != uid]
        if len(self.recipes) != before:
            await self._persist()
            return True
        return False


@dataclass
class IntelligentShoppingListData:
    """Per-config-entry runtime container."""

    manager: ListManager


type IntelligentShoppingListConfigEntry = ConfigEntry[IntelligentShoppingListData]


def _domain_data(hass: HomeAssistant) -> dict[str, Any]:
    """`hass.data[DOMAIN]`: managers, per-list shared state, setup flags."""
    data = hass.data.setdefault(DOMAIN, {})
    data.setdefault("managers", {})
    # Per list: what must survive an entry reload (subscribers, undo).
    data.setdefault("shared", {})
    # Lists are set up in parallel; the dashboard resource is shared by all.
    data.setdefault("resource_lock", asyncio.Lock())
    return data


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    _domain_data(hass)
    _async_register_ws(hass)
    await _async_register_static(hass)
    await _async_import_legacy_ai(hass)
    return True


async def _async_import_legacy_ai(hass: HomeAssistant) -> None:
    """Turn the pre-3.8.0 AI settings file into the OpenRouter AI entry.

    The file is only deleted on a later start, once the entry has come back
    from disk, so the settings can't get lost in between.
    """
    store = legacy_ai_store(hass)
    if async_get_ai_entry(hass) is not None:
        await store.async_remove()
        return
    stored = await store.async_load()
    if not isinstance(stored, dict) or not stored.get(CONF_AI_API_KEY):
        return
    hass.async_create_task(
        hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_IMPORT}, data=stored
        )
    )


async def async_migrate_entry(
    hass: HomeAssistant, entry: IntelligentShoppingListConfigEntry
) -> bool:
    """1.1 → 1.2: add `language` + `undo_limit` to the options.

    Until 3.7.0 the cards only spoke Danish, so lists created before keep
    Danish instead of switching to each viewer's HA language.
    """
    if entry.version > 1:
        return False  # from a newer version; can't downgrade
    if entry.version == 1 and entry.minor_version < 2 and not is_ai_entry(entry):
        options = {
            CONF_LANGUAGE: "da",
            CONF_UNDO_LIMIT: DEFAULT_UNDO_LIMIT,
            **entry.options,
        }
        hass.config_entries.async_update_entry(
            entry, options=options, minor_version=CONFIG_ENTRY_MINOR_VERSION
        )
        _LOGGER.info("Migrated list '%s' to config entry version 1.2", entry.title)
    return True


async def async_setup_entry(
    hass: HomeAssistant, entry: IntelligentShoppingListConfigEntry
) -> bool:
    if is_ai_entry(entry):
        return True  # settings only; read live by async_get_ai_settings()

    storage_key = entry.data[CONF_STORAGE_KEY]
    name = entry.data[CONF_NAME]

    path = Path(hass.config.path(STORAGE_PATH_TEMPLATE.format(key=storage_key)))
    store = IntelligentShoppingListStore(hass, path)

    try:
        data = await store.async_load()
        # Materialise the file for brand-new lists so it exists on disk (and
        # is therefore captured by HA backups) before the first edit.
        if not await hass.async_add_executor_job(path.exists):
            await store.async_save(data)
    except OSError as err:
        raise ConfigEntryNotReady(
            f"Failed to load {path}: {err}",
            translation_domain=DOMAIN,
            translation_key="load_failed",
            translation_placeholders={"path": str(path), "error": str(err)},
        ) from err

    domain_data = _domain_data(hass)
    shared = domain_data["shared"].setdefault(
        storage_key, {"subscribers": [], "undo": []}
    )
    language = entry.options.get(CONF_LANGUAGE, DEFAULT_LANGUAGE)
    manager = ListManager(
        name=name,
        storage_key=storage_key,
        store=store,
        items=list(data.get("items", [])),
        quick_add=list(data.get("quick_add", [])),
        recipes=list(data.get("recipes", [])),
        subscribers=shared["subscribers"],
        undo_stack=shared["undo"],
        undo_limit=_undo_limit(entry.options.get(CONF_UNDO_LIMIT, DEFAULT_UNDO_LIMIT)),
        language=language if language in LANGUAGES else DEFAULT_LANGUAGE,
    )
    del manager.undo_stack[: -manager.undo_limit]  # a smaller limit applies now

    entry.runtime_data = IntelligentShoppingListData(manager=manager)
    domain_data["managers"][storage_key] = manager
    _async_register_ws(hass)
    await _async_register_static(hass)
    # Cards still subscribed from before a reload get the new state at once
    # (e.g. a changed language).
    manager.notify()

    if entry.options.get(CONF_AUTO_REGISTER_RESOURCE, True):
        await _async_register_card_resource(hass)

    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


async def _async_update_listener(
    hass: HomeAssistant, entry: IntelligentShoppingListConfigEntry
) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(
    hass: HomeAssistant, entry: IntelligentShoppingListConfigEntry
) -> bool:
    storage_key = entry.data.get(CONF_STORAGE_KEY)
    if storage_key:
        hass.data.get(DOMAIN, {}).get("managers", {}).pop(storage_key, None)
    return True


async def async_remove_entry(
    hass: HomeAssistant, entry: IntelligentShoppingListConfigEntry
) -> None:
    if is_ai_entry(entry):
        # Or a leftover file would bring the deleted settings back.
        await legacy_ai_store(hass).async_remove()
        return

    key = entry.data.get(CONF_STORAGE_KEY) or slugify(entry.data.get(CONF_NAME, ""))
    path = Path(hass.config.path(STORAGE_PATH_TEMPLATE.format(key=key)))
    _domain_data(hass)["shared"].pop(key, None)

    def _unlink(p: Path) -> None:
        p.unlink(missing_ok=True)

    await hass.async_add_executor_job(_unlink, path)

    if entry.options.get(CONF_AUTO_REGISTER_RESOURCE, True) and not any(
        e.entry_id != entry.entry_id and not is_ai_entry(e)
        for e in hass.config_entries.async_entries(DOMAIN)
    ):
        await _async_unregister_card_resource(hass)


# ---------------------------------------------------------------------------
# WebSocket API
# ---------------------------------------------------------------------------


@callback
def _async_register_ws(hass: HomeAssistant) -> None:
    domain_data = _domain_data(hass)
    if domain_data.get("ws_registered"):
        return
    for cmd in (
        ws_lists,
        ws_subscribe,
        ws_add,
        ws_add_or_increment,
        ws_add_many,
        ws_update,
        ws_remove,
        ws_move,
        ws_clear_completed,
        ws_quick_add_create,
        ws_quick_add_update,
        ws_quick_add_remove,
        ws_recipe_create,
        ws_recipe_update,
        ws_recipe_remove,
        ws_ai_config,
        ws_ai_sort,
        ws_undo,
    ):
        websocket_api.async_register_command(hass, cmd)
    domain_data["ws_registered"] = True


def _get_manager(hass: HomeAssistant, list_id: str) -> ListManager | None:
    return hass.data.get(DOMAIN, {}).get("managers", {}).get(list_id)


def _ensure_manager(
    connection: websocket_api.ActiveConnection, msg: dict, hass: HomeAssistant
) -> ListManager | None:
    manager = _get_manager(hass, msg["list_id"])
    if not manager:
        connection.send_error(msg["id"], "not_found", "List not found")
        return None
    return manager


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/lists"})
@callback
def ws_lists(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict,
) -> None:
    managers = hass.data.get(DOMAIN, {}).get("managers", {})
    connection.send_result(
        msg["id"],
        [
            {
                "list_id": k,
                "name": m.name,
                "language": m.language,
                "count": sum(
                    1 for i in m.items if i.get("status") != "completed"
                ),
            }
            for k, m in managers.items()
        ],
    )


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/subscribe",
        vol.Required("list_id"): str,
    }
)
@callback
def ws_subscribe(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict,
) -> None:
    list_id = msg["list_id"]
    manager = _get_manager(hass, list_id)
    if not manager:
        connection.send_error(
            msg["id"], "not_found", f"No shopping list with id '{list_id}'"
        )
        return

    @callback
    def _push(snap: dict[str, Any]) -> None:
        connection.send_message(websocket_api.event_message(msg["id"], snap))

    manager.subscribers.append(_push)

    def _unsub() -> None:
        try:
            manager.subscribers.remove(_push)
        except ValueError:
            pass

    connection.subscriptions[msg["id"]] = _unsub
    connection.send_result(msg["id"])
    _push(manager.snapshot())


# --- items ---


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/add",
        vol.Required("list_id"): str,
        vol.Required("summary"): str,
    }
)
@websocket_api.async_response
async def ws_add(hass, connection, msg):
    manager = _ensure_manager(connection, msg, hass)
    if not manager:
        return
    summary = (msg["summary"] or "").strip()
    if not summary:
        connection.send_error(msg["id"], "invalid_summary", "Summary required")
        return
    item = await manager.add_item(summary)
    connection.send_result(msg["id"], item)


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/add_or_increment",
        vol.Required("list_id"): str,
        vol.Required("summary"): str,
    }
)
@websocket_api.async_response
async def ws_add_or_increment(hass, connection, msg):
    manager = _ensure_manager(connection, msg, hass)
    if not manager:
        return
    summary = (msg["summary"] or "").strip()
    if not summary:
        connection.send_error(msg["id"], "invalid_summary", "Summary required")
        return
    item = await manager.add_or_increment(summary)
    connection.send_result(msg["id"], item)


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/add_many",
        vol.Required("list_id"): str,
        vol.Required("summaries"): [str],
        vol.Optional("skip_duplicates", default=True): bool,
        # Shown in the undo label, e.g. the recipe's name.
        vol.Optional("label"): str,
    }
)
@websocket_api.async_response
async def ws_add_many(hass, connection, msg):
    manager = _ensure_manager(connection, msg, hass)
    if not manager:
        return
    added = await manager.add_many(
        msg["summaries"],
        skip_duplicates=msg.get("skip_duplicates", True),
        label=msg.get("label"),
    )
    connection.send_result(msg["id"], {"added": added, "count": len(added)})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/update",
        vol.Required("list_id"): str,
        vol.Required("uid"): str,
        vol.Optional("summary"): str,
        vol.Optional("status"): vol.In(["needs_action", "completed"]),
    }
)
@websocket_api.async_response
async def ws_update(hass, connection, msg):
    manager = _ensure_manager(connection, msg, hass)
    if not manager:
        return
    ok = await manager.update_item(
        msg["uid"], summary=msg.get("summary"), status=msg.get("status")
    )
    if not ok:
        connection.send_error(msg["id"], "not_found", "Item not found")
        return
    connection.send_result(msg["id"])


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/remove",
        vol.Required("list_id"): str,
        vol.Required("uid"): str,
    }
)
@websocket_api.async_response
async def ws_remove(hass, connection, msg):
    manager = _ensure_manager(connection, msg, hass)
    if not manager:
        return
    ok = await manager.remove_item(msg["uid"])
    if not ok:
        connection.send_error(msg["id"], "not_found", "Item not found")
        return
    connection.send_result(msg["id"])


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/move",
        vol.Required("list_id"): str,
        vol.Required("uid"): str,
        vol.Optional("before_uid"): vol.Any(str, None),
    }
)
@websocket_api.async_response
async def ws_move(hass, connection, msg):
    manager = _ensure_manager(connection, msg, hass)
    if not manager:
        return
    ok = await manager.move_item(msg["uid"], msg.get("before_uid"))
    if not ok:
        connection.send_error(msg["id"], "not_found", "Item not found")
        return
    connection.send_result(msg["id"])


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/clear_completed",
        vol.Required("list_id"): str,
    }
)
@websocket_api.async_response
async def ws_clear_completed(hass, connection, msg):
    manager = _ensure_manager(connection, msg, hass)
    if not manager:
        return
    removed = await manager.clear_completed()
    connection.send_result(msg["id"], {"removed": removed})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/undo",
        vol.Required("list_id"): str,
    }
)
@websocket_api.async_response
async def ws_undo(hass, connection, msg):
    manager = _ensure_manager(connection, msg, hass)
    if not manager:
        return
    result = await manager.undo()
    if result is None:
        connection.send_error(msg["id"], "nothing_to_undo", "There is nothing to undo")
        return
    connection.send_result(msg["id"], result)


# --- quick-add tiles ---


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/quick_add/create",
        vol.Required("list_id"): str,
        vol.Required("name"): str,
        vol.Optional("icon"): str,
        vol.Optional("color"): str,
    }
)
@websocket_api.async_response
async def ws_quick_add_create(hass, connection, msg):
    manager = _ensure_manager(connection, msg, hass)
    if not manager:
        return
    name = (msg["name"] or "").strip()
    if not name:
        connection.send_error(msg["id"], "invalid_name", "Name required")
        return
    tile = await manager.add_quick_add(
        name=name, icon=msg.get("icon"), color=msg.get("color")
    )
    connection.send_result(msg["id"], tile)


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/quick_add/update",
        vol.Required("list_id"): str,
        vol.Required("uid"): str,
        vol.Optional("name"): str,
        vol.Optional("icon"): str,
        vol.Optional("color"): str,
    }
)
@websocket_api.async_response
async def ws_quick_add_update(hass, connection, msg):
    manager = _ensure_manager(connection, msg, hass)
    if not manager:
        return
    patch = {k: msg[k] for k in ("name", "icon", "color") if k in msg}
    ok = await manager.update_quick_add(msg["uid"], **patch)
    if not ok:
        connection.send_error(msg["id"], "not_found", "Quick-add not found")
        return
    connection.send_result(msg["id"])


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/quick_add/remove",
        vol.Required("list_id"): str,
        vol.Required("uid"): str,
    }
)
@websocket_api.async_response
async def ws_quick_add_remove(hass, connection, msg):
    manager = _ensure_manager(connection, msg, hass)
    if not manager:
        return
    ok = await manager.remove_quick_add(msg["uid"])
    if not ok:
        connection.send_error(msg["id"], "not_found", "Quick-add not found")
        return
    connection.send_result(msg["id"])


# --- recipes ---


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/recipe/create",
        vol.Required("list_id"): str,
        vol.Required("name"): str,
        vol.Optional("icon"): str,
        vol.Optional("color"): str,
        vol.Optional("ingredients", default=list): [str],
    }
)
@websocket_api.async_response
async def ws_recipe_create(hass, connection, msg):
    manager = _ensure_manager(connection, msg, hass)
    if not manager:
        return
    name = (msg["name"] or "").strip()
    if not name:
        connection.send_error(msg["id"], "invalid_name", "Name required")
        return
    recipe = await manager.add_recipe(
        name=name,
        icon=msg.get("icon"),
        color=msg.get("color"),
        ingredients=msg.get("ingredients", []),
    )
    connection.send_result(msg["id"], recipe)


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/recipe/update",
        vol.Required("list_id"): str,
        vol.Required("uid"): str,
        vol.Optional("name"): str,
        vol.Optional("icon"): str,
        vol.Optional("color"): str,
        vol.Optional("ingredients"): [str],
    }
)
@websocket_api.async_response
async def ws_recipe_update(hass, connection, msg):
    manager = _ensure_manager(connection, msg, hass)
    if not manager:
        return
    patch = {
        k: msg[k]
        for k in ("name", "icon", "color", "ingredients")
        if k in msg
    }
    ok = await manager.update_recipe(msg["uid"], **patch)
    if not ok:
        connection.send_error(msg["id"], "not_found", "Recipe not found")
        return
    connection.send_result(msg["id"])


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/recipe/remove",
        vol.Required("list_id"): str,
        vol.Required("uid"): str,
    }
)
@websocket_api.async_response
async def ws_recipe_remove(hass, connection, msg):
    manager = _ensure_manager(connection, msg, hass)
    if not manager:
        return
    ok = await manager.remove_recipe(msg["uid"])
    if not ok:
        connection.send_error(msg["id"], "not_found", "Recipe not found")
        return
    connection.send_result(msg["id"])


# --- AI sort (OpenRouter) ---


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/ai/config"})
@websocket_api.async_response
async def ws_ai_config(hass, connection, msg):
    """Keys + whether OpenRouter is set up. Never returns the API key."""
    settings = async_get_ai_settings(hass)
    connection.send_result(msg["id"], settings.public())


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/ai_sort",
        vol.Required("list_id"): str,
        vol.Required("key"): str,
    }
)
@websocket_api.async_response
async def ws_ai_sort(hass, connection, msg):
    manager = _ensure_manager(connection, msg, hass)
    if not manager:
        return
    try:
        result = await manager.ai_sort(hass, msg["key"])
    except AiSortError as err:
        if err.detail:
            connection.send_error(
                msg["id"],
                err.code,
                err.message,
                translation_domain=DOMAIN,
                translation_key=err.code,
                translation_placeholders={"detail": err.detail},
            )
        else:
            connection.send_error(msg["id"], err.code, err.message)
        return
    connection.send_result(msg["id"], result)


# ---------------------------------------------------------------------------
# Bundle the Lovelace card with the integration: serve it as a static file
# and auto-register it as a Lovelace resource.
# ---------------------------------------------------------------------------


async def _async_register_static(hass: HomeAssistant) -> None:
    domain_data = _domain_data(hass)
    if domain_data.get("static_registered"):
        return
    static_dir = Path(__file__).parent / "lovelace"
    if not static_dir.is_dir():
        _LOGGER.warning("Bundled Lovelace dir missing at %s", static_dir)
        return
    try:
        await hass.http.async_register_static_paths(
            [
                StaticPathConfig(
                    url_path=CARD_STATIC_URL_BASE,
                    path=str(static_dir),
                    cache_headers=False,
                )
            ]
        )
        domain_data["static_registered"] = True
        _LOGGER.debug(
            "Serving Intelligent Shopping List cards from %s at %s",
            static_dir,
            CARD_STATIC_URL_BASE,
        )
    except Exception:  # pragma: no cover
        _LOGGER.exception("Failed to register card static path")


async def _async_get_resources(
    hass: HomeAssistant,
) -> ResourceStorageCollection | None:
    """The dashboard resources, loaded; None if they are managed in YAML."""
    lovelace = hass.data.get("lovelace")
    resources = getattr(lovelace, "resources", None)
    if not isinstance(resources, ResourceStorageCollection):
        return None
    await resources.async_get_info()  # loads them on first use
    return resources


async def _async_register_card_resource(hass: HomeAssistant) -> None:
    """Add the cards to the dashboard resources, or update their version."""
    target_url = f"{CARD_RESOURCE_URL}?v={CARD_VERSION}"
    try:
        async with _domain_data(hass)["resource_lock"]:
            if (resources := await _async_get_resources(hass)) is None:
                return
            registered = False
            for item in list(resources.async_items()):
                url = item.get("url") or ""
                base = url.split("?", 1)[0]
                if base == CARD_RESOURCE_URL:
                    if url != target_url:
                        await resources.async_update_item(
                            item["id"], {"url": target_url}
                        )
                    registered = True
                elif base.endswith(f"/{CARD_FILENAME}"):
                    # A copy from before the cards were bundled.
                    await resources.async_delete_item(item["id"])
            if not registered:
                await resources.async_create_item(
                    {"res_type": "module", "url": target_url}
                )
                _LOGGER.info("Registered the card resource %s", target_url)
    except Exception:  # pragma: no cover
        _LOGGER.exception("Failed to auto-register Lovelace resource")


async def _async_unregister_card_resource(hass: HomeAssistant) -> None:
    """Remove the dashboard resource when the last list is deleted."""
    try:
        async with _domain_data(hass)["resource_lock"]:
            if (resources := await _async_get_resources(hass)) is None:
                return
            for item in list(resources.async_items()):
                if (item.get("url") or "").split("?", 1)[0] == CARD_RESOURCE_URL:
                    await resources.async_delete_item(item["id"])
    except Exception:  # pragma: no cover
        _LOGGER.exception("Failed to remove the Lovelace resource")
