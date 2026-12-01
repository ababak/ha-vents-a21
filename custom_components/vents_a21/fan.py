"""Fan entity of a Vents A21 unit."""

from __future__ import annotations

from typing import Any

from homeassistant.components.fan import FanEntity, FanEntityFeature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityDescription
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import VentsConfigEntry, VentsCoordinator
from .device import SPEED_MODE_MANUAL
from .entity import VentsEntity

PARALLEL_UPDATES = 1

_PRESET_PREFIX = "speed_"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: VentsConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the fan."""
    async_add_entities([VentsFan(entry.runtime_data)])


class VentsFan(VentsEntity, FanEntity):
    """The ventilation itself: power, preset speeds and a free percentage."""

    _attr_name = None
    _attr_translation_key = "ventilation"
    _attr_supported_features = (
        FanEntityFeature.SET_SPEED
        | FanEntityFeature.PRESET_MODE
        | FanEntityFeature.TURN_ON
        | FanEntityFeature.TURN_OFF
    )

    def __init__(self, coordinator: VentsCoordinator) -> None:
        """Initialize the fan."""
        super().__init__(coordinator, EntityDescription(key="ventilation"))
        speeds = coordinator.device.settings.max_speed_number or 3
        self._attr_preset_modes = [
            f"{_PRESET_PREFIX}{number}" for number in range(1, speeds + 1)
        ]

    @property
    def is_on(self) -> bool | None:
        """Whether the unit is running rather than in standby."""
        return self.device.settings.power

    @property
    def percentage(self) -> int | None:
        """The speed the supply fan runs at."""
        if not self.is_on:
            return 0
        if self.device.settings.speed_mode == SPEED_MODE_MANUAL:
            return self.device.settings.manual_speed
        return self.device.status.supply_fan_speed

    @property
    def preset_mode(self) -> str | None:
        """The preset speed selected, if the speed is not set freely."""
        mode = self.device.settings.speed_mode
        if mode is None or mode == SPEED_MODE_MANUAL:
            return None
        return f"{_PRESET_PREFIX}{mode}"

    async def async_turn_on(
        self,
        percentage: int | None = None,
        preset_mode: str | None = None,
        **kwargs: Any,
    ) -> None:
        """Start the unit, optionally at a speed."""
        writes = []
        if preset_mode is not None:
            writes.append(self._speed_number_write(preset_mode))
        elif percentage:
            writes.append(self.device.async_set_manual_speed(percentage))
        writes.append(self.device.async_set_power(True))
        await self._async_send(*writes)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Put the unit in standby."""
        await self._async_send(self.device.async_set_power(False))

    async def async_set_percentage(self, percentage: int) -> None:
        """Run the fans at a free percentage; zero is standby."""
        if percentage == 0:
            await self.async_turn_off()
            return
        await self._async_send(
            self.device.async_set_manual_speed(percentage),
            self.device.async_set_power(True),
        )

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        """Select a preset speed."""
        await self._async_send(self._speed_number_write(preset_mode))

    def _speed_number_write(self, preset_mode: str):
        return self.device.async_set_speed_number(
            int(preset_mode.removeprefix(_PRESET_PREFIX))
        )
