"""Tests for config and options flow."""

import pytest
from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import (
    async_get_persistent_notifications,
)

from custom_components.hoerspielbox.const import DOMAIN


class Flow:
    """Drive an options flow."""

    def __init__(self, hass: HomeAssistant, entry) -> None:
        """Initialize."""
        self.manager = hass.config_entries.options
        self.entry = entry

    async def open(self, *steps: str) -> dict:
        """Open the flow and follow menu entries."""
        self.result = await self.manager.async_init(self.entry.entry_id)
        for step in steps:
            await self.send({"next_step_id": step})
        return self.result

    async def send(self, data: dict) -> dict:
        """Submit data."""
        self.result = await self.manager.async_configure(self.result["flow_id"], data)
        return self.result

    def assert_menu(self) -> None:
        """Assert that the main menu is shown."""
        assert self.result["type"] is FlowResultType.MENU
        assert self.result["step_id"] == "init"


@pytest.fixture
def flow(hass: HomeAssistant, setup) -> Flow:
    """Return a flow driver."""
    return Flow(hass, setup)


async def test_user_flow(hass: HomeAssistant, reader) -> None:
    """A new box can be set up and used without YAML."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"readers": [], "debounce_seconds": 5}
    )
    assert result["errors"] == {"readers": "no_reader"}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"readers": [reader], "debounce_seconds": 3}
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["options"] == {
        "readers": [reader],
        "debounce_seconds": 3,
        "series": {},
        "episode_cards": {},
        "playlist_cards": {},
        "echo_cards": {},
    }


async def test_single_instance(hass: HomeAssistant, setup) -> None:
    """Only one box can be set up."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "single_instance_allowed"


