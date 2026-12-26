"""Button platform for iQua2 regeneration and alert-dismissal commands."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.button import ButtonEntity, ButtonEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from ._lib import Iqua2CommandError
from .coordinator import Iqua2ConfigEntry, Iqua2DataUpdateCoordinator
from .entity import Iqua2Entity


@dataclass(frozen=True, kw_only=True)
class Iqua2ButtonDescription(ButtonEntityDescription):
    """Describe an iQua2 action button."""

    press_fn: Callable[[Iqua2DataUpdateCoordinator, str], Awaitable[Any]]


BUTTON_DESCRIPTIONS: tuple[Iqua2ButtonDescription, ...] = (
    Iqua2ButtonDescription(
        key="regenerate_now",
        translation_key="regenerate_now",
        icon="mdi:autorenew",
        press_fn=lambda coord, dev_id: coord.client.start_regeneration(dev_id),
    ),
    Iqua2ButtonDescription(
        key="schedule_regeneration",
        translation_key="schedule_regeneration",
        icon="mdi:calendar-clock",
        press_fn=lambda coord, dev_id: coord.client.schedule_regeneration(dev_id),
    ),
    Iqua2ButtonDescription(
        key="cancel_scheduled_regeneration",
        translation_key="cancel_scheduled_regeneration",
        icon="mdi:calendar-remove",
        press_fn=lambda coord, dev_id: coord.client.cancel_scheduled_regeneration(dev_id),
    ),
    Iqua2ButtonDescription(
        key="dismiss_alerts",
        translation_key="dismiss_alerts",
        icon="mdi:bell-check-outline",
        entity_category=EntityCategory.CONFIG,
        press_fn=lambda coord, dev_id: coord.async_dismiss_alerts(dev_id),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: Iqua2ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up iQua2 action buttons."""
    coordinator = entry.runtime_data
    entities: list[Iqua2ButtonEntity] = []
    for dev_id in coordinator.data:
        for desc in BUTTON_DESCRIPTIONS:
            entities.append(Iqua2ButtonEntity(coordinator, dev_id, desc))
    async_add_entities(entities)


class Iqua2ButtonEntity(Iqua2Entity, ButtonEntity):
    """Representation of an iQua2 command button."""

    entity_description: Iqua2ButtonDescription

    def __init__(
        self,
        coordinator: Iqua2DataUpdateCoordinator,
        device_id: str,
        description: Iqua2ButtonDescription,
    ) -> None:
        super().__init__(coordinator, device_id, description.key)
        self.entity_description = description

    async def async_press(self) -> None:
        """Execute the button command."""
        try:
            await self.entity_description.press_fn(self.coordinator, self._device_id)
        except Iqua2CommandError as err:
            raise HomeAssistantError(str(err)) from err
        await self.coordinator.async_request_refresh()
