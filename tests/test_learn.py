"""Tests for assigning a list of episodes to cards."""

import asyncio
from unittest.mock import patch

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import (
    async_get_persistent_notifications,
)

from .test_config_flow import Flow


class LearnFlow(Flow):
    """Drive the learning dialog."""

    async def start(self, episodes: str, reader: str, series: str = "paw") -> dict:
        """Open the dialog and submit the episodes."""
        await self.open("learn")
        return await self.send(
            {"series_id": series, "reader": reader, "episodes": episodes}
        )

    async def refresh(self) -> dict:
        """Fetch the current step, as the frontend does."""
        self.result = await self.manager.async_configure(self.result["flow_id"])
        return self.result

    async def choose(self, step: str) -> dict:
        """Choose a menu entry."""
        return await self.send({"next_step_id": step})


@pytest.fixture
def flow(hass: HomeAssistant, setup) -> LearnFlow:
    """Return a flow driver."""
    return LearnFlow(hass, setup)


async def _settle(hass: HomeAssistant) -> None:
    """Let the background task handle all scans, without waiting for its timeout."""
    for _ in range(20):
        await asyncio.sleep(0)
    await hass.async_block_till_done()


@pytest.fixture
def scan(hass: HomeAssistant, scan):
    """Return a function that scans a card and lets the dialog react."""

    async def _scan(*args: str) -> None:
        await scan(*args)
        await _settle(hass)

    return _scan


def _cards(entry) -> dict[str, str]:
    return {
        tag_id: card["episode"]
        for tag_id, card in entry.options["episode_cards"].items()
        if card["series_id"] == "paw"
    }


async def test_learn(hass, flow, setup, scan, reader, play_calls) -> None:
    """Cards get the episodes in order and play nothing."""
    result = await flow.start("Folge 1\n X \n\nY\nX", reader)
    assert result["type"] is FlowResultType.SHOW_PROGRESS
    assert result["progress_action"] == "learn_first"
    placeholders = result["description_placeholders"]
    # Folge 1 has a card already, the second X is a duplicate
    assert (placeholders["number"], placeholders["total"]) == ("1", "2")
    assert placeholders["episode"] == "X"

    await scan("new-1")
    assert _cards(setup) == {"card-paw": "Folge 1", "new-1": "X"}
    result = await flow.refresh()
    assert result["progress_action"] == "learn_next"
    assert result["description_placeholders"]["episode"] == "Y"
    assert result["description_placeholders"]["last"] == "X"

    await scan("new-2")
    result = await flow.refresh()
    assert result["type"] is FlowResultType.MENU
    assert result["step_id"] == "learn_summary"
    assert result["description_placeholders"]["saved"] == "2"
    assert result["description_placeholders"]["open"] == "–"
    assert _cards(setup) == {"card-paw": "Folge 1", "new-1": "X", "new-2": "Y"}
    assert not play_calls
    assert not setup.runtime_data.unknown_cards
    assert not async_get_persistent_notifications(hass)

    # The reader works normally again
    await scan("other")
    assert "other" in setup.runtime_data.unknown_cards


async def test_quick_scans(hass, flow, setup, reader) -> None:
    """Cards scanned faster than the dialog moves on are not lost."""
    await flow.start("X\nY\nZ", reader)
    for tag_id in ("1", "2", "3"):
        hass.bus.async_fire("tag_scanned", {"tag_id": tag_id, "device_id": reader})
    await _settle(hass)
    result = await flow.refresh()
    assert result["step_id"] == "learn_summary"
    assert _cards(setup) == {"card-paw": "Folge 1", "1": "X", "2": "Y", "3": "Z"}


async def test_other_reader_still_plays(
    hass, flow, setup, scan, reader, reader2, echos, play_calls
) -> None:
    """Only the chosen reader stops playing."""
    await setup.runtime_data.async_set_target(reader2, echos.one.id)
    await flow.start("X", reader)
    await scan("card-paw", reader2)
    assert len(play_calls) == 1
    assert (await flow.refresh())["type"] is FlowResultType.SHOW_PROGRESS


async def test_unknown_card_is_forgotten(flow, setup, scan, reader) -> None:
    """A learned card leaves the list of unknown cards."""
    await scan("new")
    await scan("else")
    await flow.start("X", reader)
    await scan("new")
    assert list(setup.runtime_data.unknown_cards) == ["else"]


async def test_last_card_again(hass, flow, setup, scan, reader) -> None:
    """Detecting the card just saved again does not ask anything."""
    hass.config_entries.async_update_entry(
        setup, options={**setup.options, "debounce_seconds": 0}
    )
    await flow.start("X\nY", reader)
    await scan("new-1")
    await scan("new-1")
    result = await flow.refresh()
    assert result["type"] is FlowResultType.SHOW_PROGRESS
    assert result["description_placeholders"]["episode"] == "Y"


