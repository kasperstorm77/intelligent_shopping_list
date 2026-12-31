"""OpenRouter-backed "AI sort" for Intelligent Shopping List.

The model is used only as a *classifier*: it is told which group each item
belongs to (by id) and never returns item names. The actual reordering is
done here, deterministically, so no item can ever be lost, renamed or
duplicated by the model:

    * items are stable-sorted by the position of their group in the
      configured value list (original order kept inside a group);
    * items the model leaves out, puts in an unknown group, or marks null
      go after all grouped items, in their original order;
    * completed items keep exactly the slots they had.

The settings are one optional config entry of their own, separate from the
lists (see ENTRY_TYPE_AI in const.py).
"""

from __future__ import annotations

import json
import logging
import re
import time
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from typing import Any

import aiohttp
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store

from .const import (
    CONF_AI_API_KEY,
    CONF_AI_GROUPS,
    CONF_AI_INSTRUCTION,
    CONF_AI_LISTS,
    CONF_AI_MODEL,
    CONF_AI_REMOVED,
    CONF_AI_REMOVED_FROM,
    CONF_AI_RENAMED,
    CONF_AI_SHOPS_REV,
    CONF_AI_SORT,
    CONF_ENTRY_TYPE,
    CONF_SHOP,
    DEFAULT_AI_GROUPS,
    DEFAULT_AI_INSTRUCTION,
    DEFAULT_AI_MODEL,
    DOMAIN,
    ENTRY_TYPE_AI,
    LEGACY_AI_STORAGE_KEY,
    LEGACY_AI_STORAGE_VERSION,
    OPENROUTER_API_BASE,
    REMOVED_SHOPS_MAX,
    SUGGESTED_MODELS,
)

_LOGGER = logging.getLogger(__name__)

_CATALOG_TIMEOUT = aiohttp.ClientTimeout(total=15)
_SORT_TIMEOUT = aiohttp.ClientTimeout(total=90)

# Sent to OpenRouter for its app attribution; deliberately generic.
_APP_HEADERS = {"X-Title": "Intelligent Shopping List (Home Assistant)"}

# Constrains the answer where the provider supports structured outputs.
# Item names are never part of the answer, only ids + group names. The group is
# plain text, with _NO_GROUP for none: where it may also be null, one of
# OpenRouter's providers sometimes answers null for every item.
_RESPONSE_SCHEMA: dict[str, Any] = {
    "type": "json_schema",
    "json_schema": {
        "name": "shopping_list_groups",
        "strict": True,
        "schema": {
            "type": "object",
            "properties": {
                "items": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "id": {"type": "integer"},
                            "group": {"type": "string"},
                        },
                        "required": ["id", "group"],
                        "additionalProperties": False,
                    },
                }
            },
            "required": ["items"],
            "additionalProperties": False,
        },
    },
}

# Follows every instruction, as one a user has saved may still ask for null.
# Without it some items that fit nowhere are put in a group at random.
_NO_GROUP = 'Where no group fits, write "none" as the group, not null.'

_NULLISH = {"", "null", "none", "nil", "n/a", "na", "unmatched", "unknown", "other", "-"}


class AiSortError(Exception):
    """Raised for any AI-sort failure.

    `code` is sent to the card, which shows its own translated text for it;
    `message` (English) is what gets logged. `detail` is what OpenRouter
    itself said and is shown as it is.
    Codes: not_configured, unknown_key, busy, timeout, cannot_connect,
    invalid_auth, no_credits, rate_limited, openrouter_error, bad_response,
    integrity.
    """

    def __init__(self, code: str, message: str, detail: str = "") -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.detail = detail


# ---------------------------------------------------------------------------
# Key/value group entries ("Supermarket|Vegetables, nuts, ...")
# ---------------------------------------------------------------------------


def parse_group_entry(entry: str) -> tuple[str, list[str]] | None:
    """`'Shop|a, b'` → `('Shop', ['a', 'b'])`; None if malformed."""
    if not isinstance(entry, str) or "|" not in entry:
        return None
    key, _, raw_values = entry.partition("|")
    key = key.strip()
    values: list[str] = []
    seen: set[str] = set()
    for v in raw_values.split(","):
        v = v.strip()
        if v and v.lower() not in seen:
            seen.add(v.lower())
            values.append(v)
    if not key or not values:
        return None
    return key, values


