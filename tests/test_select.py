"""Tests for the target select entity."""

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er


@pytest.fixture
def entity_id(hass: HomeAssistant, setup, reader) -> str:
    """Return the entity ID of the select entity."""
    result = er.async_get(hass).async_get_entity_id(
        "select", "hoerspielbox", f"{setup.entry_id}_{reader}_target_echo"
    )
    assert result
    return result


async def _select(hass: HomeAssistant, entity_id: str, option: str) -> None:
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": entity_id, "option": option},
        blocking=True,
    )
    await hass.async_block_till_done()


async def test_select_and_cards_share_target(
    hass: HomeAssistant, play_calls, entity_id, scan, echos
) -> None:
    """Card and select entity change the same target."""
    state = hass.states.get(entity_id)
    assert state.state == "unknown"
    assert state.attributes["options"] == ["Echo Eins", "Echo Zwei"]

    await scan("card-two")
    assert hass.states.get(entity_id).state == "Echo Zwei"

    await _select(hass, entity_id, "Echo Eins")
    assert hass.states.get(entity_id).state == "Echo Eins"
    await scan("card-blaze")
    assert play_calls[0].data["entity_id"] == echos.one.entity_id


async def test_target_restored(hass: HomeAssistant, setup, entity_id) -> None:
    """The selection survives a reload."""
    await _select(hass, entity_id, "Echo Zwei")
    assert await hass.config_entries.async_reload(setup.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(entity_id).state == "Echo Zwei"


async def test_options_follow_registry(hass: HomeAssistant, entity_id, echos) -> None:
    """Added, renamed and other players are handled."""
    registry = er.async_get(hass)
    registry.async_get_or_create(
        "media_player", "alexa_media", "three", original_name="Echo Eins"
    )
    registry.async_get_or_create(
        "media_player", "sonos", "other", original_name="Sonos"
    )
    registry.async_update_entity(echos.two.entity_id, name="Kinderzimmer")
    await hass.async_block_till_done()
    options = hass.states.get(entity_id).attributes["options"]
    assert len(options) == 3
    assert "Kinderzimmer" in options
    assert "Echo Eins (media_player.echo_one)" in options
    assert "Sonos" not in options


async def test_one_entity_per_reader(
    hass: HomeAssistant, play_calls, setup, entity_id, scan, reader2, echos
) -> None:
    """Each reader is controlled by its own entity."""
    other = er.async_get(hass).async_get_entity_id(
        "select", "hoerspielbox", f"{setup.entry_id}_{reader2}_target_echo"
    )
    assert hass.states.get(other).name == "Hörspielbox Target Echo Leser Zwei"
    await _select(hass, other, "Echo Zwei")
    assert hass.states.get(entity_id).state == "unknown"
    await scan("card-blaze", reader2)
    assert play_calls[0].data["entity_id"] == echos.two.entity_id
