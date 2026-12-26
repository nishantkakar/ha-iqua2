"""Select platform for safe, user-configurable iQua2 softener settings."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.components.select import SelectEntity, SelectEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from ._lib import DeviceSetting
from .coordinator import Iqua2ConfigEntry, Iqua2DataUpdateCoordinator
from .entity import Iqua2Entity


@dataclass(frozen=True, kw_only=True)
class Iqua2SelectDescription(SelectEntityDescription):
    """Describe an iQua2 configurable setting exposed as a Select entity."""

    setting_name: str


SELECT_DESCRIPTIONS: tuple[Iqua2SelectDescription, ...] = (
    Iqua2SelectDescription(
        key="efficiency_mode",
        setting_name="efficiency_mode",
        translation_key="efficiency_mode",
        icon="mdi:leaf",
        entity_category=EntityCategory.CONFIG,
    ),
    Iqua2SelectDescription(
        key="salt_type",
        setting_name="salt_type",
        translation_key="salt_type",
        icon="mdi:shaker",
        entity_category=EntityCategory.CONFIG,
    ),
    Iqua2SelectDescription(
        key="regeneration_time",
        setting_name="regeneration_time",
        translation_key="regeneration_time",
        icon="mdi:clock-outline",
        entity_category=EntityCategory.CONFIG,
    ),
    Iqua2SelectDescription(
        key="max_days_between_recharges",
        setting_name="max_days_between_recharges",
        translation_key="max_days_between_recharges",
        icon="mdi:calendar-sync",
        entity_category=EntityCategory.CONFIG,
    ),
    Iqua2SelectDescription(
        key="flow_monitor_alert_rate",
        setting_name="flow_monitor_alert_rate",
        translation_key="flow_monitor_alert_rate",
        icon="mdi:pipe-leak",
        entity_category=EntityCategory.CONFIG,
    ),
    Iqua2SelectDescription(
        key="flow_monitor_alert_time",
        setting_name="flow_monitor_alert_time",
        translation_key="flow_monitor_alert_time",
        icon="mdi:timer-alert-outline",
        entity_category=EntityCategory.CONFIG,
    ),
    Iqua2SelectDescription(
        key="inlet_hardness",
        setting_name="inlet_hardness",
        translation_key="inlet_hardness",
        icon="mdi:water-opacity",
        entity_category=EntityCategory.CONFIG,
        entity_registry_enabled_default=False,
    ),
    Iqua2SelectDescription(
        key="feature_97_percent",
        setting_name="feature_97_percent",
        translation_key="feature_97_percent",
        icon="mdi:percent-outline",
        entity_category=EntityCategory.CONFIG,
        entity_registry_enabled_default=False,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: Iqua2ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up configurable iQua2 Select entities discovered on each device."""
    coordinator = entry.runtime_data
    entities: list[Iqua2SelectEntity] = []
    for dev_id, snap in coordinator.data.items():
        for desc in SELECT_DESCRIPTIONS:
            setting = snap.settings.get(desc.setting_name)
            if setting and setting.options:
                entities.append(Iqua2SelectEntity(coordinator, dev_id, desc))
    async_add_entities(entities)


class Iqua2SelectEntity(Iqua2Entity, SelectEntity):
    """Representation of a configurable softener setting."""

    entity_description: Iqua2SelectDescription

    def __init__(
        self,
        coordinator: Iqua2DataUpdateCoordinator,
        device_id: str,
        description: Iqua2SelectDescription,
    ) -> None:
        super().__init__(coordinator, device_id, f"setting_{description.setting_name}")
        self.entity_description = description

    @property
    def _setting(self) -> DeviceSetting | None:
        return self.snapshot.settings.get(self.entity_description.setting_name)

    @property
    def options(self) -> list[str]:
        """Return human-readable option labels reported by the softener."""
        setting = self._setting
        if not setting:
            return []
        return [opt.label for opt in setting.options]

    @property
    def current_option(self) -> str | None:
        """Map the current raw API value to its human-readable option label."""
        setting = self._setting
        if not setting:
            return None
        cur_val = str(setting.current_value)
        for opt in setting.options:
            if opt.value == cur_val:
                return opt.label
        return None

    async def async_select_option(self, option: str) -> None:
        """Translate the selected human-readable label back to its API value and PATCH."""
        setting = self._setting
        if not setting:
            return
        for opt in setting.options:
            if opt.label == option:
                await self.coordinator.async_set_setting(
                    self._device_id,
                    self.entity_description.setting_name,
                    opt.value,
                )
                return
