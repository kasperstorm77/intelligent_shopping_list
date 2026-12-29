"""Constants for the Intelligent Shopping List integration."""

from __future__ import annotations

DOMAIN = "intelligent_shopping_list"

# Two kinds of config entry share the domain:
#   * a shopping list: one entry per list. Has no CONF_ENTRY_TYPE, exactly
#     as lists created before 3.8.0;
#   * the OpenRouter AI entry: at most one, optional, used by AI sort.
# Neither kind holds anything that belongs to the other.
CONF_ENTRY_TYPE = "entry_type"
ENTRY_TYPE_AI = "openrouter_ai"
AI_ENTRY_TITLE = "OpenRouter AI"

CONF_NAME = "name"
CONF_STORAGE_KEY = "storage_key"
CONF_AUTO_REGISTER_RESOURCE = "auto_register_resource"
CONF_LANGUAGE = "language"
CONF_UNDO_LIMIT = "undo_limit"
CONF_SHOW_COMPLETED = "show_completed"
CONF_COMPLETED_LIMIT = "completed_limit"
CONF_AUTO_CLEAR = "auto_clear"
CONF_AUTO_CLEAR_DAYS = "auto_clear_days"

# Card language per list. "auto" = each viewer's Home Assistant language.
# Cards can override it with their own `language` option.
LANGUAGES = ["auto", "da", "en"]
DEFAULT_LANGUAGE = "auto"

# Undo history size per list.
DEFAULT_UNDO_LIMIT = 10
MIN_UNDO_LIMIT = 1
MAX_UNDO_LIMIT = 50

# What the cards show of the completed items: whether, and how many before
# "Show more".
DEFAULT_SHOW_COMPLETED = False
DEFAULT_COMPLETED_LIMIT = 5
MIN_COMPLETED_LIMIT = 1
MAX_COMPLETED_LIMIT = 100

# Completed items are cleared by themselves, at night so that nothing goes
# while someone is shopping.
DEFAULT_AUTO_CLEAR = True
DEFAULT_AUTO_CLEAR_DAYS = 5
MIN_AUTO_CLEAR_DAYS = 1
MAX_AUTO_CLEAR_DAYS = 365
# How long a list remembers what was removed, for devices that sync with it.
REMOVED_KEEP_DAYS = 90
REMOVED_KEEP_MAX = 1000

AUTO_CLEAR_HOUR = 4

# Config entry version. 1.2 (3.7.0) added `language` + `undo_limit`; entries
# from before keep Danish, the only language the cards had until then.
CONFIG_ENTRY_VERSION = 1
CONFIG_ENTRY_MINOR_VERSION = 2

# The colours a tile can have: names of Home Assistant's own colour variables.
# The same as COLOR_CHOICES in the card, which puts them in its HTML.
COLOR_CHOICES = [
    "primary", "accent", "red", "pink", "purple", "deep-purple", "indigo",
    "blue", "light-blue", "cyan", "teal", "green", "light-green", "lime",
    "yellow", "amber", "orange", "deep-orange", "brown", "grey", "blue-grey",
    "black", "white", "disabled",
]  # fmt: skip

# Where each list's items are persisted (one JSON file per config entry).
STORAGE_PATH_TEMPLATE = ".storage/intelligent_shopping_list.{key}.json"

# Public URL the card is served from (registered via async_register_static_paths).
CARD_STATIC_URL_BASE = f"/{DOMAIN}_static"
CARD_FILENAME = "intelligent-shopping-list.js"
CARD_RESOURCE_URL = f"{CARD_STATIC_URL_BASE}/{CARD_FILENAME}"
# Repair issue: another copy of the card is among the dashboard resources.
ISSUE_CARD_COPY = "card_copy"
CARD_VERSION = "3.10.2"

# ---------------------------------------------------------------------------
# OpenRouter "AI sort"
#
# Lives in its own config entry (ENTRY_TYPE_AI): the API key in the entry's
# data, the rest in its options. Every list may use it; no list needs it.
#
# Until 3.8.0 these settings were in a storage file edited from any list's
# options. That file is imported into the entry once (see __init__.py).
# ---------------------------------------------------------------------------

LEGACY_AI_STORAGE_KEY = f"{DOMAIN}_ai"
LEGACY_AI_STORAGE_VERSION = 1

CONF_AI_API_KEY = "api_key"
CONF_AI_MODEL = "model"
CONF_AI_INSTRUCTION = "instruction"
CONF_AI_GROUPS = "groups"
CONF_AI_LISTS = "lists"
CONF_AI_RENAMED = "renamed"
CONF_AI_SHOPS_REV = "shops_rev"
CONF_AI_REMOVED = "removed"
CONF_AI_REMOVED_FROM = "removed_from"
REMOVED_SHOPS_MAX = 100
# What the cards of one list show of its shop
CONF_SHOP = "shop"
CONF_AI_SORT = "ai_sort"

OPENROUTER_API_BASE = "https://openrouter.ai/api/v1"

# Models suggested in the dropdown. The list is loaded live from
# OpenRouter's catalogue and filtered to these IDs (the catalogue's display
# name wins; the value here is the fallback label when it can't be
# reached). Any other OpenRouter model ID can be typed into the dropdown —
# it is checked against the catalogue when saved.
SUGGESTED_MODELS: dict[str, str] = {
    "z-ai/glm-5.3-flash": "Z.ai: GLM 5.3 Flash",
}
DEFAULT_AI_MODEL = "z-ai/glm-5.3-flash"

# Key/value entries: "<key>|<comma-separated values>". The key is what a
# card selects; the values are the groups, in the order they should appear.
# This is only the example a new install starts with.
DEFAULT_AI_GROUPS: list[str] = [
    "Supermarket|Fruit & vegetables, Bread & bakery, Meat & fish, "
    "Cold cuts & chilled, Dairy & eggs, Pantry, Frozen food, Drinks, "
    "Household & personal care, Snacks & sweets",
]

# Placeholders replaced before the call (plain text replace, so any other
# braces in the instruction are left alone):
#   {key}    — the shop the list is sorted for, e.g. "Supermarket"
#   {values} — that key's values, comma-separated, in their configured order
# If {values} is missing from a custom instruction the groups are appended
# to it, so the model always sees them.
DEFAULT_AI_INSTRUCTION = """\
You sort a household's shopping list for a trip to "{key}".

These are the groups, in the order the shopping list must follow \
(comma-separated):
{values}

You receive the shopping-list items as JSON: a list of objects with an "id" \
and a "name". Names are written in the household's own language, often \
informal, misspelled or abbreviated, and may include quantities, brands or \
notes (for example "2x grated mozarella", "organic raspberry jam", \
"cucumber for the burgers").

For every item, choose the single group it belongs to: the group that \
matches it, or failing that the group it is most similar to (for example, \
carrots belong in a vegetables group, cottage cheese in a cheese or dairy \
group). Judge by what the product is, not by the words around it. Write the \
group name exactly as it is spelled in the list above. If an item does not \
reasonably fit any group, or you cannot tell what it is, use null.

Rules:
- Return every id you received exactly once. Never invent, drop, merge, \
split or rename items.
- Return only ids and group names, never item names.
- Answer with JSON only, no explanation, in exactly this form:
{"items": [{"id": 0, "group": "Vegetables"}, {"id": 1, "group": null}]}
"""
