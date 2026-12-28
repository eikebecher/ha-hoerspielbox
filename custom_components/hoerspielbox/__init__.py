"""Play audio dramas on an Echo by scanning NFC cards."""

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .const import CONF_PLAYLIST_CARDS
from .manager import HoerspielboxConfigEntry, HoerspielboxManager, async_get_store

PLATFORMS = [Platform.SELECT]


async def async_setup_entry(
    hass: HomeAssistant, entry: HoerspielboxConfigEntry
) -> bool:
    """Set up Hörspielbox from a config entry."""
    manager = HoerspielboxManager(hass, entry)
    await manager.async_load()
    entry.runtime_data = manager
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(manager.async_listen())
    return True


async def async_migrate_entry(
    hass: HomeAssistant, entry: HoerspielboxConfigEntry
) -> bool:
    """Migrate entries of older versions."""
    if entry.version > 1:
        return False
    if entry.minor_version < 2:
        hass.config_entries.async_update_entry(
            entry,
            options={CONF_PLAYLIST_CARDS: {}, **entry.options},
            minor_version=2,
        )
    return True


async def async_unload_entry(
    hass: HomeAssistant, entry: HoerspielboxConfigEntry
) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(
    hass: HomeAssistant, entry: HoerspielboxConfigEntry
) -> None:
    """Delete the stored targets, positions and unknown cards."""
    await async_get_store(hass).async_remove()
