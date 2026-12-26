"""Sensor platform for iQua2 Water Softener & Shutoff Valve."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    EntityCategory,
    UnitOfMass,
    UnitOfTime,
    UnitOfVolume,
    UnitOfVolumeFlowRate,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from ._lib import DeviceSnapshot, ValveStatus, VolumeUnit, WeightUnit
from .coordinator import Iqua2ConfigEntry, Iqua2DataUpdateCoordinator
from .entity import Iqua2Entity


@dataclass(frozen=True, kw_only=True)
class Iqua2SensorDescription(SensorEntityDescription):
    """Describe an iQua2 sensor entity."""

    value_fn: Callable[[DeviceSnapshot], Any]
    unit_fn: Callable[[DeviceSnapshot], str | None] | None = None
    attrs_fn: Callable[[DeviceSnapshot], dict[str, Any] | None] | None = None
    exists_fn: Callable[[DeviceSnapshot], bool] = lambda _: True


def _vol_unit(snap: DeviceSnapshot) -> str:
    return (
        UnitOfVolume.LITERS
        if snap.preferred_volume_unit == VolumeUnit.LITERS
        else UnitOfVolume.GALLONS
    )


def _flow_unit(snap: DeviceSnapshot) -> str:
    return (
        UnitOfVolumeFlowRate.LITERS_PER_MINUTE
        if snap.preferred_volume_unit == VolumeUnit.LITERS
        else UnitOfVolumeFlowRate.GALLONS_PER_MINUTE
    )


def _mass_unit(snap: DeviceSnapshot) -> str:
    return (
        UnitOfMass.KILOGRAMS
        if snap.preferred_weight_unit == WeightUnit.KILOGRAMS
        else UnitOfMass.POUNDS
    )


def _unread_alert_attrs(snap: DeviceSnapshot) -> dict[str, Any]:
    if not snap.unread_alerts:
        return {}
    top = snap.unread_alerts[0]
    return {
        "latest_alert_title": top.title,
        "latest_alert_message": top.message,
        "latest_alert_level": top.level,
        "latest_alert_type": top.alert_type,
    }


def _last_regen_attrs(snap: DeviceSnapshot) -> dict[str, Any]:
    ev = snap.last_regeneration_event
    if not ev:
        return {}
    return {
        "last_cycle_duration_seconds": ev.duration_seconds,
    }


SENSOR_DESCRIPTIONS: tuple[Iqua2SensorDescription, ...] = (
    Iqua2SensorDescription(
        key="total_water_used",
        translation_key="total_water_used",
        device_class=SensorDeviceClass.WATER,
        state_class=SensorStateClass.TOTAL_INCREASING,
        suggested_display_precision=0,
        unit_fn=_vol_unit,
        value_fn=lambda s: (
            s.total_water_used_l
            if s.preferred_volume_unit == VolumeUnit.LITERS
            else s.total_water_used_gal
        ),
    ),
    Iqua2SensorDescription(
        key="water_used_today",
        translation_key="water_used_today",
        device_class=SensorDeviceClass.WATER,
        state_class=SensorStateClass.TOTAL_INCREASING,
        suggested_display_precision=0,
        unit_fn=_vol_unit,
        value_fn=lambda s: (
            s.water_used_today_l
            if s.preferred_volume_unit == VolumeUnit.LITERS
            else s.water_used_today_gal
        ),
    ),
    Iqua2SensorDescription(
        key="avg_daily_water_use",
        translation_key="avg_daily_water_use",
        icon="mdi:water-check",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        unit_fn=_vol_unit,
        value_fn=lambda s: (
            s.avg_daily_use_l
            if s.preferred_volume_unit == VolumeUnit.LITERS
            else s.avg_daily_use_gal
        ),
    ),
    Iqua2SensorDescription(
        key="treated_water_available",
        translation_key="treated_water_available",
        icon="mdi:water-circle",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        unit_fn=_vol_unit,
        value_fn=lambda s: (
            s.treated_water_available_l
            if s.preferred_volume_unit == VolumeUnit.LITERS
            else s.treated_water_available_gal
        ),
    ),
    Iqua2SensorDescription(
        key="current_water_flow",
        translation_key="current_water_flow",
        device_class=SensorDeviceClass.VOLUME_FLOW_RATE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        unit_fn=_flow_unit,
        value_fn=lambda s: (
            s.current_water_flow_lpm
            if s.preferred_volume_unit == VolumeUnit.LITERS
            else s.current_water_flow_gpm
        ),
    ),
    Iqua2SensorDescription(
        key="peak_water_flow",
        translation_key="peak_water_flow",
        device_class=SensorDeviceClass.VOLUME_FLOW_RATE,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        suggested_display_precision=2,
        unit_fn=_flow_unit,
        exists_fn=lambda s: s.peak_water_flow_gpm is not None,
        value_fn=lambda s: (
            s.peak_water_flow_lpm
            if s.preferred_volume_unit == VolumeUnit.LITERS
            else s.peak_water_flow_gpm
        ),
    ),
    Iqua2SensorDescription(
        key="capacity_remaining",
        translation_key="capacity_remaining",
        icon="mdi:gauge",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        exists_fn=lambda s: s.capacity_remaining_percent is not None,
        value_fn=lambda s: s.capacity_remaining_percent,
    ),
    Iqua2SensorDescription(
        key="salt_level",
        translation_key="salt_level",
        icon="mdi:shaker-outline",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        exists_fn=lambda s: s.salt_level_percent is not None,
        value_fn=lambda s: s.salt_level_percent,
    ),
    Iqua2SensorDescription(
        key="out_of_salt_days",
        translation_key="out_of_salt_days",
        icon="mdi:calendar-clock",
        native_unit_of_measurement=UnitOfTime.DAYS,
        state_class=SensorStateClass.MEASUREMENT,
        exists_fn=lambda s: s.out_of_salt_days is not None,
        value_fn=lambda s: s.out_of_salt_days,
    ),
    Iqua2SensorDescription(
        key="out_of_salt_estimated_date",
        translation_key="out_of_salt_estimated_date",
        device_class=SensorDeviceClass.TIMESTAMP,
        icon="mdi:calendar-alert",
        exists_fn=lambda s: s.estimated_out_of_salt_at is not None,
        value_fn=lambda s: s.estimated_out_of_salt_at,
    ),
    Iqua2SensorDescription(
        key="water_hardness",
        translation_key="water_hardness",
        icon="mdi:water-opacity",
        native_unit_of_measurement="gpg",
        state_class=SensorStateClass.MEASUREMENT,
        exists_fn=lambda s: s.hardness_gpg is not None,
        value_fn=lambda s: s.hardness_gpg,
    ),
    Iqua2SensorDescription(
        key="water_shutoff_valve_status",
        translation_key="water_shutoff_valve_status",
        device_class=SensorDeviceClass.ENUM,
        options=[v.value for v in ValveStatus],
        icon="mdi:valve",
        exists_fn=lambda s: s.water_shutoff_valve.is_installed,
        value_fn=lambda s: s.water_shutoff_valve.status.value,
    ),
    Iqua2SensorDescription(
        key="recharge_state",
        translation_key="recharge_state",
        icon="mdi:autorenew",
        value_fn=lambda s: s.recharge_state,
    ),
    Iqua2SensorDescription(
        key="media_valve_phase",
        translation_key="media_valve_phase",
        icon="mdi:cog-clockwise",
        entity_category=EntityCategory.DIAGNOSTIC,
        exists_fn=lambda s: bool(s.current_media_valve_state),
        value_fn=lambda s: s.current_media_valve_state,
    ),
    Iqua2SensorDescription(
        key="regeneration_time_remaining",
        translation_key="regeneration_time_remaining",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.SECONDS,
        suggested_unit_of_measurement=UnitOfTime.MINUTES,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:timer-sand",
        value_fn=lambda s: s.regeneration_time_remaining_secs,
    ),
    Iqua2SensorDescription(
        key="last_regeneration",
        translation_key="last_regeneration",
        device_class=SensorDeviceClass.TIMESTAMP,
        icon="mdi:history",
        attrs_fn=_last_regen_attrs,
        exists_fn=lambda s: s.last_regeneration_at is not None,
        value_fn=lambda s: s.last_regeneration_at,
    ),
    Iqua2SensorDescription(
        key="days_since_last_regeneration",
        translation_key="days_since_last_regeneration",
        icon="mdi:calendar-refresh",
        native_unit_of_measurement=UnitOfTime.DAYS,
        state_class=SensorStateClass.MEASUREMENT,
        exists_fn=lambda s: s.days_since_last_regeneration is not None,
        value_fn=lambda s: s.days_since_last_regeneration,
    ),
    Iqua2SensorDescription(
        key="total_regenerations",
        translation_key="total_regenerations",
        icon="mdi:counter",
        state_class=SensorStateClass.TOTAL_INCREASING,
        entity_category=EntityCategory.DIAGNOSTIC,
        exists_fn=lambda s: s.total_regenerations is not None,
        value_fn=lambda s: s.total_regenerations,
    ),
    Iqua2SensorDescription(
        key="avg_days_between_regenerations",
        translation_key="avg_days_between_regenerations",
        icon="mdi:calendar-range",
        native_unit_of_measurement=UnitOfTime.DAYS,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        suggested_display_precision=1,
        exists_fn=lambda s: s.avg_days_between_regenerations is not None,
        value_fn=lambda s: s.avg_days_between_regenerations,
    ),
    Iqua2SensorDescription(
        key="avg_salt_per_regeneration",
        translation_key="avg_salt_per_regeneration",
        device_class=SensorDeviceClass.WEIGHT,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        suggested_display_precision=2,
        unit_fn=_mass_unit,
        exists_fn=lambda s: s.avg_salt_per_regen_lbs is not None,
        value_fn=lambda s: (
            s.avg_salt_per_regen_kg
            if s.preferred_weight_unit == WeightUnit.KILOGRAMS
            else s.avg_salt_per_regen_lbs
        ),
    ),
    Iqua2SensorDescription(
        key="total_salt_used",
        translation_key="total_salt_used",
        device_class=SensorDeviceClass.WEIGHT,
        state_class=SensorStateClass.TOTAL_INCREASING,
        entity_category=EntityCategory.DIAGNOSTIC,
        suggested_display_precision=0,
        unit_fn=_mass_unit,
        exists_fn=lambda s: s.total_salt_used_lbs is not None,
        value_fn=lambda s: (
            s.total_salt_used_kg
            if s.preferred_weight_unit == WeightUnit.KILOGRAMS
            else s.total_salt_used_lbs
        ),
    ),
    Iqua2SensorDescription(
        key="hardness_removed_since_regeneration",
        translation_key="hardness_removed_since_regeneration",
        device_class=SensorDeviceClass.WEIGHT,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        suggested_display_precision=2,
        unit_fn=_mass_unit,
        exists_fn=lambda s: s.rock_removed_since_regen_lbs is not None,
        value_fn=lambda s: (
            s.rock_removed_since_regen_kg
            if s.preferred_weight_unit == WeightUnit.KILOGRAMS
            else s.rock_removed_since_regen_lbs
        ),
    ),
    Iqua2SensorDescription(
        key="total_hardness_removed",
        translation_key="total_hardness_removed",
        device_class=SensorDeviceClass.WEIGHT,
        state_class=SensorStateClass.TOTAL_INCREASING,
        entity_category=EntityCategory.DIAGNOSTIC,
        suggested_display_precision=0,
        unit_fn=_mass_unit,
        exists_fn=lambda s: s.total_rock_removed_lbs is not None,
        value_fn=lambda s: (
            s.total_rock_removed_kg
            if s.preferred_weight_unit == WeightUnit.KILOGRAMS
            else s.total_rock_removed_lbs
        ),
    ),
    Iqua2SensorDescription(
        key="unread_alerts",
        translation_key="unread_alerts",
        icon="mdi:bell-badge-outline",
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        attrs_fn=_unread_alert_attrs,
        value_fn=lambda s: s.unread_alerts_count,
    ),
    Iqua2SensorDescription(
        key="days_in_operation",
        translation_key="days_in_operation",
        icon="mdi:timer-outline",
        native_unit_of_measurement=UnitOfTime.DAYS,
        state_class=SensorStateClass.TOTAL_INCREASING,
        entity_category=EntityCategory.DIAGNOSTIC,
        exists_fn=lambda s: s.days_in_operation is not None,
        value_fn=lambda s: s.days_in_operation,
    ),
    Iqua2SensorDescription(
        key="power_outages",
        translation_key="power_outages",
        icon="mdi:power-plug-off-outline",
        state_class=SensorStateClass.TOTAL_INCREASING,
        entity_category=EntityCategory.DIAGNOSTIC,
        exists_fn=lambda s: s.power_outage_count is not None,
        value_fn=lambda s: s.power_outage_count,
    ),
    Iqua2SensorDescription(
        key="wifi_rssi",
        translation_key="wifi_rssi",
        device_class=SensorDeviceClass.SIGNAL_STRENGTH,
        native_unit_of_measurement=SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        exists_fn=lambda s: s.wifi_rssi_dbm is not None,
        value_fn=lambda s: s.wifi_rssi_dbm,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: Iqua2ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up iQua2 sensors."""
    coordinator = entry.runtime_data
    entities: list[Iqua2SensorEntity] = []
    for dev_id, snap in coordinator.data.items():
        for desc in SENSOR_DESCRIPTIONS:
            if desc.exists_fn(snap):
                entities.append(Iqua2SensorEntity(coordinator, dev_id, desc))
    async_add_entities(entities)


class Iqua2SensorEntity(Iqua2Entity, SensorEntity):
    """Representation of an iQua2 telemetry sensor."""

    entity_description: Iqua2SensorDescription

    def __init__(
        self,
        coordinator: Iqua2DataUpdateCoordinator,
        device_id: str,
        description: Iqua2SensorDescription,
    ) -> None:
        super().__init__(coordinator, device_id, description.key)
        self.entity_description = description

    @property
    def native_unit_of_measurement(self) -> str | None:
        """Return dynamic unit (Gallons vs Liters / lbs vs kg) or static unit."""
        if self.entity_description.unit_fn is not None:
            return self.entity_description.unit_fn(self.snapshot)
        return self.entity_description.native_unit_of_measurement

    @property
    def native_value(self) -> Any:
        """Return the sensor value."""
        return self.entity_description.value_fn(self.snapshot)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return optional extra state attributes for this sensor."""
        if self.entity_description.attrs_fn is not None:
            return self.entity_description.attrs_fn(self.snapshot)
        return None
