"""Select entity for the target Echo."""

from typing import override

from homeassistant.components.media_player import DOMAIN as MEDIA_PLAYER_DOMAIN
from homeassistant.components.select import SelectEntity
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN
from .manager import HoerspielboxConfigEntry, async_get_echos

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HoerspielboxConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the select entity."""
    async_add_entities([TargetEchoSelect(entry)])


class TargetEchoSelect(SelectEntity):
    """Choose the Echo that plays the next card."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_translation_key = "target_echo"

    def __init__(self, entry: HoerspielboxConfigEntry) -> None:
        """Initialize the entity."""
        self._manager = entry.runtime_data
        # The platform reads the options before async_added_to_hass runs
        self._attr_options = list(async_get_echos(self._manager.hass).values())
        self._attr_unique_id = f"{entry.entry_id}_target_echo"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            entry_type=DeviceEntryType.SERVICE,
            name=entry.title,
        )

    @callback
    def _refresh(self) -> None:
        echos = async_get_echos(self.hass)
        self._attr_options = list(echos.values())
        self._attr_current_option = echos.get(self._manager.target_id or "")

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
                await self._manager.async_set_target(echo_id)
                return
