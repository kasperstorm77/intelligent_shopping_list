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

Optional "AI sort" (see ai.py) puts a list's open items in the sections of a
shop. The shops, which one each list is sorted for, and the OpenRouter settings
are a config entry of their own, next to the lists' entries: a list never holds
AI settings, and works without them.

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
from datetime import datetime
from pathlib import Path
from typing import Any

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.components.lovelace.resources import ResourceStorageCollection
from homeassistant.config_entries import (
    SOURCE_IMPORT,
    ConfigEntry,
    ConfigEntryState,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.event import async_track_time_change
from homeassistant.util import dt as dt_util, slugify

from .ai import (
    AiSettings,
    AiSortError,
    async_classify,
    async_get_ai_entry,
    async_get_ai_settings,
    is_ai_entry,
    legacy_ai_store,
    next_rev,
    section_names,
    shop_name,
)
from .const import (
    AUTO_CLEAR_HOUR,
    CARD_FILENAME,
    CARD_RESOURCE_URL,
    CARD_STATIC_URL_BASE,
    CARD_VERSION,
    CONF_AI_API_KEY,
    CONF_AI_REMOVED_FROM,
    CONF_AI_LISTS,
    CONF_AI_SORT,
    CONF_AUTO_CLEAR,
    CONF_AUTO_CLEAR_DAYS,
    CONF_AUTO_REGISTER_RESOURCE,
    CONF_COMPLETED_LIMIT,
    CONF_LANGUAGE,
    CONF_NAME,
    CONF_SHOP,
    CONF_SHOW_COMPLETED,
    CONF_SHOW_SECTIONS,
    CONF_STORAGE_KEY,
    CONF_UNDO_LIMIT,
    CONFIG_ENTRY_MINOR_VERSION,
    DEFAULT_AUTO_CLEAR,
    DEFAULT_AUTO_CLEAR_DAYS,
    DEFAULT_COMPLETED_LIMIT,
    DEFAULT_LANGUAGE,
    DEFAULT_SHOW_COMPLETED,
    DEFAULT_UNDO_LIMIT,
    DOMAIN,
    LANGUAGES,
    MAX_UNDO_LIMIT,
    MIN_UNDO_LIMIT,
    REMOVED_KEEP_DAYS,
    REMOVED_KEEP_MAX,
    STORAGE_PATH_TEMPLATE,
)
from .amounts import set_summary, split_count, split_item, split_total
from .store import IntelligentShoppingListStore

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list = []  # No HA entities — fully separate from the todo platform.

# Set up from the UI only; no YAML configuration.
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

def _format_count(count: int, base: str) -> str:
    return base if count <= 1 else f"{count}× {base}"


def _new_item(summary: str, uid: str | None = None) -> dict[str, Any]:
    return set_summary(
        {"uid": uid or uuid.uuid4().hex, "status": "needs_action"}, summary
    )


def _name_key(name: str) -> str:
    """How items are recognised as the same thing; the card does it alike."""
    return " ".join(name.lower().split())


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
    cleared: str | None = None  # date completed items were last cleared
    # {shop: {item name: {"section", "manual"?, "rev"}}}, see store.py
    sections: dict[str, dict[str, dict[str, Any]]] = field(default_factory=dict)
    # The shops, and which one this list is sorted for
    settings: Callable[[], AiSettings] = lambda: AiSettings(group_entries=[])
    # For devices that sync with the list, see store.py
    rev: int = 0
    removed: dict[str, dict[str, Any]] = field(default_factory=dict)
    removed_from: int = 0
    # {uid: (summary, status)} at the last change, to see what the next one did
    _seen: dict[str, tuple[Any, Any]] = field(default_factory=dict)
    # {(shop, item name): (section, rev)}, likewise
    _seen_places: dict[tuple[str, str], tuple[Any, int]] = field(default_factory=dict)
    ai_busy: bool = False
    # Newest last. Entries:
    #   {"kind": "restore", "old": {uid: {field: old value or None}}, "info"}
    #   {"kind": "remove",  "uids": [...added uids], "info"}
    #   {"kind": "replace", "uids": [...new uids], "old": [(index, item)], "info"}
    #   {"kind": "put_back", "to": items|quick_add|recipes, "old": [(index, it)], "info"}
    # and each has an "id", to undo that one and not the newest.
    # `info` describes the action for the card, which words it in its own
    # language: {"action": complete|uncomplete|rename|edit|quick_add|
    # quick_add_increment|recipe|add_many|remove|remove_quick_add|remove_recipe,
    # "name", "new_name", "label", "count"}.
    undo_stack: list[dict[str, Any]] = field(default_factory=list)
    undo_limit: int = DEFAULT_UNDO_LIMIT
    show_completed: bool = DEFAULT_SHOW_COMPLETED
    completed_limit: int = DEFAULT_COMPLETED_LIMIT  # rows before "Show more"
    language: str = DEFAULT_LANGUAGE

    # ------------------------------------------------------------------
    # Snapshot / persistence / pub-sub
    # ------------------------------------------------------------------

    def _sections_of(
        self, item: dict[str, Any], shops: dict[str, list[str]]
    ) -> dict[str, str]:
        """The item's section per shop; one that was deleted doesn't count."""
        name = _name_key(item["name"])
        found = {
            shop: (self.sections.get(shop, {}).get(name) or {}).get("section")
            for shop in shops
        }
        return {shop: sec for shop, sec in found.items() if sec in shops[shop]}

    def _sections_rev(self, item: dict[str, Any]) -> int | None:
        """When the item last got another section; None if it never had one."""
        name = _name_key(item["name"])
        revs = [p[name]["rev"] for p in self.sections.values() if name in p]
        return max(revs, default=None)

    def snapshot(self) -> dict[str, Any]:
        settings = self.settings()
        shops = settings.groups
        return {
            "name": self.name,
            "language": self.language,
            "show_completed": self.show_completed,
            "completed_limit": self.completed_limit,
            "undo": self.undo_info(),
            "rev": self.rev,
            # Only for subscriptions that ask for them, see ws_subscribe.
            "removed": self.removed,
            "removed_from": self.removed_from,
            "sections": shops,
            "shops_renamed": settings.renamed,
            # None: there are no shops here, as OpenRouter AI isn't set up (or
            # not yet, while Home Assistant starts).
            "shops_rev": settings.shops_rev if settings.configured else None,
            "shops_removed": settings.removed,
            "shops_removed_from": (
                settings.removed_from if settings.configured else None
            ),
            "shop_setup": settings.list_setup(self.storage_key),
            "items": [
                {
                    **i,
                    **({"sections": found} if found else {}),
                    **({"sections_rev": rev} if rev else {}),
                }
                for i in self.items
                for found, rev in [(self._sections_of(i, shops), self._sections_rev(i))]
            ],
            # Tiles and ingredients are stored as text and split here, so the
            # cards show them the same way as items on the list.
            "quick_add": [
                {**t, "item": split_item(t.get("name") or "")} for t in self.quick_add
            ],
            "recipes": [
                {
                    **r,
                    "ingredients": list(r.get("ingredients") or []),
                    "items": [
                        {"summary": s, **split_item(s)}
                        for s in r.get("ingredients") or []
                    ],
                }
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

    # ------------------------------------------------------------------
    # Revisions
    #
    # Every change passes `_persist`, so what it did to the items is found
    # here by comparing, whichever action it was (undo and clearing too).
    # ------------------------------------------------------------------

    def next_rev(self) -> int:
        self.rev = next_rev(self.rev)
        return self.rev

    def loaded(self) -> bool:
        """Start from what was in the file; True if that must be saved.

        The list gets a new rev, the items keep theirs. Without a `rev`, the
        file is new or was last written by a version before 3.9.0.
        """
        known = bool(self.rev)
        rev = self.next_rev()
        for item in self.items:
            item.setdefault("uid", uuid.uuid4().hex)
        if not known:
            self.removed = {}
            self.removed_from = rev
            for item in self.items:
                item["rev"] = rev
        self._seen = self._state()
        no_rev = [p for _, p in self._places() if "rev" not in p]
        for place in no_rev:
            place["rev"] = rev
        self._seen_places = self._places_state()
        return not known or bool(no_rev)

    def _state(self) -> dict[str, tuple[Any, Any]]:
        return {i["uid"]: (i.get("summary"), i.get("status")) for i in self.items}

    def _places(self) -> list[tuple[tuple[str, str], dict[str, Any]]]:
        return [
            ((shop, name), place)
            for shop, places in self.sections.items()
            for name, place in places.items()
        ]

    def _places_state(self) -> dict[tuple[str, str], tuple[Any, int]]:
        return {key: (p["section"], p["rev"]) for key, p in self._places()}

    def _stamp(self) -> None:
        rev = self.next_rev()
        for key, place in self._places():
            section, since = self._seen_places.get(key, (None, 0))
            place["rev"] = since if since and section == place["section"] else rev
        self._seen_places = self._places_state()
        now = self._state()
        for item in self.items:
            if self._seen.get(item["uid"]) != now[item["uid"]]:
                item["rev"] = rev
            self.removed.pop(item["uid"], None)
        for uid, (_, status) in self._seen.items():
            if uid not in now:
                self.removed[uid] = {"rev": rev, "done": status == "completed"}
        self._seen = now
        # Oldest first, as removals are added at the end.
        old = rev - REMOVED_KEEP_DAYS * 24 * 60 * 60 * 1000
        for uid, entry in list(self.removed.items()):
            if entry["rev"] > old and len(self.removed) <= REMOVED_KEEP_MAX:
                break
            self.removed_from = max(self.removed_from, entry["rev"])
            del self.removed[uid]

    async def _persist(self) -> None:
        self._stamp()
        await self.store.async_save(
            {
                "items": self.items,
                "quick_add": self.quick_add,
                "recipes": self.recipes,
                "cleared": self.cleared,
                "sections": self.sections,
                "rev": self.rev,
                "removed": self.removed,
                "removed_from": self.removed_from,
            }
        )
        self.notify()

    # ------------------------------------------------------------------
    # Undo
    #
    # Recorded: completion toggles and renames (`update_item`), quick-add
    # (`add_or_increment`: removes a new item / restores the old count),
    # recipe adds (`add_many`: removes exactly the items it added), and removed
    # items, tiles and recipes (`_take_out`: puts them back). Undo is
    # last-in-first-out, unless a card offers to undo what it just removed, and
    # only ever reverts what the recorded action itself changed.
    # ------------------------------------------------------------------

    def _push_undo(self, entry: dict[str, Any]) -> str:
        entry["id"] = uuid.uuid4().hex
        self.undo_stack.append(entry)
        del self.undo_stack[: -self.undo_limit]
        return entry["id"]

    async def _take_out(
        self, kind: str, uids: list[str], action: str, label: str | None = None
    ) -> str | None:
        """Remove from `items`, `quick_add` or `recipes`, as one undo step.

        Returns the step's id; None if there was nothing to remove.
        """
        current: list[dict[str, Any]] = getattr(self, kind)
        old = [(n, i) for n, i in enumerate(current) if i.get("uid") in uids]
        if not old:
            return None
        setattr(self, kind, [i for i in current if i.get("uid") not in uids])
        first = old[0][1]
        name = (label or "").strip() or first.get("summary") or first.get("name")
        step = self._push_undo({
            "kind": "put_back",
            "to": kind,
            "old": old,
            "info": {"action": action, "name": name},
        })
        await self._persist()
        return step

    def undo_info(self) -> dict[str, Any]:
        top = self.undo_stack[-1] if self.undo_stack else None
        return {
            "count": len(self.undo_stack),
            "limit": self.undo_limit,
            "next": dict(top["info"]) if top else None,
        }

    async def undo(self, step: str | None = None) -> dict[str, Any] | None:
        """Revert the newest recorded action, or `step`; None if there is none."""
        entry = next(
            (e for e in reversed(self.undo_stack) if step in (None, e["id"])), None
        )
        if entry is None:
            return None
        self.undo_stack.remove(entry)
        applied = 0
        if entry["kind"] == "restore":
            for item in self.items:
                if fields := entry["old"].get(item.get("uid")):
                    for key, value in fields.items():
                        if value is None:
                            item.pop(key, None)
                        else:
                            item[key] = value
                    set_summary(item, item.get("summary") or "")
                    applied += 1
        elif entry["kind"] == "remove":
            uids = set(entry["uids"])
            before = len(self.items)
            self.items = [i for i in self.items if i.get("uid") not in uids]
            applied = before - len(self.items)
        elif entry["kind"] == "replace":
            uids = set(entry["uids"])
            left = [i for i in self.items if i.get("uid") not in uids]
            # Gone since: leave the list as it is.
            if len(left) < len(self.items):
                for index, item in entry["old"]:
                    left.insert(index, item)
                self.items = left
                applied = len(entry["old"])
        elif entry["kind"] == "put_back":
            left = list(getattr(self, entry["to"]))
            there = {i.get("uid") for i in left}
            for index, item in entry["old"]:
                if item["uid"] not in there:
                    left.insert(index, item)
                    applied += 1
            setattr(self, entry["to"], left)
        # Persist/notify even if nothing applied: the history count changed.
        await self._persist()
        return {"undone": dict(entry["info"]), "applied": applied}

    # ------------------------------------------------------------------
    # Items (the list itself)
    # ------------------------------------------------------------------

    def item(self, uid: str) -> dict[str, Any] | None:
        return next((i for i in self.items if i.get("uid") == uid), None)

    async def add_item(self, summary: str, uid: str | None = None) -> dict[str, Any]:
        item = _new_item(summary, uid)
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
        _, base_in = split_count(summary)
        if not base_in:
            raise ValueError("empty summary")
        base_lc = base_in.lower()
        for it in self.items:
            if it.get("status") == "completed":
                continue
            cur_count, cur_base = split_count(it.get("summary") or "")
            if cur_base.lower() == base_lc:
                prev = it.get("summary") or ""
                set_summary(it, _format_count(cur_count + 1, cur_base))
                self._push_undo({
                    "kind": "restore",
                    "old": {it["uid"]: {"summary": prev}},
                    "info": {
                        "action": "quick_add_increment",
                        "name": cur_base,
                        "new_name": it["summary"],
                    },
                })
                await self._persist()
                return it
        item = _new_item(_format_count(1, base_in))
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
                i["name"].lower()
                for i in self.items
                if i.get("status") != "completed"
            }
            if skip_duplicates
            else set()
        )
        label = (label or "").strip()
        added: list[dict[str, Any]] = []
        for summary in summaries:
            s = (summary or "").strip()
            if not s:
                continue
            # An amount is always added to what is there; "salt" without one
            # is only needed once.
            fields = split_item(s)
            name = fields["name"].lower()
            if skip_duplicates and name in existing and "amount" not in fields:
                continue
            item = _new_item(s)
            self.items.append(item)
            existing.add(name)
            added.append(item)
        if added:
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
                    set_summary(it, summary)
                if status is not None and status != it.get("status"):
                    fields["status"] = it.get("status")
                    fields["batch"] = it.pop("batch", None)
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
                        {"kind": "restore", "old": {uid: fields}, "info": info}
                    )
                await self._persist()
                return True
        return False

    async def set_status(
        self, uids: list[str], status: str, *, label: str | None = None
    ) -> int:
        """Check items off, or back on, as one undo step.

        For a card row that stands for several items; `label` is its text.
        Checked off together, they stay one row (`batch`), so one more tap
        brings back exactly what was there.
        """
        wanted = set(uids)
        changed = [
            i for i in self.items if i.get("uid") in wanted and i.get("status") != status
        ]
        if changed:
            self._push_undo({
                "kind": "restore",
                "old": {
                    i["uid"]: {"status": i.get("status"), "batch": i.get("batch")}
                    for i in changed
                },
                "info": {
                    "action": "complete" if status == "completed" else "uncomplete",
                    "name": (label or "").strip() or changed[0].get("summary") or "",
                },
            })
            batch = uuid.uuid4().hex
            for item in changed:
                item["status"] = status
                item.pop("batch", None)
                if status == "completed" and len(changed) > 1:
                    item["batch"] = batch
            await self._persist()
        return len(changed)

    async def replace_items(
        self, uids: list[str], text: str, *, label: str | None = None
    ) -> int:
        """Give a card row that stands for several items a new text.

        "2.4 l + 1× milk" takes an item per amount. The first item stays in
        place with its uid; the ones not needed any more go. One undo step.
        """
        wanted = set(uids)
        old = [(n, i) for n, i in enumerate(self.items) if i.get("uid") in wanted]
        if not old:
            return 0
        first = old[0][1]
        new = [
            set_summary({"uid": uuid.uuid4().hex, "status": first["status"]}, part)
            for part in split_total(text)
        ]
        new[0]["uid"] = first["uid"]
        self.items = [
            item
            for i in self.items
            for item in (
                new if i is first else [] if i.get("uid") in wanted else [i]
            )
        ]
        self._push_undo({
            "kind": "replace",
            "uids": [i["uid"] for i in new],
            "old": old,
            "info": {
                "action": "rename",
                "name": (label or "").strip() or first["summary"],
                "new_name": text,
            },
        })
        await self._persist()
        return len(new)

    async def move_items(
        self,
        uids: list[str],
        before_uid: str | None = None,
        *,
        shop: str | None = None,
        section: str | None = None,
    ) -> bool:
        """Move the items `uids` so they sit directly before `before_uid`.

        `before_uid=None` moves them to the end. Positioning relative to a
        neighbour (rather than an absolute index) stays correct when the
        card hides completed items or another client edits concurrently.
        One of their own uids leaves them where they are.

        With `shop`, they also belong in that shop's `section` from now on
        (None: in none), and so does everything else with their name.
        """
        changed = False
        if shop is not None:
            places = self.sections.setdefault(shop, {})
            place = {"section": section, "manual": True}
            for item in self.items:
                if item.get("uid") in uids:
                    name = _name_key(item["name"])
                    changed = changed or places.get(name) != place
                    places[name] = place
        return await self._move("items", uids, before_uid, changed=changed)

    async def move_quick_add(self, uid: str, before_uid: str | None = None) -> bool:
        return await self._move("quick_add", [uid], before_uid)

    async def move_recipe(self, uid: str, before_uid: str | None = None) -> bool:
        return await self._move("recipes", [uid], before_uid)

    async def _move(
        self,
        kind: str,
        uids: list[str],
        before_uid: str | None,
        *,
        changed: bool = False,
    ) -> bool:
        current: list[dict[str, Any]] = getattr(self, kind)
        moving = [i for i in current if i.get("uid") in uids]
        if not moving:
            return False
        if before_uid not in uids:
            rest = [i for i in current if i.get("uid") not in uids]
            idx = next(
                (n for n, i in enumerate(rest) if i.get("uid") == before_uid),
                len(rest),
            )
            rest[idx:idx] = moving
            if [i.get("uid") for i in rest] != [i.get("uid") for i in current]:
                setattr(self, kind, rest)
                changed = True
        if changed:
            await self._persist()
        return True

    async def ai_sort(self, hass: HomeAssistant, key: str) -> dict[str, int]:
        """Group the open items by `key`'s values using the OpenRouter model.

        Only the order changes, and the sections are remembered. What was put
        in a section by hand stays there; the model classifies the rest. The
        reorder itself is deterministic and verified before saving (see
        `_apply_group_order`).
        """
        if self.ai_busy:
            raise AiSortError("busy", "An AI sort is already running for this list")
        self.ai_busy = True
        try:
            settings = async_get_ai_settings(hass)
            groups = settings.groups.get(key) or []

            def by_hand(name: str) -> bool:
                place = self.sections.get(key, {}).get(name) or {}
                return bool(place.get("manual")) and (
                    place["section"] is None or place["section"] in groups
                )

            # The amount ("2× Mælk") is noise for classification, and a name
            # is only asked about once.
            names: dict[str, str] = {}
            for i in self.items:
                if i.get("status") != "completed":
                    names.setdefault(_name_key(i["name"]), i["name"])
            asked = [n for n in names if not by_hand(n)]
            by_index = await async_classify(
                hass, settings, key, [names[n] for n in asked]
            )
            # The list may have changed during the call; apply to what's
            # there now (new items simply count as unmatched).
            places = self.sections.setdefault(key, {})
            before = dict(places)
            for idx, group in by_index.items():
                if by_hand(asked[idx]):
                    continue
                if group is None:
                    places.pop(asked[idx], None)
                else:
                    places[asked[idx]] = {"section": groups[group]}
            ranks = {
                i["uid"]: groups.index(section)
                for i in self.items
                if (section := self._sections_of(i, {key: groups}).get(key))
            }
            return await self._apply_group_order(
                ranks, len(groups), save=places != before
            )
        finally:
            self.ai_busy = False

    async def _apply_group_order(
        self, ranks: dict[str, int | None], n_groups: int, *, save: bool = False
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
            save = True
        if save:
            await self._persist()
        return {
            "sorted": len(active),
            "matched": matched,
            "unmatched": len(active) - matched,
        }

    async def remove_items(
        self, uids: list[str], *, label: str | None = None
    ) -> str | None:
        return await self._take_out("items", uids, "remove", label)

    async def clear_completed(self) -> int:
        before = len(self.items)
        self.items = [i for i in self.items if i.get("status") != "completed"]
        removed = before - len(self.items)
        today = dt_util.now().date().isoformat()
        if removed or self.cleared != today:
            self.cleared = today
            await self._persist()
        return removed

    async def auto_clear(self, days: int) -> int:
        """Clear completed items if the last time is `days` days ago.

        The first call only starts the count, so an update never empties a
        list at once.
        """
        today = dt_util.now().date()
        last = dt_util.parse_date(self.cleared or "")
        if last is None:
            self.cleared = today.isoformat()
            await self._persist()
            return 0
        if (today - last).days < days:
            return 0
        return await self.clear_completed()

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

    async def remove_quick_add(self, uid: str) -> str | None:
        return await self._take_out("quick_add", [uid], "remove_quick_add")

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

    async def remove_recipe(self, uid: str) -> str | None:
        return await self._take_out("recipes", [uid], "remove_recipe")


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


@callback
def _notify_lists(hass: HomeAssistant) -> None:
    for manager in _domain_data(hass)["managers"].values():
        manager.next_rev()
        manager.notify()


async def async_save_shops(
    hass: HomeAssistant,
    entry: ConfigEntry,
    settings: AiSettings,
    old: str | None = None,
    new: str = "",
    renamed: dict[str, str] | None = None,
) -> None:
    """Save the shops, and let the items come along on every list.

    `old` and `new` are the shop's name before and after, and `renamed` is
    {old section: new section}.
    """
    before = AiSettings.from_mapping(entry.options)
    if settings.group_entries != before.group_entries:
        settings = settings.changed_from(before)
    hass.config_entries.async_update_entry(
        entry, options={**entry.options, **settings.options()}
    )
    renamed = renamed or {}
    for manager in list(_domain_data(hass)["managers"].values()):
        before = manager.sections.get(old)
        if not before:
            continue
        after = {
            name: {**place, "section": renamed.get(place["section"], place["section"])}
            for name, place in before.items()
        }
        if new != old or after != before:
            del manager.sections[old]
            manager.sections[new] = after
            await manager._persist()


async def _async_ai_updated(hass: HomeAssistant, entry: ConfigEntry) -> None:
    _notify_lists(hass)


async def async_setup_entry(
    hass: HomeAssistant, entry: IntelligentShoppingListConfigEntry
) -> bool:
    if is_ai_entry(entry):
        # Settings only; read live by async_get_ai_settings(). The lists show
        # the sections, so tell them when those come or change.
        entry.async_on_unload(
            entry.async_on_state_change(lambda: _notify_lists(hass))
        )
        if CONF_AI_REMOVED_FROM not in entry.options:  # from before 3.9.0
            settings = AiSettings.from_mapping(entry.options).begun()
            hass.config_entries.async_update_entry(
                entry, options={**entry.options, **settings.options()}
            )
        entry.async_on_unload(entry.add_update_listener(_async_ai_updated))
        return True

    storage_key = entry.data[CONF_STORAGE_KEY]
    name = entry.title  # follows a rename in Home Assistant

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
        items=[
            set_summary(i, i.get("summary") or "") for i in data.get("items", [])
        ],
        quick_add=list(data.get("quick_add", [])),
        recipes=list(data.get("recipes", [])),
        cleared=data.get("cleared"),
        rev=int(data.get("rev") or 0),
        removed=dict(data.get("removed") or {}),
        removed_from=int(data.get("removed_from") or 0),
        sections=dict(data.get("sections") or {}),
        settings=lambda: async_get_ai_settings(hass),
        subscribers=shared["subscribers"],
        undo_stack=shared["undo"],
        undo_limit=_undo_limit(entry.options.get(CONF_UNDO_LIMIT, DEFAULT_UNDO_LIMIT)),
        show_completed=entry.options.get(CONF_SHOW_COMPLETED, DEFAULT_SHOW_COMPLETED),
        completed_limit=entry.options.get(
            CONF_COMPLETED_LIMIT, DEFAULT_COMPLETED_LIMIT
        ),
        language=language if language in LANGUAGES else DEFAULT_LANGUAGE,
    )
    del manager.undo_stack[: -manager.undo_limit]  # a smaller limit applies now

    if manager.loaded():
        await manager._persist()

    entry.runtime_data = IntelligentShoppingListData(manager=manager)
    domain_data["managers"][storage_key] = manager
    _async_register_ws(hass)
    await _async_register_static(hass)
    # Cards still subscribed from before a reload get the new state at once
    # (e.g. a changed language).
    manager.notify()

    if entry.options.get(CONF_AUTO_REGISTER_RESOURCE, True):
        await _async_register_card_resource(hass)

    if entry.options.get(CONF_AUTO_CLEAR, DEFAULT_AUTO_CLEAR):
        days = int(entry.options.get(CONF_AUTO_CLEAR_DAYS, DEFAULT_AUTO_CLEAR_DAYS))
        if manager.cleared is None:
            await manager.auto_clear(days)

        async def _auto_clear(_now: datetime) -> None:
            if removed := await manager.auto_clear(days):
                _LOGGER.info("Cleared %d completed items from '%s'", removed, name)

        entry.async_on_unload(
            async_track_time_change(
                hass, _auto_clear, hour=AUTO_CLEAR_HOUR, minute=0, second=0
            )
        )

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
    else:
        _notify_lists(hass)  # the sections are gone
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
    if (ai := async_get_ai_entry(hass)) and key in ai.options.get(CONF_AI_LISTS, {}):
        # Or a new list with this name would start with the old one's shop.
        settings = AiSettings.from_mapping(ai.options).with_list(key, None)
        await async_save_shops(hass, ai, settings)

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
        ws_update_many,
        ws_replace,
        ws_split,
        ws_remove,
        ws_move,
        ws_clear_completed,
        ws_quick_add_create,
        ws_quick_add_update,
        ws_quick_add_remove,
        ws_quick_add_move,
        ws_recipe_create,
        ws_recipe_update,
        ws_recipe_remove,
        ws_recipe_move,
        ws_sections_update,
        ws_shop_add,
        ws_shop_rename,
        ws_shop_remove,
        ws_shop_setup_update,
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
        # For devices that sync: also send what was removed after this rev.
        vol.Optional("since"): int,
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
        snap = dict(snap)
        removed, complete_from = snap.pop("removed"), snap.pop("removed_from")
        if (since := msg.get("since")) is not None:
            snap["removed_from"] = complete_from
            snap["removed"] = {
                uid: entry for uid, entry in removed.items() if entry["rev"] > since
            }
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


