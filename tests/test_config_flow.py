"""Tests for the config flow."""

from unittest.mock import MagicMock

from modbus_connection import ModbusTimeoutError
from modbus_connection.mock import MockModbusUnit
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.vents_a21_modbus.const import DOMAIN
from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

USER_INPUT = {"host": "192.0.2.40", "port": 502, "unit_id": 1}
MOVED = {"host": "192.0.2.41", "port": 502, "unit_id": 1}
# From the range reserved for documentation (RFC 7042), not a real unit's.
MAC = "00:00:5E:00:53:01"
UNIQUE_ID = "00:00:5e:00:53:01-1"


async def test_user_flow(hass: HomeAssistant, shared_unit: MockModbusUnit) -> None:
    """A unit that answers as an A21 is added."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], USER_INPUT
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Vents A21"
    assert result["data"] == USER_INPUT
    # Out of sight of the neighbour table: added all the same, unidentified.
    assert result["result"].unique_id is None
    # A new entry has nothing from earlier versions to be brought up to date.
    assert result["result"].minor_version == 2


async def test_user_flow_identifies_the_unit(
    hass: HomeAssistant, shared_unit: MockModbusUnit, mac_lookup: MagicMock
) -> None:
    """A unit on the local network is remembered by its MAC address."""
    mac_lookup.return_value = MAC
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}, data=USER_INPUT
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["result"].unique_id == UNIQUE_ID
    mac_lookup.assert_called_with(ip="192.0.2.40")


async def test_known_unit_at_a_new_address(
    hass: HomeAssistant, shared_unit: MockModbusUnit, mac_lookup: MagicMock
) -> None:
    """Adding a unit that moved updates its entry instead of doubling it."""
    entry = MockConfigEntry(domain=DOMAIN, data=USER_INPUT, unique_id=UNIQUE_ID)
    entry.add_to_hass(hass)
    mac_lookup.return_value = MAC

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}, data=MOVED
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert entry.data == MOVED
    assert len(hass.config_entries.async_entries(DOMAIN)) == 1


async def test_reconfigure(
    hass: HomeAssistant,
    shared_unit: MockModbusUnit,
    config_entry: MockConfigEntry,
    mac_lookup: MagicMock,
) -> None:
    """An entry is pointed at a new address, and learns the unit's MAC."""
    config_entry.add_to_hass(hass)
    mac_lookup.return_value = MAC

    result = await config_entry.start_reconfigure_flow(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reconfigure"

    result = await hass.config_entries.flow.async_configure(result["flow_id"], MOVED)
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert config_entry.data == MOVED
    assert config_entry.unique_id == UNIQUE_ID


async def test_reconfigure_after_board_replacement(
    hass: HomeAssistant, shared_unit: MockModbusUnit, mac_lookup: MagicMock
) -> None:
    """A new control board brings a new MAC address; the entry follows it."""
    entry = MockConfigEntry(domain=DOMAIN, data=USER_INPUT, unique_id=UNIQUE_ID)
    entry.add_to_hass(hass)
    mac_lookup.return_value = "00:00:5E:00:53:02"

    result = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], MOVED)
    await hass.async_block_till_done()

    assert result["reason"] == "reconfigure_successful"
    assert entry.unique_id == "00:00:5e:00:53:02-1"


async def test_reconfigure_keeps_identity_when_out_of_sight(
    hass: HomeAssistant, shared_unit: MockModbusUnit
) -> None:
    """Without a MAC address to see, the remembered identity stays."""
    entry = MockConfigEntry(domain=DOMAIN, data=USER_INPUT, unique_id=UNIQUE_ID)
    entry.add_to_hass(hass)

    result = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], MOVED)
    await hass.async_block_till_done()

    assert result["reason"] == "reconfigure_successful"
    assert (entry.data, entry.unique_id) == (MOVED, UNIQUE_ID)


async def test_reconfigure_onto_another_unit_is_refused(
    hass: HomeAssistant,
    shared_unit: MockModbusUnit,
    config_entry: MockConfigEntry,
    mac_lookup: MagicMock,
) -> None:
    """An entry cannot take over a unit that another entry already has."""
    config_entry.add_to_hass(hass)
    other = MockConfigEntry(domain=DOMAIN, data=MOVED, unique_id=UNIQUE_ID)
    other.add_to_hass(hass)
    mac_lookup.return_value = MAC

    result = await config_entry.start_reconfigure_flow(hass)
    # A different port, so the address itself is not the one already taken.
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**MOVED, "port": 1502}
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert config_entry.data == USER_INPUT


async def test_reconfigure_cannot_connect(
    hass: HomeAssistant, shared_unit: MockModbusUnit, config_entry: MockConfigEntry
) -> None:
    """A silent unit keeps the form open and the entry as it was."""
    config_entry.add_to_hass(hass)
    shared_unit.fail_requests(ModbusTimeoutError("no answer"))

    result = await config_entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], MOVED)

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}
    assert config_entry.data == USER_INPUT


async def test_cannot_connect_then_recover(
    hass: HomeAssistant, shared_unit: MockModbusUnit
) -> None:
    """A silent unit shows an error, and the form can be sent again."""
    shared_unit.fail_requests(ModbusTimeoutError("no answer"))
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}, data=USER_INPUT
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}

    shared_unit.fail_requests(None)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], USER_INPUT
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_unsupported_device(
    hass: HomeAssistant, shared_unit: MockModbusUnit
) -> None:
    """Another controller is refused."""
    shared_unit.input[37] = 7
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}, data=USER_INPUT
    )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "unsupported_device"}


async def test_already_configured(
    hass: HomeAssistant, shared_unit: MockModbusUnit, config_entry: MockConfigEntry
) -> None:
    """The same unit is not added twice."""
    config_entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}, data=USER_INPUT
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_options(hass: HomeAssistant, shared_unit: MockModbusUnit) -> None:
    """Keeping the unit's clock is offered, and is off until asked for."""
    entry = MockConfigEntry(domain=DOMAIN, data=USER_INPUT)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.options == {}

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "init"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"sync_clock": True}
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {"sync_clock": True}
