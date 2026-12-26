"""Switch platform for on-demand or continuous iQua2 live WebSocket flow streaming."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import Iqua2ConfigEntry, Iqua2DataUpdateCoordinator
from .entity import Iqua2Entity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: Iqua2ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the Live Flow Stream switch per device."""
    coordinator = entry.runtime_data
    async_add_entities(
        [Iqua2LiveStreamSwitch(coordinator, dev_id) for dev_id in coordinator.data]
    )


class Iqua2LiveStreamSwitch(Iqua2Entity, SwitchEntity):
    """Toggle a live WebSocket stream to wake real-time flow telemetry."""

    _attr_translation_key = "live_flow_stream"
    _attr_icon = "mdi:broadcast"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(
        self,
        coordinator: Iqua2DataUpdateCoordinator,
        device_id: str,
    ) -> None:
        super().__init__(coordinator, device_id, "live_flow_stream")

    @property
    def is_on(self) -> bool:
        """Return True while the live WebSocket stream is connected."""
        return self.coordinator.is_live_stream_active(self._device_id)

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Open the live WebSocket stream (continuous if 24/7 mode is enabled, else timed)."""
        await self.coordinator.async_start_live_stream(
            self._device_id,
            continuous=self.coordinator.always_on_websocket,
        )

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Close the live WebSocket stream immediately."""
        await self.coordinator.async_stop_live_stream(self._device_id)
