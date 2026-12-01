"""Numbers of a Vents A21 unit."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from homeassistant.components.number import (
    NumberDeviceClass,
    NumberEntity,
    NumberEntityDescription,
    NumberMode,
)
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import VentsConfigEntry
from .device import VentsA21
from .entity import VentsEntity

PARALLEL_UPDATES = 1


@dataclass(frozen=True, kw_only=True)
class VentsNumberDescription(NumberEntityDescription):
    """Describe a Vents A21 number."""

    value_fn: Callable[[VentsA21], float | None]
    set_fn: Callable[[VentsA21, int], Awaitable[None]]
    exists_fn: Callable[[VentsA21], bool] = lambda device: True


def _setting(key: str, **kwargs) -> VentsNumberDescription:
    """A number stored as is in a writable holding register."""
    return VentsNumberDescription(
        key=key,
        translation_key=key,
        entity_category=EntityCategory.CONFIG,
        mode=NumberMode.BOX,
        native_step=1,
        value_fn=lambda device: getattr(device.settings, key),
        set_fn=lambda device, value: device.settings.write(key, value),
        **kwargs,
    )


def _fan_speed(key: str, speed_number: int | None = None) -> VentsNumberDescription:
    """What a fan runs at in one of the speeds."""
    return _setting(
        key,
        native_min_value=0,
        native_max_value=100,
        native_unit_of_measurement=PERCENTAGE,
        entity_registry_enabled_default=False,
        exists_fn=lambda device: (
            speed_number is None
            or speed_number <= (device.settings.max_speed_number or 3)
        ),
    )


NUMBERS: tuple[VentsNumberDescription, ...] = (
    VentsNumberDescription(
        key="timer_duration",
        translation_key="timer_duration",
        entity_category=EntityCategory.CONFIG,
        device_class=NumberDeviceClass.DURATION,
        mode=NumberMode.BOX,
        native_min_value=1,
        native_max_value=23 * 60 + 59,
        native_step=1,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        value_fn=lambda device: device.settings.timer_duration,
        set_fn=lambda device, value: device.async_set_timer_duration(value),
    ),
    _setting(
        "filter_interval",
        device_class=NumberDeviceClass.DURATION,
        native_min_value=0,
        native_max_value=365,
        native_unit_of_measurement=UnitOfTime.DAYS,
    ),
    _setting(
        "boost_on_delay",
        device_class=NumberDeviceClass.DURATION,
        native_min_value=0,
        native_max_value=15,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        entity_registry_enabled_default=False,
    ),
    _setting(
        "boost_off_delay",
        device_class=NumberDeviceClass.DURATION,
        native_min_value=0,
        native_max_value=60,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        entity_registry_enabled_default=False,
    ),
    *(
        _fan_speed(f"{fan}_speed_{number}", number)
        for number in range(1, 6)
        for fan in ("supply", "extract")
    ),
    _fan_speed("boost_supply_speed"),
    _fan_speed("boost_extract_speed"),
    _fan_speed("fireplace_supply_speed"),
    _fan_speed("fireplace_extract_speed"),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: VentsConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the numbers."""
    coordinator = entry.runtime_data
    async_add_entities(
        VentsNumber(coordinator, description)
        for description in NUMBERS
        if description.exists_fn(coordinator.device)
    )


class VentsNumber(VentsEntity, NumberEntity):
    """A numeric setting of the unit."""

    entity_description: VentsNumberDescription

    @property
    def native_value(self) -> float | None:
        """Return the setting."""
        return self.entity_description.value_fn(self.device)

    async def async_set_native_value(self, value: float) -> None:
        """Change the setting."""
        await self._async_send(
            self.entity_description.set_fn(self.device, round(value))
        )
