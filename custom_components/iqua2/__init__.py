"""The iQua2 Water Softener & Shutoff Valve integration."""

from __future__ import annotations

import voluptuous as vol
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers import device_registry as dr

from .const import (
    ATTR_DEVICE_ID,
    ATTR_DURATION_SECONDS,
    DEFAULT_LIVE_STREAM_SECONDS,
    DOMAIN,
    PLATFORMS,
    SERVICE_DISMISS_ALERTS,
    SERVICE_WAKE_LIVE_STREAM,
)
from .coordinator import Iqua2ConfigEntry, Iqua2DataUpdateCoordinator

WAKE_STREAM_SCHEMA = vol.Schema(
    {
        vol.Optional(ATTR_DEVICE_ID): str,
        vol.Optional(ATTR_DURATION_SECONDS, default=DEFAULT_LIVE_STREAM_SECONDS): vol.All(
            vol.Coerce(int),
            vol.Range(min=15, max=3600),
        ),
    }
)

DISMISS_ALERTS_SCHEMA = vol.Schema(
    {
        vol.Optional(ATTR_DEVICE_ID): str,
    }
)


def _iter_target_coordinators(
    hass: HomeAssistant,
    ha_device_id: str | None,
) -> list[tuple[Iqua2DataUpdateCoordinator, str]]:
    """Resolve an optional HA Device Registry ID (or all configured devices) to (coordinator, iqua_id)."""
    targets: list[tuple[Iqua2DataUpdateCoordinator, str]] = []
    wanted_iqua_id: str | None = None

    if ha_device_id:
        dev_reg = dr.async_get(hass)
        dev_entry = dev_reg.async_get(ha_device_id)
        if dev_entry:
            for domain, ident in dev_entry.identifiers:
                if domain == DOMAIN:
                    wanted_iqua_id = ident
                    break
        else:
            wanted_iqua_id = ha_device_id

    for entry in hass.config_entries.async_loaded_entries(DOMAIN):
        coord: Iqua2DataUpdateCoordinator = entry.runtime_data
        for iqua_id in coord.data or {}:
            if wanted_iqua_id is None or iqua_id == wanted_iqua_id:
                targets.append((coord, iqua_id))
    return targets


def _async_register_services(hass: HomeAssistant) -> None:
    """Register domain-level services once."""
    if hass.services.has_service(DOMAIN, SERVICE_WAKE_LIVE_STREAM):
        return

    async def _handle_wake_live_stream(call: ServiceCall) -> None:
        duration = float(call.data.get(ATTR_DURATION_SECONDS, DEFAULT_LIVE_STREAM_SECONDS))
        for coord, iqua_id in _iter_target_coordinators(hass, call.data.get(ATTR_DEVICE_ID)):
            await coord.async_start_live_stream(iqua_id, duration_seconds=duration)

    async def _handle_dismiss_alerts(call: ServiceCall) -> None:
        for coord, iqua_id in _iter_target_coordinators(hass, call.data.get(ATTR_DEVICE_ID)):
            await coord.async_dismiss_alerts(iqua_id)

    hass.services.async_register(
        DOMAIN,
        SERVICE_WAKE_LIVE_STREAM,
        _handle_wake_live_stream,
        schema=WAKE_STREAM_SCHEMA,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_DISMISS_ALERTS,
        _handle_dismiss_alerts,
        schema=DISMISS_ALERTS_SCHEMA,
    )


async def async_setup_entry(hass: HomeAssistant, entry: Iqua2ConfigEntry) -> bool:
    """Set up iQua2 from a config entry."""
    coordinator = Iqua2DataUpdateCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = coordinator
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))

    _async_register_services(hass)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    await coordinator.async_ensure_configured_streams()
    return True


async def _async_update_listener(hass: HomeAssistant, entry: Iqua2ConfigEntry) -> None:
    """Reload integration when options change."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: Iqua2ConfigEntry) -> bool:
    """Unload an iQua2 config entry."""
    await entry.runtime_data.async_shutdown_streams()
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok and not hass.config_entries.async_loaded_entries(DOMAIN):
        hass.services.async_remove(DOMAIN, SERVICE_WAKE_LIVE_STREAM)
        hass.services.async_remove(DOMAIN, SERVICE_DISMISS_ALERTS)
    return unload_ok
