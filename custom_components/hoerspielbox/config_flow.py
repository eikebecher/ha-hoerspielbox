"""Config and options flow for Hörspielbox."""

from collections.abc import Mapping
from typing import Any, override

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntryState,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.selector import (
    BooleanSelector,
    DeviceSelector,
    DeviceSelectorConfig,
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
)
from homeassistant.util import dt as dt_util
from homeassistant.util.ulid import ulid_now

from .const import (
    ALEXA_DOMAIN,
    CONF_DEBOUNCE,
    CONF_ECHO_CARDS,
    CONF_ECHO_ID,
    CONF_EPISODE,
    CONF_EPISODE_CARDS,
    CONF_NAME,
    CONF_READERS,
    CONF_SERIES,
    CONF_SERIES_ID,
    CONF_TEMPLATE,
    DEFAULT_DEBOUNCE,
    DOMAIN,
    PLACEHOLDER,
)
from .manager import HoerspielboxConfigEntry, HoerspielboxManager, async_get_echos

ATTR_ACTION = "action"
ATTR_DELETE = "delete"
ATTR_ECHO = "echo"
ATTR_ITEM = "item"
ATTR_TAG_ID = "tag_id"

SETTINGS_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_READERS): DeviceSelector(
            DeviceSelectorConfig(filter={"integration": "esphome"}, multiple=True)
        ),
        vol.Required(CONF_DEBOUNCE, default=DEFAULT_DEBOUNCE): NumberSelector(
            NumberSelectorConfig(
                min=0,
                max=60,
                step=1,
                mode=NumberSelectorMode.BOX,
                unit_of_measurement="s",
            )
        ),
    }
)
SERIES_FIELDS = {
    vol.Required(CONF_NAME): TextSelector(),
    vol.Required(CONF_TEMPLATE): TextSelector(),
}
ECHO_SELECTOR = EntitySelector(
    EntitySelectorConfig(filter={"integration": ALEXA_DOMAIN, "domain": "media_player"})
)
DELETE_FIELD = {vol.Required(ATTR_DELETE, default=False): BooleanSelector()}
SERIES_PLACEHOLDERS = {
    "placeholder": PLACEHOLDER,
    "example": f"spiele Blaze und die Monstermaschinen das Album {PLACEHOLDER}",
}


def _dropdown(options: Mapping[str, str], custom_value: bool = False) -> SelectSelector:
    return SelectSelector(
        SelectSelectorConfig(
            options=[
                SelectOptionDict(value=value, label=label)
                for value, label in options.items()
            ],
            custom_value=custom_value,
            mode=SelectSelectorMode.DROPDOWN,
        )
    )


def _settings(user_input: dict[str, Any]) -> dict[str, Any]:
    return {
        CONF_READERS: user_input[CONF_READERS],
        CONF_DEBOUNCE: int(user_input[CONF_DEBOUNCE]),
    }


class HoerspielboxConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up the readers."""

    @staticmethod
    @callback
    @override
    def async_get_options_flow(
        config_entry: HoerspielboxConfigEntry,
    ) -> HoerspielboxOptionsFlow:
        """Return the options flow."""
        return HoerspielboxOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Choose the readers."""
        errors = {}
        if user_input is not None:
            if user_input[CONF_READERS]:
                return self.async_create_entry(
                    title="Hörspielbox",
                    data={},
                    options={
                        **_settings(user_input),
                        CONF_SERIES: {},
                        CONF_EPISODE_CARDS: {},
                        CONF_ECHO_CARDS: {},
                    },
                )
            errors[CONF_READERS] = "no_reader"
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                SETTINGS_SCHEMA, user_input
            ),
            errors=errors,
        )


