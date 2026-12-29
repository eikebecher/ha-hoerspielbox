"""Handle scanned cards."""

from asyncio import Queue
from collections.abc import Callable, Sequence
from random import choice
from time import monotonic
from typing import Any, NotRequired, TypedDict, override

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
from homeassistant.helpers import device_registry as dr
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
    CONF_EPISODES,
    CONF_MODE,
    CONF_PLAYLIST_CARDS,
    CONF_READERS,
    CONF_SERIES,
    CONF_SERIES_ID,
    CONF_TEMPLATE,
    DEFAULT_DEBOUNCE,
    DOMAIN,
    MAX_UNKNOWN_CARDS,
    MODE_RANDOM,
    PLACEHOLDER,
)

STORAGE_VERSION = 2
NOTIFICATION_UNKNOWN = f"{DOMAIN}_unknown"
NOTIFICATION_PLAYBACK = f"{DOMAIN}_playback"

type HoerspielboxConfigEntry = ConfigEntry[HoerspielboxManager]


class StoredData(TypedDict):
    """Data that changes at runtime and survives a restart."""

    # Device ID of the reader -> entity registry ID of the Echo
    targets: dict[str, str]
    # Device ID of the reader -> tag ID of a playlist card -> last episode
    last_played: dict[str, dict[str, str]]
    # Tag ID -> time of the last scan (ISO), oldest first
    unknown_cards: dict[str, str]
    # Target of all readers before version 0.2, until it has been taken over
    shared_target: NotRequired[str | None]


class HoerspielboxStore(Store[StoredData]):
    """Store that can read the data of version 0.1."""

    @override
    async def _async_migrate_func(
        self,
        old_major_version: int,
        old_minor_version: int,
        old_data: dict[str, Any],
    ) -> StoredData:
        return {
            "targets": {},
            "last_played": {},
            "unknown_cards": old_data["unknown_cards"],
            "shared_target": old_data["target_id"],
        }


@callback
def async_get_store(hass: HomeAssistant) -> HoerspielboxStore:
    """Return the store for runtime data."""
    return HoerspielboxStore(hass, STORAGE_VERSION, DOMAIN)


def build_sentence(template: str, episode: str) -> str:
    """Insert the episode into the sentence of a series."""
    # str.format would fail on other braces in the user's text
    return template.replace(PLACEHOLDER, episode.strip())


def choose_episode(mode: str, episodes: Sequence[str], last: str | None) -> str:
    """Choose the next episode of a playlist card."""
    if mode == MODE_RANDOM:
        return choice([item for item in episodes if item != last] or episodes)
    # The title is remembered instead of an index, so edits do not shift it
    if last not in episodes:
        return episodes[0]
    return episodes[(episodes.index(last) + 1) % len(episodes)]


