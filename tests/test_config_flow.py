"""Tests for the config flow."""

from modbus_connection import ModbusTimeoutError
from modbus_connection.mock import MockModbusUnit
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.vents_a21_modbus.const import DOMAIN
from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

USER_INPUT = {"host": "192.0.2.40", "port": 502, "unit_id": 1}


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