async def test_add_series(flow, setup) -> None:
    """Series are validated and saved at once."""
    await flow.open("series", "series_add")
    result = await flow.send({"name": "Bibi", "template": "spiele Bibi"})
    assert result["errors"] == {"template": "missing_placeholder"}
    result = await flow.send({"name": " ", "template": "spiele {folge}"})
    assert result["errors"] == {"name": "empty"}
    result = await flow.send({"name": "blaze", "template": "spiele {folge}"})
    assert result["errors"] == {"name": "name_exists"}
    await flow.send({"name": " Bibi ", "template": " spiele Bibi {folge} "})
    flow.assert_menu()
    assert {"name": "Bibi", "template": "spiele Bibi {folge}"} in setup.options[
        "series"
    ].values()
    result = await flow.send({"next_step_id": "done"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert len(setup.options["series"]) == 3


async def test_edit_and_delete_series(flow, setup) -> None:
    """A series in use can be changed but not deleted."""
    await flow.open("series", "series_select")
    await flow.send({"item": "blaze"})
    data = {"name": "Blaze", "template": "spiele {folge}"}
    result = await flow.send({**data, "delete": True})
    assert result["errors"] == {"base": "series_in_use"}
    await flow.send({**data, "delete": False})
    flow.assert_menu()
    assert setup.options["series"]["blaze"] == data

    await flow.open("episodes", "episode_select")
    await flow.send({"item": "card-blaze"})
    await flow.send({"series_id": "blaze", "episode": "x", "delete": True})
    assert "card-blaze" not in setup.options["episode_cards"]
    await flow.open("series", "series_select")
    await flow.send({"item": "blaze"})
    await flow.send({**data, "delete": True})
    assert "blaze" not in setup.options["series"]


async def test_assign_unknown_episode(
    hass: HomeAssistant, flow, setup, scan, play_calls
) -> None:
    """An unknown card becomes an episode card and plays without a reload."""
    result = await flow.open()
    assert "unknown" not in result["menu_options"]
    await scan("card-one")
    await scan("new-card")
    await flow.open("unknown")
    result = await flow.send({"tag_id": "new-card", "action": "episode"})
    assert result["step_id"] == "episode_add"
    result = await flow.send(
        {"tag_id": "new-card", "series_id": "blaze", "episode": " "}
    )
    assert result["errors"] == {"episode": "empty"}
    await flow.send(
        {"tag_id": "new-card", "series_id": "blaze", "episode": "Das Rennen"}
    )
    flow.assert_menu()
    assert "unknown" not in flow.result["menu_options"]
    assert not setup.runtime_data.unknown_cards
    assert "hoerspielbox_unknown" not in async_get_persistent_notifications(hass)

    await scan("card-one")
    await scan("new-card")
    assert play_calls[0].data["media_content_id"].endswith("das Album Das Rennen")


async def test_assign_unknown_echo(flow, setup, scan, echos, reader) -> None:
    """An unknown card becomes an Echo card."""
    await scan("new-card")
    await flow.open("unknown")
    result = await flow.send({"tag_id": "new-card", "action": "echo"})
    assert result["step_id"] == "echo_add"
    await flow.send({"tag_id": "new-card", "echo": echos.two.entity_id})
    flow.assert_menu()
    assert setup.options["echo_cards"]["new-card"] == {"echo_id": echos.two.id}
    await scan("card-one")
    await scan("new-card")
    assert setup.runtime_data.targets[reader] == echos.two.id


async def test_discard_unknown(flow, setup, scan) -> None:
    """An unknown card can be dropped from the list."""
    await scan("new-card")
    await scan("other-card")
    await flow.open("unknown")
    await flow.send({"tag_id": "new-card", "action": "discard"})
    flow.assert_menu()
    assert list(setup.runtime_data.unknown_cards) == ["other-card"]


async def test_unknown_without_series(hass: HomeAssistant, flow, setup, scan) -> None:
    """Without a series, the user is told to add one."""
    hass.config_entries.async_update_entry(
        setup,
        options={
            **setup.options,
            "series": {},
            "episode_cards": {},
            "playlist_cards": {},
        },
    )
    result = await flow.open()
    assert "episodes" not in result["menu_options"]
    assert "playlists" not in result["menu_options"]
    await scan("new-card")
    await flow.open("unknown")
    result = await flow.send({"tag_id": "new-card", "action": "episode"})
    assert result["errors"] == {"base": "no_series"}


async def test_manual_card_must_be_unique(flow, setup, echos) -> None:
    """A tag ID can be typed, but has only one meaning."""
    await flow.open("episodes", "episode_add")
    data = {"series_id": "paw", "episode": "Folge 2"}
    result = await flow.send({"tag_id": "card-one", **data})
    assert result["errors"] == {"tag_id": "tag_in_use"}
    await flow.send({"tag_id": " typed ", **data})
    assert setup.options["episode_cards"]["typed"] == data
    await flow.open("echos", "echo_add")
    result = await flow.send({"tag_id": "typed", "echo": echos.one.entity_id})
    assert result["errors"] == {"tag_id": "tag_in_use"}


async def test_edit_cards(flow, setup, echos) -> None:
    """Cards can be changed and deleted."""
    await flow.open("episodes", "episode_select")
    await flow.send({"item": "card-paw"})
    await flow.send({"series_id": "blaze", "episode": "Neu", "delete": False})
    assert setup.options["episode_cards"]["card-paw"] == {
        "series_id": "blaze",
        "episode": "Neu",
    }
    await flow.open("echos", "echo_select")
    await flow.send({"item": "card-one"})
    await flow.send({"echo": echos.two.entity_id, "delete": False})
    assert setup.options["echo_cards"]["card-one"] == {"echo_id": echos.two.id}
    await flow.open("echos", "echo_select")
    await flow.send({"item": "card-one"})
    await flow.send({"delete": True})
    assert "card-one" not in setup.options["echo_cards"]


async def test_echo_must_be_alexa(hass: HomeAssistant, flow, setup) -> None:
    """Other media players are rejected."""
    hass.states.async_set("media_player.tv", "idle")
    await flow.open("echos", "echo_add")
    result = await flow.send({"tag_id": "typed", "echo": "media_player.tv"})
    assert result["errors"] == {"echo": "unknown_echo"}


async def test_playlist_card(flow, setup, scan, play_calls) -> None:
    """A playlist card can be assigned, changed and deleted."""
    await scan("card-one")
    await scan("new-card")
    await flow.open("unknown")
    result = await flow.send({"tag_id": "new-card", "action": "playlist"})
    assert result["step_id"] == "playlist_add"
    data = {"series_id": "blaze", "mode": "order"}
    result = await flow.send({"tag_id": "new-card", **data, "episodes": " \n "})
    assert result["errors"] == {"episodes": "no_episodes"}
    result = await flow.send({"tag_id": "card-blaze", **data, "episodes": "X"})
    assert result["errors"] == {"tag_id": "tag_in_use"}
    await flow.send({"tag_id": "new-card", **data, "episodes": " X \n\nY\nX"})
    flow.assert_menu()
    assert setup.options["playlist_cards"]["new-card"] == {
        **data,
        "episodes": ["X", "Y"],
    }
    assert not setup.runtime_data.unknown_cards
    await scan("card-one")
    await scan("new-card")
    assert play_calls[0].data["media_content_id"].endswith("das Album X")

    await flow.open("playlists", "playlist_select")
    result = await flow.send({"item": "new-card"})
    field = next(key for key in result["data_schema"].schema if key == "episodes")
    assert field.description["suggested_value"] == "X\nY"
    await flow.send(
        {"series_id": "paw", "mode": "random", "episodes": "Z", "delete": False}
    )
    assert setup.options["playlist_cards"]["new-card"] == {
        "series_id": "paw",
        "mode": "random",
        "episodes": ["Z"],
    }
    await flow.open("playlists", "playlist_select")
    await flow.send({"item": "new-card"})
    await flow.send({**data, "episodes": "", "delete": True})
    assert "new-card" not in setup.options["playlist_cards"]
    assert not any(
        "new-card" in played for played in setup.runtime_data.last_played.values()
    )


async def test_series_used_by_playlist(flow, setup) -> None:
    """A series that only a playlist card uses cannot be deleted."""
    await flow.open("episodes", "episode_select")
    await flow.send({"item": "card-paw"})
    await flow.send({"series_id": "paw", "episode": "x", "delete": True})
    await flow.open("series", "series_select")
    await flow.send({"item": "paw"})
    result = await flow.send({"name": "P", "template": "{folge}", "delete": True})
    assert result["errors"] == {"base": "series_in_use"}


async def test_reader_change_updates_entities(
    hass: HomeAssistant, flow, setup, reader, reader2
) -> None:
    """Entities follow the chosen readers."""

    def readers() -> set[str]:
        return {
            entity.unique_id.split("_")[1]
            for entity in er.async_entries_for_config_entry(
                er.async_get(hass), setup.entry_id
            )
        }

    assert readers() == {reader, reader2}
    await flow.open("settings")
    await flow.send({"readers": [reader2], "debounce_seconds": 5})
    flow.assert_menu()
    await hass.async_block_till_done()
    assert readers() == {reader2}


async def test_settings(flow, setup, reader, scan, play_calls) -> None:
    """Readers and debounce time can be changed."""
    await flow.open("settings")
    result = await flow.send({"readers": [], "debounce_seconds": 5})
    assert result["errors"] == {"readers": "no_reader"}
    await flow.send({"readers": ["second"], "debounce_seconds": 9})
    flow.assert_menu()
    assert setup.options["debounce_seconds"] == 9
    await scan("new-card")
    assert not setup.runtime_data.unknown_cards
    await scan("new-card", "second")
    assert setup.runtime_data.unknown_cards


async def test_not_loaded(hass: HomeAssistant, flow, setup) -> None:
    """The flow needs a loaded entry."""
    assert await hass.config_entries.async_unload(setup.entry_id)
    result = await flow.open()
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "not_loaded"
