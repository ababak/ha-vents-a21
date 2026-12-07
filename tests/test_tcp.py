"""End to end over a real socket, through the modbus integration's shared link."""

import asyncio
from collections.abc import AsyncIterator
import json
import struct

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.vents_a21_modbus.const import CONF_UNIT_ID, DOMAIN
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant

from .conftest import PROBE


class FakeUnit:
    """A Modbus TCP server that answers like the unit, one client at a time."""

    def __init__(self) -> None:
        raw = json.loads(PROBE.read_text())
        self.spaces = {
            1: {int(a): int(v) for a, v in raw["coil"].items()},
            2: {int(a): int(v) for a, v in raw["discrete"].items()},
            3: {int(a): v for a, v in raw["holding"].items()},
            4: {int(a): v for a, v in raw["input"].items()},
        }
        self.clients = 0
        self.max_clients = 0

    async def handle(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        self.clients += 1
        self.max_clients = max(self.max_clients, self.clients)
        try:
            while True:
                header = await reader.readexactly(7)
                transaction, _, length, unit = struct.unpack(">HHHB", header)
                pdu = await reader.readexactly(length - 1)
                reply = self.answer(pdu)
                writer.write(
                    struct.pack(">HHHB", transaction, 0, len(reply) + 1, unit) + reply
                )
                await writer.drain()
        except asyncio.IncompleteReadError, ConnectionError:
            pass
        finally:
            self.clients -= 1
            writer.close()

    def answer(self, pdu: bytes) -> bytes:
        function = pdu[0]
        address, value = struct.unpack(">HH", pdu[1:5])
        if function in (1, 2):
            bits = [self.spaces[function].get(address + i, 0) for i in range(value)]
            packed = bytearray((value + 7) // 8)
            for index, bit in enumerate(bits):
                packed[index // 8] |= bit << (index % 8)
            return bytes([function, len(packed)]) + bytes(packed)
        if function in (3, 4):
            words = [self.spaces[function].get(address + i, 0) for i in range(value)]
            return bytes([function, value * 2]) + struct.pack(f">{value}H", *words)
        if function == 5:
            self.spaces[1][address] = int(value == 0xFF00)
            return pdu
        if function == 6:
            self.spaces[3][address] = value
            return pdu
        return bytes([function | 0x80, 1])


@pytest.fixture
async def fake_unit(socket_enabled: None) -> AsyncIterator[tuple[FakeUnit, int]]:
    """A fake unit listening on a local port."""
    unit = FakeUnit()
    server = await asyncio.start_server(unit.handle, "127.0.0.1", 0)
    try:
        yield unit, server.sockets[0].getsockname()[1]
    finally:
        server.close()


async def test_over_tcp(hass: HomeAssistant, fake_unit: tuple[FakeUnit, int]) -> None:
    """The unit is set up, read and commanded over a single TCP connection."""
    unit, port = fake_unit
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Vents A21",
        data={"host": "127.0.0.1", "port": port, CONF_UNIT_ID: 1},
    )
    entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.LOADED
    assert hass.states.get("sensor.vents_a21_outdoor_air_temperature").state == "-3.0"
    assert hass.states.get("fan.vents_a21").attributes["preset_mode"] == "speed_1"

    await hass.services.async_call(
        "fan",
        "set_preset_mode",
        {"entity_id": "fan.vents_a21", "preset_mode": "speed_3"},
        blocking=True,
    )

    assert unit.spaces[3][2] == 3
    assert hass.states.get("fan.vents_a21").attributes["preset_mode"] == "speed_3"
    assert unit.max_clients == 1

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