def groups_by_key(entries: list[str]) -> dict[str, list[str]]:
    """Ordered `{key: [values]}` from stored entries (malformed ones skipped)."""
    out: dict[str, list[str]] = {}
    for entry in entries or []:
        parsed = parse_group_entry(entry)
        if parsed and parsed[0] not in out:
            out[parsed[0]] = parsed[1]
    return out


def _shop_of(entry: str) -> str:
    parsed = parse_group_entry(entry)
    return parsed[0] if parsed else ""


def next_rev(rev: int) -> int:
    """A greater number: ms since 1970, also if the clock was put back."""
    return max(rev + 1, int(time.time() * 1000))


def shop_name(name: str) -> str | None:
    """The name, cleaned; None if it can't be stored as "Shop|Section"."""
    name = " ".join(name.split())
    return name if name and "|" not in name else None


def section_names(names: Iterable[str]) -> list[str] | None:
    """The names, cleaned; the same one twice, in any case, is one section.

    None if they can't be stored as "Shop|Section, Section".
    """
    found: dict[str, str] = {}
    for name in names:
        if name := " ".join(name.split()):
            found.setdefault(name.lower(), name)
    if not found or any("," in name for name in found):
        return None
    return list(found.values())


# ---------------------------------------------------------------------------
# Settings (the OpenRouter AI config entry)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AiSettings:
    """Read-only view of the OpenRouter settings."""

    api_key: str = ""
    model: str = DEFAULT_AI_MODEL
    instruction: str = DEFAULT_AI_INSTRUCTION
    group_entries: list[str] = field(default_factory=lambda: list(DEFAULT_AI_GROUPS))
    # {list ID: {"shop", "ai_sort"}}: what the cards of a
    # list show. A list that was never set up is not in here.
    lists: dict[str, dict[str, Any]] = field(default_factory=dict)
    # {old name: name now} of shops, for devices that were offline meanwhile.
    renamed: dict[str, str] = field(default_factory=dict)
    # Grows with every change of a shop: its name, its sections, their order.
    shops_rev: int = 0
    # {name: shops_rev it got} of shops that were deleted here, oldest first,
    # and the `shops_rev` from which that is complete.
    removed: dict[str, int] = field(default_factory=dict)
    removed_from: int = 0

    @classmethod
    def from_mapping(cls, data: Mapping[str, Any]) -> AiSettings:
        """Build from stored values; missing or empty ones get the default."""
        groups = data.get(CONF_AI_GROUPS)
        return cls(
            api_key=str(data.get(CONF_AI_API_KEY) or ""),
            model=str(data.get(CONF_AI_MODEL) or DEFAULT_AI_MODEL),
            instruction=str(data.get(CONF_AI_INSTRUCTION) or DEFAULT_AI_INSTRUCTION),
            group_entries=list(DEFAULT_AI_GROUPS if groups is None else groups),
            lists=dict(data.get(CONF_AI_LISTS) or {}),
            renamed=dict(data.get(CONF_AI_RENAMED) or {}),
            shops_rev=int(data.get(CONF_AI_SHOPS_REV) or 0),
            removed=dict(data.get(CONF_AI_REMOVED) or {}),
            removed_from=int(data.get(CONF_AI_REMOVED_FROM) or 0),
        )

    @property
    def groups(self) -> dict[str, list[str]]:
        return groups_by_key(self.group_entries)

    @property
    def configured(self) -> bool:
        return bool(self.api_key and self.model)

    def options(self) -> dict[str, Any]:
        """Everything but the API key, as stored in the entry's options."""
        return {
            CONF_AI_MODEL: self.model,
            CONF_AI_INSTRUCTION: self.instruction,
            CONF_AI_GROUPS: list(self.group_entries),
            CONF_AI_LISTS: dict(self.lists),
            CONF_AI_RENAMED: dict(self.renamed),
            CONF_AI_SHOPS_REV: self.shops_rev,
            CONF_AI_REMOVED: dict(self.removed),
            CONF_AI_REMOVED_FROM: self.removed_from,
        }

    def begun(self) -> AiSettings:
        """With a new `shops_rev`; what was deleted before it isn't known."""
        rev = next_rev(self.shops_rev)
        return replace(self, shops_rev=rev, removed={}, removed_from=rev)

    def changed_from(self, before: AiSettings) -> AiSettings:
        """With a new `shops_rev`, and the shops that were deleted since."""
        rev = next_rev(before.shops_rev)
        now = {name.lower() for name in self.groups}
        gone = {n for n in before.groups if n not in self.groups | self.renamed}
        # Also by the names it had before, for a device that still uses one.
        gone |= {old for old, name in before.renamed.items() if name in gone}
        removed = {
            name: since
            for name, since in {**before.removed, **dict.fromkeys(sorted(gone), rev)}.items()
            if name.lower() not in now
        }
        removed_from = before.removed_from
        while len(removed) > REMOVED_SHOPS_MAX:
            removed_from = removed.pop(next(iter(removed)))
        return replace(self, shops_rev=rev, removed=removed, removed_from=removed_from)

    def find_shop(self, name: str) -> str | None:
        """The shop with this name, in any case."""
        return next((s for s in self.groups if s.lower() == name.lower()), None)

    def list_setup(self, list_id: str) -> dict[str, Any] | None:
        """The shop a list is sorted for and what its cards show of it."""
        if (setup := self.lists.get(list_id)) is None:
            return None
        shop = setup.get(CONF_SHOP)
        return {
            CONF_SHOP: shop if shop in self.groups else "",
            CONF_AI_SORT: bool(setup.get(CONF_AI_SORT)),
        }

    def with_list(self, list_id: str, setup: dict[str, Any] | None) -> AiSettings:
        """With another setup for a list; None: as if it was never set up."""
        lists = {k: v for k, v in self.lists.items() if k != list_id}
        return replace(self, lists=lists if setup is None else {**lists, list_id: setup})

    def with_shop(self, old: str | None, new: str, sections: list[str]) -> AiSettings:
        """With shop `old` renamed to `new`, or a new one if `old` is None."""
        entry = f"{new}|{', '.join(sections)}"
        entries = [entry if _shop_of(e) == old else e for e in self.group_entries]
        if old is None:
            entries = [*self.group_entries, entry]
        renamed = {k: new if v == old else v for k, v in self.renamed.items()}
        if old is not None:
            renamed[old] = new
        renamed.pop(new, None)  # that name is in use again
        return replace(
            self, group_entries=entries, lists=self._moved(old, new), renamed=renamed
        )

    def without_shop(self, shop: str) -> AiSettings:
        """With a shop deleted; its lists are left without one."""
        return replace(
            self,
            group_entries=[e for e in self.group_entries if _shop_of(e) != shop],
            lists=self._moved(shop, ""),
            renamed={k: v for k, v in self.renamed.items() if v != shop},
        )

    def _moved(self, old: str | None, new: str) -> dict[str, dict[str, Any]]:
        return {
            list_id: {**setup, CONF_SHOP: new}
            if old and setup.get(CONF_SHOP) == old
            else setup
            for list_id, setup in self.lists.items()
        }

    def public(self) -> dict[str, Any]:
        """What cards / editors may see — never the API key."""
        groups = self.groups
        return {
            "configured": self.configured,
            "model": self.model,
            "keys": list(groups),
            "groups": groups,
        }


