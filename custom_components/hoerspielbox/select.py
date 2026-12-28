"""Select entities for the target Echo of each reader."""

from typing import override

from homeassistant.components.media_player import DOMAIN as MEDIA_PLAYER_DOMAIN
from homeassistant.components.select import DOMAIN as SELECT_DOMAIN
from homeassistant.components.select import SelectEntity
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import CONF_READERS, DOMAIN
from .manager import (
    HoerspielboxConfigEntry,
    async_get_echos,
    async_get_reader_name,
)

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HoerspielboxConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up a select entity for each reader."""
    readers = entry.options[CONF_READERS]
    registry = er.async_get(hass)
    # Until version 0.2 all readers shared one entity
    if old_entity_id := registry.async_get_entity_id(
        SELECT_DOMAIN, DOMAIN, f"{entry.entry_id}_target_echo"
    ):
        registry.async_update_entity(
            old_entity_id, new_unique_id=_unique_id(entry, readers[0])
        )
    unique_ids = {_unique_id(entry, reader_id) for reader_id in readers}
    for entity in er.async_entries_for_config_entry(registry, entry.entry_id):
        if entity.unique_id not in unique_ids:
            registry.async_remove(entity.entity_id)
    async_add_entities(TargetEchoSelect(hass, entry, reader) for reader in readers)


def _unique_id(entry: HoerspielboxConfigEntry, reader_id: str) -> str:
    return f"{entry.entry_id}_{reader_id}_target_echo"


class TargetEchoSelect(SelectEntity):
    """Choose the Echo that plays the cards of a reader."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_translation_key = "target_echo"

    def __init__(
        self, hass: HomeAssistant, entry: HoerspielboxConfigEntry, reader_id: str
    ) -> None:
        """Initialize the entity."""
        self._manager = entry.runtime_data
        self._reader_id = reader_id
        # The platform reads the options before async_added_to_hass runs
        self._attr_options = list(async_get_echos(hass).values())
        self._attr_unique_id = _unique_id(entry, reader_id)
        self._attr_translation_placeholders = {
            "reader": async_get_reader_name(hass, reader_id)
        }
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            entry_type=DeviceEntryType.SERVICE,
            name=entry.title,
        )

    @callback
    def _refresh(self) -> None:
        echos = async_get_echos(self.hass)
        self._attr_options = list(echos.values())
        self._attr_current_option = echos.get(
            self._manager.targets.get(self._reader_id, "")
        )

    @callback
    def _handle_update(self) -> None:
        self._refresh()
        self.async_write_ha_state()

    @callback
    def _handle_registry_event(self, event: Event) -> None:
        # Device events matter because entity names can contain the device name
        entity_id = event.data.get("entity_id")
        if entity_id is None or entity_id.startswith(f"{MEDIA_PLAYER_DOMAIN}."):
            self._handle_update()

    @override
    async def async_added_to_hass(self) -> None:
        """Follow the target and the registries."""
        self._refresh()
        self.async_on_remove(
            self._manager.async_add_target_listener(self._handle_update)
        )
        for event_type in (
            er.EVENT_ENTITY_REGISTRY_UPDATED,
            dr.EVENT_DEVICE_REGISTRY_UPDATED,
        ):
            self.async_on_remove(
                self.hass.bus.async_listen(event_type, self._handle_registry_event)
            )

    @override
    async def async_select_option(self, option: str) -> None:
        """Set the target."""
        for echo_id, name in async_get_echos(self.hass).items():
            if name == option:
                await self._manager.async_set_target(self._reader_id, echo_id)
                return