async def test_overwrite_playlist_card(flow, setup, scan, reader) -> None:
    """A used card can be overwritten, whatever it was used for."""
    setup.runtime_data.last_played = {reader: {"card-order": "A"}}
    await flow.start("X\nY", reader)
    await scan("card-order")
    result = await flow.refresh()
    assert result["step_id"] == "learn_conflict"
    assert result["description_placeholders"]["card"] == "Paw Patrol: A … 3×"
    assert "card-order" in setup.options["playlist_cards"]
    result = await flow.choose("learn_overwrite")
    assert result["type"] is FlowResultType.SHOW_PROGRESS
    assert result["description_placeholders"]["episode"] == "Y"
    assert "card-order" not in setup.options["playlist_cards"]
    assert _cards(setup)["card-order"] == "X"
    assert setup.runtime_data.last_played == {reader: {}}


async def test_conflict_other_card(flow, setup, scan, reader, echos) -> None:
    """A used card can be kept and another one taken."""
    await flow.start("X", reader)
    await scan("card-one")
    result = await flow.refresh()
    assert result["description_placeholders"]["card"] == "Echo Eins"
    result = await flow.choose("learn_scan")
    assert result["description_placeholders"]["episode"] == "X"
    await scan("new")
    assert (await flow.refresh())["step_id"] == "learn_summary"
    assert _cards(setup)["new"] == "X"
    assert "card-one" in setup.options["echo_cards"]


async def test_overwritten_episode_is_open(flow, setup, scan, reader) -> None:
    """The summary lists episodes that lost their card during learning."""
    await flow.start("X\nY\nZ", reader)
    await scan("new-1")
    await scan("new-2")
    await scan("new-1")
    await flow.refresh()
    result = await flow.choose("learn_overwrite")
    assert result["step_id"] == "learn_summary"
    assert result["description_placeholders"]["open"] == "X"


async def test_timeout(hass, flow, setup, scan, reader) -> None:
    """Without a card the reader stops learning and the user decides."""
    with patch("custom_components.hoerspielbox.config_flow.LEARN_TIMEOUT", 0.01):
        await flow.start("X\nY", reader)
        await hass.async_block_till_done(wait_background_tasks=True)
    result = await flow.refresh()
    assert result["step_id"] == "learn_paused"
    await scan("while-paused")
    assert "while-paused" in setup.runtime_data.unknown_cards

    result = await flow.choose("learn_skip")
    assert result["description_placeholders"]["episode"] == "Y"
    await scan("new")
    result = await flow.refresh()
    assert result["step_id"] == "learn_summary"
    assert result["description_placeholders"]["saved"] == "1"
    assert result["description_placeholders"]["open"] == "X"
    await flow.choose("init")
    flow.assert_menu()


async def test_skip_last(hass, flow, reader) -> None:
    """Skipping the last episode ends the dialog."""
    with patch("custom_components.hoerspielbox.config_flow.LEARN_TIMEOUT", 0.01):
        await flow.start("X", reader)
        await hass.async_block_till_done(wait_background_tasks=True)
    await flow.refresh()
    assert (await flow.choose("learn_skip"))["step_id"] == "learn_summary"


async def test_closed_dialog(flow, setup, scan, reader) -> None:
    """Closing the dialog keeps saved cards and ends learning."""
    await flow.start("X\nY", reader)
    await scan("new-1")
    flow.manager.async_abort(flow.result["flow_id"])
    await scan("new-2")
    assert _cards(setup) == {"card-paw": "Folge 1", "new-1": "X"}
    assert "new-2" in setup.runtime_data.unknown_cards


async def test_series_deleted_meanwhile(hass, flow, setup, scan, reader) -> None:
    """No card is saved for a series deleted in another window."""
    await flow.start("X", reader, "blaze")
    hass.config_entries.async_update_entry(
        setup,
        options={
            **setup.options,
            "series": {"paw": setup.options["series"]["paw"]},
            "episode_cards": {},
        },
    )
    await scan("new")
    assert (await flow.refresh())["step_id"] == "learn_summary"
    assert not setup.options["episode_cards"]


async def test_nothing_to_learn(flow, reader) -> None:
    """The episodes are validated."""
    result = await flow.start(" \n", reader)
    assert result["errors"] == {"episodes": "no_episodes"}
    result = await flow.send(
        {"series_id": "paw", "reader": reader, "episodes": "folge 1"}
    )
    assert result["errors"] == {"episodes": "all_learned"}


async def test_single_reader(hass, flow, setup, scan, reader) -> None:
    """With one reader there is nothing to choose."""
    hass.config_entries.async_update_entry(
        setup, options={**setup.options, "readers": [reader]}
    )
    result = await flow.open("learn")
    assert "reader" not in result["data_schema"].schema
    await flow.send({"series_id": "paw", "episodes": "X"})
    await scan("new")
    assert _cards(setup)["new"] == "X"
