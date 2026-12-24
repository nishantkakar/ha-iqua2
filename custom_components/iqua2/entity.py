"""Base entity shared by all iQua2 platforms."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from ._lib import DeviceSnapshot
from .const import DOMAIN
from .coordinator import Iqua2DataUpdateCoordinator


class Iqua2Entity(CoordinatorEntity[Iqua2DataUpdateCoordinator]):
    """Base CoordinatorEntity for an iQua2 water softener device."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: Iqua2DataUpdateCoordinator,
        device_id: str,
        unique_suffix: str,
    ) -> None:
        super().__init__(coordinator)
        self._device_id = device_id
        self._attr_unique_id = f"{device_id}_{unique_suffix}"

    @property
    def snapshot(self) -> DeviceSnapshot:
        """Return the latest normalized snapshot for this device."""
        return self.coordinator.data[self._device_id]

    @property
    def available(self) -> bool:
        """Return True when coordinator succeeded and device is present."""
        return (
            super().available
            and self.coordinator.data is not None
            and self._device_id in self.coordinator.data
            and self.snapshot.is_online
        )

    @property
    def device_info(self) -> DeviceInfo:
        """Return Home Assistant Device Registry metadata."""
        snap = self.snapshot
        model_label = f"{snap.model} ({snap.part_number})" if snap.part_number else snap.model
        return DeviceInfo(
            identifiers={(DOMAIN, self._device_id)},
            name=snap.nickname,
            manufacturer=snap.manufacturer,
            model=model_label,
            sw_version=snap.firmware_version,
            hw_version=snap.wifi_firmware_version,
            serial_number=snap.product_serial_number or snap.serial_number,
        )
