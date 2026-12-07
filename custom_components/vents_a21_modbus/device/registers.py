"""Register map of the Vents A21 automation, from the vendor's Modbus table.

Addresses are zero-based, as the vendor documents them. Two-byte registers
carry the first value of the table in the high byte, which the unit's clock
and firmware-version registers confirm.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from enum import IntEnum

from modbus_connection.model import (
    Component,
    bits,
    coil,
    discrete_input,
    enum,
    gauge,
    integer,
    raw_register,
)

from .alarms import AlarmCode, by_seriousness

# A temperature probe that is not fitted reads -32768, a shorted one +32767.
_TEMPERATURE_NAN = (0x8000, 0x7FFF)

SPEED_MODE_MANUAL = 255
ALARM_CODE_COUNT = 53
_FIRST_ALARM_INPUT = 19

COIL_RESET_FILTER_TIMER = 17
COIL_RESET_ALARMS = 18
REGISTER_TIMER_DURATION = 51
REGISTER_RTC = 61


class FilterState(IntEnum):
    """What the filter monitoring reports."""

    CLEAN = 0
    SUPPLY_DIRTY = 1
    EXTRACT_DIRTY = 2
    REPLACE = 3


class AlarmState(IntEnum):
    """Whether an alarm or a warning is active."""

    NONE = 0
    ALARM = 1
    WARNING = 2


class VentilationMode(IntEnum):
    """How the fans are regulated."""

    PERCENT = 0
    CONSTANT_FLOW = 1
    CONSTANT_PRESSURE = 2


class OperationMode(IntEnum):
    """What the unit does with the supply air temperature."""

    VENTILATION = 0
    HEATING = 1
    COOLING = 2
    AUTO = 3


class TemperatureSensor(IntEnum):
    """Which probe the room temperature is regulated by."""

    EXTRACT = 0
    EXTERNAL = 1
    SUPPLY = 2


class HeaterType(IntEnum):
    """The main heater fitted."""

    NONE = 0
    ELECTRIC = 1
    WATER = 2


class CoolerType(IntEnum):
    """The cooler fitted."""

    NONE = 0
    DISCRETE = 1
    ANALOG = 2


class BypassMode(IntEnum):
    """How the bypass or the rotor is driven."""

    CLOSED = 0
    OPEN = 1
    AUTO = 2


def _between(low: int, high: int) -> Callable[[int], int]:
    """Build a write validator accepting whole numbers from low to high."""

    def validate(value: int) -> int:
        number = int(value)
        if not low <= number <= high:
            raise ValueError(f"{number} is outside {low}..{high}")
        return number

    return validate


def _filter_interval(value: int) -> int:
    """Accept 0 (timer off) or 70 to 365 days."""
    number = int(value)
    if number != 0 and not 70 <= number <= 365:
        raise ValueError(f"{number} is neither 0 nor within 70..365")
    return number


def _speed_mode(value: int) -> int:
    """Accept a speed number or the manual-speed marker."""
    number = int(value)
    if number != SPEED_MODE_MANUAL and not 1 <= number <= 5:
        raise ValueError(f"{number} is neither 1..5 nor {SPEED_MODE_MANUAL}")
    return number


_PERCENT = _between(0, 100)


class Status(Component):
    """Live readings: input registers and discrete inputs."""

    register_space = "input"

    control_temperature = gauge(0, 0.1, nan=_TEMPERATURE_NAN, unit="°C")
    outdoor_temperature = gauge(1, 0.1, nan=_TEMPERATURE_NAN, unit="°C")
    supply_temperature = gauge(2, 0.1, nan=_TEMPERATURE_NAN, unit="°C")
    extract_temperature = gauge(3, 0.1, nan=_TEMPERATURE_NAN, unit="°C")
    exhaust_temperature = gauge(4, 0.1, nan=_TEMPERATURE_NAN, unit="°C")
    external_temperature = gauge(5, 0.1, nan=_TEMPERATURE_NAN, unit="°C")
    water_temperature = gauge(8, 0.1, nan=_TEMPERATURE_NAN, unit="°C")
    rtc_battery_voltage = integer(9, signed=False, unit="mV")
    # The air-quality probes read 0 when they are not fitted.
    humidity = integer(10, signed=False, nan=0, unit="%")
    external_humidity = integer(11, signed=False, nan=0, unit="%")
    co2 = integer(12, signed=False, nan=0, unit="ppm")
    external_co2 = integer(13, signed=False, nan=0, unit="ppm")
    pm25 = integer(14, signed=False, nan=0, unit="µg/m³")
    external_pm25 = integer(15, signed=False, nan=0, unit="µg/m³")
    voc = integer(16, signed=False, nan=0, unit="%")
    external_voc = integer(17, signed=False, nan=0, unit="%")
    analog_input = integer(18, signed=False, unit="%")
    supply_air_flow = integer(19, signed=False, unit="m³/h")
    extract_air_flow = integer(20, signed=False, unit="m³/h")
    supply_pressure = integer(21, signed=False, unit="Pa")
    extract_pressure = integer(22, signed=False, unit="Pa")
    supply_fan_rpm = integer(23, signed=False, unit="rpm")
    extract_fan_rpm = integer(24, signed=False, unit="rpm")
    timer_minutes = bits(25, 8, 8)
    timer_seconds = bits(25, 0, 8)
    timer_hours = bits(26, 0, 8)
    filter_timer_hours = bits(27, 8, 8)
    filter_timer_minutes = bits(27, 0, 8)
    filter_timer_days = integer(28, signed=False, unit="d")
    operating_hours_part = bits(29, 8, 8)
    operating_minutes_part = bits(29, 0, 8)
    operating_days_part = integer(30, signed=False, unit="d")
    filter_state = enum(31, FilterState)
    schedule_speed = integer(32, signed=False)
    schedule_temperature = integer(33, signed=False, unit="°C")
    firmware_major = bits(34, 8, 8)
    firmware_minor = bits(34, 0, 8)
    firmware_day = bits(35, 8, 8)
    firmware_month = bits(35, 0, 8)
    firmware_year = integer(36, signed=False)
    device_type = integer(37, signed=False)
    alarm_state = enum(38, AlarmState)
    preheater_output = integer(43, signed=False, unit="%")
    main_heater_output = integer(44, signed=False, unit="%")
    bypass_output = integer(45, signed=False, unit="%")
    cooler_output = integer(46, signed=False, unit="%")
    supply_setpoint = gauge(48, 0.1, unit="°C")
    bypass_position = integer(51, signed=False, unit="%")
    supply_fan_speed = integer(52, signed=False, unit="%")
    extract_fan_speed = integer(53, signed=False, unit="%")

    boost_switch = discrete_input(0)
    fireplace_switch = discrete_input(1)
    fire_alarm_input = discrete_input(2)
    humidity_exceeded = discrete_input(3)
    co2_exceeded = discrete_input(4)
    pm25_exceeded = discrete_input(5)
    voc_exceeded = discrete_input(6)
    heater_active = discrete_input(7)
    cooler_active = discrete_input(8)
    heater_purge = discrete_input(9)
    preheater_thermostat = discrete_input(10)
    main_heater_thermostat = discrete_input(11)
    supply_filter_pressure_switch = discrete_input(12)
    extract_filter_pressure_switch = discrete_input(13)
    water_pressure_switch = discrete_input(14)
    water_flow_switch = discrete_input(15)
    supply_fan_pressure_switch = discrete_input(16)
    extract_fan_pressure_switch = discrete_input(17)
    water_preheating = discrete_input(18)
    # One input per alarm code, 0 to 52.
    for _code in range(ALARM_CODE_COUNT):
        locals()[f"alarm_code_{_code}"] = discrete_input(_FIRST_ALARM_INPUT + _code)
    del _code

    @property
    def active_alarm_codes(self) -> list[int]:
        """The alarm and warning codes raised right now."""
        return [
            code
            for code in range(ALARM_CODE_COUNT)
            if getattr(self, f"alarm_code_{code}")
        ]

    @property
    def active_alarms(self) -> list[AlarmCode]:
        """What is raised right now, the most serious first."""
        return by_seriousness(self.active_alarm_codes)

    @property
    def operating_hours(self) -> float | None:
        """Total running time of the unit, in hours."""
        if self.operating_days_part is None:
            return None
        return round(
            self.operating_days_part * 24
            + self.operating_hours_part
            + self.operating_minutes_part / 60,
            2,
        )

    @property
    def timer_remaining_minutes(self) -> float | None:
        """Time left on the main timer, in minutes."""
        if self.timer_hours is None:
            return None
        return round(
            self.timer_hours * 60 + self.timer_minutes + self.timer_seconds / 60, 1
        )

    @property
    def firmware_version(self) -> str | None:
        """The controller firmware version."""
        if self.firmware_major is None:
            return None
        return f"{self.firmware_major}.{self.firmware_minor}"

    @property
    def firmware_date(self) -> str | None:
        """The controller firmware build date, ISO formatted."""
        if self.firmware_year is None:
            return None
        return f"{self.firmware_year:04d}-{self.firmware_month:02d}-{self.firmware_day:02d}"


class Settings(Component):
    """What can be set: holding registers and coils."""

    register_space = "holding"

    ventilation_mode = enum(0, VentilationMode)
    max_speed_number = integer(1, signed=False)
    speed_mode = integer(2, signed=False, writable=_speed_mode)
    min_fan_speed = integer(3, signed=False, unit="%")
    max_fan_speed = integer(4, signed=False, unit="%")
    supply_speed_1 = integer(7, signed=False, writable=_PERCENT, unit="%")
    extract_speed_1 = integer(8, signed=False, writable=_PERCENT, unit="%")
    supply_speed_2 = integer(9, signed=False, writable=_PERCENT, unit="%")
    extract_speed_2 = integer(10, signed=False, writable=_PERCENT, unit="%")
    supply_speed_3 = integer(11, signed=False, writable=_PERCENT, unit="%")
    extract_speed_3 = integer(12, signed=False, writable=_PERCENT, unit="%")
    supply_speed_4 = integer(13, signed=False, writable=_PERCENT, unit="%")
    extract_speed_4 = integer(14, signed=False, writable=_PERCENT, unit="%")
    supply_speed_5 = integer(15, signed=False, writable=_PERCENT, unit="%")
    extract_speed_5 = integer(16, signed=False, writable=_PERCENT, unit="%")
    manual_speed = integer(17, signed=False, writable=_PERCENT, unit="%")
    boost_supply_speed = integer(19, signed=False, writable=_PERCENT, unit="%")
    boost_extract_speed = integer(20, signed=False, writable=_PERCENT, unit="%")
    fireplace_supply_speed = integer(21, signed=False, writable=_PERCENT, unit="%")
    fireplace_extract_speed = integer(22, signed=False, writable=_PERCENT, unit="%")
    operation_mode = enum(43, OperationMode, writable=_between(0, 3))
    target_temperature = integer(44, signed=False, writable=_between(15, 30), unit="°C")
    timer_speed = integer(49, signed=False, writable=_between(0, 5))
    timer_duration_hours = bits(REGISTER_TIMER_DURATION, 8, 8)
    timer_duration_minutes = bits(REGISTER_TIMER_DURATION, 0, 8)
    temperature_sensor = enum(53, TemperatureSensor)
    main_heater_type = enum(54, HeaterType)
    cooler_type = enum(55, CoolerType)
    defrost_mode = integer(56, signed=False)
    bypass_type = integer(57, signed=False)
    filter_interval = integer(58, signed=False, writable=_filter_interval, unit="d")
    boost_off_delay = integer(59, signed=False, writable=_between(0, 60), unit="min")
    boost_on_delay = integer(60, signed=False, writable=_between(0, 15), unit="min")
    clock_minute_second = raw_register(61)
    clock_hour = raw_register(62)
    clock_day_weekday = raw_register(63)
    clock_month_year = raw_register(64)
    bypass_mode = enum(74, BypassMode, writable=_between(0, 2))

    power = coil(0, writable=True)
    timer = coil(1, writable=True)
    week_schedule = coil(2, writable=True)
    boost_active = coil(3)
    fireplace_active = coil(4)

    @property
    def clock(self) -> datetime | None:
        """The unit's own date and time: local, and with no time zone.

        ``None`` before the first reading, and while the registers hold no
        real date. The weekday register is left out: the date implies it.
        """
        words = (
            self.clock_minute_second,
            self.clock_hour,
            self.clock_day_weekday,
            self.clock_month_year,
        )
        if None in words:
            return None
        minute_second, hour, day_weekday, month_year = words
        try:
            return datetime(
                2000 + (month_year & 0xFF),
                month_year >> 8,
                day_weekday >> 8,
                hour & 0xFF,
                minute_second >> 8,
                minute_second & 0xFF,
            )
        except ValueError:
            return None

    @property
    def timer_duration(self) -> int | None:
        """The main timer's set duration, in minutes."""
        if self.timer_duration_hours is None:
            return None
        return self.timer_duration_hours * 60 + self.timer_duration_minutes
