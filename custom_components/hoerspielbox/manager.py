"""Handle scanned cards."""

from collections.abc import Callable
from time import monotonic
from typing import TypedDict

from homeassistant.components import persistent_notification
from homeassistant.components.media_player import (
    ATTR_MEDIA_CONTENT_ID,
    ATTR_MEDIA_CONTENT_TYPE,
    SERVICE_PLAY_MEDIA,
)
from homeassistant.components.media_player import DOMAIN as MEDIA_PLAYER_DOMAIN
from homeassistant.components.tag import EVENT_TAG_SCANNED, TAG_ID
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import ATTR_DEVICE_ID, ATTR_ENTITY_ID, STATE_UNAVAILABLE
from homeassistant.core import CALLBACK_TYPE, Event, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.storage import Store
from homeassistant.helpers.translation import async_get_translations
from homeassistant.util import dt as dt_util

from .const import (
    ALEXA_DOMAIN,
    CONF_DEBOUNCE,
    CONF_ECHO_CARDS,
    CONF_ECHO_ID,
    CONF_EPISODE,
    CONF_EPISODE_CARDS,
    CONF_READERS,
    CONF_SERIES,
    CONF_SERIES_ID,
    CONF_TEMPLATE,
    DEFAULT_DEBOUNCE,
    DOMAIN,
    MAX_UNKNOWN_CARDS,
    PLACEHOLDER,
)

STORAGE_VERSION = 1
NOTIFICATION_UNKNOWN = f"{DOMAIN}_unknown"
NOTIFICATION_PLAYBACK = f"{DOMAIN}_playback"

type HoerspielboxConfigEntry = ConfigEntry[HoerspielboxManager]


class StoredData(TypedDict):
    """Data that changes at runtime and survives a restart."""

    target_id: str | None
    # Tag ID -> time of the last scan (ISO), oldest first
    unknown_cards: dict[str, str]


@callback
def async_get_store(hass: HomeAssistant) -> Store[StoredData]:
    """Return the store for runtime data."""
    return Store(hass, STORAGE_VERSION, DOMAIN)


def build_sentence(template: str, episode: str) -> str:
    """Insert the episode into the sentence of a series."""
    # str.format would fail on other braces in the user's text
    return template.replace(PLACEHOLDER, episode.strip())


@callback
def async_get_echos(hass: HomeAssistant) -> dict[str, str]:
    """Return registry ID -> unique display name of all enabled Echo devices."""
    entries = [
        entry
        for entry in er.async_get(hass).entities.values()
        if entry.platform == ALEXA_DOMAIN
        and entry.domain == MEDIA_PLAYER_DOMAIN
        and entry.disabled_by is None
    ]
    names = {
        entry.id: er.async_get_full_entity_name(hass, entry) or entry.entity_id
        for entry in entries
    }
    used = list(names.values())
    result = {
        entry.id: (
            f"{names[entry.id]} ({entry.entity_id})"
            if used.count(names[entry.id]) > 1
            else names[entry.id]
        )
        for entry in entries
    }
    return dict(sorted(result.items(), key=lambda item: item[1].casefold()))