def _changed_since(
    connection: websocket_api.ActiveConnection, msg: dict, manager: ListManager
) -> bool:
    """Refuse a change that was meant for an older version of the item."""
    item = manager.item(msg["uid"])
    if item is None or msg.get("if_rev") in (None, item["rev"]):
        return False
    connection.send_error(msg["id"], "changed", "The item was changed since")
    return True


def _rev_of(manager: ListManager, uid: str) -> int | None:
    """The rev of an item, or of its removal."""
    return (manager.item(uid) or manager.removed.get(uid) or {}).get("rev")


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/add",
        vol.Required("list_id"): str,
        vol.Required("summary"): str,
        # Made by the client, so that it can repeat an unanswered `add`.
        vol.Optional("uid"): vol.All(str, vol.Length(min=1, max=64)),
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
    uid = msg.get("uid")
    if uid in manager.removed:
        connection.send_error(msg["id"], "removed", "It was removed since")
        return
    item = (manager.item(uid) if uid else None) or await manager.add_item(summary, uid)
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
        vol.Optional("if_rev"): int,
    }
)
@websocket_api.async_response
async def ws_update(hass, connection, msg):
    manager = _ensure_manager(connection, msg, hass)
    if not manager:
        return
    if _changed_since(connection, msg, manager):
        return
    ok = await manager.update_item(
        msg["uid"], summary=msg.get("summary"), status=msg.get("status")
    )
    if not ok:
        connection.send_error(msg["id"], "not_found", "Item not found")
        return
    connection.send_result(msg["id"], {"rev": _rev_of(manager, msg["uid"])})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/update_many",
        vol.Required("list_id"): str,
        vol.Required("uids"): [str],
        vol.Required("status"): vol.In(["needs_action", "completed"]),
        # Shown in the undo label, e.g. "2.4 l milk".
        vol.Optional("label"): str,
    }
)
@websocket_api.async_response
async def ws_update_many(hass, connection, msg):
    manager = _ensure_manager(connection, msg, hass)
    if not manager:
        return
    count = await manager.set_status(
        msg["uids"], msg["status"], label=msg.get("label")
    )
    connection.send_result(msg["id"], {"count": count})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/replace",
        vol.Required("list_id"): str,
        vol.Required("uids"): [str],
        vol.Required("summary"): str,
        # The row's old text, shown in the undo label.
        vol.Optional("label"): str,
    }
)
@websocket_api.async_response
async def ws_replace(hass, connection, msg):
    manager = _ensure_manager(connection, msg, hass)
    if not manager:
        return
    summary = msg["summary"].strip()
    if not summary:
        connection.send_error(msg["id"], "invalid_summary", "Summary required")
        return
    count = await manager.replace_items(msg["uids"], summary, label=msg.get("label"))
    if not count:
        connection.send_error(msg["id"], "not_found", "Item not found")
        return
    connection.send_result(msg["id"], {"count": count})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/split",
        vol.Required("list_id"): str,
        vol.Required("text"): str,
    }
)
@callback
def ws_split(hass, connection, msg):
    """Read a line the way a list item is read, without saving anything."""
    connection.send_result(
        msg["id"],
        {"items": [{"summary": s, **split_item(s)} for s in split_total(msg["text"])]},
    )


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/remove",
        vol.Required("list_id"): str,
        # Several, for a card row that stands for several items.
        vol.Required("uid"): vol.Any(str, [str]),
        vol.Optional("label"): str,
        vol.Optional("if_rev"): int,  # for one item only
    }
)
@websocket_api.async_response
async def ws_remove(hass, connection, msg):
    manager = _ensure_manager(connection, msg, hass)
    if not manager:
        return
    if _changed_since(connection, msg, manager):
        return
    uids = msg["uid"] if isinstance(msg["uid"], list) else [msg["uid"]]
    step = await manager.remove_items(uids, label=msg.get("label"))
    if not step:
        connection.send_error(msg["id"], "not_found", "Item not found")
        return
    revs = [_rev_of(manager, uid) for uid in uids]
    connection.send_result(
        msg["id"], {"rev": max(r for r in revs if r), "undo_id": step}
    )


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/move",
        vol.Required("list_id"): str,
        # Several, for a card row that stands for several items.
        vol.Required("uid"): vol.Any(str, [str]),
        vol.Optional("before_uid"): vol.Any(str, None),
        # Also put it in this shop's section (null: in none).
        vol.Optional("key"): str,
        vol.Optional("section"): vol.Any(str, None),
    }
)
@websocket_api.async_response
async def ws_move(hass, connection, msg):
    manager = _ensure_manager(connection, msg, hass)
    if not manager:
        return
    shop, section = msg.get("key"), msg.get("section")
    if shop is not None:
        names = manager.settings().groups.get(shop)
        if names is None:
            connection.send_error(msg["id"], "unknown_key", "No such shop")
            return
        if section is not None and section not in names:
            connection.send_error(msg["id"], "invalid_section", "No such section")
            return
    uids = [msg["uid"]] if isinstance(msg["uid"], str) else msg["uid"]
    ok = await manager.move_items(
        uids, msg.get("before_uid"), shop=shop, section=section
    )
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
        vol.Optional("undo_id"): str,
    }
)
@websocket_api.async_response
async def ws_undo(hass, connection, msg):
    manager = _ensure_manager(connection, msg, hass)
    if not manager:
        return
    result = await manager.undo(msg.get("undo_id"))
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
    step = await manager.remove_quick_add(msg["uid"])
    if not step:
        connection.send_error(msg["id"], "not_found", "Quick-add not found")
        return
    connection.send_result(msg["id"], {"undo_id": step})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/quick_add/move",
        vol.Required("list_id"): str,
        vol.Required("uid"): str,
        vol.Optional("before_uid"): vol.Any(str, None),
    }
)
@websocket_api.async_response
async def ws_quick_add_move(hass, connection, msg):
    manager = _ensure_manager(connection, msg, hass)
    if not manager:
        return
    ok = await manager.move_quick_add(msg["uid"], msg.get("before_uid"))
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
    step = await manager.remove_recipe(msg["uid"])
    if not step:
        connection.send_error(msg["id"], "not_found", "Recipe not found")
        return
    connection.send_result(msg["id"], {"undo_id": step})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/recipe/move",
        vol.Required("list_id"): str,
        vol.Required("uid"): str,
        vol.Optional("before_uid"): vol.Any(str, None),
    }
)
@websocket_api.async_response
async def ws_recipe_move(hass, connection, msg):
    manager = _ensure_manager(connection, msg, hass)
    if not manager:
        return
    ok = await manager.move_recipe(msg["uid"], msg.get("before_uid"))
    if not ok:
        connection.send_error(msg["id"], "not_found", "Recipe not found")
        return
    connection.send_result(msg["id"])


