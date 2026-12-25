"""Config flow for the Intelligent Shopping List integration.

Two kinds of entry, each with its own setup and its own options:

* a shopping list (any number): name and card language; options for the
  undo history size, automatic clearing and the card resource;
* OpenRouter AI (at most one, optional): API key, model and instruction; in
  its options also the shops with their sections, and which shop each list
  is sorted for.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.selector import (
    BooleanSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    ObjectSelector,
    ObjectSelectorConfig,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
from homeassistant.util import slugify

from . import async_save_shops
from .ai import (
    AiSettings,
    async_fetch_catalog,
    async_get_ai_entry,
    async_validate_api_key,
    is_ai_entry,
    section_names,
    shop_name,
    suggested_models,
)
from .const import (
    AI_ENTRY_TITLE,
    CONF_AI_API_KEY,
    CONF_AI_INSTRUCTION,
    CONF_AI_MODEL,
    CONF_AI_SORT,
    CONF_AUTO_CLEAR,
    CONF_AUTO_CLEAR_DAYS,
    CONF_AUTO_REGISTER_RESOURCE,
    CONF_COMPLETED_LIMIT,
    CONF_ENTRY_TYPE,
    CONF_LANGUAGE,
    CONF_NAME,
    CONF_SHOP,
    CONF_SHOW_COMPLETED,
    CONF_STORAGE_KEY,
    CONF_UNDO_LIMIT,
    CONFIG_ENTRY_MINOR_VERSION,
    CONFIG_ENTRY_VERSION,
    DEFAULT_AI_INSTRUCTION,
    DEFAULT_AUTO_CLEAR,
    DEFAULT_AUTO_CLEAR_DAYS,
    DEFAULT_COMPLETED_LIMIT,
    DEFAULT_LANGUAGE,
    DEFAULT_SHOW_COMPLETED,
    DEFAULT_UNDO_LIMIT,
    DOMAIN,
    ENTRY_TYPE_AI,
    LANGUAGES,
    MAX_AUTO_CLEAR_DAYS,
    MAX_COMPLETED_LIMIT,
    MAX_UNDO_LIMIT,
    MIN_AUTO_CLEAR_DAYS,
    MIN_COMPLETED_LIMIT,
    MIN_UNDO_LIMIT,
)

LANGUAGE_SELECTOR = SelectSelector(
    SelectSelectorConfig(
        options=LANGUAGES,
        mode=SelectSelectorMode.DROPDOWN,
        translation_key="language",
    )
)

AUTO_CLEAR_DAYS_SELECTOR = NumberSelector(
    NumberSelectorConfig(
        min=MIN_AUTO_CLEAR_DAYS,
        max=MAX_AUTO_CLEAR_DAYS,
        step=1,
        mode=NumberSelectorMode.BOX,
    )
)
COMPLETED_LIMIT_SELECTOR = NumberSelector(
    NumberSelectorConfig(
        min=MIN_COMPLETED_LIMIT,
        max=MAX_COMPLETED_LIMIT,
        step=1,
        mode=NumberSelectorMode.BOX,
    )
)
UNDO_LIMIT_SELECTOR = NumberSelector(
    NumberSelectorConfig(
        min=MIN_UNDO_LIMIT, max=MAX_UNDO_LIMIT, step=1, mode=NumberSelectorMode.BOX
    )
)


# ---------------------------------------------------------------------------
# OpenRouter AI form, shared by adding the entry and by its options
# ---------------------------------------------------------------------------


async def _async_check_ai_input(
    hass: HomeAssistant,
    user_input: dict[str, Any],
    current: AiSettings,
    catalog: dict[str, str] | None,
) -> tuple[AiSettings, dict[str, str]]:
    """Validate the form: `(settings to save, errors per field)`."""
    errors: dict[str, str] = {}
    # Blank = keep the saved key (it is never sent back to the browser).
    api_key = str(user_input.get(CONF_AI_API_KEY) or "").strip() or current.api_key
    model = str(user_input.get(CONF_AI_MODEL) or "").strip() or current.model
    instruction = str(user_input.get(CONF_AI_INSTRUCTION) or "").strip()
    # A typed model ID must exist (checked only when the catalogue is
    # reachable, so an outage doesn't block saving).
    if catalog is not None and model not in catalog:
        errors[CONF_AI_MODEL] = "unknown_model"
    if not api_key:
        errors[CONF_AI_API_KEY] = "api_key_required"
    elif api_key != current.api_key:
        if key_error := await async_validate_api_key(hass, api_key):
            errors[CONF_AI_API_KEY] = key_error
    settings = replace(
        current,
        api_key=api_key,
        model=model,
        instruction=instruction or DEFAULT_AI_INSTRUCTION,
    )
    return settings, errors


def _ai_schema(
    current: AiSettings, catalog: dict[str, str] | None, *, key_required: bool
) -> vol.Schema:
    options = [
        SelectOptionDict(value=mid, label=name)
        for mid, name in suggested_models(catalog)
    ]
    if not any(o["value"] == current.model for o in options):
        label = (catalog or {}).get(current.model) or current.model
        options.append(SelectOptionDict(value=current.model, label=label))
    key_marker = vol.Required if key_required else vol.Optional
    return vol.Schema(
        {
            key_marker(CONF_AI_API_KEY): TextSelector(
                TextSelectorConfig(type=TextSelectorType.PASSWORD, autocomplete="off")
            ),
            # Suggestions plus free entry of any OpenRouter model ID.
            vol.Required(CONF_AI_MODEL): SelectSelector(
                SelectSelectorConfig(
                    options=options,
                    mode=SelectSelectorMode.DROPDOWN,
                    custom_value=True,
                )
            ),
            vol.Optional(CONF_AI_INSTRUCTION): TextSelector(
                TextSelectorConfig(multiline=True)
            ),
        }
    )


def _ai_suggested(
    current: AiSettings, user_input: dict[str, Any] | None
) -> dict[str, Any]:
    """What the form shows: what was typed, else what is saved. Never the key."""
    values = current.options() if user_input is None else user_input
    return {k: values.get(k) for k in (CONF_AI_MODEL, CONF_AI_INSTRUCTION)}


# {key} and {values} are literal text in the instruction, so the dialog's
# own placeholders have to put them back.
_TOKENS = {"key_token": "{key}", "values_token": "{values}"}


# ---------------------------------------------------------------------------
# Adding an entry
# ---------------------------------------------------------------------------


class IntelligentShoppingListConfigFlow(ConfigFlow, domain=DOMAIN):
    """Add a shopping list, or OpenRouter AI."""

    VERSION = CONFIG_ENTRY_VERSION
    MINOR_VERSION = CONFIG_ENTRY_MINOR_VERSION

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Choose what to add; straight to a list once OpenRouter AI exists."""
        if async_get_ai_entry(self.hass) is not None:
            return await self.async_step_list()
        return self.async_show_menu(
            step_id="user", menu_options=["list", ENTRY_TYPE_AI]
        )

    async def async_step_list(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Add a shopping list."""
        errors: dict[str, str] = {}
        if user_input is not None:
            name = user_input[CONF_NAME].strip()
            key = slugify(name)
            if not key:
                errors[CONF_NAME] = "invalid_name"
            else:
                self._async_abort_entries_match({CONF_STORAGE_KEY: key})
                return self.async_create_entry(
                    title=name,
                    data={CONF_NAME: name, CONF_STORAGE_KEY: key},
                    options={
                        CONF_AUTO_REGISTER_RESOURCE: True,
                        CONF_LANGUAGE: user_input.get(CONF_LANGUAGE, DEFAULT_LANGUAGE),
                        CONF_UNDO_LIMIT: DEFAULT_UNDO_LIMIT,
                        CONF_SHOW_COMPLETED: DEFAULT_SHOW_COMPLETED,
                        CONF_COMPLETED_LIMIT: DEFAULT_COMPLETED_LIMIT,
                        CONF_AUTO_CLEAR: DEFAULT_AUTO_CLEAR,
                        CONF_AUTO_CLEAR_DAYS: DEFAULT_AUTO_CLEAR_DAYS,
                    },
                )

        schema = vol.Schema(
            {
                vol.Required(CONF_NAME): str,
                vol.Required(CONF_LANGUAGE, default=DEFAULT_LANGUAGE): LANGUAGE_SELECTOR,
            }
        )
        return self.async_show_form(step_id="list", data_schema=schema, errors=errors)

    async def async_step_openrouter_ai(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Add OpenRouter AI."""
        await self.async_set_unique_id(ENTRY_TYPE_AI)
        self._abort_if_unique_id_configured(error="ai_already_configured")

        current = AiSettings()
        catalog = await async_fetch_catalog(self.hass)
        errors: dict[str, str] = {}
        if user_input is not None:
            settings, errors = await _async_check_ai_input(
                self.hass, user_input, current, catalog
            )
            if not errors:
                return self._create_ai_entry(settings)

        return self.async_show_form(
            step_id=ENTRY_TYPE_AI,
            data_schema=self.add_suggested_values_to_schema(
                _ai_schema(current, catalog, key_required=True),
                _ai_suggested(current, user_input),
            ),
            errors=errors,
            description_placeholders=_TOKENS,
        )

    async def async_step_import(self, import_data: dict[str, Any]) -> ConfigFlowResult:
        """Take over the AI settings file from before 3.8.0, unchanged."""
        await self.async_set_unique_id(ENTRY_TYPE_AI)
        self._abort_if_unique_id_configured(error="ai_already_configured")
        return self._create_ai_entry(AiSettings.from_mapping(import_data))

    @callback
    def _create_ai_entry(self, settings: AiSettings) -> ConfigFlowResult:
        return self.async_create_entry(
            title=AI_ENTRY_TITLE,
            data={CONF_ENTRY_TYPE: ENTRY_TYPE_AI, CONF_AI_API_KEY: settings.api_key},
            options=settings.begun().options(),
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        if is_ai_entry(config_entry):
            return OpenRouterAiOptionsFlow()
        return ShoppingListOptionsFlow()


# ---------------------------------------------------------------------------
# Options
# ---------------------------------------------------------------------------


class ShoppingListOptionsFlow(OptionsFlow):
    """Options of one shopping list."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        opts = self.config_entry.options
        if user_input is not None:
            data = {**opts, **user_input}
            data[CONF_UNDO_LIMIT] = int(data.get(CONF_UNDO_LIMIT, DEFAULT_UNDO_LIMIT))
            data[CONF_COMPLETED_LIMIT] = int(
                data.get(CONF_COMPLETED_LIMIT, DEFAULT_COMPLETED_LIMIT)
            )
            data[CONF_AUTO_CLEAR_DAYS] = int(
                data.get(CONF_AUTO_CLEAR_DAYS, DEFAULT_AUTO_CLEAR_DAYS)
            )
            return self.async_create_entry(title="", data=data)

        schema = vol.Schema(
            {
                vol.Required(
                    CONF_LANGUAGE, default=opts.get(CONF_LANGUAGE, DEFAULT_LANGUAGE)
                ): LANGUAGE_SELECTOR,
                vol.Required(
                    CONF_SHOW_COMPLETED,
                    default=opts.get(CONF_SHOW_COMPLETED, DEFAULT_SHOW_COMPLETED),
                ): BooleanSelector(),
                vol.Required(
                    CONF_COMPLETED_LIMIT,
                    default=opts.get(CONF_COMPLETED_LIMIT, DEFAULT_COMPLETED_LIMIT),
                ): COMPLETED_LIMIT_SELECTOR,
                vol.Required(
                    CONF_UNDO_LIMIT,
                    default=opts.get(CONF_UNDO_LIMIT, DEFAULT_UNDO_LIMIT),
                ): UNDO_LIMIT_SELECTOR,
                vol.Required(
                    CONF_AUTO_CLEAR,
                    default=opts.get(CONF_AUTO_CLEAR, DEFAULT_AUTO_CLEAR),
                ): BooleanSelector(),
                vol.Required(
                    CONF_AUTO_CLEAR_DAYS,
                    default=opts.get(CONF_AUTO_CLEAR_DAYS, DEFAULT_AUTO_CLEAR_DAYS),
                ): AUTO_CLEAR_DAYS_SELECTOR,
                vol.Required(
                    CONF_AUTO_REGISTER_RESOURCE,
                    default=opts.get(CONF_AUTO_REGISTER_RESOURCE, True),
                ): BooleanSelector(),
            }
        )
        return self.async_show_form(
            step_id="init",
            data_schema=schema,
            description_placeholders={
                "list_id": self.config_entry.data[CONF_STORAGE_KEY]
            },
        )


CONF_DELETE = "delete"
CONF_LIST = "list"
CONF_SECTIONS = "sections"


class SectionsSelector(ObjectSelector):
    """Rows that can be added, renamed, deleted and dragged into order.

    Each row carries `was`, its name when the form was opened, so that a
    renamed section is recognised. The browser only returns it.
    """

    def __init__(self) -> None:
        name = {"selector": {"text": {}}, "required": True}
        super().__init__(
            ObjectSelectorConfig(
                fields={"name": name},
                multiple=True,
                label_field="name",
                translation_key="section",
            )
        )

    def __call__(self, data: Any) -> Any:
        super().__call__([{"name": r.get("name")} for r in data])
        return data


def _read_sections(rows: list[dict[str, str]]) -> tuple[list[str] | None, dict[str, str]]:
    """The names, and `{old name: new name}`. Commas add several at once."""
    parts = [
        ([p.strip() for p in row["name"].split(",") if p.strip()], row.get("was"))
        for row in rows
    ]
    names = section_names(name for found, _ in parts for name in found)
    if names is None:
        return None, {}
    # Two that got the same name are one section, with the items of both.
    known = {name.lower(): name for name in names}
    renamed = {
        was: known[" ".join(found[0].split()).lower()] for found, was in parts if found and was
    }
    return names, {old: new for old, new in renamed.items() if old != new}


class OpenRouterAiOptionsFlow(OptionsFlow):
    """Options of the OpenRouter AI entry."""

    _list_id: str = ""
    _shop: str | None = None  # None: a new one

    @property
    def _settings(self) -> AiSettings:
        entry = self.config_entry
        return AiSettings.from_mapping({**entry.options, **entry.data})

    @property
    def _lists(self) -> dict[str, str]:
        """`{list ID: name}`"""
        return {
            entry.data[CONF_STORAGE_KEY]: entry.title
            for entry in self.hass.config_entries.async_entries(DOMAIN)
            if not is_ai_entry(entry)
        }

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return await self.async_step_ai()

    async def async_step_ai(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        steps = ["pick_list"] if self._lists and self._settings.groups else []
        steps += ["pick_shop"] if self._settings.groups else []
        return self.async_show_menu(
            step_id="ai", menu_options=[*steps, "new_shop", ENTRY_TYPE_AI]
        )

    def _pick(self, step_id: str, field: str, names: dict[str, str]) -> ConfigFlowResult:
        options = [SelectOptionDict(value=k, label=v) for k, v in names.items()]
        select = SelectSelector(
            SelectSelectorConfig(options=options, mode=SelectSelectorMode.LIST)
        )
        return self.async_show_form(
            step_id=step_id,
            data_schema=vol.Schema(
                {vol.Required(field, default=options[0]["value"]): select}
            ),
        )

    # --- what a list shows ---

    async def async_step_pick_list(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        lists = self._lists
        if user_input is None and len(lists) > 1:
            return self._pick("pick_list", CONF_LIST, lists)
        self._list_id = user_input[CONF_LIST] if user_input else next(iter(lists))
        return await self.async_step_list_setup()

    async def async_step_list_setup(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        settings = self._settings
        if user_input is not None:
            setup = {
                **(settings.list_setup(self._list_id) or {}),
                CONF_SHOP: user_input.get(CONF_SHOP) or "",
                CONF_AI_SORT: user_input[CONF_AI_SORT],
            }
            return await self._save(settings.with_list(self._list_id, setup))

        setup = settings.list_setup(self._list_id) or {}
        schema = vol.Schema(
            {
                # Can be emptied: the list is then a plain one.
                vol.Optional(
                    CONF_SHOP, description={"suggested_value": setup.get(CONF_SHOP)}
                ): SelectSelector(
                    SelectSelectorConfig(
                        options=list(settings.groups), mode=SelectSelectorMode.DROPDOWN
                    )
                ),
                vol.Required(
                    CONF_AI_SORT, default=setup.get(CONF_AI_SORT, True)
                ): BooleanSelector(),
            }
        )
        return self.async_show_form(
            step_id="list_setup",
            data_schema=schema,
            description_placeholders={"list": self._lists[self._list_id]},
        )

    # --- the shops ---

    async def async_step_pick_shop(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        shops = list(self._settings.groups)
        if user_input is None and len(shops) > 1:
            return self._pick("pick_shop", CONF_SHOP, {s: s for s in shops})
        self._shop = user_input[CONF_SHOP] if user_input else shops[0]
        return await self.async_step_shop()

    async def async_step_new_shop(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return await self._shop_form("new_shop", user_input)

    async def async_step_shop(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return await self._shop_form("shop", user_input)

    async def _shop_form(
        self, step_id: str, user_input: dict[str, Any] | None
    ) -> ConfigFlowResult:
        settings = self._settings
        old = self._shop
        errors: dict[str, str] = {}
        if user_input is not None:
            if user_input.get(CONF_DELETE):
                return await self._save(settings.without_shop(old))
            name = shop_name(user_input[CONF_NAME])
            sections, renamed = _read_sections(user_input[CONF_SECTIONS])
            if name is None:
                errors[CONF_NAME] = "invalid_shop"
            elif settings.find_shop(name) not in (None, old):
                errors[CONF_NAME] = "duplicate_shop"
            if sections is None:
                errors[CONF_SECTIONS] = "no_sections"
            if not errors:
                return await self._save(
                    settings.with_shop(old, name, sections), old, name, renamed
                )

        schema: dict[Any, Any] = {
            vol.Required(CONF_NAME): TextSelector(),
            vol.Required(CONF_SECTIONS): SectionsSelector(),
        }
        if old is not None:
            schema[vol.Required(CONF_DELETE, default=False)] = BooleanSelector()
        saved = {
            CONF_NAME: old or "",
            CONF_SECTIONS: [
                {"name": s, "was": s} for s in settings.groups.get(old or "", [])
            ],
        }
        return self.async_show_form(
            step_id=step_id,
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema(schema), user_input or saved
            ),
            errors=errors,
        )

    async def _save(
        self,
        settings: AiSettings,
        old: str | None = None,
        new: str = "",
        renamed: dict[str, str] | None = None,
    ) -> ConfigFlowResult:
        entry = self.config_entry
        await async_save_shops(self.hass, entry, settings, old, new, renamed)
        return self.async_create_entry(title="", data=dict(entry.options))

    # --- the connection ---

    async def async_step_openrouter_ai(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        entry = self.config_entry
        current = self._settings
        catalog = await async_fetch_catalog(self.hass)
        errors: dict[str, str] = {}
        if user_input is not None:
            settings, errors = await _async_check_ai_input(
                self.hass, user_input, current, catalog
            )
            if not errors:
                if settings.api_key != current.api_key:
                    self.hass.config_entries.async_update_entry(
                        entry, data={**entry.data, CONF_AI_API_KEY: settings.api_key}
                    )
                return await self._save(settings)
        elif catalog is not None and current.model not in catalog:
            # Say so right away: AI sort fails until another model is chosen.
            errors[CONF_AI_MODEL] = "unknown_model"

        return self.async_show_form(
            step_id=ENTRY_TYPE_AI,
            data_schema=self.add_suggested_values_to_schema(
                _ai_schema(current, catalog, key_required=False),
                _ai_suggested(current, user_input),
            ),
            errors=errors,
            description_placeholders={
                "key_status": f"…{current.api_key[-4:]}" if current.api_key else "—",
                **_TOKENS,
            },
        )
