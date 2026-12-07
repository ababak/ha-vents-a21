"""Tests for the integration as Home Assistant sees it."""

from datetime import datetime, timedelta
from unittest.mock import MagicMock

from freezegun.api import FrozenDateTimeFactory
from modbus_connection import ModbusTimeoutError
from modbus_connection.mock import MockModbusUnit
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.vents_a21_modbus.const import CONF_SYNC_CLOCK, DOMAIN
from custom_components.vents_a21_modbus.diagnostics import (
    async_get_config_entry_diagnostics,
)
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

# What the clock of the unit in the dump shows.
UNIT_CLOCK = datetime(2026, 12, 1, 16, 45, 47)
CLOCK_DRIFT = "sensor.vents_a21_clock_drift"
CLOCK_BUTTON = "button.vents_a21_synchronize_clock"


def _local(moment: datetime) -> datetime:
    """A wall-clock time in the place Home Assistant is set to."""
    return moment.replace(tzinfo=dt_util.get_default_time_zone())


async def _poll(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """Read the unit once more, as the next scheduled update would."""
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()


@pytest.fixture
async def loaded(
    hass: HomeAssistant, shared_unit: MockModbusUnit, config_entry: MockConfigEntry
) -> MockConfigEntry:
    """The integration, set up against the mock unit."""
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    return config_entry


@pytest.fixture
async def keeping_clock(
    hass: HomeAssistant, loaded: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> MockConfigEntry:
    """The integration, asked to keep the unit's clock, which is right just now."""
    freezer.move_to(_local(UNIT_CLOCK))
    await _poll(hass, loaded)
    hass.config_entries.async_update_entry(loaded, options={CONF_SYNC_CLOCK: True})
    return loaded


def _clock_warnings(caplog: pytest.LogCaptureFixture) -> list[str]:
    """What the integration has said about setting the clock."""
    return [
        record.getMessage()
        for record in caplog.records
        if record.levelname == "WARNING"
        and record.name == "custom_components.vents_a21_modbus.coordinator"
    ]


async def test_states(hass: HomeAssistant, loaded: MockConfigEntry) -> None:
    """The entities show what the unit reported."""
    assert loaded.state is ConfigEntryState.LOADED

    fan = hass.states.get("fan.vents_a21")
    assert fan.state == "on"
    assert fan.attributes["preset_mode"] == "speed_1"
    assert fan.attributes["preset_modes"] == ["speed_1", "speed_2", "speed_3"]
    assert fan.attributes["percentage"] == 40

    climate = hass.states.get("climate.vents_a21_air_temperature")
    assert climate.state == "heat"
    assert climate.attributes["hvac_action"] == "heating"
    assert climate.attributes["temperature"] == 22
    assert climate.attributes["current_temperature"] == 22.0
    assert climate.attributes["hvac_modes"] == ["off", "fan_only", "heat", "auto"]

    assert hass.states.get("sensor.vents_a21_outdoor_air_temperature").state == "-3.0"
    assert hass.states.get("sensor.vents_a21_extract_air_temperature").state == "15.2"
    assert hass.states.get("sensor.vents_a21_heater_output").state == "72"
    assert hass.states.get("sensor.vents_a21_filter_state").state == "replace"
    assert hass.states.get("sensor.vents_a21_alarm_state").state == "warning"
    assert hass.states.get("sensor.vents_a21_alarm_codes").state == "40"
    assert hass.states.get("binary_sensor.vents_a21_warning").state == "on"
    assert hass.states.get("binary_sensor.vents_a21_alarm").state == "off"
    assert hass.states.get("binary_sensor.vents_a21_filter").state == "on"
    assert hass.states.get("binary_sensor.vents_a21_heater").state == "on"
    assert hass.states.get("switch.vents_a21_timer").state == "off"
    assert hass.states.get("select.vents_a21_bypass_mode").state == "auto"
    mode = hass.states.get("select.vents_a21_control_mode")
    assert mode.state == "heating"
    assert mode.attributes["options"] == ["ventilation", "heating", "cooling", "auto"]
    assert hass.states.get("number.vents_a21_timer_duration").state == "30"


async def test_alarm_message_and_efficiency(
    hass: HomeAssistant, loaded: MockConfigEntry
) -> None:
    """The raised code is named, and the heat recovery is worked out."""
    message = hass.states.get("sensor.vents_a21_alarm_message")
    assert message.state == "filter_timer_elapsed"
    assert message.attributes["codes"] == [40]
    assert message.attributes["descriptions"] == [
        "Filter timer ran out; replace the filters"
    ]
    # (15.2 - 0.1) / (15.2 - -3.0): extract, exhaust and outdoor air.
    efficiency = hass.states.get("sensor.vents_a21_heat_recovery_efficiency")
    assert float(efficiency.state) == 83.0


async def test_no_efficiency_while_the_fans_stand(
    hass: HomeAssistant, shared_unit: MockModbusUnit, config_entry: MockConfigEntry
) -> None:
    """A unit in standby moves no air through the exchanger."""
    shared_unit.input[52] = 0
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    state = hass.states.get("sensor.vents_a21_heat_recovery_efficiency")
    assert state.state == "unknown"


async def test_clock_drift(
    hass: HomeAssistant, loaded: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    """A clock ahead of Home Assistant counts up, one behind counts down."""
    freezer.move_to(_local(UNIT_CLOCK - timedelta(minutes=42)))
    await _poll(hass, loaded)
    assert hass.states.get(CLOCK_DRIFT).state == "2520"

    freezer.move_to(_local(UNIT_CLOCK + timedelta(seconds=90)))
    await _poll(hass, loaded)
    assert hass.states.get(CLOCK_DRIFT).state == "-90"


async def test_clock_drift_holds_still_through_jitter(
    hass: HomeAssistant, loaded: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    """The unit counts whole seconds, so a reading wobbles; the state does not."""
    freezer.move_to(_local(UNIT_CLOCK - timedelta(minutes=42)))
    await _poll(hass, loaded)

    # The mock's clock stands still, so every tick here is drift lost.
    freezer.tick(2)
    await _poll(hass, loaded)
    assert hass.states.get(CLOCK_DRIFT).state == "2520"

    freezer.tick(1)
    await _poll(hass, loaded)
    assert hass.states.get(CLOCK_DRIFT).state == "2517"


async def test_clock_without_a_date_has_no_drift(
    hass: HomeAssistant, loaded: MockConfigEntry, shared_unit: MockModbusUnit
) -> None:
    """A clock that holds no real date cannot be compared."""
    shared_unit.holding[63] = 0
    await _poll(hass, loaded)

    assert hass.states.get(CLOCK_DRIFT).state == "unknown"


async def test_synchronizing_the_clock(
    hass: HomeAssistant,
    loaded: MockConfigEntry,
    writes: list,
    freezer: FrozenDateTimeFactory,
) -> None:
    """The button, there without being enabled first, sets the unit's clock."""
    freezer.move_to(_local(datetime(2026, 12, 7, 9, 30, 15)))
    await hass.services.async_call(
        "button",
        "press",
        {"entity_id": "button.vents_a21_synchronize_clock"},
        blocking=True,
    )

    # Monday 7 December 2026, 09:30:15, sent as one write.
    assert writes == [("holding", 61, [30 << 8 | 15, 9, 7 << 8 | 1, 12 << 8 | 26])]
    assert hass.states.get(CLOCK_DRIFT).state == "0"


# An hour after the dump's clock: Tuesday 1 December 2026, 17:45:47.
HOUR_LATER = [45 << 8 | 47, 17, 1 << 8 | 2, 12 << 8 | 26]


async def test_clock_is_left_alone_unless_asked(
    hass: HomeAssistant,
    loaded: MockConfigEntry,
    writes: list,
    freezer: FrozenDateTimeFactory,
) -> None:
    """A clock an hour behind is shown, and no more, until the option is set."""
    freezer.move_to(_local(UNIT_CLOCK + timedelta(hours=1)))
    await _poll(hass, loaded)

    assert writes == []
    assert hass.states.get(CLOCK_DRIFT).state == "-3600"


async def test_clock_is_kept(
    hass: HomeAssistant,
    keeping_clock: MockConfigEntry,
    writes: list,
    freezer: FrozenDateTimeFactory,
) -> None:
    """With the option set, a clock an hour behind is set in the same poll."""
    freezer.move_to(_local(UNIT_CLOCK + timedelta(hours=1)))
    await _poll(hass, keeping_clock)

    assert writes == [("holding", 61, HOUR_LATER)]
    assert hass.states.get(CLOCK_DRIFT).state == "0"


async def test_clock_a_minute_off_is_left(
    hass: HomeAssistant,
    keeping_clock: MockConfigEntry,
    writes: list,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Up to a minute of drift is not worth a write; more is.

    The drift judged is the one shown, which follows a reading only once it
    has left it by more than two seconds.
    """
    freezer.move_to(_local(UNIT_CLOCK + timedelta(seconds=60)))
    await _poll(hass, keeping_clock)
    assert writes == []

    freezer.tick(3)
    await _poll(hass, keeping_clock)
    assert len(writes) == 1


async def test_clock_without_a_date_is_set(
    hass: HomeAssistant,
    keeping_clock: MockConfigEntry,
    shared_unit: MockModbusUnit,
    writes: list,
) -> None:
    """A clock that holds no real date needs setting most of all."""
    shared_unit.holding[63] = 0
    await _poll(hass, keeping_clock)

    assert len(writes) == 1
    assert hass.states.get(CLOCK_DRIFT).state == "0"


async def test_clock_is_set_again_as_soon_as_it_is_off(
    hass: HomeAssistant,
    keeping_clock: MockConfigEntry,
    writes: list,
    freezer: FrozenDateTimeFactory,
) -> None:
    """A write that worked asks for no pause: the time here may still jump."""
    freezer.move_to(_local(UNIT_CLOCK + timedelta(hours=1)))
    await _poll(hass, keeping_clock)
    freezer.move_to(_local(UNIT_CLOCK + timedelta(hours=1, minutes=5)))
    await _poll(hass, keeping_clock)

    assert len(writes) == 2
    assert hass.states.get(CLOCK_DRIFT).state == "0"


async def test_refused_clock_is_not_tried_every_poll(
    hass: HomeAssistant,
    keeping_clock: MockConfigEntry,
    shared_unit: MockModbusUnit,
    writes: list,
    freezer: FrozenDateTimeFactory,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A unit that refuses the clock is asked again an hour later, not sooner."""
    shared_unit.fail_write(61, ModbusTimeoutError("no answer"))
    freezer.move_to(_local(UNIT_CLOCK + timedelta(hours=1)))
    await _poll(hass, keeping_clock)

    # The readings are as good as ever: nothing goes unavailable.
    assert hass.states.get(CLOCK_DRIFT).state == "-3600"
    assert hass.states.get("sensor.vents_a21_outdoor_air_temperature").state == "-3.0"
    assert len(_clock_warnings(caplog)) == 1

    shared_unit.fail_write(61, None)
    freezer.tick(timedelta(minutes=59))
    await _poll(hass, keeping_clock)
    assert writes == []
    assert len(_clock_warnings(caplog)) == 1

    freezer.tick(timedelta(minutes=2))
    await _poll(hass, keeping_clock)
    assert len(writes) == 1
    assert hass.states.get(CLOCK_DRIFT).state == "0"


async def test_clock_the_unit_does_not_take(
    hass: HomeAssistant,
    keeping_clock: MockConfigEntry,
    shared_unit: MockModbusUnit,
    writes: list,
    freezer: FrozenDateTimeFactory,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A write that changes nothing is not repeated poll after poll either."""
    held = {address: shared_unit.holding[address] for address in range(61, 65)}
    shared_unit.on_write(lambda event: shared_unit.holding.update(held))
    freezer.move_to(_local(UNIT_CLOCK + timedelta(hours=1)))
    await _poll(hass, keeping_clock)
    await _poll(hass, keeping_clock)

    assert len(writes) == 1
    assert len(_clock_warnings(caplog)) == 1
    assert hass.states.get(CLOCK_DRIFT).state == "-3600"


async def test_diagnostics_tell_the_clock(
    hass: HomeAssistant, loaded: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    """A diagnostics download shows the unit's clock next to its drift."""
    freezer.move_to(_local(UNIT_CLOCK - timedelta(minutes=42)))
    await _poll(hass, loaded)

    diagnostics = await async_get_config_entry_diagnostics(hass, loaded)

    assert diagnostics["firmware_version"] == "0.43"
    assert diagnostics["clock"] == "2026-12-01T16:45:47"
    assert diagnostics["clock_drift"] == 2520


async def test_old_entry_learns_the_unit(
    hass: HomeAssistant,
    shared_unit: MockModbusUnit,
    config_entry: MockConfigEntry,
    mac_lookup: MagicMock,
) -> None:
    """An entry made before units were told apart gets its unique ID."""
    mac_lookup.return_value = "00:00:5E:00:53:01"
    config_entry.add_to_hass(hass)
    assert config_entry.unique_id is None

    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    assert config_entry.unique_id == "00:00:5e:00:53:01-1"


async def test_absent_hardware_gets_no_entities(
    hass: HomeAssistant, loaded: MockConfigEntry
) -> None:
    """Probes the unit lacks, and speeds it does not have, are left out."""
    unique_ids = {
        entry.unique_id.removeprefix(f"{loaded.entry_id}_")
        for entry in er.async_entries_for_config_entry(
            er.async_get(hass), loaded.entry_id
        )
    }

    assert {"outdoor_temperature", "supply_speed_3", "ventilation"} <= unique_ids
    assert not unique_ids & {
        "humidity",
        "co2",
        "pm25",
        "voc",
        "external_temperature",
        "water_temperature",
        "supply_air_flow",
        "supply_pressure",
        "cooler_active",
        "supply_speed_4",
        "extract_speed_5",
    }


async def test_commands(
    hass: HomeAssistant, loaded: MockConfigEntry, writes: list
) -> None:
    """Services reach the unit as the writes the table names."""
    calls = [
        ("fan", "set_preset_mode", "fan.vents_a21", {"preset_mode": "speed_2"}),
        ("fan", "set_percentage", "fan.vents_a21", {"percentage": 65}),
        ("fan", "turn_off", "fan.vents_a21", {}),
        (
            "climate",
            "set_temperature",
            "climate.vents_a21_air_temperature",
            {"temperature": 24},
        ),
        (
            "climate",
            "set_hvac_mode",
            "climate.vents_a21_air_temperature",
            {"hvac_mode": "fan_only"},
        ),
        ("switch", "turn_on", "switch.vents_a21_timer", {}),
        ("select", "select_option", "select.vents_a21_bypass_mode", {"option": "open"}),
        ("number", "set_value", "number.vents_a21_timer_duration", {"value": 90}),
        ("button", "press", "button.vents_a21_reset_filter_timer", {}),
        ("button", "press", "button.vents_a21_reset_alarms", {}),
        (
            "select",
            "select_option",
            "select.vents_a21_control_mode",
            {"option": "auto"},
        ),
    ]
    for domain, service, entity_id, data in calls:
        await hass.services.async_call(
            domain, service, {"entity_id": entity_id, **data}, blocking=True
        )

    assert writes == [
        ("holding", 2, [2]),
        ("holding", 17, [65]),
        ("holding", 2, [255]),
        ("coil", 0, [True]),
        ("coil", 0, [False]),
        ("holding", 44, [24]),
        ("holding", 43, [0]),
        ("coil", 0, [True]),
        ("coil", 1, [True]),
        ("holding", 74, [1]),
        ("holding", 51, [1 << 8 | 30]),
        ("coil", 17, [True]),
        ("coil", 18, [True]),
        ("holding", 43, [3]),
    ]
    # The factory reset coil is never touched.
    assert ("coil", 19, [True]) not in writes
    assert hass.states.get("fan.vents_a21").state == "on"
    assert hass.states.get("climate.vents_a21_air_temperature").state == "auto"
    assert hass.states.get("select.vents_a21_control_mode").state == "auto"


async def test_refused_command_raises(
    hass: HomeAssistant, loaded: MockConfigEntry, shared_unit: MockModbusUnit
) -> None:
    """A write the unit does not take surfaces as an error to the user."""
    shared_unit.fail_write(0, ModbusTimeoutError("no answer"), register_type="coil")

    with pytest.raises(HomeAssistantError) as raised:
        await hass.services.async_call(
            "fan", "turn_off", {"entity_id": "fan.vents_a21"}, blocking=True
        )

    assert raised.value.translation_key == "command_failed"


async def test_forbidden_value_never_reaches_the_unit(
    hass: HomeAssistant, loaded: MockConfigEntry, writes: list
) -> None:
    """A value the number's range allows but the table forbids is refused.

    The filter interval is 0 (off) or 70 to 365 days: a range with a gap,
    which a number entity cannot express.
    """
    with pytest.raises(ServiceValidationError) as raised:
        await hass.services.async_call(
            "number",
            "set_value",
            {"entity_id": "number.vents_a21_filter_replacement_interval", "value": 30},
            blocking=True,
        )

    assert raised.value.translation_key == "invalid_value"
    assert writes == []


async def test_setup_retries_while_unit_is_silent(
    hass: HomeAssistant, shared_unit: MockModbusUnit, config_entry: MockConfigEntry
) -> None:
    """A unit that does not answer leaves the entry waiting, not failed."""
    shared_unit.fail_requests(ModbusTimeoutError("no answer"))
    config_entry.add_to_hass(hass)

    assert not await hass.config_entries.async_setup(config_entry.entry_id)
    assert config_entry.state is ConfigEntryState.SETUP_RETRY


async def test_unload(hass: HomeAssistant, loaded: MockConfigEntry) -> None:
    """The entry unloads cleanly."""
    assert await hass.config_entries.async_unload(loaded.entry_id)
    assert loaded.state is ConfigEntryState.NOT_LOADED


def _clock_button_from_1_0_0(
    hass: HomeAssistant, entry: MockConfigEntry, disabled_by: er.RegistryEntryDisabler
) -> er.EntityRegistry:
    """Register the clock button as version 1.0.0 left it: there, but disabled."""
    registry = er.async_get(hass)
    registry.async_get_or_create(
        "button",
        DOMAIN,
        f"{entry.entry_id}_sync_clock",
        config_entry=entry,
        disabled_by=disabled_by,
        suggested_object_id="vents_a21_synchronize_clock",
    )
    return registry


async def test_clock_button_disabled_by_1_0_0_is_enabled(
    hass: HomeAssistant, shared_unit: MockModbusUnit, config_entry: MockConfigEntry
) -> None:
    """A button that an earlier version registered disabled comes alive once."""
    config_entry.add_to_hass(hass)
    registry = _clock_button_from_1_0_0(
        hass, config_entry, er.RegistryEntryDisabler.INTEGRATION
    )

    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    assert registry.async_get(CLOCK_BUTTON).disabled_by is None
    assert hass.states.get(CLOCK_BUTTON) is not None
    assert config_entry.minor_version == 2

    # Home Assistant reloads an entry half a minute after one of its entities
    # was enabled; the entry comes through that with the button in place.
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=31))
    await hass.async_block_till_done()

    assert config_entry.state is ConfigEntryState.LOADED
    assert hass.states.get(CLOCK_BUTTON) is not None


async def test_clock_button_disabled_by_the_user_stays_so(
    hass: HomeAssistant, shared_unit: MockModbusUnit, config_entry: MockConfigEntry
) -> None:
    """What the user switched off is the user's to switch on."""
    config_entry.add_to_hass(hass)
    registry = _clock_button_from_1_0_0(
        hass, config_entry, er.RegistryEntryDisabler.USER
    )

    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    assert registry.async_get(CLOCK_BUTTON).disabled_by is er.RegistryEntryDisabler.USER
    assert hass.states.get(CLOCK_BUTTON) is None
    assert config_entry.minor_version == 2


async def test_entry_is_brought_up_to_date_only_once(
    hass: HomeAssistant, shared_unit: MockModbusUnit
) -> None:
    """An entry that is up to date already is left as it is found."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Vents A21",
        data={"host": "192.0.2.40", "port": 502, "unit_id": 1},
        minor_version=2,
    )
    entry.add_to_hass(hass)
    registry = _clock_button_from_1_0_0(
        hass, entry, er.RegistryEntryDisabler.INTEGRATION
    )

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert (
        registry.async_get(CLOCK_BUTTON).disabled_by
        is er.RegistryEntryDisabler.INTEGRATION
    )
