"""The iQua2 Water Softener & Shutoff Valve integration."""

from __future__ import annotations

from homeassistant.core import HomeAssistant

from .const import PLATFORMS
from .coordinator import Iqua2ConfigEntry, Iqua2DataUpdateCoordinator


async def async_setup_entry(hass: HomeAssistant, entry: Iqua2ConfigEntry) -> bool:
    """Set up iQua2 from a config entry."""
    coordinator = Iqua2DataUpdateCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = coordinator
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def _async_update_listener(hass: HomeAssistant, entry: Iqua2ConfigEntry) -> None:
    """Reload integration when options change."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: Iqua2ConfigEntry) -> bool:
    """Unload an iQua2 config entry."""
    await entry.runtime_data.async_shutdown_streams()
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
