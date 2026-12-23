"""Config flow for the Intelligent Shopping List integration.

Two kinds of entry, each with its own setup and its own options:

* a shopping list (any number): name and card language; options for the
  undo history size and the card resource;
* OpenRouter AI (at most one, optional): API key, model, instruction and
  groups for the "AI sort" button.
"""

from __future__ import annotations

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
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
from homeassistant.util import slugify

from .ai import (
    AiSettings,
    async_fetch_catalog,
    async_get_ai_entry,
    async_validate_api_key,
    is_ai_entry,
    normalize_group_entries,
    suggested_models,
)
from .const import (
    AI_ENTRY_TITLE,
    CONF_AI_API_KEY,
    CONF_AI_GROUPS,
    CONF_AI_INSTRUCTION,
    CONF_AI_MODEL,
    CONF_AUTO_REGISTER_RESOURCE,
    CONF_ENTRY_TYPE,
    CONF_LANGUAGE,
    CONF_NAME,
    CONF_STORAGE_KEY,
    CONF_UNDO_LIMIT,
    CONFIG_ENTRY_MINOR_VERSION,
    CONFIG_ENTRY_VERSION,
    DEFAULT_AI_INSTRUCTION,
    DEFAULT_LANGUAGE,
    DEFAULT_UNDO_LIMIT,
    DOMAIN,
    ENTRY_TYPE_AI,
    LANGUAGES,
    MAX_UNDO_LIMIT,
    MIN_UNDO_LIMIT,
)

LANGUAGE_SELECTOR = SelectSelector(
    SelectSelectorConfig(
        options=LANGUAGES,
        mode=SelectSelectorMode.DROPDOWN,
        translation_key="language",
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
    groups, group_error = normalize_group_entries(user_input.get(CONF_AI_GROUPS) or [])
    if group_error:
        errors[CONF_AI_GROUPS] = group_error
    # A typed model ID must exist (checked only when the catalogue is
    # reachable, so an outage doesn't block saving).
    if catalog is not None and model not in catalog:
        errors[CONF_AI_MODEL] = "unknown_model"
    if not api_key:
        errors[CONF_AI_API_KEY] = "api_key_required"
    elif api_key != current.api_key:
        if key_error := await async_validate_api_key(hass, api_key):
            errors[CONF_AI_API_KEY] = key_error
    settings = AiSettings(
        api_key=api_key,
        model=model,
        instruction=instruction or DEFAULT_AI_INSTRUCTION,
        group_entries=groups,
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
            vol.Optional(CONF_AI_GROUPS): TextSelector(
                TextSelectorConfig(multiple=True)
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
    return {k: v for k, v in values.items() if k != CONF_AI_API_KEY}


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
            options=settings.options(),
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
            return self.async_create_entry(title="", data=data)

        schema = vol.Schema(
            {
                vol.Required(
                    CONF_LANGUAGE, default=opts.get(CONF_LANGUAGE, DEFAULT_LANGUAGE)
                ): LANGUAGE_SELECTOR,
                vol.Required(
                    CONF_UNDO_LIMIT,
                    default=opts.get(CONF_UNDO_LIMIT, DEFAULT_UNDO_LIMIT),
                ): UNDO_LIMIT_SELECTOR,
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


class OpenRouterAiOptionsFlow(OptionsFlow):
    """Options of the OpenRouter AI entry."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return await self.async_step_openrouter_ai(user_input)

    async def async_step_openrouter_ai(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        entry = self.config_entry
        current = AiSettings.from_mapping({**entry.options, **entry.data})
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
                return self.async_create_entry(title="", data=settings.options())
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
