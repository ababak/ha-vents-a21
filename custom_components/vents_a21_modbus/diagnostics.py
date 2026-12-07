"""Diagnostics support for Vents A21."""

from __future__ import annotations

from typing import Any

from modbus_connection import ModbusError

from homeassistant.core import HomeAssistant

from .coordinator import VentsConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: VentsConfigEntry
) -> dict[str, Any]:
    """Return the unit's identity and every mapped register, undecoded."""
    coordinator = entry.runtime_data
    device = coordinator.device
    raw = read_error = None
    try:
        raw = await device.async_read_all_raw()
    except ModbusError as err:
        read_error = type(err).__name__
    clock = device.settings.clock
    return {
        "firmware_version": device.status.firmware_version,
        "firmware_date": device.status.firmware_date,
        "device_type": device.status.device_type,
        "active_alarm_codes": device.status.active_alarm_codes,
        "clock": None if clock is None else clock.isoformat(),
        "clock_drift": coordinator.clock_drift,
        "read_error": read_error,
        "raw": raw,
    }