def is_ai_entry(entry: ConfigEntry) -> bool:
    """Whether this is the OpenRouter AI entry (anything else is a list)."""
    return entry.data.get(CONF_ENTRY_TYPE) == ENTRY_TYPE_AI


@callback
def async_get_ai_entry(hass: HomeAssistant) -> ConfigEntry | None:
    """The OpenRouter AI entry, if it has been added."""
    return next(
        (e for e in hass.config_entries.async_entries(DOMAIN) if is_ai_entry(e)), None
    )


@callback
def async_get_ai_settings(hass: HomeAssistant) -> AiSettings:
    """Current settings; "not configured" without a loaded OpenRouter AI entry."""
    entry = async_get_ai_entry(hass)
    if entry is None or entry.state is not ConfigEntryState.LOADED:
        return AiSettings(group_entries=[])
    return AiSettings.from_mapping({**entry.options, **entry.data})


def legacy_ai_store(hass: HomeAssistant) -> Store[dict[str, Any]]:
    """The storage file that held the settings before 3.8.0."""
    return Store(hass, LEGACY_AI_STORAGE_VERSION, LEGACY_AI_STORAGE_KEY)


# ---------------------------------------------------------------------------
# OpenRouter HTTP
# ---------------------------------------------------------------------------


async def async_fetch_catalog(hass: HomeAssistant) -> dict[str, str] | None:
    """OpenRouter's public model catalogue as `{id: name}`; None if unreachable."""
    session = async_get_clientsession(hass)
    try:
        async with session.get(
            f"{OPENROUTER_API_BASE}/models", timeout=_CATALOG_TIMEOUT
        ) as resp:
            resp.raise_for_status()
            payload = await resp.json(content_type=None)
        return {
            m["id"]: str(m.get("name") or m["id"])
            for m in (payload or {}).get("data", [])
            if isinstance(m, dict) and isinstance(m.get("id"), str)
        }
    except (TimeoutError, aiohttp.ClientError, ValueError, TypeError) as err:
        _LOGGER.warning("Could not load the OpenRouter model list: %s", err)
        return None


