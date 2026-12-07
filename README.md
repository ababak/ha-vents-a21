# Vents A21 for Home Assistant

Local Modbus TCP integration for Vents (Blauberg) air handling units with the
**A21 automation**, such as the VUT ... V5B EC series.

It is built on the Modbus approach Home Assistant introduced in 2026: the
register map lives in a small device library on top of
[`modbus-connection`](https://home-assistant-libs.github.io/modbus-connection/),
and the TCP link is taken from the core `modbus` integration, which shares one
connection between every consumer. That matters here, because the unit accepts
**a single Modbus TCP connection** and drops it after 30 idle seconds.

## Status

Version 1.1.1. Reading is checked against register dumps of a real unit
(firmware 0.43). The automated tests cover writing against a simulated unit.
On the real unit these commands are confirmed: speed number, timer duration
and the timer switch (`make command-check`), and setting the clock, the one
command sent as a write of several registers. Power, operation mode, target
temperature, bypass mode and the reset buttons use the same write paths but
have not been tried on hardware yet.

Installing from the Marketplace, updating to a release, recognising the unit by
its MAC address and **Reconfigure** are confirmed on a Home Assistant install
running on Linux. So are the clock drift sensor, the synchronize clock button
(the drift read -1 s after it) and the option to keep the clock right, which
opens and saves. The automatic setting itself has not had a clock far enough
off to act on there.

## Requirements

- Home Assistant 2026.10 or newer (developed against 2026.10 and 2026.11).
- The unit reachable over Wi-Fi or Ethernet, Modbus TCP on port 502.
- No other Modbus TCP client connected to the unit. Remove any YAML `modbus:`
  hub that points at it.

## Installation

Home Assistant 2026.11 and newer: go to **Settings > Marketplace**, select
**Add from link** and enter `ababak/ha-vents-a21`. Open **Vents A21** in the
list and select **Install**. Adding a repository by link needs the
Marketplace's GitHub connection.

Home Assistant 2026.10: in HACS, add this repository as a custom repository of
type *Integration*, install **Vents A21** and restart Home Assistant.

Manually: copy `custom_components/vents_a21_modbus` into `config/custom_components/`
and restart Home Assistant.

The Marketplace opens the setup page when the installation is done. Otherwise
go to **Settings > Devices & services > Add integration > Vents A21**. Enter
the unit's IP address; port 502 and Modbus address 1 are the defaults.

If the unit gets another IP address, or a new control board, open the
integration's menu and choose **Reconfigure**: the entry is pointed at the new
address, and the entities keep their history. A unit on the same network as
Home Assistant is recognised by its MAC address, so adding it again at a new
address updates the existing entry instead of creating a second one.

## Entities

| Entity | What it does |
| --- | --- |
| Fan | On/standby, preset speeds 1 to 3 (up to 5 if the unit has them), free percentage (manual speed mode) |
| Climate | Target temperature 15 to 30 °C, mode: fan only / heat / cool / auto, current action |
| Sensors | Outdoor, supply, extract and exhaust air temperatures, fan speed and rotation, heater output, bypass position, heat recovery efficiency, filter state and countdown, alarm state, active alarm codes and what the most serious one means, timer countdown, operating time, clock battery, clock drift |
| Binary sensors | Alarm, warning, filter, heater, Boost, fireplace mode; raw controller inputs (disabled by default) |
| Switches | Timer, week schedule |
| Selects | Control mode (ventilation / heating / cooling / auto, as in the vendor's app), bypass mode, timer speed |
| Numbers | Timer duration, filter replacement interval; fan percentages of each speed and Boost delays (disabled by default) |
| Buttons | Reset filter timer, reset alarms, synchronize clock |

Sensors for hardware the unit lacks are not created: humidity, CO2, PM2.5 and
VOC probes, the control panel and return water probes, air flow (constant-flow
units only), duct pressure (constant-pressure units only) and the cooler.
After fitting such hardware, reload the integration.

Not exposed: factory reset (on purpose), the week schedule's periods, PID
coefficients and the other engineering-menu settings.

Boost and fireplace mode are read-only in the unit's Modbus table: they are
started by the switch inputs, not over Modbus.

Heat recovery efficiency is measured on the exhaust side, (extract − exhaust) /
(extract − outdoor), because the supply probe sits after the reheater. It
reads *unknown* while the fans stand, the bypass is fully open, or room and
outdoor air are within 3 °C of each other.

Clock drift is the unit's clock minus Home Assistant's local time, in seconds:
positive for a clock that runs ahead. The week schedule runs on that clock,
which keeps local time with no time zone, so it shows an hour of drift after a
daylight saving change. The synchronize clock button sets it to Home
Assistant's time; the unit takes a new time at its next second tick, so a
second or two of drift remain. To have the clock set on its own whenever it is
more than a minute off, turn on *Keep the unit's clock right* under
**Configure**. It is off by default; a unit that does not take the new time is
asked again an hour later.

## Development

Needs [uv](https://docs.astral.sh/uv/) and `make`; uv fetches Python 3.14 if
needed. Run `make` to list the tasks.

```bash
make install   # .venv with the test and lint dependencies (uv sync)
make check     # ruff + pytest
make brand     # brand/icon*.png from assets/brand/mark.svg
```

`tests/probe_*.json` are dumps of a real unit that the tests replay.
`make fixture HOST=<unit ip>` saves a new one from your unit (read-only, needs
no other Modbus client connected); `make probe HOST=<unit ip>` prints what the
unit reports. `make command-check HOST=<unit ip>` shows a few small, reversible
changes it would make to prove the commands on your unit, and `WRITE=1` carries
them out. `STEPS=clock` checks setting the clock instead, which is left at your
computer's time; on a clock that is right already it cannot tell whether the
unit took the write.
The device library in `custom_components/vents_a21_modbus/device/` does not import
Home Assistant and can be used on its own.

The Modbus libraries in `pyproject.toml` are pinned to the versions Home
Assistant's `modbus` integration installs, and a test fails when a newer Home
Assistant moves them.

The version is written in `manifest.json`, `pyproject.toml` and under Status
above; a test fails when the three differ.

## License

Copyright 2026 Andriy Babak. Licensed under the
[Apache License, Version 2.0](LICENSE).

The register map and everything else known about the unit come from the
vendor's Modbus table for the A21 automation (V55-8-1UA-02), the vendor's A21
user manual (V55-8EN-05) and readings of a real unit.
