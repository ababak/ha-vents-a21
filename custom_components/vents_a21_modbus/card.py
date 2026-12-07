"""Serve the dashboard card that comes with the integration."""

from __future__ import annotations

from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant
from homeassistant.loader import async_get_integration

from .const import DOMAIN

CARD_FILE = "vents-a21-card.js"
CARD_URL = f"/{DOMAIN}/{CARD_FILE}"
CARD_PATH = Path(__file__).parent / "www" / CARD_FILE


async def async_register_card(hass: HomeAssistant) -> None:
    """Serve the card's module and have every dashboard load it.

    The card needs no step of its own to install: it is a file of the
    integration, served by Home Assistant and loaded with the interface.
    Its address carries the integration's version, so a browser does not
    keep the card of an earlier version after an update.

    A Home Assistant with no interface, as in most tests, has nothing to
    load the card into, and is left alone.
    """
    if hass.http is None or "frontend" not in hass.config.components:
        return
    await hass.http.async_register_static_paths(
        [StaticPathConfig(CARD_URL, str(CARD_PATH), cache_headers=True)]
    )
    integration = await async_get_integration(hass, DOMAIN)
    add_extra_js_url(hass, f"{CARD_URL}?v={integration.version}")