def suggested_models(catalog: dict[str, str] | None) -> list[tuple[str, str]]:
    """Suggested models as `(id, display name)`.

    Without a catalogue the suggestions keep their fallback names; with one,
    a suggestion it no longer lists is dropped (it can't be called anyway).
    """
    out: list[tuple[str, str]] = []
    for model_id, fallback in SUGGESTED_MODELS.items():
        if catalog is None:
            out.append((model_id, fallback))
        elif model_id in catalog:
            out.append((model_id, catalog[model_id]))
    return out


async def async_validate_api_key(hass: HomeAssistant, api_key: str) -> str | None:
    """Check a key against OpenRouter; returns an error key or None."""
    session = async_get_clientsession(hass)
    try:
        async with session.get(
            f"{OPENROUTER_API_BASE}/key",
            headers={"Authorization": f"Bearer {api_key}", **_APP_HEADERS},
            timeout=_CATALOG_TIMEOUT,
        ) as resp:
            if resp.status in (401, 403):
                return "invalid_auth"
            if resp.status >= 400:
                _LOGGER.warning("OpenRouter key check returned HTTP %s", resp.status)
                return "cannot_connect"
    except (TimeoutError, aiohttp.ClientError) as err:
        _LOGGER.warning("OpenRouter key check failed: %s", err)
        return "cannot_connect"
    return None


def _http_error(status: int, body: Any) -> AiSortError:
    detail = ""
    if isinstance(body, dict):
        err = body.get("error")
        if isinstance(err, dict):
            detail = str(err.get("message") or "")
        elif isinstance(err, str):
            detail = err
    if status in (401, 403):
        return AiSortError("invalid_auth", "OpenRouter rejected the API key")
    if status == 402:
        return AiSortError("no_credits", "The OpenRouter account has no credits left")
    if status == 429:
        return AiSortError("rate_limited", "OpenRouter: too many requests")
    detail = f"HTTP {status}{': ' + detail if detail else ''}"
    return AiSortError("openrouter_error", f"OpenRouter error: {detail}", detail)


async def _async_chat(
    hass: HomeAssistant, api_key: str, payload: dict[str, Any]
) -> tuple[int, Any]:
    session = async_get_clientsession(hass)
    try:
        async with session.post(
            f"{OPENROUTER_API_BASE}/chat/completions",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                **_APP_HEADERS,
            },
            json=payload,
            timeout=_SORT_TIMEOUT,
        ) as resp:
            try:
                body = await resp.json(content_type=None)
            except (ValueError, aiohttp.ContentTypeError):
                body = None
            return resp.status, body
    except TimeoutError as err:
        raise AiSortError("timeout", "OpenRouter did not answer in time") from err
    except aiohttp.ClientError as err:
        raise AiSortError(
            "cannot_connect", f"Could not reach OpenRouter: {err}"
        ) from err


def _message_text(body: Any) -> str:
    try:
        content = body["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        return ""
    if isinstance(content, list):  # content-parts form
        return "".join(
            p.get("text", "") for p in content if isinstance(p, dict)
        )
    return content if isinstance(content, str) else ""


def _extract_json(text: str) -> Any:
    """Parse the model's JSON, tolerating code fences and surrounding prose."""
    text = (text or "").strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL | re.IGNORECASE)
    if fence:
        text = fence.group(1).strip()
    try:
        return json.loads(text)
    except ValueError:
        pass
    for open_c, close_c in (("{", "}"), ("[", "]")):
        start, end = text.find(open_c), text.rfind(close_c)
        if 0 <= start < end:
            try:
                return json.loads(text[start : end + 1])
            except ValueError:
                continue
    return None


