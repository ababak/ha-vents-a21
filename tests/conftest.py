"""Fixtures for the Vents A21 tests."""

from collections.abc import Iterator
from contextlib import asynccontextmanager
import json
from pathlib import Path
from unittest.mock import patch

from modbus_connection.mock import MockModbusConnection, MockModbusUnit
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.vents_a21_modbus.const import CONF_UNIT_ID, DOMAIN

PROBE = Path(__file__).parent / "probe_2026_12_01.json"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Let Home Assistant load the integration under test."""


@pytest.fixture
def unit() -> MockModbusUnit:
    """A mock unit holding what a real A21 answered on 2026-12-01."""
    mock_unit = MockModbusConnection().for_unit(1)
    mock_unit.load_raw(json.loads(PROBE.read_text()))
    return mock_unit


@pytest.fixture
def writes(unit: MockModbusUnit) -> list[tuple[str, int, list]]:
    """Every write the unit receives, as (space, address, values)."""
    seen: list[tuple[str, int, list]] = []
    unit.on_write(
        lambda event: seen.append(
            (event.register_type, event.address, list(event.values))
        )
    )
    return seen


@pytest.fixture
def config_entry() -> MockConfigEntry:
    """A config entry for the unit."""
    return MockConfigEntry(
        domain=DOMAIN,
        title="Vents A21",
        data={"host": "192.0.2.40", "port": 502, CONF_UNIT_ID: 1},
    )


@pytest.fixture
def shared_unit(unit: MockModbusUnit) -> Iterator[MockModbusUnit]:
    """Hand the mock unit out wherever the modbus integration is asked for one."""

    @asynccontextmanager
    async def temporary_unit(hass, params, unit_id):
        yield unit

    with (
        patch("custom_components.vents_a21_modbus.async_get_unit", return_value=unit),
        patch(
            "custom_components.vents_a21_modbus.config_flow.async_get_temporary_unit",
            temporary_unit,
        ),
    ):
        yield unit
