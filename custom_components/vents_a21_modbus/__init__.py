"""Integrate Vents ventilation units with the A21 automation."""

from __future__ import annotations

from modbus_connection import ModbusTcpParams

from homeassistant.components.modbus import async_get_unit
from homeassistant.const import CONF_HOST, CONF_PORT, Platform
from homeassistant.core import HomeAssistant

from .const import CONF_UNIT_ID
from .coordinator import VentsConfigEntry, VentsCoordinator
from .device import VentsA21
from .network import async_get_mac, unit_unique_id

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.CLIMATE,
    Platform.FAN,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
]


async def async_setup_entry(hass: HomeAssistant, entry: VentsConfigEntry) -> bool:
    """Set up a Vents A21 unit from a config entry."""
    # The unit accepts a single Modbus TCP connection, so it is taken from
    # the modbus integration, which shares one link between every consumer.
    unit = async_get_unit(
        hass,
        entry,
        ModbusTcpParams(host=entry.data[CONF_HOST], port=entry.data[CONF_PORT]),
        entry.data[CONF_UNIT_ID],
    )
    coordinator = VentsCoordinator(hass, entry, VentsA21(unit))
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await _async_remember_unit(hass, entry)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def _async_remember_unit(hass: HomeAssistant, entry: VentsConfigEntry) -> None:
    """Give an entry made before units were told apart its unique ID.

    The unit has just answered, so its MAC address is fresh in the neighbour
    table of the operating system.
    """
    if entry.unique_id is not None:
        return
    if (mac := await async_get_mac(hass, entry.data[CONF_HOST])) is None:
        return
    unique_id = unit_unique_id(mac, entry.data[CONF_UNIT_ID])
    if hass.config_entries.async_entry_for_domain_unique_id(entry.domain, unique_id):
        return
    hass.config_entries.async_update_entry(entry, unique_id=unique_id)


async def async_unload_entry(hass: HomeAssistant, entry: VentsConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