# --- shop sections (kept in the OpenRouter AI entry, shared by all lists) ---


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/sections/update",
        vol.Required("key"): str,
        # All of the shop's sections, in order.
        vol.Required("sections"): [str],
        # {old name: new name}, so items stay in a section that is renamed.
        vol.Optional("renamed", default=dict): {str: str},
        vol.Optional("if_rev"): int,
    }
)
@websocket_api.async_response
async def ws_sections_update(hass, connection, msg):
    key = msg["key"]
    entry = async_get_ai_entry(hass)
    settings = async_get_ai_settings(hass)
    if entry is None or key not in settings.groups:
        connection.send_error(msg["id"], "unknown_key", "No such shop")
        return
    names = section_names(msg["sections"])
    if names is None:
        connection.send_error(
            msg["id"], "invalid_sections", "At least one section, without commas"
        )
        return
    if names != settings.groups[key]:  # or it was done already
        if _shops_changed_since(connection, msg, settings):
            return
        changed = settings.with_shop(key, key, names)
        await async_save_shops(hass, entry, changed, key, key, msg["renamed"])
    _send_shop(hass, connection, msg, {"sections": names})


def _shops_changed_since(
    connection: websocket_api.ActiveConnection, msg: dict, settings: AiSettings
) -> bool:
    """Refuse a change that was meant for older shops."""
    if msg.get("if_rev") in (None, settings.shops_rev):
        return False
    connection.send_error(msg["id"], "changed", "The shops were changed since")
    return True


