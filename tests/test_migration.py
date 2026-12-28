"""Tests for the update from version 0.1."""

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry


async def test_update_from_0_1(
    hass: HomeAssistant, hass_storage, options, echos, reader, reader2, scan, play_calls
) -> None:
    """Cards, target, unknown cards and the entity ID are kept."""
    del options["playlist_cards"]
    entry = MockConfigEntry(
        domain="hoerspielbox", title="Hörspielbox", options=options, minor_version=1
    )
    entry.add_to_hass(hass)
    er.async_get(hass).async_get_or_create(
        "select",
        "hoerspielbox",
        f"{entry.entry_id}_target_echo",
        suggested_object_id="my_box",
        config_entry=entry,
    )
    hass_storage["hoerspielbox"] = {
        "version": 1,
        "minor_version": 1,
        "key": "hoerspielbox",
        "data": {
            "target_id": echos.two.id,
            "unknown_cards": {"old-card": "2026-12-28T18:00:00+00:00"},
        },
    }

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.minor_version == 2
    assert entry.options == {**options, "playlist_cards": {}}
    assert list(entry.runtime_data.unknown_cards) == ["old-card"]
    assert entry.runtime_data.targets == {reader: echos.two.id, reader2: echos.two.id}
    assert hass.states.get("select.my_box").state == "Echo Zwei"
    entities = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    assert len(entities) == 2

    # The old shared target must not come back after a change
    await scan("card-one")
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.runtime_data.targets == {reader: echos.one.id, reader2: echos.two.id}
