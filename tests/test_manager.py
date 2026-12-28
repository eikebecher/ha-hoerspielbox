"""Tests for scan handling."""

from itertools import pairwise

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import (
    async_get_persistent_notifications,
    async_mock_service,
)

from custom_components.hoerspielbox import manager as manager_module
from custom_components.hoerspielbox.manager import build_sentence, choose_episode


def _playback_errors(hass: HomeAssistant) -> list[str]:
    """Return the messages of all playback notifications."""
    return [
        notification["message"]
        for key, notification in async_get_persistent_notifications(hass).items()
        if key.startswith("hoerspielbox_playback_")
    ]


def _sentences(play_calls) -> list[str]:
    """Return what was said."""
    return [call.data["media_content_id"] for call in play_calls]


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """Control the debounce clock."""
    now = [1000.0]
    monkeypatch.setattr(manager_module, "monotonic", lambda: now[0])
    return now


@pytest.mark.parametrize(
    ("template", "episode", "expected"),
    [
        (
            "spiele Blaze und die Monstermaschinen das Album {folge}",
            "Der Drachen",
            "spiele Blaze und die Monstermaschinen das Album Der Drachen",
        ),
        ("spiele {folge} von Paw Patrol", " Folge 1 ", "spiele Folge 1 von Paw Patrol"),
        ("{x} {folge}", "a {b} {", "{x} a {b} {"),
    ],
)
def test_build_sentence(template: str, episode: str, expected: str) -> None:
    """The episode is inserted, other braces are left alone."""
    assert build_sentence(template, episode) == expected


async def test_episode_card_plays_on_target(
    hass: HomeAssistant, play_calls, setup, scan, echos
) -> None:
    """Each series uses its own sentence on the chosen Echo."""
    await scan("card-one")
    assert not play_calls
    await scan("card-blaze")
    await scan("card-paw")
    assert [dict(call.data) for call in play_calls] == [
        {
            "entity_id": echos.one.entity_id,
            "media_content_type": "custom",
            "media_content_id": (
                "spiele Blaze und die Monstermaschinen das Album Der Drachen"
            ),
        },
        {
            "entity_id": echos.one.entity_id,
            "media_content_type": "custom",
            "media_content_id": "spiele Folge 1 von Paw Patrol",
        },
    ]


async def test_echo_card_switches_target(play_calls, setup, scan, echos) -> None:
    """The last Echo card wins."""
    await scan("card-one")
    await scan("card-two")
    await scan("card-blaze")
    assert play_calls[0].data["entity_id"] == echos.two.entity_id


async def test_target_and_unknown_survive_reload(
    hass: HomeAssistant, play_calls, setup, scan, echos
) -> None:
    """Target and unknown cards are read back from storage."""
    await scan("card-two")
    await scan("new-card")
    assert await hass.config_entries.async_reload(setup.entry_id)
    await hass.async_block_till_done()
    assert list(setup.runtime_data.unknown_cards) == ["new-card"]
    await scan("card-blaze")
    assert play_calls[0].data["entity_id"] == echos.two.entity_id


async def test_renamed_echo_still_works(
    hass: HomeAssistant, play_calls, setup, scan, echos
) -> None:
    """A changed entity ID does not break target or card."""
    await scan("card-one")
    er.async_get(hass).async_update_entity(
        echos.one.entity_id, new_entity_id="media_player.renamed"
    )
    hass.states.async_set("media_player.renamed", "idle")
    await scan("card-blaze")
    assert play_calls[0].data["entity_id"] == "media_player.renamed"


@pytest.mark.parametrize("device_id", ["other-device", None])
async def test_other_readers_are_ignored(play_calls, setup, scan, device_id) -> None:
    """Scans of unselected devices have no effect at all."""
    await scan("card-one")
    await scan("card-blaze", device_id)
    await scan("new-card", device_id)
    await scan("card-two", device_id)
    assert not play_calls
    assert not setup.runtime_data.unknown_cards
    await scan("card-blaze")
    assert len(play_calls) == 1


async def test_debounce(play_calls, setup, scan, clock) -> None:
    """Repeats are ignored, and every repeat extends the window."""
    await scan("card-one")
    await scan("card-blaze")
    for _ in range(3):
        clock[0] += 4
        await scan("card-blaze")
    assert len(play_calls) == 1
    clock[0] += 5
    await scan("card-blaze")
    assert len(play_calls) == 2


async def test_debounce_only_same_card(play_calls, setup, scan, clock) -> None:
    """A different card in between acts at once."""
    await scan("card-one")
    await scan("card-blaze")
    await scan("card-paw")
    await scan("card-blaze")
    assert len(play_calls) == 3


async def test_debounce_can_be_disabled(
    hass: HomeAssistant, play_calls, setup, scan, clock
) -> None:
    """Zero disables debouncing, and options apply without a reload."""
    hass.config_entries.async_update_entry(
        setup, options={**setup.options, "debounce_seconds": 0}
    )
    await scan("card-one")
    await scan("card-blaze")
    await scan("card-blaze")
    assert len(play_calls) == 2


async def test_unknown_card(hass: HomeAssistant, play_calls, setup, scan) -> None:
    """Unknown cards are remembered and reported in the system language."""
    hass.config.language = "de"
    await scan("new-card")
    assert list(setup.runtime_data.unknown_cards) == ["new-card"]
    assert not play_calls
    notification = async_get_persistent_notifications(hass)["hoerspielbox_unknown"]
    assert "new-card" in notification["message"]
    assert "Unbekannte Karte" in notification["message"]


async def test_unknown_cards_are_limited(setup, scan) -> None:
    """The oldest cards are dropped, a rescan moves a card to the end."""
    for number in range(50):
        await scan(f"new-{number}")
    await scan("new-0")
    await scan("new-50")
    unknown = list(setup.runtime_data.unknown_cards)
    assert len(unknown) == 50
    assert unknown[-2:] == ["new-0", "new-50"]
    assert "new-1" not in unknown


