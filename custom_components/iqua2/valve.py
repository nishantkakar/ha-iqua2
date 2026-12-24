"""Native Home Assistant Valve platform for the iQua2 whole-house water shutoff valve."""

from __future__ import annotations

from typing import Any

from homeassistant.components.valve import (
    ValveDeviceClass,
    ValveEntity,
    ValveEntityFeature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from ._lib import ValveStatus
from .coordinator import Iqua2ConfigEntry, Iqua2DataUpdateCoordinator
from .entity import Iqua2Entity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: Iqua2ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the native whole-house water shutoff valve entity if installed."""
    coordinator = entry.runtime_data
    entities = [
        Iqua2WaterShutoffValveEntity(coordinator, dev_id)
        for dev_id, snap in coordinator.data.items()
        if snap.water_shutoff_valve.is_installed
    ]
    async_add_entities(entities)


class Iqua2WaterShutoffValveEntity(Iqua2Entity, ValveEntity):
    """Representation of the iQua2 motorized whole-house water shutoff valve."""

    _attr_translation_key = "water_shutoff_valve"
    _attr_device_class = ValveDeviceClass.WATER
    _attr_reports_position = False
    _attr_supported_features = ValveEntityFeature.OPEN | ValveEntityFeature.CLOSE

    def __init__(
        self,
        coordinator: Iqua2DataUpdateCoordinator,
        device_id: str,
    ) -> None:
        super().__init__(coordinator, device_id, "water_shutoff_valve")

    @property
    def is_closed(self) -> bool | None:
        """Return True if the water shutoff valve is closed, False if open, None if unknown."""
        return self.snapshot.water_shutoff_valve.is_closed

    @property
    def is_opening(self) -> bool:
        """Return True while the motorized valve is actively opening."""
        target = self.coordinator.pending_valve_targets.get(self._device_id)
        if target == ValveStatus.OPEN:
            return True
        valve = self.snapshot.water_shutoff_valve
        return valve.is_moving and valve.status == ValveStatus.CLOSED

    @property
    def is_closing(self) -> bool:
        """Return True while the motorized valve is actively closing."""
        target = self.coordinator.pending_valve_targets.get(self._device_id)
        if target == ValveStatus.CLOSED:
            return True
        valve = self.snapshot.water_shutoff_valve
        return valve.is_moving and valve.status == ValveStatus.OPEN

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose detailed valve diagnostics for safety automations."""
        valve = self.snapshot.water_shutoff_valve
        return {
            "valve_status": valve.status.value,
            "is_moving": valve.is_moving,
            "manual_override": valve.manual_override,
            "error_code": valve.error_code,
            "auto_shutoff_supported": valve.auto_shutoff_supported,
            "auto_shutoff_features": valve.auto_shutoff_features,
        }

    async def async_open_valve(self, **kwargs: Any) -> None:
        """Open the whole-house water shutoff valve (enable water flow)."""
        await self.coordinator.async_set_valve(self._device_id, open_valve=True)

    async def async_close_valve(self, **kwargs: Any) -> None:
        """Close the whole-house water shutoff valve (shut off house water)."""
        await self.coordinator.async_set_valve(self._device_id, open_valve=False)
