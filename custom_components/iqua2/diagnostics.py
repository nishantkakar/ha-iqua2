"""Diagnostics support for iQua2 Water Softener & Shutoff Valve."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant

from ._lib import redact_payload
from .const import (
    CONF_REGION,
    CONF_SCAN_INTERVAL_MINUTES,
    DEFAULT_SCAN_INTERVAL_MINUTES,
)
from .coordinator import Iqua2ConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant,
    entry: Iqua2ConfigEntry,
) -> dict[str, Any]:
    """Return PII-redacted diagnostics for a config entry."""
    coordinator = entry.runtime_data
    devices_diag: dict[str, Any] = {}

    for dev_id, snap in (coordinator.data or {}).items():
        devices_diag[dev_id] = {
            "manufacturer": snap.manufacturer,
            "model": snap.model,
            "part_number": snap.part_number,
            "firmware_version": snap.firmware_version,
            "wifi_firmware_version": snap.wifi_firmware_version,
            "is_online": snap.is_online,
            "preferred_volume_unit": snap.preferred_volume_unit.value,
            "water_shutoff_valve": {
                "is_installed": snap.water_shutoff_valve.is_installed,
                "status": snap.water_shutoff_valve.status.value,
                "is_moving": snap.water_shutoff_valve.is_moving,
                "manual_override": snap.water_shutoff_valve.manual_override,
                "error_code": snap.water_shutoff_valve.error_code,
            },
            "settings": {
                k: {"label": s.label, "type": s.component_type, "current_value": s.current_value}
                for k, s in snap.settings.items()
            },
            "raw_device_redacted": snap.redacted_diagnostics(),
        }

    return redact_payload(
        {
            "config": {
                "region": entry.data.get(CONF_REGION),
                "scan_interval_minutes": entry.options.get(
                    CONF_SCAN_INTERVAL_MINUTES,
                    DEFAULT_SCAN_INTERVAL_MINUTES,
                ),
            },
            "devices": devices_diag,
        }
    )
