"""Tests for the device library, against a dump of a real unit."""

from datetime import datetime

from modbus_connection.mock import MockModbusUnit
import pytest

from custom_components.vents_a21_modbus.device import (
    AlarmState,
    BypassMode,
    FilterState,
    HeaterType,
    OperationMode,
    UnsupportedDeviceError,
    VentilationMode,
    VentsA21,
)


async def test_decodes_readings(unit: MockModbusUnit) -> None:
    """The readings decode to what the unit showed."""
    device = VentsA21(unit)
    report = await device.async_update()

    assert report.complete
    status = device.status
    assert status.control_temperature == 22.0
    assert status.outdoor_temperature == -3.0
    assert status.supply_temperature == 22.0
    assert status.extract_temperature == 15.2
    assert status.exhaust_temperature == 0.1
    assert status.external_temperature is None
    assert status.water_temperature is None
    assert status.humidity is None
    assert status.co2 is None
    assert status.supply_fan_rpm == 960
    assert status.supply_fan_speed == 40
    assert status.main_heater_output == 72
    assert status.rtc_battery_voltage == 3255
    assert status.filter_state is FilterState.REPLACE
    assert status.filter_timer_days == 0
    assert status.alarm_state is AlarmState.WARNING
    assert status.active_alarm_codes == [40]
    assert status.heater_active is True
    assert status.cooler_active is False
    assert status.firmware_version == "0.43"
    assert status.firmware_date == "2024-06-28"
    assert status.operating_hours == pytest.approx(164 * 24 + 17 + 25 / 60, abs=0.01)
    assert status.timer_remaining_minutes == 0


async def test_decodes_readings_without_alarms(fresh_unit: MockModbusUnit) -> None:
    """A unit with a new filter and nothing raised reads as such."""
    device = VentsA21(fresh_unit)
    report = await device.async_update()

    assert report.complete
    status = device.status
    assert status.outdoor_temperature == 1.5
    assert status.exhaust_temperature == 2.6
    assert status.main_heater_output == 62
    assert status.filter_state is FilterState.CLEAN
    assert (status.filter_timer_days, status.filter_timer_hours) == (89, 20)
    assert status.alarm_state is AlarmState.NONE
    assert status.active_alarm_codes == []
    # The counter starts over after a factory reset: it was 164 days before.
    assert status.operating_hours == pytest.approx(3 + 50 / 60, abs=0.01)


async def test_decodes_settings(unit: MockModbusUnit) -> None:
    """The settings decode to what the unit showed."""
    device = VentsA21(unit)
    await device.async_update()

    settings = device.settings
    assert settings.power is True
    assert settings.timer is False
    assert settings.week_schedule is False
    assert settings.ventilation_mode is VentilationMode.PERCENT
    assert settings.max_speed_number == 3
    assert settings.speed_mode == 1
    assert (settings.min_fan_speed, settings.max_fan_speed) == (20, 100)
    assert (settings.supply_speed_1, settings.supply_speed_2) == (40, 70)
    assert settings.supply_speed_3 == 90
    assert settings.manual_speed == 50
    assert settings.operation_mode is OperationMode.HEATING
    assert settings.target_temperature == 22
    assert settings.timer_duration == 30
    assert settings.main_heater_type is HeaterType.ELECTRIC
    assert settings.filter_interval == 90
    assert settings.bypass_mode is BypassMode.AUTO


async def test_poll_takes_five_requests(unit: MockModbusUnit) -> None:
    """One poll is one request per block, as the unit serves one client."""
    await VentsA21(unit).async_update()

    assert sorted(
        (event.register_type, event.address, event.count) for event in unit.read_events
    ) == [
        ("coil", 0, 5),
        ("discrete", 0, 72),
        ("holding", 0, 23),
        ("holding", 43, 32),
        ("input", 0, 54),
    ]


async def test_validate_rejects_other_controllers(unit: MockModbusUnit) -> None:
    """A device that is not an A21 is refused."""
    unit.input[37] = 2

    with pytest.raises(UnsupportedDeviceError):
        await VentsA21(unit).async_validate()


async def test_manual_speed_is_clamped(unit: MockModbusUnit, writes: list) -> None:
    """A free speed stays within the unit's limits and selects manual mode."""
    device = VentsA21(unit)
    await device.async_update()

    await device.async_set_manual_speed(5)

    assert writes == [("holding", 17, [20]), ("holding", 2, [255])]


async def test_commands(unit: MockModbusUnit, writes: list) -> None:
    """Each command writes the register or coil the table names."""
    device = VentsA21(unit)

    await device.async_set_power(False)
    await device.async_set_speed_number(3)
    await device.settings.write("operation_mode", OperationMode.AUTO)
    await device.settings.write("target_temperature", 24)
    await device.async_set_timer_duration(95)
    await device.async_reset_filter_timer()
    await device.async_reset_alarms()
    await device.async_set_clock(datetime(2026, 12, 1, 16, 45, 47))

    assert writes == [
        ("coil", 0, [False]),
        ("holding", 2, [3]),
        ("holding", 43, [3]),
        ("holding", 44, [24]),
        ("holding", 51, [1 << 8 | 35]),
        ("coil", 17, [True]),
        ("coil", 18, [True]),
        # The same words the unit's own clock held at that moment.
        ("holding", 61, [11567, 16, 258, 3098]),
    ]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("target_temperature", 31),
        ("speed_mode", 6),
        ("filter_interval", 30),
        ("manual_speed", 101),
    ],
)
async def test_out_of_range_writes_are_refused(
    unit: MockModbusUnit, writes: list, field: str, value: int
) -> None:
    """A value the table does not allow never reaches the unit."""
    with pytest.raises(ValueError):
        await VentsA21(unit).settings.write(field, value)

    assert writes == []


async def test_read_only_fields_cannot_be_written(unit: MockModbusUnit) -> None:
    """Fields the table marks read-only are refused."""
    with pytest.raises(AttributeError):
        await VentsA21(unit).settings.write("max_speed_number", 5)


async def test_reads_the_clock(
    unit: MockModbusUnit, fresh_unit: MockModbusUnit
) -> None:
    """The four clock registers make one date and time."""
    old_board = VentsA21(unit)
    new_board = VentsA21(fresh_unit)
    assert old_board.settings.clock is None

    await old_board.async_update()
    await new_board.async_update()

    assert old_board.settings.clock == datetime(2026, 12, 1, 16, 45, 47)
    assert new_board.settings.clock == datetime(2026, 12, 7, 17, 42, 7)


async def test_impossible_clock_reads_as_none(unit: MockModbusUnit) -> None:
    """A clock holding no real date, as one that was never set, tells nothing."""
    unit.holding[63] = 0  # day 0
    device = VentsA21(unit)
    await device.async_update()

    assert device.settings.clock is None
