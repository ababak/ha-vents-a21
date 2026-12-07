#!/usr/bin/env python3
"""Check the integration's commands against a real Vents A21 unit.

Unlike vents_probe.py this WRITES to the unit. It goes through the same
device library the integration uses, so a pass means the commands work on
real hardware and not only against the mock of the tests.

Every change is small, lasts a few seconds and is put back, also when a step
fails or the script is interrupted.

The one exception is the ``clock`` step, which runs only when it is named: it
sets the unit's clock to this computer's local time and leaves it there, as
the earlier time would be wrong by the time it could be put back.

    python scripts/vents_command_check.py 192.0.2.10           # show the plan
    python scripts/vents_command_check.py 192.0.2.10 --write   # carry it out
    python scripts/vents_command_check.py 192.0.2.10 --write --steps speed,timer
    python scripts/vents_command_check.py 192.0.2.10 --write --steps clock

NOTE: the unit accepts only ONE Modbus TCP connection at a time, so stop any
other Modbus client (the integration in Home Assistant included) first.
"""

from __future__ import annotations

import argparse
import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime
import operator
from pathlib import Path
import sys
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from modbus_connection import ModbusError  # noqa: E402
from modbus_connection.tmodbus import connect_tcp  # noqa: E402

from custom_components.vents_a21_modbus.device import (  # noqa: E402
    SPEED_MODE_MANUAL,
    VentsA21,
)

# The unit's clock, which runs on between two readings.
_CLOCK_REGISTERS = range(61, 65)
# Seconds a clock just set may be away from this computer's. The unit takes
# a new time at its next second tick, which leaves it up to two seconds
# behind, and it reads in whole seconds, which hides up to one more.
_CLOCK_TOLERANCE = 3


@dataclass(frozen=True)
class Step:
    """One setting to change and put back."""

    key: str
    name: str
    read: Callable[[VentsA21], Any]
    other: Callable[[Any], Any]
    write: Callable[[VentsA21, Any], Awaitable[None]]
    # Seconds to let the unit act on the change before reading it back.
    settle: float = 2.0
    # Whether a reading shows that the unit took the value written.
    took: Callable[[Any, Any], bool] = operator.eq
    # Whether the value from before is written back afterwards.
    put_back: bool = True
    # Whether the step runs when no steps are named.
    by_default: bool = True
    # How a value of the setting is printed.
    show: Callable[[Any], str] = repr


def _other_speed(speed: int) -> int:
    return 2 if speed in (1, SPEED_MODE_MANUAL) else 1


def _now() -> datetime:
    """This computer's local time, in the whole seconds the unit counts."""
    return datetime.now().replace(microsecond=0)


def _clock_is_right(clock: datetime | None, _written: datetime) -> bool:
    """Whether the unit's clock, which ran on since the write, is the time here."""
    if clock is None:
        return False
    return abs((clock - datetime.now()).total_seconds()) <= _CLOCK_TOLERANCE


STEPS: tuple[Step, ...] = (
    Step(
        "speed",
        "speed number (HR2, write single register)",
        lambda device: device.settings.speed_mode,
        _other_speed,
        lambda device, value: device.settings.write("speed_mode", value),
        settle=6.0,
    ),
    Step(
        "temperature",
        "target temperature (HR44)",
        lambda device: device.settings.target_temperature,
        lambda value: value + 1 if value < 30 else value - 1,
        lambda device, value: device.settings.write("target_temperature", value),
    ),
    Step(
        "timer_duration",
        "timer duration, minutes (HR51, two bytes in one register)",
        lambda device: device.settings.timer_duration,
        lambda value: value + 5 if value < 23 * 60 else value - 5,
        lambda device, value: device.async_set_timer_duration(value),
    ),
    Step(
        "timer",
        "timer switch (coil 1, write single coil)",
        lambda device: device.settings.timer,
        lambda value: not value,
        lambda device, value: device.settings.write("timer", value),
        settle=4.0,
    ),
    Step(
        "clock",
        "clock (HR61-64, write multiple registers), set to this computer's time",
        lambda device: device.settings.clock,
        lambda value: _now(),
        lambda device, value: device.async_set_clock(value),
        took=_clock_is_right,
        put_back=False,
        by_default=False,
        show=str,
    ),
)


def _settings_snapshot(raw: dict[str, Any]) -> dict[str, Any]:
    """Everything that can be set, without the clock."""
    return {
        f"{space} {address}": value
        for space, values in raw.items()
        if space in ("holding", "coil")
        for address, value in values.items()
        if not (space == "holding" and address in _CLOCK_REGISTERS)
    }


