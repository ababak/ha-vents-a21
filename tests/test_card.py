"""Tests for how the dashboard card reaches the browser."""

import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from modbus_connection.mock import MockModbusUnit
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.vents_a21_modbus.card import CARD_PATH
from homeassistant.core import HomeAssistant

MANIFEST = CARD_PATH.parent.parent / "manifest.json"
LOAD = "custom_components.vents_a21_modbus.card.add_extra_js_url"


async def test_card_is_served_and_loaded(
    hass: HomeAssistant, shared_unit: MockModbusUnit, config_entry: MockConfigEntry
) -> None:
    """With an interface to load it into, the card is served and announced.

    The web server and the interface are stood in for: what is checked is
    what the integration asks of them, not that a browser gets the file.
    """
    hass.http = MagicMock(async_register_static_paths=AsyncMock())
    hass.config.components.add("frontend")
    config_entry.add_to_hass(hass)

    with patch(LOAD) as load:
        assert await hass.config_entries.async_setup(config_entry.entry_id)
        await hass.async_block_till_done()

    ((served,),) = hass.http.async_register_static_paths.call_args.args
    assert served.url_path == "/vents_a21_modbus/vents-a21-card.js"
    assert "customElements.define(CARD" in Path(served.path).read_text()
    # The version in the address makes a browser fetch the card anew after an update.
    version = json.loads(MANIFEST.read_text())["version"]
    load.assert_called_once_with(
        hass, f"/vents_a21_modbus/vents-a21-card.js?v={version}"
    )


async def test_no_interface_no_card(
    hass: HomeAssistant, shared_unit: MockModbusUnit, config_entry: MockConfigEntry
) -> None:
    """A Home Assistant with no interface sets the unit up all the same."""
    config_entry.add_to_hass(hass)

    with patch(LOAD) as load:
        assert await hass.config_entries.async_setup(config_entry.entry_id)
        await hass.async_block_till_done()

    load.assert_not_called()