def _match_group(raw: Any, groups: list[str]) -> int | None:
    """Map the model's group name back to an index in `groups`."""
    if not isinstance(raw, str):
        return None
    name = raw.strip().strip("\"'").strip().lower()
    if name in _NULLISH:
        return None
    lowered = [g.lower() for g in groups]
    if name in lowered:
        return lowered.index(name)
    # Tolerate small deviations ("vegetable" vs "Vegetables", "cheese section").
    best: tuple[int, int] | None = None  # (overlap length, index)
    for idx, g in enumerate(lowered):
        if g in name or name in g:
            score = min(len(g), len(name))
            if best is None or score > best[0]:
                best = (score, idx)
    return best[1] if best else None


def _parse_assignments(
    parsed: Any, count: int, groups: list[str]
) -> dict[int, int | None]:
    entries = parsed.get("items") if isinstance(parsed, dict) else parsed
    if not isinstance(entries, list):
        return {}
    out: dict[int, int | None] = {}
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        raw_id = entry.get("id")
        try:
            idx = int(raw_id)
        except (TypeError, ValueError):
            continue
        if isinstance(raw_id, bool) or not 0 <= idx < count or idx in out:
            continue  # unknown / duplicate ids are ignored
        group = entry.get("group", entry.get("section"))
        out[idx] = _match_group(group, groups)
    return out


def build_instruction(instruction: str, key: str, values: list[str]) -> str:
    joined = ", ".join(values)
    text = (instruction or DEFAULT_AI_INSTRUCTION).replace("{key}", key)
    if "{values}" in text:
        text = text.replace("{values}", joined)
    else:
        text = f"{text.rstrip()}\n\nGroups, in order (comma-separated):\n{joined}"
    return f"{text.rstrip()}\n\n{_NO_GROUP}\n"


async def async_classify(
    hass: HomeAssistant,
    settings: AiSettings,
    key: str,
    names: list[str],
) -> dict[int, int | None]:
    """Ask the model which group each name belongs to.

    Returns `{item index: group index or None}`; indices the model did not
    return are simply absent (the caller treats them as unmatched).
    """
    if not settings.configured:
        raise AiSortError(
            "not_configured",
            "OpenRouter AI is not set up (add it as an entry of this integration)",
        )
    groups = settings.groups.get(key)
    if not groups:
        raise AiSortError(
            "unknown_key", f"The key '{key}' is not in the OpenRouter settings"
        )
    if not names:
        return {}

    system = build_instruction(settings.instruction, key, groups)
    user = json.dumps(
        {"items": [{"id": n, "name": name} for n, name in enumerate(names)]},
        ensure_ascii=False,
    )
    base_payload: dict[str, Any] = {
        "model": settings.model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "temperature": 0,
        "max_tokens": 4096 + 40 * len(names),
    }
    # Structured output + light reasoning. If the provider rejects those
    # parameters: a plain request, parsed loosely.
    payload = {
        **base_payload,
        "response_format": _RESPONSE_SCHEMA,
        "reasoning": {"effort": "low", "exclude": True},
    }
    asked_again = False
    while True:
        status, body = await _async_chat(hass, settings.api_key, payload)
        if status == 400 and payload is not base_payload:
            _LOGGER.debug("OpenRouter rejected structured request, retrying plain: %s", body)
            payload = base_payload
            continue
        if status >= 400:
            raise _http_error(status, body)
        text = _message_text(body)
        parsed = _extract_json(text)
        if parsed is None:
            _LOGGER.warning("AI sort: could not parse model answer: %.500s", text)
            raise AiSortError("bad_response", "Could not read the AI model's answer")
        assignments = _parse_assignments(parsed, len(names), groups)
        grouped = sum(1 for v in assignments.values() if v is not None)
        _LOGGER.debug(
            "AI sort (%s, %s): %d items, %d assigned, %d grouped",
            settings.model,
            key,
            len(names),
            len(assignments),
            grouped,
        )
        # An answer that places nothing is more likely a bad one than a list
        # where nothing fits, so ask once more before believing it.
        if grouped or asked_again:
            return assignments
        asked_again = True
