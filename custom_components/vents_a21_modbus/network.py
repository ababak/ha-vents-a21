"""Tell one unit from another by the MAC address of its network module."""

from __future__ import annotations

from functools import partial
from ipaddress import ip_address
import logging

from getmac import get_mac_address

from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import format_mac

_LOGGER = logging.getLogger(__name__)

# What an operating system answers for a neighbour it has not resolved yet.
_NO_MAC = "00:00:00:00:00:00"


def _lookup(host: str) -> str | None:
    """Ask the operating system's neighbour table; blocking."""
    try:
        address = ip_address(host)
    except ValueError:
        return get_mac_address(hostname=host)
    if address.version == 6:
        return get_mac_address(ip6=host)
    return get_mac_address(ip=host)


async def async_get_mac(hass: HomeAssistant, host: str) -> str | None:
    """Return the MAC address behind a host, or ``None`` if it cannot be told.

    It can be told only for a unit on the same network segment as Home
    Assistant; behind a router there is no MAC address to see.
    """
    try:
        mac = await hass.async_add_executor_job(partial(_lookup, host))
    except Exception:  # noqa: BLE001 - a lookup must never break the setup
        _LOGGER.debug("MAC lookup for %s failed", host, exc_info=True)
        return None
    if not mac or mac == _NO_MAC:
        return None
    return format_mac(mac)


def unit_unique_id(mac: str, unit_id: int) -> str:
    """Identify a unit: several may share one Modbus gateway, hence one MAC."""
    return f"{mac}-{unit_id}"
