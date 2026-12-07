"""Talk to a Vents A21 ventilation controller over Modbus.

This package knows nothing about Home Assistant: it only needs a
``modbus_connection`` unit to read from and write to.
"""

from __future__ import annotations

from datetime import datetime

from modbus_connection import ModbusUnit
from modbus_connection.model import Device, UpdateReport

from .alarms import ALARM_CODES, AlarmCode, AlarmSeverity, describe_alarm
from .derived import heat_recovery_efficiency
from .registers import (
    ALARM_CODE_COUNT,
    COIL_RESET_ALARMS,
    COIL_RESET_FILTER_TIMER,
    REGISTER_RTC,
    REGISTER_TIMER_DURATION,
    SPEED_MODE_MANUAL,
    AlarmState,
    BypassMode,
    CoolerType,
    FilterState,
    HeaterType,
    OperationMode,
    Settings,
    Status,
    TemperatureSensor,
    VentilationMode,
)

__all__ = [
    "ALARM_CODES",
    "ALARM_CODE_COUNT",
    "DEVICE_TYPE_A21",
    "SPEED_MODE_MANUAL",
    "AlarmCode",
    "AlarmSeverity",
    "AlarmState",
    "BypassMode",
    "CoolerType",
    "FilterState",
    "HeaterType",
    "OperationMode",
    "Settings",
    "Status",
    "TemperatureSensor",
    "UnsupportedDeviceError",
    "VentilationMode",
    "VentsA21",
    "describe_alarm",
]

DEVICE_TYPE_A21 = 1
_COMPONENTS = ("status", "settings")


class UnsupportedDeviceError(Exception):
    """The device answered, but it is not an A21 controller."""

    def __init__(self, device_type: int | None) -> None:
        super().__init__(f"unsupported device type {device_type}")
        self.device_type = device_type


class VentsA21(Device):
    """A ventilation unit with the Vents A21 automation."""

    def __init__(self, unit: ModbusUnit) -> None:
        super().__init__(unit)
        self.status = Status(unit)
        self.settings = Settings(unit)

    async def async_validate(self) -> None:
        """Read the unit once and check that it is an A21.

        Raises ``UnsupportedDeviceError`` for another controller, and a
        ``ModbusError`` if the unit cannot be read.
        """
        await self.status.async_update()
        if self.status.device_type != DEVICE_TYPE_A21:
            raise UnsupportedDeviceError(self.status.device_type)

    async def async_update(self) -> UpdateReport:
        """Poll the readings and the settings."""
        return await self.async_poll(_COMPONENTS)

    async def async_read_all_raw(self) -> dict[str, dict[int, int | bool]]:
        """Read every mapped register and bit, undecoded."""
        return await self.async_read_raw(_COMPONENTS)

    @property
    def heat_recovery_efficiency(self) -> float | None:
        """How much heat the exchanger recovers right now, in percent.

        ``None`` while there is nothing to measure: a fan stands still, or
        the air goes past the exchanger through a fully open bypass.
        """
        status = self.status
        if not status.supply_fan_speed or not status.extract_fan_speed:
            return None
        if status.bypass_position == 100:
            return None
        return heat_recovery_efficiency(
            status.outdoor_temperature,
            status.extract_temperature,
            status.exhaust_temperature,
        )

    async def async_set_power(self, on: bool) -> None:
        """Switch the unit on or to standby."""
        await self.settings.write("power", on)

    async def async_set_speed_number(self, number: int) -> None:
        """Select one of the preset speeds."""
        await self.settings.write("speed_mode", number)

    async def async_set_manual_speed(self, percent: int) -> None:
        """Run the fans at a free percentage, within the unit's limits."""
        low = self.settings.min_fan_speed or 0
        high = self.settings.max_fan_speed or 100
        await self.settings.write("manual_speed", max(low, min(high, round(percent))))
        await self.settings.write("speed_mode", SPEED_MODE_MANUAL)

    async def async_set_timer_duration(self, minutes: int) -> None:
        """Set how long the main timer runs, up to 23 h 59 min."""
        if not 0 <= minutes <= 23 * 60 + 59:
            raise ValueError(f"{minutes} min is outside 0..1439")
        hours, rest = divmod(int(minutes), 60)
        # One write of the whole register: both bytes change together.
        await self.modbus_unit.write_register(
            REGISTER_TIMER_DURATION, hours << 8 | rest
        )

    async def async_reset_filter_timer(self) -> None:
        """Restart the countdown to the next filter replacement."""
        await self.modbus_unit.write_coil(COIL_RESET_FILTER_TIMER, True)

    async def async_reset_alarms(self) -> None:
        """Acknowledge every alarm and warning."""
        await self.modbus_unit.write_coil(COIL_RESET_ALARMS, True)

    async def async_set_clock(self, now: datetime) -> None:
        """Set the unit's clock, which its week schedule runs on.

        The unit takes the new time at its next own second tick, so its
        clock ends up behind ``now`` by what was left of that second, plus
        the part of a second ``now`` is cut by: up to two seconds in all.
        Measured on firmware 0.43.
        """
        await self.modbus_unit.write_registers(
            REGISTER_RTC,
            [
                now.minute << 8 | now.second,
                now.hour,
                now.day << 8 | now.isoweekday(),
                now.month << 8 | now.year % 100,
            ],
        )