async def test_no_target(hass: HomeAssistant, play_calls, setup, scan) -> None:
    """Without a target nothing is played and the user is told."""
    await scan("card-blaze")
    assert not play_calls
    assert _playback_errors(hass)


async def test_unavailable_target_keeps_target(
    hass: HomeAssistant, play_calls, setup, scan, echos
) -> None:
    """An unavailable Echo is reported, the error clears after success."""
    await scan("card-one")
    hass.states.async_set(echos.one.entity_id, "unavailable")
    await scan("card-blaze")
    assert not play_calls
    assert _playback_errors(hass)
    hass.states.async_set(echos.one.entity_id, "idle")
    await scan("card-paw")
    assert len(play_calls) == 1
    assert not _playback_errors(hass)


async def test_failing_service(hass: HomeAssistant, setup, scan) -> None:
    """A failing service call is reported."""
    async_mock_service(
        hass, "media_player", "play_media", raise_exception=HomeAssistantError("boom")
    )
    await scan("card-one")
    await scan("card-blaze")
    assert "boom" in _playback_errors(hass)[0]


async def test_removed_echo_keeps_old_target(
    hass: HomeAssistant, play_calls, setup, scan, echos, reader
) -> None:
    """A card of a removed Echo does not change the target."""
    await scan("card-one")
    er.async_get(hass).async_remove(echos.two.entity_id)
    await scan("card-two")
    assert setup.runtime_data.targets[reader] == echos.one.id
    assert _playback_errors(hass)


async def test_unload_stops_listening(
    hass: HomeAssistant, play_calls, setup, scan
) -> None:
    """After unloading, scans are ignored."""
    await scan("card-one")
    assert await hass.config_entries.async_unload(setup.entry_id)
    await scan("card-blaze")
    assert not play_calls


async def test_remove_entry_deletes_storage(
    hass: HomeAssistant, hass_storage, setup, scan
) -> None:
    """Removing the integration removes its stored data."""
    await scan("card-one")
    assert "hoerspielbox" in hass_storage
    assert await hass.config_entries.async_remove(setup.entry_id)
    await hass.async_block_till_done()
    assert "hoerspielbox" not in hass_storage


async def test_readers_have_their_own_target(
    hass: HomeAssistant, play_calls, setup, scan, echos, reader2
) -> None:
    """An Echo card only affects the reader it was held to."""
    await scan("card-one")
    await scan("card-blaze", reader2)
    assert not play_calls
    assert "Leser Zwei" in _playback_errors(hass)[0]
    await scan("card-two", reader2)
    await scan("card-blaze", reader2)
    await scan("card-blaze")
    assert [call.data["entity_id"] for call in play_calls] == [
        echos.two.entity_id,
        echos.one.entity_id,
    ]


async def test_success_keeps_error_of_other_reader(
    hass: HomeAssistant, play_calls, setup, scan, reader2
) -> None:
    """Playing in one room does not hide a problem in another."""
    await scan("card-blaze", reader2)
    await scan("card-one")
    await scan("card-blaze")
    assert len(play_calls) == 1
    assert len(_playback_errors(hass)) == 1


async def test_debounce_per_reader(play_calls, setup, scan, clock, reader2) -> None:
    """Scans in another room do not reset the debounce window."""
    await scan("card-one")
    await scan("card-two", reader2)
    await scan("card-blaze")
    await scan("card-blaze", reader2)
    await scan("card-blaze")
    assert len(play_calls) == 2


async def test_playlist_in_order(
    hass: HomeAssistant, play_calls, setup, scan, clock, reader2
) -> None:
    """Every reader has its own position, which survives a reload."""
    await scan("card-one")
    await scan("card-two", reader2)

    async def play(device_id: str | None = None) -> str:
        clock[0] += 60
        await scan("card-order", *([device_id] if device_id else []))
        return _sentences(play_calls)[-1]

    assert await play() == "spiele A von Paw Patrol"
    assert await play() == "spiele B von Paw Patrol"
    assert await play(reader2) == "spiele A von Paw Patrol"
    assert await hass.config_entries.async_reload(setup.entry_id)
    await hass.async_block_till_done()
    assert await play() == "spiele C von Paw Patrol"
    assert await play() == "spiele A von Paw Patrol"
    assert await play(reader2) == "spiele B von Paw Patrol"


async def test_failed_playback_keeps_position(
    hass: HomeAssistant, play_calls, setup, scan, clock, echos
) -> None:
    """An episode that was not started is not skipped."""
    await scan("card-one")
    hass.states.async_set(echos.one.entity_id, "unavailable")
    await scan("card-order")
    hass.states.async_set(echos.one.entity_id, "idle")
    clock[0] += 60
    await scan("card-order")
    assert _sentences(play_calls) == ["spiele A von Paw Patrol"]


async def test_playlist_random(play_calls, setup, scan, clock) -> None:
    """Random cards use the whole list and never repeat directly."""
    await scan("card-one")
    for _ in range(60):
        clock[0] += 60
        await scan("card-random")
    said = _sentences(play_calls)
    assert len(set(said)) == 3
    assert all(a != b for a, b in pairwise(said))


@pytest.mark.parametrize("mode", ["order", "random"])
@pytest.mark.parametrize(
    ("last", "episodes", "expected"),
    [("A", ["A"], "A"), ("gone", ["B"], "B"), (None, ["B"], "B")],
)
def test_choose_episode_edge_cases(mode, last, episodes, expected) -> None:
    """Short lists and removed episodes work."""
    assert choose_episode(mode, episodes, last) == expected
