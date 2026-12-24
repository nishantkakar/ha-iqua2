"""Binary sensor platform for iQua2 alerts, regeneration state, and connectivity."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from ._lib import DeviceSnapshot
from .coordinator import Iqua2ConfigEntry, Iqua2DataUpdateCoordinator
from .entity import Iqua2Entity


@dataclass(frozen=True, kw_only=True)
class Iqua2BinarySensorDescription(BinarySensorEntityDescription):
    """Describe an iQua2 binary sensor."""

    is_on_fn: Callable[[DeviceSnapshot], bool]
    exists_fn: Callable[[DeviceSnapshot], bool] = lambda _: True
    always_available: bool = False


BINARY_SENSOR_DESCRIPTIONS: tuple[Iqua2BinarySensorDescription, ...] = (
    Iqua2BinarySensorDescription(
        key="leak_alert",
        translation_key="leak_alert",
        device_class=BinarySensorDeviceClass.MOISTURE,
        is_on_fn=lambda s: s.alerts.flow_monitor_alert or s.alerts.floor_leak_detector_alert,
    ),
    Iqua2BinarySensorDescription(
        key="low_salt_alert",
        translation_key="low_salt_alert",
        device_class=BinarySensorDeviceClass.PROBLEM,
        is_on_fn=lambda s: s.alerts.low_salt_alert,
    ),
    Iqua2BinarySensorDescription(
        key="excessive_water_use_alert",
        translation_key="excessive_water_use_alert",
        device_class=BinarySensorDeviceClass.PROBLEM,
        is_on_fn=lambda s: s.alerts.excessive_water_use_alert,
    ),
    Iqua2BinarySensorDescription(
        key="resin_maintenance_alert",
        translation_key="resin_maintenance_alert",
        device_class=BinarySensorDeviceClass.PROBLEM,
        is_on_fn=lambda s: s.alerts.resin_alert,
    ),
    Iqua2BinarySensorDescription(
        key="water_shutoff_valve_fault",
        translation_key="water_shutoff_valve_fault",
        device_class=BinarySensorDeviceClass.PROBLEM,
        exists_fn=lambda s: s.water_shutoff_valve.is_installed,
        is_on_fn=lambda s: s.alerts.water_shutoff_valve_alert,
    ),
    Iqua2BinarySensorDescription(
        key="system_error",
        translation_key="system_error",
        device_class=BinarySensorDeviceClass.PROBLEM,
        is_on_fn=lambda s: s.alerts.error_code_alert,
    ),
    Iqua2BinarySensorDescription(
        key="audible_alarm",
        translation_key="audible_alarm",
        device_class=BinarySensorDeviceClass.SOUND,
        is_on_fn=lambda s: s.alerts.alarm_is_beeping,
    ),
    Iqua2BinarySensorDescription(
        key="is_regenerating",
        translation_key="is_regenerating",
        device_class=BinarySensorDeviceClass.RUNNING,
        is_on_fn=lambda s: s.is_regenerating,
    ),
    Iqua2BinarySensorDescription(
        key="cloud_connected",
        translation_key="cloud_connected",
        device_class=BinarySensorDeviceClass.CONNECTIVITY,
        entity_category=EntityCategory.DIAGNOSTIC,
        always_available=True,
        is_on_fn=lambda s: s.is_online,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: Iqua2ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up iQua2 binary sensors."""
    coordinator = entry.runtime_data
    entities: list[Iqua2BinarySensorEntity] = []
    for dev_id, snap in coordinator.data.items():
        for desc in BINARY_SENSOR_DESCRIPTIONS:
            if desc.exists_fn(snap):
                entities.append(Iqua2BinarySensorEntity(coordinator, dev_id, desc))
    async_add_entities(entities)


class Iqua2BinarySensorEntity(Iqua2Entity, BinarySensorEntity):
    """Representation of an iQua2 alert or status binary sensor."""

    entity_description: Iqua2BinarySensorDescription

    def __init__(
        self,
        coordinator: Iqua2DataUpdateCoordinator,
        device_id: str,
        description: Iqua2BinarySensorDescription,
    ) -> None:
        super().__init__(coordinator, device_id, description.key)
        self.entity_description = description

    @property
    def available(self) -> bool:
        """Keep connectivity sensor available even when device goes offline."""
        if self.entity_description.always_available:
            return (
                self.coordinator.last_update_success
                and self.coordinator.data is not None
                and self._device_id in self.coordinator.data
            )
        return super().available

    @property
    def is_on(self) -> bool:
        """Return True if the alert or state is active."""
        return self.entity_description.is_on_fn(self.snapshot)
