"""Climate entity of a Vents A21 unit."""

from __future__ import annotations

from typing import Any

from homeassistant.components.climate import (
    ClimateEntity,
    ClimateEntityFeature,
    HVACAction,
    HVACMode,
)
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityDescription
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import VentsConfigEntry, VentsCoordinator
from .device import CoolerType, HeaterType, OperationMode
from .entity import VentsEntity

PARALLEL_UPDATES = 1

_HVAC_MODES = {
    OperationMode.VENTILATION: HVACMode.FAN_ONLY,
    OperationMode.HEATING: HVACMode.HEAT,
    OperationMode.COOLING: HVACMode.COOL,
    OperationMode.AUTO: HVACMode.AUTO,
}
_OPERATION_MODES = {hvac: operation for operation, hvac in _HVAC_MODES.items()}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: VentsConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the climate entity."""
    async_add_entities([VentsClimate(entry.runtime_data)])


class VentsClimate(VentsEntity, ClimateEntity):
    """The supply air temperature control."""

    _attr_translation_key = "air_temperature"
    _attr_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_min_temp = 15
    _attr_max_temp = 30
    _attr_target_temperature_step = 1
    _attr_supported_features = (
        ClimateEntityFeature.TARGET_TEMPERATURE
        | ClimateEntityFeature.TURN_ON
        | ClimateEntityFeature.TURN_OFF
    )

    def __init__(self, coordinator: VentsCoordinator) -> None:
        """Initialize the climate entity."""
        super().__init__(coordinator, EntityDescription(key="air_temperature"))
        settings = coordinator.device.settings
        heats = settings.main_heater_type not in (None, HeaterType.NONE)
        cools = settings.cooler_type not in (None, CoolerType.NONE)
        modes = [HVACMode.OFF, HVACMode.FAN_ONLY]
        if heats:
            modes.append(HVACMode.HEAT)
        if cools:
            modes.append(HVACMode.COOL)
        if heats or cools:
            modes.append(HVACMode.AUTO)
        self._attr_hvac_modes = modes

    @property
    def current_temperature(self) -> float | None:
        """The temperature of the probe the unit regulates by."""
        return self.device.status.control_temperature

    @property
    def target_temperature(self) -> float | None:
        """The room temperature setpoint."""
        return self.device.settings.target_temperature

    @property
    def hvac_mode(self) -> HVACMode | None:
        """What the unit does with the supply air."""
        settings = self.device.settings
        if settings.power is None or settings.operation_mode is None:
            return None
        if not settings.power:
            return HVACMode.OFF
        return _HVAC_MODES[settings.operation_mode]

    @property
    def hvac_action(self) -> HVACAction | None:
        """What the unit is doing right now."""
        if self.device.settings.power is None:
            return None
        if not self.device.settings.power:
            return HVACAction.OFF
        if self.device.status.heater_active:
            return HVACAction.HEATING
        if self.device.status.cooler_active:
            return HVACAction.COOLING
        return HVACAction.FAN

    async def async_set_temperature(self, **kwargs: Any) -> None:
        """Set the room temperature setpoint."""
        await self._async_send(
            self.device.settings.write(
                "target_temperature", round(kwargs[ATTR_TEMPERATURE])
            )
        )

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        """Select the operation mode, or put the unit in standby."""
        if hvac_mode is HVACMode.OFF:
            await self._async_send(self.device.async_set_power(False))
            return
        await self._async_send(
            self.device.settings.write("operation_mode", _OPERATION_MODES[hvac_mode]),
            self.device.async_set_power(True),
        )

    async def async_turn_on(self) -> None:
        """Start the unit in the mode it was last in."""
        await self._async_send(self.device.async_set_power(True))

    async def async_turn_off(self) -> None:
        """Put the unit in standby."""
        await self._async_send(self.device.async_set_power(False))
