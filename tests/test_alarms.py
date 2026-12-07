"""Tests for the alarm and warning codes."""

from modbus_connection.mock import MockModbusUnit

from custom_components.vents_a21_modbus.device import AlarmState, VentsA21
from custom_components.vents_a21_modbus.device.alarms import (
    ALARM_CODES,
    AlarmSeverity,
    describe_alarm,
    worst_severity,
)
from custom_components.vents_a21_modbus.device.registers import ALARM_CODE_COUNT

# The codes the manual marks "Alarm!"; every other described code is a warning.
ALARMS = {*range(13), 25, 26, 27, 28, 30, 31, 32, 33, 34, 43}


def test_every_described_code_has_its_severity() -> None:
    """Codes 0 to 45 are described, each as the manual marks it."""
    assert sorted(ALARM_CODES) == list(range(46))
    assert {
        code
        for code, alarm in ALARM_CODES.items()
        if alarm.severity is AlarmSeverity.ALARM
    } == ALARMS
    assert all(alarm.code == code for code, alarm in ALARM_CODES.items())


def test_keys_are_unique() -> None:
    """A key names one code, so it can serve as a translation key."""
    keys = [alarm.key for alarm in ALARM_CODES.values()]
    assert len(set(keys)) == len(keys)
    assert "unknown" not in keys


def test_undescribed_codes_are_unknown() -> None:
    """The table has inputs for more codes than the manual describes."""
    for code in range(len(ALARM_CODES), ALARM_CODE_COUNT):
        alarm = describe_alarm(code)
        assert (alarm.code, alarm.severity, alarm.key) == (code, None, "unknown")


def test_worst_severity() -> None:
    """An alarm outranks a warning; unknown codes do not count."""
    assert worst_severity([]) is None
    assert worst_severity([52]) is None
    assert worst_severity([40, 52]) is AlarmSeverity.WARNING
    assert worst_severity([40, 0]) is AlarmSeverity.ALARM


async def test_severity_agrees_with_the_unit(unit: MockModbusUnit) -> None:
    """The real unit called its raised code 40 a warning, and so do we."""
    device = VentsA21(unit)
    await device.async_update()

    assert device.status.active_alarm_codes == [40]
    assert describe_alarm(40).key == "filter_timer_elapsed"
    assert device.status.alarm_state is AlarmState.WARNING
    assert worst_severity(device.status.active_alarm_codes) is AlarmSeverity.WARNING
