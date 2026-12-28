"""Shared fixtures."""

from collections.abc import Awaitable, Callable
from types import SimpleNamespace

import pytest
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_mock_service,
)

from custom_components.hoerspielbox.const import DOMAIN


@pytest.fixture(autouse=True)
def _custom_integrations(enable_custom_integrations: None) -> None:
    """Load integrations from custom_components."""


@pytest.fixture
def reader(hass: HomeAssistant) -> str:
    """Return the device ID of an ESPHome reader."""
    entry = MockConfigEntry(domain="esphome")
    entry.add_to_hass(hass)
    return (
        dr.async_get(hass)
        .async_get_or_create(
            config_entry_id=entry.entry_id,
            identifiers={("esphome", "reader")},
            name="Leser",
        )
        .id
    )


@pytest.fixture
def reader2(hass: HomeAssistant, reader: str) -> str:
    """Return the device ID of a second reader."""
    registry = dr.async_get(hass)
    return registry.async_get_or_create(
        config_entry_id=registry.async_get(reader).config_entry_id,
        identifiers={("esphome", "reader2")},
        name="Leser Zwei",
    ).id


@pytest.fixture
def echos(hass: HomeAssistant) -> SimpleNamespace:
    """Register two available Echo devices."""
    registry = er.async_get(hass)
    result = SimpleNamespace()
    for key, name in (("one", "Echo Eins"), ("two", "Echo Zwei")):
        entity = registry.async_get_or_create(
            "media_player",
            "alexa_media",
            key,
            suggested_object_id=f"echo_{key}",
            original_name=name,
        )
        hass.states.async_set(entity.entity_id, "idle")
        setattr(result, key, entity)
    return result


@pytest.fixture
def options(reader: str, reader2: str, echos: SimpleNamespace) -> dict:
    """Return populated options."""
    return {
        "readers": [reader, reader2],
        "debounce_seconds": 5,
        "series": {
            "blaze": {
                "name": "Blaze",
                "template": "spiele Blaze und die Monstermaschinen das Album {folge}",
            },
            "paw": {"name": "Paw Patrol", "template": "spiele {folge} von Paw Patrol"},
        },
        "episode_cards": {
            "card-blaze": {"series_id": "blaze", "episode": "Der Drachen"},
            "card-paw": {"series_id": "paw", "episode": "Folge 1"},
        },
        "playlist_cards": {
            "card-order": {
                "series_id": "paw",
                "mode": "order",
                "episodes": ["A", "B", "C"],
            },
            "card-random": {
                "series_id": "paw",
                "mode": "random",
                "episodes": ["A", "B", "C"],
            },
        },
        "echo_cards": {
            "card-one": {"echo_id": echos.one.id},
            "card-two": {"echo_id": echos.two.id},
        },
    }


@pytest.fixture
def entry(hass: HomeAssistant, options: dict) -> MockConfigEntry:
    """Return a config entry that is not yet set up."""
    entry = MockConfigEntry(
        domain=DOMAIN, title="Hörspielbox", options=options, minor_version=2
    )
    entry.add_to_hass(hass)
    return entry


@pytest.fixture
def play_calls(hass: HomeAssistant) -> list[ServiceCall]:
    """Record play_media calls."""
    return async_mock_service(hass, "media_player", "play_media")


@pytest.fixture
async def setup(hass: HomeAssistant, entry: MockConfigEntry) -> MockConfigEntry:
    """Set up the integration."""
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


@pytest.fixture
def scan(hass: HomeAssistant, reader: str) -> Callable[..., Awaitable[None]]:
    """Return a function that simulates a scan."""

    async def _scan(tag_id: str, device_id: str | None = reader) -> None:
        hass.bus.async_fire("tag_scanned", {"tag_id": tag_id, "device_id": device_id})
        await hass.async_block_till_done()

    return _scan