class HoerspielboxOptionsFlow(OptionsFlow):
    """Manage series and cards.

    Every step saves at once and returns to the menu, so that several cards can
    be assigned in a row and closing the dialog loses nothing.
    """

    _item: str
    _tag_id: str | None = None

    @property
    def _options(self) -> Mapping[str, Any]:
        return self.config_entry.options

    @property
    def _manager(self) -> HoerspielboxManager:
        return self.config_entry.runtime_data

    @callback
    def _save(self, changes: dict[str, Any]) -> None:
        self.hass.config_entries.async_update_entry(
            self.config_entry, options={**self._options, **changes}
        )

    @callback
    def _save_item(self, section: str, key: str, value: dict[str, Any]) -> None:
        self._save({section: {**self._options[section], key: value}})

    @callback
    def _delete_item(self, section: str, key: str) -> None:
        self._save(
            {section: {k: v for k, v in self._options[section].items() if k != key}}
        )

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show the main menu."""
        if self.config_entry.state is not ConfigEntryState.LOADED:
            return self.async_abort(reason="not_loaded")
        self._tag_id = None
        menu = ["series"]
        if self._manager.unknown_cards:
            menu.insert(0, "unknown")
        if self._options[CONF_SERIES]:
            menu.append("episodes")
        return self.async_show_menu(
            step_id="init",
            menu_options=[*menu, "echos", "settings", "done"],
            description_placeholders={
                "series_count": str(len(self._options[CONF_SERIES])),
                "episode_count": str(len(self._options[CONF_EPISODE_CARDS])),
                "echo_count": str(len(self._options[CONF_ECHO_CARDS])),
                "unknown_count": str(len(self._manager.unknown_cards)),
            },
        )

    async def async_step_done(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Close the flow, everything is saved already."""
        return self.async_create_entry(data=dict(self._options))

    async def async_step_settings(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change readers and debounce time."""
        errors = {}
        if user_input is not None:
            if user_input[CONF_READERS]:
                self._save(_settings(user_input))
                return await self.async_step_init()
            errors[CONF_READERS] = "no_reader"
        return self.async_show_form(
            step_id="settings",
            data_schema=self.add_suggested_values_to_schema(
                SETTINGS_SCHEMA, user_input or self._options
            ),
            errors=errors,
        )

    # Unknown cards

    def _unknown_options(self) -> dict[str, str]:
        """Return unknown cards with their scan time, newest first."""
        return {
            tag_id: f"{tag_id} ({self._format_time(scanned)})"
            for tag_id, scanned in reversed(self._manager.unknown_cards.items())
        }

    @staticmethod
    def _format_time(value: str) -> str:
        parsed = dt_util.parse_datetime(value, raise_on_error=True)
        return dt_util.as_local(parsed).strftime("%Y-%m-%d %H:%M")

    async def async_step_unknown(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Choose an unknown card and what to do with it."""
        errors = {}
        if user_input is not None:
            tag_id = user_input[ATTR_TAG_ID]
            action = user_input[ATTR_ACTION]
            if action == "discard":
                await self._manager.async_forget_unknown(tag_id)
                return await self.async_step_init()
            self._tag_id = tag_id
            if action == "echo":
                return await self.async_step_echo_add()
            if self._options[CONF_SERIES]:
                return await self.async_step_episode_add()
            errors["base"] = "no_series"
        unknown = self._unknown_options()
        if not unknown:
            return await self.async_step_init()
        schema = vol.Schema(
            {
                vol.Required(ATTR_TAG_ID, default=next(iter(unknown))): _dropdown(
                    unknown
                ),
                vol.Required(ATTR_ACTION, default="episode"): SelectSelector(
                    SelectSelectorConfig(
                        options=["episode", "echo", "discard"],
                        mode=SelectSelectorMode.LIST,
                        translation_key="unknown_action",
                    )
                ),
            }
        )
        return self.async_show_form(
            step_id="unknown",
            data_schema=self.add_suggested_values_to_schema(schema, user_input),
            errors=errors,
        )

    # Series

    async def async_step_series(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show the series menu."""
        return self._show_submenu("series", "series", CONF_SERIES)

    @callback
    def _show_submenu(
        self, step_id: str, prefix: str, section: str
    ) -> ConfigFlowResult:
        menu = [f"{prefix}_add"]
        if self._options[section]:
            menu.append(f"{prefix}_select")
        return self.async_show_menu(step_id=step_id, menu_options=[*menu, "init"])

    @callback
    def _show_select(self, step_id: str, labels: dict[str, str]) -> ConfigFlowResult:
        labels = dict(sorted(labels.items(), key=lambda item: item[1].casefold()))
        return self.async_show_form(
            step_id=step_id,
            data_schema=vol.Schema({vol.Required(ATTR_ITEM): _dropdown(labels)}),
        )

    def _validate_series(
        self, series: dict[str, str], own_id: str | None = None
    ) -> dict[str, str]:
        errors = {}
        if not series[CONF_NAME]:
            errors[CONF_NAME] = "empty"
        elif any(
            other[CONF_NAME].casefold() == series[CONF_NAME].casefold()
            for series_id, other in self._options[CONF_SERIES].items()
            if series_id != own_id
        ):
            errors[CONF_NAME] = "name_exists"
        if PLACEHOLDER not in series[CONF_TEMPLATE]:
            errors[CONF_TEMPLATE] = "missing_placeholder"
        return errors

    async def async_step_series_add(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Add a series."""
        errors = {}
        if user_input is not None:
            series = {key: value.strip() for key, value in user_input.items()}
            if not (errors := self._validate_series(series)):
                self._save_item(CONF_SERIES, ulid_now(), series)
                return await self.async_step_init()
        return self.async_show_form(
            step_id="series_add",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema(SERIES_FIELDS), user_input
            ),
            errors=errors,
            description_placeholders=SERIES_PLACEHOLDERS,
        )

    async def async_step_series_select(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Choose a series to change."""
        if user_input is not None:
            self._item = user_input[ATTR_ITEM]
            return await self.async_step_series_edit()
        return self._show_select("series_select", self._series_names())

    async def async_step_series_edit(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change or delete a series."""
        errors = {}
        if user_input is not None:
            if user_input[ATTR_DELETE]:
                if not any(
                    card[CONF_SERIES_ID] == self._item
                    for card in self._options[CONF_EPISODE_CARDS].values()
                ):
                    self._delete_item(CONF_SERIES, self._item)
                    return await self.async_step_init()
                errors["base"] = "series_in_use"
            else:
                series = {
                    key: user_input[key].strip() for key in (CONF_NAME, CONF_TEMPLATE)
                }
                if not (errors := self._validate_series(series, self._item)):
                    self._save_item(CONF_SERIES, self._item, series)
                    return await self.async_step_init()
        return self.async_show_form(
            step_id="series_edit",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema({**SERIES_FIELDS, **DELETE_FIELD}),
                user_input or self._options[CONF_SERIES][self._item],
            ),
            errors=errors,
            description_placeholders=SERIES_PLACEHOLDERS,
        )

    # Cards

    def _series_names(self) -> dict[str, str]:
        return {
            series_id: series[CONF_NAME]
            for series_id, series in self._options[CONF_SERIES].items()
        }

    def _tag_field(self) -> dict[Any, Any]:
        """Return a field to choose an unknown card or type a tag ID."""
        return {
            vol.Required(
                ATTR_TAG_ID, description={"suggested_value": self._tag_id}
            ): _dropdown(self._unknown_options(), custom_value=True)
        }

    def _validate_tag(self, tag_id: str) -> dict[str, str]:
        if not tag_id:
            return {ATTR_TAG_ID: "empty"}
        if (
            tag_id in self._options[CONF_EPISODE_CARDS]
            or tag_id in self._options[CONF_ECHO_CARDS]
        ):
            return {ATTR_TAG_ID: "tag_in_use"}
        return {}

    def _episode_fields(self) -> dict[Any, Any]:
        return {
            vol.Required(CONF_SERIES_ID): _dropdown(self._series_names()),
            vol.Required(CONF_EPISODE): TextSelector(),
        }

    async def async_step_episodes(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show the episode card menu."""
        return self._show_submenu("episodes", "episode", CONF_EPISODE_CARDS)

    async def async_step_episode_add(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Add an episode card."""
        errors = {}
        if user_input is not None:
            tag_id = user_input[ATTR_TAG_ID].strip()
            episode = user_input[CONF_EPISODE].strip()
            errors = self._validate_tag(tag_id)
            if not episode:
                errors[CONF_EPISODE] = "empty"
            if not errors:
                self._save_item(
                    CONF_EPISODE_CARDS,
                    tag_id,
                    {
                        CONF_SERIES_ID: user_input[CONF_SERIES_ID],
                        CONF_EPISODE: episode,
                    },
                )
                await self._manager.async_forget_unknown(tag_id)
                return await self.async_step_init()
        return self.async_show_form(
            step_id="episode_add",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema({**self._tag_field(), **self._episode_fields()}),
                user_input,
            ),
            errors=errors,
        )

    async def async_step_episode_select(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Choose an episode card to change."""
        if user_input is not None:
            self._item = user_input[ATTR_ITEM]
            return await self.async_step_episode_edit()
        names = self._series_names()
        return self._show_select(
            "episode_select",
            {
                tag_id: (
                    f"{names[card[CONF_SERIES_ID]]}: {card[CONF_EPISODE]} ({tag_id})"
                )
                for tag_id, card in self._options[CONF_EPISODE_CARDS].items()
            },
        )

    async def async_step_episode_edit(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change or delete an episode card."""
        errors = {}
        if user_input is not None:
            if user_input[ATTR_DELETE]:
                self._delete_item(CONF_EPISODE_CARDS, self._item)
                return await self.async_step_init()
            if episode := user_input[CONF_EPISODE].strip():
                self._save_item(
                    CONF_EPISODE_CARDS,
                    self._item,
                    {
                        CONF_SERIES_ID: user_input[CONF_SERIES_ID],
                        CONF_EPISODE: episode,
                    },
                )
                return await self.async_step_init()
            errors[CONF_EPISODE] = "empty"
        return self.async_show_form(
            step_id="episode_edit",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema({**self._episode_fields(), **DELETE_FIELD}),
                user_input or self._options[CONF_EPISODE_CARDS][self._item],
            ),
            errors=errors,
            description_placeholders={"tag_id": self._item},
        )

    def _echo_id(self, entity_id: str | None) -> str | None:
        """Return the registry ID of an Echo, or None for other entities."""
        if entity_id is None:
            return None
        entry = er.async_get(self.hass).async_get(entity_id)
        if entry is None or entry.platform != ALEXA_DOMAIN:
            return None
        return entry.id

    async def async_step_echos(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show the Echo card menu."""
        return self._show_submenu("echos", "echo", CONF_ECHO_CARDS)

    async def async_step_echo_add(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Add an Echo card."""
        errors = {}
        if user_input is not None:
            tag_id = user_input[ATTR_TAG_ID].strip()
            errors = self._validate_tag(tag_id)
            if (echo_id := self._echo_id(user_input[ATTR_ECHO])) is None:
                errors[ATTR_ECHO] = "unknown_echo"
            if not errors:
                self._save_item(CONF_ECHO_CARDS, tag_id, {CONF_ECHO_ID: echo_id})
                await self._manager.async_forget_unknown(tag_id)
                return await self.async_step_init()
        return self.async_show_form(
            step_id="echo_add",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema(
                    {**self._tag_field(), vol.Required(ATTR_ECHO): ECHO_SELECTOR}
                ),
                user_input,
            ),
            errors=errors,
        )

    async def async_step_echo_select(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Choose an Echo card to change."""
        if user_input is not None:
            self._item = user_input[ATTR_ITEM]
            return await self.async_step_echo_edit()
        echos = async_get_echos(self.hass)
        return self._show_select(
            "echo_select",
            {
                tag_id: f"{echos.get(card[CONF_ECHO_ID], '?')} ({tag_id})"
                for tag_id, card in self._options[CONF_ECHO_CARDS].items()
            },
        )

    async def async_step_echo_edit(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change or delete an Echo card."""
        errors = {}
        if user_input is not None:
            if user_input[ATTR_DELETE]:
                self._delete_item(CONF_ECHO_CARDS, self._item)
                return await self.async_step_init()
            if echo_id := self._echo_id(user_input.get(ATTR_ECHO)):
                self._save_item(CONF_ECHO_CARDS, self._item, {CONF_ECHO_ID: echo_id})
                return await self.async_step_init()
            errors[ATTR_ECHO] = "unknown_echo"
        current = er.async_resolve_entity_id(
            er.async_get(self.hass),
            self._options[CONF_ECHO_CARDS][self._item][CONF_ECHO_ID],
        )
        return self.async_show_form(
            step_id="echo_edit",
            data_schema=self.add_suggested_values_to_schema(
                # Optional, so a card can be deleted after its Echo was removed
                vol.Schema({vol.Optional(ATTR_ECHO): ECHO_SELECTOR, **DELETE_FIELD}),
                user_input or {ATTR_ECHO: current},
            ),
            errors=errors,
            description_placeholders={"tag_id": self._item},
        )
