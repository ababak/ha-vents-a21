"""Selects of a Vents A21 unit."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity, SelectEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import VentsConfigEntry, VentsCoordinator
from .device import BypassMode, OperationMode
from .entity import VentsEntity

PARALLEL_UPDATES = 1

_STANDBY = "standby"
_SPEED_PREFIX = "speed_"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: VentsConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the selects."""
    coordinator = entry.runtime_data
    async_add_entities(
        [
            VentsOperationModeSelect(coordinator),
            VentsBypassModeSelect(coordinator),
            VentsTimerSpeedSelect(coordinator),
        ]
    )


class VentsOperationModeSelect(VentsEntity, SelectEntity):
    """The control mode, with the same four choices as the vendor's app.

    The climate entity sets the same register, and also folds standby in.
    """

    _attr_options = [mode.name.lower() for mode in OperationMode]

    def __init__(self, coordinator: VentsCoordinator) -> None:
        """Initialize the select."""
        super().__init__(
            coordinator,
            SelectEntityDescription(
                key="operation_mode", translation_key="operation_mode"
            ),
        )

    @property
    def current_option(self) -> str | None:
        """Return the mode."""
        mode = self.device.settings.operation_mode
        return None if mode is None else mode.name.lower()

    async def async_select_option(self, option: str) -> None:
        """Select the mode."""
        await self._async_send(
            self.device.settings.write("operation_mode", OperationMode[option.upper()])
        )


class VentsBypassModeSelect(VentsEntity, SelectEntity):
    """How the bypass is driven."""

    _attr_options = [mode.name.lower() for mode in BypassMode]

    def __init__(self, coordinator: VentsCoordinator) -> None:
        """Initialize the select."""
        super().__init__(
            coordinator,
            SelectEntityDescription(
                key="bypass_mode",
                translation_key="bypass_mode",
                entity_category=EntityCategory.CONFIG,
            ),
        )

    @property
    def current_option(self) -> str | None:
        """Return the mode."""
        mode = self.device.settings.bypass_mode
        return None if mode is None else mode.name.lower()

    async def async_select_option(self, option: str) -> None:
        """Select the mode."""
        await self._async_send(
            self.device.settings.write("bypass_mode", BypassMode[option.upper()])
        )


class VentsTimerSpeedSelect(VentsEntity, SelectEntity):
    """The speed the unit runs at while the main timer counts down."""

    def __init__(self, coordinator: VentsCoordinator) -> None:
        """Initialize the select."""
        super().__init__(
            coordinator,
            SelectEntityDescription(
                key="timer_speed",
                translation_key="timer_speed",
                entity_category=EntityCategory.CONFIG,
            ),
        )
        speeds = coordinator.device.settings.max_speed_number or 3
        self._attr_options = [_STANDBY] + [
            f"{_SPEED_PREFIX}{number}" for number in range(1, speeds + 1)
        ]

    @property
    def current_option(self) -> str | None:
        """Return the speed."""
        speed = self.device.settings.timer_speed
        if speed is None:
            return None
        option = _STANDBY if speed == 0 else f"{_SPEED_PREFIX}{speed}"
        return option if option in self.options else None

    async def async_select_option(self, option: str) -> None:
        """Select the speed."""
        speed = 0 if option == _STANDBY else int(option.removeprefix(_SPEED_PREFIX))
        await self._async_send(self.device.settings.write("timer_speed", speed))