async def _snapshot(device: VentsA21) -> dict[str, Any]:
    return _settings_snapshot(await device.async_read_all_raw())


def _fans(device: VentsA21) -> str:
    status = device.status
    return (
        f"fans {status.supply_fan_speed}/{status.extract_fan_speed} %, "
        f"{status.supply_fan_rpm}/{status.extract_fan_rpm} rpm"
    )


def _plan(step: Step, before: Any, wanted: Any) -> str:
    """One line telling what a step changes."""
    back = step.show(before) if step.put_back else "left so"
    return f"{step.name}: {step.show(before)} -> {step.show(wanted)} -> {back}"


async def _put_back(device: VentsA21, step: Step, before: Any) -> bool:
    """Write the value from before the step again and check that it holds."""
    try:
        await step.write(device, before)
        await asyncio.sleep(1.0)
        await device.async_update()
    except ModbusError as err:
        print(f"  COULD NOT PUT BACK {step.show(before)}: {type(err).__name__}: {err}")
        return False
    print(f"  put back:         {step.show(step.read(device))}, {_fans(device)}")
    return step.read(device) == before


async def _run_step(device: VentsA21, step: Step) -> bool:
    """Change one setting, check that the unit took it, and put it back."""
    await device.async_update()
    before = step.read(device)
    wanted = step.other(before)
    print(f"\n{_plan(step, before, wanted)}")
    if step.took(before, wanted):
        print("  it reads so already: the unit taking the write will not show")
    took = False
    # A step that leaves its change in place has nothing to put back.
    restored = not step.put_back
    try:
        await step.write(device, wanted)
        await asyncio.sleep(step.settle)
        await device.async_update()
        took = step.took(step.read(device), wanted)
        print(f"  after the change: {step.show(step.read(device))}, {_fans(device)}")
    except ModbusError as err:
        print(f"  the unit refused the change: {type(err).__name__}: {err}")
    finally:
        if step.put_back:
            restored = await _put_back(device, step, before)
    print(f"  {'ok' if took and restored else 'FAILED'}")
    return took and restored


async def _main(args: argparse.Namespace) -> int:
    connection = await connect_tcp(args.host, port=args.port, timeout=args.timeout)
    try:
        device = VentsA21(connection.for_unit(args.unit))
        await device.async_validate()
        await device.async_update()
        print(
            f"A21 at {args.host}:{args.port}, firmware "
            f"{device.status.firmware_version}, {_fans(device)}"
        )
        steps = [step for step in STEPS if step.key in args.steps]
        if not args.write:
            print("\nPlan (nothing is written without --write):")
            for step in steps:
                before = step.read(device)
                print(f"  {_plan(step, before, step.other(before))}")
            return 0

        settings_before = await _snapshot(device)
        results = [await _run_step(device, step) for step in steps]
        settings_after = await _snapshot(device)

        changed = {
            key: (settings_before[key], settings_after.get(key))
            for key in settings_before
            if settings_after.get(key) != settings_before[key]
        }
        print(f"\n{sum(results)}/{len(results)} commands confirmed")
        if changed:
            print("SETTINGS THAT DIFFER FROM THE START (address: before, after):")
            for key, (was, now) in changed.items():
                print(f"  {key}: {was!r}, {now!r}")
        else:
            print("Every setting reads as it did at the start.")
        return 0 if all(results) and not changed else 1
    finally:
        await connection.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("host")
    parser.add_argument("--port", type=int, default=502)
    parser.add_argument("--unit", type=int, default=1)
    parser.add_argument("--timeout", type=float, default=5.0)
    parser.add_argument(
        "--steps",
        type=lambda text: text.split(","),
        default=[step.key for step in STEPS if step.by_default],
        help="which commands to check, comma separated (default: "
        + ",".join(step.key for step in STEPS if step.by_default)
        + "; only when named: "
        + ",".join(step.key for step in STEPS if not step.by_default)
        + ")",
    )
    parser.add_argument(
        "--write",
        action="store_true",
        help="carry the plan out; without it the unit is only read",
    )
    try:
        sys.exit(asyncio.run(_main(parser.parse_args())))
    except ModbusError as err:
        sys.exit(f"Modbus failure: {type(err).__name__}: {err}")


if __name__ == "__main__":
    main()
