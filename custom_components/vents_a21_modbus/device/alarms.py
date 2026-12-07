"""Alarm and warning codes of the A21 automation.

Which code means what, and whether it is an alarm or a warning, follows the
vendor's user manual "A21 Wireless control system" (V55-8EN-05), section
"Alarm and warning codes". The wording is our own.

The Modbus table has an input for each of the codes 0 to 52. The manual
describes 0 to 45; the rest are reported as unknown.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum


class AlarmSeverity(StrEnum):
    """How serious a raised code is."""

    # The unit stops and stays off until the alarms are reset by hand.
    ALARM = "alarm"
    # The unit keeps running; the code clears once its cause is gone.
    WARNING = "warning"


@dataclass(frozen=True, slots=True)
class AlarmCode:
    """What one code stands for."""

    code: int
    # None for a code the manual does not describe.
    severity: AlarmSeverity | None
    # Stable name, for translations and automations.
    key: str
    description: str


_A = AlarmSeverity.ALARM
_W = AlarmSeverity.WARNING

_DESCRIBED: tuple[tuple[AlarmSeverity, str, str], ...] = (
    (_A, "supply_fan_fault", "Supply fan fault"),
    (_A, "extract_fan_fault", "Extract fan fault"),
    (_A, "outdoor_sensor_missing", "Outdoor air temperature sensor missing"),
    (_A, "outdoor_sensor_short", "Outdoor air temperature sensor shorted"),
    (_A, "supply_sensor_missing", "Supply air temperature sensor missing"),
    (_A, "supply_sensor_short", "Supply air temperature sensor shorted"),
    (_A, "extract_sensor_missing", "Extract air temperature sensor missing"),
    (_A, "extract_sensor_short", "Extract air temperature sensor shorted"),
    (_A, "exhaust_sensor_missing", "Exhaust air temperature sensor missing"),
    (_A, "exhaust_sensor_short", "Exhaust air temperature sensor shorted"),
    (_A, "preheater_thermostat", "Preheater safety thermostat tripped"),
    (_A, "main_heater_thermostat", "Main heater safety thermostat tripped"),
    (
        _A,
        "preheater_freeze_protection_failed",
        "The preheater cannot keep the heat exchanger from freezing",
    ),
    (_W, "humidity_sensor_missing", "Humidity sensor missing"),
    (_W, "co2_sensor_missing", "CO2 sensor missing"),
    (_W, "pm25_sensor_missing", "PM2.5 sensor missing"),
    (_W, "voc_sensor_missing", "VOC sensor missing"),
    (_W, "external_humidity_sensor_missing", "External humidity sensor silent"),
    (_W, "external_co2_sensor_missing", "External CO2 sensor silent"),
    (_W, "external_pm25_sensor_missing", "External PM2.5 sensor silent"),
    (_W, "external_voc_sensor_missing", "External VOC sensor silent"),
    (
        _W,
        "room_sensor_missing",
        "No room temperature from the control panel; the supply air sensor is used",
    ),
    (_W, "freezing_danger", "The heat exchanger may freeze"),
    (_W, "battery_low", "Clock battery low; the week schedule may misbehave"),
    (_W, "supply_filter_dirty", "Supply air filter clogged"),
    (_A, "fire_alarm", "Fire alarm input triggered"),
    (_A, "supply_temperature_low", "Supply air too cold"),
    (_A, "water_sensor_missing", "Return water temperature sensor missing"),
    (_A, "water_sensor_short", "Return water temperature sensor shorted"),
    (_W, "extract_filter_dirty", "Extract air filter clogged"),
    (_A, "water_pressure_missing", "No water pressure"),
    (_A, "water_flow_missing", "No water flow"),
    (_A, "water_temperature_low", "Return water too cold"),
    (
        _A,
        "fan_freeze_protection_failed",
        "The supply fan cannot keep the heat exchanger from freezing",
    ),
    (
        _A,
        "bypass_freeze_protection_failed",
        "The bypass cannot keep the heat exchanger from freezing",
    ),
    (_W, "freeze_protection_disabled", "Freeze protection is switched off"),
    (_W, "main_heater_manual", "Main heater in manual mode"),
    (_W, "cooler_manual", "Cooler in manual mode"),
    (_W, "bypass_manual", "Bypass in manual mode"),
    (_W, "rotor_manual", "Rotary heat exchanger in manual mode"),
    (_W, "filter_timer_elapsed", "Filter timer ran out; replace the filters"),
    (_W, "rotor_fault", "Rotary heat exchanger not working properly"),
    (_W, "preheater_manual", "Preheater in manual mode"),
    (
        _A,
        "water_preheat_timeout",
        "Return water did not warm up in time before the start",
    ),
    (
        _W,
        "freeze_protection_by_fan",
        "Freeze protection moved from the bypass to the supply fan",
    ),
    (_W, "fireplace_mode_locked", "Fireplace mode is blocked by the freeze protection"),
)

ALARM_CODES: dict[int, AlarmCode] = {
    code: AlarmCode(code, severity, key, description)
    for code, (severity, key, description) in enumerate(_DESCRIBED)
}


def describe_alarm(code: int) -> AlarmCode:
    """Return what a code stands for, also when the manual does not list it."""
    if (known := ALARM_CODES.get(code)) is not None:
        return known
    return AlarmCode(code, None, "unknown", f"Unknown code {code}")


_RANK = {AlarmSeverity.ALARM: 0, AlarmSeverity.WARNING: 1, None: 2}


def by_seriousness(codes: Iterable[int]) -> list[AlarmCode]:
    """Describe the codes: alarms first, then warnings, then unknown ones."""
    return sorted(
        (describe_alarm(code) for code in codes),
        key=lambda alarm: (_RANK[alarm.severity], alarm.code),
    )


def worst_severity(codes: Iterable[int]) -> AlarmSeverity | None:
    """Return the most serious severity among the codes, if any is known."""
    severities = {describe_alarm(code).severity for code in codes}
    if AlarmSeverity.ALARM in severities:
        return AlarmSeverity.ALARM
    if AlarmSeverity.WARNING in severities:
        return AlarmSeverity.WARNING
    return None