def _send_shop(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict,
    result: dict[str, Any],
) -> None:
    rev = async_get_ai_settings(hass).shops_rev
    connection.send_result(msg["id"], {**result, "shops_rev": rev})


def _shops_entry(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict
) -> tuple[ConfigEntry, AiSettings] | None:
    """Where the shops are kept, or an error if OpenRouter AI isn't set up."""
    entry = async_get_ai_entry(hass)
    if entry is None or entry.state is not ConfigEntryState.LOADED:
        connection.send_error(msg["id"], "not_configured", "OpenRouter AI is not set up")
        return None
    return entry, async_get_ai_settings(hass)


# Several devices may ask for the same thing: the second time changes nothing.


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/shop/add",
        vol.Required("name"): str,
        vol.Required("sections"): [str],
    }
)
@websocket_api.async_response
async def ws_shop_add(hass, connection, msg):
    """Add a shop. One with this name, in any case, is returned as it is."""
    if not (found := _shops_entry(hass, connection, msg)):
        return
    entry, settings = found
    name, sections = shop_name(msg["name"]), section_names(msg["sections"])
    if name is None:
        connection.send_error(msg["id"], "invalid_shop", "A name, without |")
        return
    if known := settings.find_shop(name):
        name, sections = known, settings.groups[known]
    elif sections is None:
        connection.send_error(
            msg["id"], "invalid_sections", "At least one section, without commas"
        )
        return
    else:
        await async_save_shops(hass, entry, settings.with_shop(None, name, sections))
    _send_shop(hass, connection, msg, {"key": name, "sections": sections})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/shop/rename",
        vol.Required("key"): str,
        vol.Required("name"): str,
        vol.Optional("if_rev"): int,
    }
)
@websocket_api.async_response
async def ws_shop_rename(hass, connection, msg):
    """Rename a shop, on all lists."""
    if not (found := _shops_entry(hass, connection, msg)):
        return
    entry, settings = found
    key, name = msg["key"], shop_name(msg["name"])
    if name is None:
        connection.send_error(msg["id"], "invalid_shop", "A name, without |")
        return
    taken = settings.find_shop(name)
    if key in settings.groups:
        if taken not in (None, key):
            connection.send_error(msg["id"], "duplicate_shop", "The name is in use")
            return
        if name != key:
            if _shops_changed_since(connection, msg, settings):
                return
            changed = settings.with_shop(key, name, settings.groups[key])
            await async_save_shops(hass, entry, changed, key, name)
    elif taken and settings.renamed.get(key) == taken:
        name = taken  # done already
    else:
        connection.send_error(msg["id"], "unknown_key", "No such shop")
        return
    _send_shop(hass, connection, msg, {"key": name})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/shop/remove",
        vol.Required("key"): str,
        vol.Optional("if_rev"): int,
    }
)
@websocket_api.async_response
async def ws_shop_remove(hass, connection, msg):
    """Remove a shop; its lists are left without one. Not an error if gone."""
    if not (found := _shops_entry(hass, connection, msg)):
        return
    entry, settings = found
    if msg["key"] in settings.groups:
        if _shops_changed_since(connection, msg, settings):
            return
        await async_save_shops(hass, entry, settings.without_shop(msg["key"]))
    _send_shop(hass, connection, msg, {})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/shop_setup/update",
        vol.Required("list_id"): str,
        vol.Required("shop"): str,  # "" for none
        vol.Optional(CONF_AI_SORT): bool,
        vol.Optional(CONF_SHOW_SECTIONS): bool,
    }
)
@websocket_api.async_response
async def ws_shop_setup_update(hass, connection, msg):
    """Choose the shop of a list; what is left out stays as it was, or on."""
    manager = _ensure_manager(connection, msg, hass)
    if not manager or not (found := _shops_entry(hass, connection, msg)):
        return
    entry, settings = found
    if msg["shop"] and msg["shop"] not in settings.groups:
        connection.send_error(msg["id"], "unknown_key", "No such shop")
        return
    before = settings.list_setup(manager.storage_key) or {}
    setup = {
        CONF_SHOP: msg["shop"],
        **{
            key: msg.get(key, before.get(key, True))
            for key in (CONF_AI_SORT, CONF_SHOW_SECTIONS)
        },
    }
    if setup != before:
        await async_save_shops(
            hass, entry, settings.with_list(manager.storage_key, setup)
        )
    connection.send_result(msg["id"], setup)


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
