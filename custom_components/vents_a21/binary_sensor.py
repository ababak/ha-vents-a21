"""Binary sensors of a Vents A21 unit."""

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
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import VentsConfigEntry
from .device import AlarmState, CoolerType, FilterState, VentsA21
from .entity import VentsEntity

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class VentsBinarySensorDescription(BinarySensorEntityDescription):
    """Describe a Vents A21 binary sensor."""

    is_on_fn: Callable[[VentsA21], bool | None]
    exists_fn: Callable[[VentsA21], bool] = lambda device: True


def _input(key: str, **kwargs) -> VentsBinarySensorDescription:
    """A raw input of the controller, hidden until the user wants it."""
    return VentsBinarySensorDescription(
        key=key,
        translation_key=key,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        is_on_fn=lambda device: getattr(device.status, key),
        **kwargs,
    )


BINARY_SENSORS: tuple[VentsBinarySensorDescription, ...] = (
    VentsBinarySensorDescription(
        key="alarm",
        translation_key="alarm",
        device_class=BinarySensorDeviceClass.PROBLEM,
        is_on_fn=lambda device: device.status.alarm_state is AlarmState.ALARM,
    ),
    VentsBinarySensorDescription(
        key="warning",
        translation_key="warning",
        device_class=BinarySensorDeviceClass.PROBLEM,
        is_on_fn=lambda device: device.status.alarm_state is AlarmState.WARNING,
    ),
    VentsBinarySensorDescription(
        key="filter",
        translation_key="filter",
        device_class=BinarySensorDeviceClass.PROBLEM,
        is_on_fn=lambda device: (
            None
            if device.status.filter_state is None
            else device.status.filter_state is not FilterState.CLEAN
        ),
    ),
    VentsBinarySensorDescription(
        key="heater_active",
        translation_key="heater_active",
        device_class=BinarySensorDeviceClass.RUNNING,
        is_on_fn=lambda device: device.status.heater_active,
    ),
    VentsBinarySensorDescription(
        key="cooler_active",
        translation_key="cooler_active",
        device_class=BinarySensorDeviceClass.RUNNING,
        is_on_fn=lambda device: device.status.cooler_active,
        exists_fn=lambda device: (
            device.settings.cooler_type not in (None, CoolerType.NONE)
        ),
    ),
    VentsBinarySensorDescription(
        key="boost_active",
        translation_key="boost_active",
        device_class=BinarySensorDeviceClass.RUNNING,
        is_on_fn=lambda device: device.settings.boost_active,
    ),
    VentsBinarySensorDescription(
        key="fireplace_active",
        translation_key="fireplace_active",
        device_class=BinarySensorDeviceClass.RUNNING,
        is_on_fn=lambda device: device.settings.fireplace_active,
    ),
    _input("heater_purge", device_class=BinarySensorDeviceClass.RUNNING),
    _input("boost_switch"),
    _input("fireplace_switch"),
    _input("fire_alarm_input"),
    _input("preheater_thermostat"),
    _input("main_heater_thermostat"),
    _input("supply_filter_pressure_switch"),
    _input("extract_filter_pressure_switch"),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: VentsConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the binary sensors."""
    coordinator = entry.runtime_data
    async_add_entities(
        VentsBinarySensor(coordinator, description)
        for description in BINARY_SENSORS
        if description.exists_fn(coordinator.device)
    )


class VentsBinarySensor(VentsEntity, BinarySensorEntity):
    """An on/off state of the unit."""

    entity_description: VentsBinarySensorDescription

    @property
    def is_on(self) -> bool | None:
        """Return the state."""
        return self.entity_description.is_on_fn(self.device)
