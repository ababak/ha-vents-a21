"""Config flow for the Vents A21 integration."""

from __future__ import annotations

import logging
from typing import Any

from modbus_connection import ModbusError, ModbusTcpParams
import probatio

from homeassistant.components.modbus import async_get_temporary_unit
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    TextSelector,
)

from .const import CONF_UNIT_ID, DEFAULT_NAME, DEFAULT_PORT, DEFAULT_UNIT_ID, DOMAIN
from .device import UnsupportedDeviceError, VentsA21

_LOGGER = logging.getLogger(__name__)


def _whole_number(low: int, high: int) -> Any:
    return probatio.All(
        NumberSelector(
            NumberSelectorConfig(mode=NumberSelectorMode.BOX, min=low, max=high)
        ),
        probatio.Coerce(int),
    )


STEP_USER_DATA_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_HOST): TextSelector(),
        probatio.Required(CONF_PORT, default=DEFAULT_PORT): _whole_number(1, 65535),
        probatio.Required(CONF_UNIT_ID, default=DEFAULT_UNIT_ID): _whole_number(1, 247),
    }
)


async def _async_probe(hass: HomeAssistant, data: dict[str, Any]) -> None:
    """Read the unit once and check that it is an A21, or raise."""
    params = ModbusTcpParams(host=data[CONF_HOST], port=data[CONF_PORT])
    async with async_get_temporary_unit(hass, params, data[CONF_UNIT_ID]) as unit:
        await VentsA21(unit).async_validate()


class VentsA21ConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a Vents A21 config flow."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask where the unit is reached and check that it answers."""
        errors: dict[str, str] = {}
        if user_input is not None:
            user_input[CONF_HOST] = user_input[CONF_HOST].strip()
            self._async_abort_entries_match(
                {key: user_input[key] for key in (CONF_HOST, CONF_PORT, CONF_UNIT_ID)}
            )
            try:
                await _async_probe(self.hass, user_input)
            except UnsupportedDeviceError:
                errors["base"] = "unsupported_device"
            except (ModbusError, HomeAssistantError) as err:
                _LOGGER.debug("Probe of %s failed: %r", user_input[CONF_HOST], err)
                errors["base"] = "cannot_connect"
            else:
                return self.async_create_entry(title=DEFAULT_NAME, data=user_input)

        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                STEP_USER_DATA_SCHEMA, user_input
            ),
            errors=errors,
        )