@callback
def async_get_reader_name(hass: HomeAssistant, reader_id: str) -> str:
    """Return the name of a reader."""
    device = dr.async_get(hass).async_get(reader_id)
    return (device and (device.name_by_user or device.name)) or reader_id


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
        self.targets: dict[str, str] = {}
        self.last_played: dict[str, dict[str, str]] = {}
        self.unknown_cards: dict[str, str] = {}
        self._store = async_get_store(hass)
        # Device ID of the reader -> last tag ID and when it was detected
        self._last_scans: dict[str, tuple[str, float]] = {}
        self._target_listeners: set[Callable[[], None]] = set()
        # Device ID of the reader -> cards for the dialog that assigns them
        self._learners: dict[str, Queue[str]] = {}

    async def async_load(self) -> None:
        """Load the stored data."""
        if data := await self._store.async_load():
            self.targets = data["targets"]
            self.last_played = data["last_played"]
            self.unknown_cards = data["unknown_cards"]
            if shared_target := data.get("shared_target"):
                self.targets = dict.fromkeys(
                    self.entry.options[CONF_READERS], shared_target
                )
                await self._async_save()

    async def _async_save(self) -> None:
        await self._store.async_save(
            {
                "targets": self.targets,
                "last_played": self.last_played,
                "unknown_cards": self.unknown_cards,
            }
        )

    @callback
    def async_listen(self) -> CALLBACK_TYPE:
        """Start listening for scans."""
        return self.hass.bus.async_listen(EVENT_TAG_SCANNED, self._handle_scan)

    @callback
    def async_add_target_listener(self, listener: Callable[[], None]) -> CALLBACK_TYPE:
        """Call listener whenever a target changes."""
        self._target_listeners.add(listener)

        @callback
        def remove() -> None:
            self._target_listeners.discard(listener)

        return remove

    @callback
    def async_start_learning(self, reader_id: str) -> tuple[Queue[str], CALLBACK_TYPE]:
        """Collect the cards of a reader instead of playing them."""
        cards: Queue[str] = Queue()
        self._learners[reader_id] = cards

        @callback
        def stop() -> None:
            # Another dialog may have taken over the reader
            if self._learners.get(reader_id) is cards:
                del self._learners[reader_id]

        return cards, stop

    @callback
    def _handle_scan(self, event: Event) -> None:
        """Filter and debounce scans."""
        # Options are read on every scan, so changes apply without a reload
        reader_id = event.data.get(ATTR_DEVICE_ID)
        if reader_id not in self.entry.options[CONF_READERS]:
            return
        tag_id: str = event.data[TAG_ID]
        if self._is_repeat(reader_id, tag_id):
            return
        if (cards := self._learners.get(reader_id)) is not None:
            cards.put_nowait(tag_id)
            return
        self.entry.async_create_task(
            self.hass, self._async_process(reader_id, tag_id), f"{DOMAIN} scan"
        )

    def _is_repeat(self, reader_id: str, tag_id: str) -> bool:
        """Return if the card has been on the reader until just now.

        Every detection extends the window, so a card with a loose connection
        does not restart its episode.
        """
        now = monotonic()
        window = self.entry.options.get(CONF_DEBOUNCE, DEFAULT_DEBOUNCE)
        last_tag, last_seen = self._last_scans.get(reader_id, (None, 0.0))
        self._last_scans[reader_id] = (tag_id, now)
        return tag_id == last_tag and now - last_seen < window

    async def _async_process(self, reader_id: str, tag_id: str) -> None:
        options = self.entry.options
        if card := options[CONF_EPISODE_CARDS].get(tag_id):
            await self._async_play(reader_id, card[CONF_SERIES_ID], card[CONF_EPISODE])
        elif card := options[CONF_PLAYLIST_CARDS].get(tag_id):
            last_played = self.last_played.setdefault(reader_id, {})
            episode = choose_episode(
                card[CONF_MODE], card[CONF_EPISODES], last_played.get(tag_id)
            )
            if await self._async_play(reader_id, card[CONF_SERIES_ID], episode):
                last_played[tag_id] = episode
                await self._async_save()
        elif card := options[CONF_ECHO_CARDS].get(tag_id):
            if er.async_resolve_entity_id(er.async_get(self.hass), card[CONF_ECHO_ID]):
                await self.async_set_target(reader_id, card[CONF_ECHO_ID])
            else:
                await self._async_notify_playback(reader_id, "echo_missing")
        else:
            await self._async_remember(tag_id)

    async def _async_play(self, reader_id: str, series_id: str, episode: str) -> bool:
        """Play an episode on the Echo of the reader and return if it was sent."""
        if (target_id := self.targets.get(reader_id)) is None:
            await self._async_notify_playback(reader_id, "no_target")
            return False
        entity_id = er.async_resolve_entity_id(er.async_get(self.hass), target_id)
        if entity_id is None:
            await self._async_notify_playback(reader_id, "echo_missing")
            return False
        state = self.hass.states.get(entity_id)
        if state is None or state.state == STATE_UNAVAILABLE:
            await self._async_notify_playback(
                reader_id, "echo_unavailable", echo=entity_id
            )
            return False
        template = self.entry.options[CONF_SERIES][series_id][CONF_TEMPLATE]
        try:
            await self.hass.services.async_call(
                MEDIA_PLAYER_DOMAIN,
                SERVICE_PLAY_MEDIA,
                {
                    ATTR_ENTITY_ID: entity_id,
                    ATTR_MEDIA_CONTENT_TYPE: "custom",
                    ATTR_MEDIA_CONTENT_ID: build_sentence(template, episode),
                },
                blocking=True,
            )
        except HomeAssistantError as err:
            await self._async_notify_playback(
                reader_id, "playback_failed", error=str(err)
            )
            return False
        persistent_notification.async_dismiss(
            self.hass, f"{NOTIFICATION_PLAYBACK}_{reader_id}"
        )
        return True

    async def async_set_target(self, reader_id: str, echo_id: str) -> None:
        """Set the Echo of a reader by its entity registry ID."""
        self.targets[reader_id] = echo_id
        for listener in list(self._target_listeners):
            listener()
        await self._async_save()

    async def async_forget_playlist(self, tag_id: str) -> None:
        """Forget the positions of a deleted playlist card."""
        for last_played in self.last_played.values():
            last_played.pop(tag_id, None)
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

    async def _async_notify_playback(
        self, reader_id: str, key: str, **placeholders: str
    ) -> None:
        """Tell why a reader could not do what the card asks for."""
        await self._async_notify(
            f"{NOTIFICATION_PLAYBACK}_{reader_id}",
            key,
            reader=async_get_reader_name(self.hass, reader_id),
            **placeholders,
        )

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