class HoerspielboxManager:
    """Map scanned cards to actions."""

    def __init__(self, hass: HomeAssistant, entry: HoerspielboxConfigEntry) -> None:
        """Initialize the manager."""
        self.hass = hass
        self.entry = entry
        self.target_id: str | None = None
        self.unknown_cards: dict[str, str] = {}
        self._store = async_get_store(hass)
        self._last_tag: str | None = None
        self._last_seen = 0.0
        self._target_listeners: set[Callable[[], None]] = set()

    async def async_load(self) -> None:
        """Load the target and the unknown cards."""
        if data := await self._store.async_load():
            self.target_id = data["target_id"]
            self.unknown_cards = data["unknown_cards"]

    async def _async_save(self) -> None:
        await self._store.async_save(
            {"target_id": self.target_id, "unknown_cards": dict(self.unknown_cards)}
        )

    @callback
    def async_listen(self) -> CALLBACK_TYPE:
        """Start listening for scans."""
        return self.hass.bus.async_listen(EVENT_TAG_SCANNED, self._handle_scan)

    @callback
    def async_add_target_listener(self, listener: Callable[[], None]) -> CALLBACK_TYPE:
        """Call listener whenever the target changes."""
        self._target_listeners.add(listener)

        @callback
        def remove() -> None:
            self._target_listeners.discard(listener)

        return remove

    @callback
    def _handle_scan(self, event: Event) -> None:
        """Filter and debounce scans."""
        # Options are read on every scan, so changes apply without a reload
        if event.data.get(ATTR_DEVICE_ID) not in self.entry.options[CONF_READERS]:
            return
        tag_id: str = event.data[TAG_ID]
        if self._is_repeat(tag_id):
            return
        self.entry.async_create_task(
            self.hass, self._async_process(tag_id), f"{DOMAIN} scan"
        )

    def _is_repeat(self, tag_id: str) -> bool:
        """Return if the card has been on the reader until just now.

        Every detection extends the window, so a card with a loose connection
        does not restart its episode.
        """
        now = monotonic()
        window = self.entry.options.get(CONF_DEBOUNCE, DEFAULT_DEBOUNCE)
        repeat = tag_id == self._last_tag and now - self._last_seen < window
        self._last_tag = tag_id
        self._last_seen = now
        return repeat

    async def _async_process(self, tag_id: str) -> None:
        options = self.entry.options
        if card := options[CONF_EPISODE_CARDS].get(tag_id):
            series = options[CONF_SERIES][card[CONF_SERIES_ID]]
            await self._async_play(
                build_sentence(series[CONF_TEMPLATE], card[CONF_EPISODE])
            )
        elif card := options[CONF_ECHO_CARDS].get(tag_id):
            if er.async_resolve_entity_id(er.async_get(self.hass), card[CONF_ECHO_ID]):
                await self.async_set_target(card[CONF_ECHO_ID])
            else:
                await self._async_notify(NOTIFICATION_PLAYBACK, "echo_missing")
        else:
            await self._async_remember(tag_id)

    async def _async_play(self, sentence: str) -> None:
        """Send the sentence to the target Echo."""
        if self.target_id is None:
            await self._async_notify(NOTIFICATION_PLAYBACK, "no_target")
            return
        entity_id = er.async_resolve_entity_id(er.async_get(self.hass), self.target_id)
        if entity_id is None:
            await self._async_notify(NOTIFICATION_PLAYBACK, "echo_missing")
            return
        state = self.hass.states.get(entity_id)
        if state is None or state.state == STATE_UNAVAILABLE:
            await self._async_notify(
                NOTIFICATION_PLAYBACK, "echo_unavailable", echo=entity_id
            )
            return
        try:
            await self.hass.services.async_call(
                MEDIA_PLAYER_DOMAIN,
                SERVICE_PLAY_MEDIA,
                {
                    ATTR_ENTITY_ID: entity_id,
                    ATTR_MEDIA_CONTENT_TYPE: "custom",
                    ATTR_MEDIA_CONTENT_ID: sentence,
                },
                blocking=True,
            )
        except HomeAssistantError as err:
            await self._async_notify(
                NOTIFICATION_PLAYBACK, "playback_failed", error=str(err)
            )
            return
        persistent_notification.async_dismiss(self.hass, NOTIFICATION_PLAYBACK)

    async def async_set_target(self, echo_id: str) -> None:
        """Set the target Echo by its entity registry ID."""
        self.target_id = echo_id
        for listener in list(self._target_listeners):
            listener()
        await self._async_save()

    async def _async_remember(self, tag_id: str) -> None:
        """Remember an unknown card, dropping the oldest ones."""
        self.unknown_cards.pop(tag_id, None)
        self.unknown_cards[tag_id] = dt_util.utcnow().isoformat()
        while len(self.unknown_cards) > MAX_UNKNOWN_CARDS:
            del self.unknown_cards[next(iter(self.unknown_cards))]
        await self._async_save()
        await self._async_notify(NOTIFICATION_UNKNOWN, "unknown_card", tag_id=tag_id)

    async def async_forget_unknown(self, tag_id: str) -> None:
        """Forget an unknown card."""
        if self.unknown_cards.pop(tag_id, None) is None:
            return
        if not self.unknown_cards:
            persistent_notification.async_dismiss(self.hass, NOTIFICATION_UNKNOWN)
        await self._async_save()

    async def _async_notify(
        self, notification_id: str, key: str, **placeholders: str
    ) -> None:
        """Show a notification in the system language."""
        translations = await async_get_translations(
            self.hass, self.hass.config.language, "exceptions", [DOMAIN]
        )
        message = translations[f"component.{DOMAIN}.exceptions.{key}.message"]
        for name, value in placeholders.items():
            message = message.replace(f"{{{name}}}", value)
        persistent_notification.async_create(
            self.hass, message, self.entry.title, notification_id
        )
