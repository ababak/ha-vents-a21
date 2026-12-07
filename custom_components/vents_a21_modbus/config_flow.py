"""Config flow for the Vents A21 integration."""

from __future__ import annotations

import logging
from typing import Any

from modbus_connection import ModbusError, ModbusTcpParams
import probatio

from homeassistant.components.modbus import async_get_temporary_unit
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.selector import (
    BooleanSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    TextSelector,
)

from .const import (
    CONF_SYNC_CLOCK,
    CONF_UNIT_ID,
    DEFAULT_NAME,
    DEFAULT_PORT,
    DEFAULT_UNIT_ID,
    DOMAIN,
)
from .device import UnsupportedDeviceError, VentsA21
from .network import async_get_mac, unit_unique_id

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

OPTIONS_SCHEMA = probatio.Schema(
    {probatio.Required(CONF_SYNC_CLOCK, default=False): BooleanSelector()}
)


async def _async_probe(hass: HomeAssistant, data: dict[str, Any]) -> None:
    """Read the unit once and check that it is an A21, or raise."""
    params = ModbusTcpParams(host=data[CONF_HOST], port=data[CONF_PORT])
    async with async_get_temporary_unit(hass, params, data[CONF_UNIT_ID]) as unit:
        await VentsA21(unit).async_validate()


class VentsA21ConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a Vents A21 config flow."""

    VERSION = 1
    # 2: the synchronize clock button, once disabled by default, is enabled.
    MINOR_VERSION = 2

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> VentsA21OptionsFlow:
        """Offer what can be chosen after the unit was added."""
        return VentsA21OptionsFlow()

    async def _async_check(self, user_input: dict[str, Any]) -> dict[str, str]:
        """Reach the unit at the address entered; return the form's errors.

        Aborts if another entry already talks to that address.
        """
        user_input[CONF_HOST] = user_input[CONF_HOST].strip()
        self._async_abort_entries_match(
            {key: user_input[key] for key in (CONF_HOST, CONF_PORT, CONF_UNIT_ID)}
        )
        try:
            await _async_probe(self.hass, user_input)
        except UnsupportedDeviceError:
            return {"base": "unsupported_device"}
        except (ModbusError, HomeAssistantError) as err:
            _LOGGER.debug("Probe of %s failed: %r", user_input[CONF_HOST], err)
            return {"base": "cannot_connect"}
        return {}

    async def _async_unit_unique_id(self, user_input: dict[str, Any]) -> str | None:
        """Identify the unit that has just answered, if its MAC can be seen."""
        mac = await async_get_mac(self.hass, user_input[CONF_HOST])
        return unit_unique_id(mac, user_input[CONF_UNIT_ID]) if mac else None

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask where the unit is reached and check that it answers."""
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = await self._async_check(user_input)
            if not errors:
                if unique_id := await self._async_unit_unique_id(user_input):
                    await self.async_set_unique_id(unique_id)
                    # A known unit found at a new address: point its entry there.
                    self._abort_if_unique_id_configured(
                        updates={
                            CONF_HOST: user_input[CONF_HOST],
                            CONF_PORT: user_input[CONF_PORT],
                        }
                    )
                return self.async_create_entry(title=DEFAULT_NAME, data=user_input)

        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                STEP_USER_DATA_SCHEMA, user_input
            ),
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Point an existing entry at the unit's new address.

        Entities, their history and the automations built on them stay, which
        deleting the entry and adding the unit again would not keep. The MAC
        address may differ from the one remembered: a replaced control board
        brings a new one.
        """
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = await self._async_check(user_input)
            if not errors:
                unique_id = await self._async_unit_unique_id(user_input)
                if unique_id is None:
                    # Out of sight (another subnet): keep what was known.
                    unique_id = entry.unique_id
                elif (
                    other := self.hass.config_entries.async_entry_for_domain_unique_id(
                        DOMAIN, unique_id
                    )
                ) is not None and other.entry_id != entry.entry_id:
                    return self.async_abort(reason="already_configured")
                return self.async_update_reload_and_abort(
                    entry, unique_id=unique_id, data_updates=user_input
                )

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                STEP_USER_DATA_SCHEMA, user_input or entry.data
            ),
            errors=errors,
        )


class VentsA21OptionsFlow(OptionsFlow):
    """Choose what the integration does on its own."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask whether to keep the unit's clock.

        The coordinator reads the answer on every poll, so nothing is
        reloaded when it changes.
        """
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                OPTIONS_SCHEMA, self.config_entry.options
            ),
        )
