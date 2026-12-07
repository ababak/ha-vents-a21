#!/usr/bin/env python3
"""Read-only Modbus TCP probe for Vents A21 automation (VUT ... V5B EC).

Only uses read functions (1, 2, 3, 4) - nothing is written to the unit.
No dependencies beyond the Python 3 standard library.

    python3 scripts/vents_probe.py 192.0.2.10                 # port 502, unit 1
    python3 scripts/vents_probe.py 192.0.2.10 --unit 1 --loops 20
    python3 scripts/vents_probe.py 192.0.2.10 --json tests/probe_2026_12_01.json

NOTE: the unit accepts only ONE Modbus TCP connection at a time, so stop any
other Modbus client (Home Assistant modbus integration, BMS tool) first.
"""

import argparse
import json
import socket
import struct
import sys
import time

IR = {
    0: ("IR_CurSelTEMP", "control temperature", "t"),
    1: ("IR_CurTEMP_SuAirIn", "outdoor air (before preheater)", "t"),
    2: ("IR_CurTEMP_SuAirOut", "supply air out of unit", "t"),
    3: ("IR_CurTEMP_ExAirIn", "extract air into unit", "t"),
    4: ("IR_CurTEMP_ExAirOut", "exhaust air out of unit", "t"),
    5: ("IR_CurTEMP_Ext", "external sensor (control panel)", "t"),
    8: ("IR_CurTEMP_Water", "return water", "t"),
    9: ("IR_CurVBAT", "RTC battery, mV", "u"),
    10: ("IR_CurRH_Int", "humidity main, %", "u"),
    11: ("IR_CurRH_Ext", "humidity external, %", "u"),
    12: ("IR_CurCO2_Int", "CO2 main, ppm", "u"),
    13: ("IR_CurCO2_Ext", "CO2 external, ppm", "u"),
    14: ("IR_CurPM2_5_Int", "PM2.5 main", "u"),
    15: ("IR_CurPM2_5_Ext", "PM2.5 external", "u"),
    16: ("IR_CurVOC_Int", "VOC main, %", "u"),
    17: ("IR_CurVOC_Ext", "VOC external, %", "u"),
    18: ("IR_Cur10V_SENSOR", "0-10V input, %", "u"),
    19: ("IR_CurSuAirFLOW", "supply flow, m3/h", "u"),
    20: ("IR_CurExAirFLOW", "extract flow, m3/h", "u"),
    21: ("IR_CurSuPRESS", "supply pressure, Pa", "u"),
    22: ("IR_CurExPRESS", "extract pressure, Pa", "u"),
    23: ("IR_SuRPM", "supply fan rpm", "u"),
    24: ("IR_ExRPM", "extract fan rpm", "u"),
    25: ("IR_CurTIMER_TIME[0]", "timer countdown: min/sec bytes", "x"),
    26: ("IR_CurTIMER_TIME[1]", "timer countdown: -/hours bytes", "x"),
    27: ("IR_CurFILTER_TIMER[0]", "filter countdown: hours/min bytes", "x"),
    28: ("IR_CurFILTER_TIMER[1]", "filter countdown: days", "u"),
    29: ("IR_TotalWorkingTime[0]", "motor hours: hours/min bytes", "x"),
    30: ("IR_TotalWorkingTime[1]", "motor hours: days", "u"),
    31: ("IR_StateFILTER", "0 clean,1 supply,2 extract,3 both/timer", "u"),
    32: ("IR_CurWeekSpeed", "schedule speed", "u"),
    33: ("IR_CurWeekSetTemp", "schedule setpoint", "u"),
    34: ("IR_VerMAIN_FMW[0]", "firmware major/minor bytes", "x"),
    35: ("IR_VerMAIN_FMW[1]", "firmware day/month bytes", "x"),
    36: ("IR_VerMAIN_FMW[2]", "firmware year", "u"),
    37: ("IR_DeviceTYPE", "1 = A21", "u"),
    38: ("IR_ALARM", "0 none, 1 alarm, 2 warning", "u"),
    43: ("IR_PreHeater_U", "preheater PID, %", "u"),
    44: ("IR_MainHeater_U", "main heater PID, %", "u"),
    45: ("IR_BPS_ROTOR_U", "bypass/rotor PID, %", "u"),
    48: ("IR_SuAirOutSetTemp", "supply duct setpoint", "t"),
    51: ("IR_StatusBpsRotor", "bypass state, %", "u"),
    52: ("IR_CurSuFanSpeed", "supply fan, %", "u"),
    53: ("IR_CurExFanSpeed", "extract fan, %", "u"),
}
HR = {
    0: "HR_VENTILATION_MODE (0 %,1 const flow,2 const press)",
    1: "HR_MaxSPEED_MODE (max speed number)",
    2: "HR_SPEED_MODE (1..5, 255 manual)",
    3: "HR_MinSPEED %",
    4: "HR_MaxSPEED %",
    7: "HR_SuSPEED1 %",
    8: "HR_ExSPEED1 %",
    9: "HR_SuSPEED2 %",
    10: "HR_ExSPEED2 %",
    11: "HR_SuSPEED3 %",
    12: "HR_ExSPEED3 %",
    17: "HR_ManualSPEED %",
    19: "HR_Boost_SuSPEED %",
    20: "HR_Boost_ExSPEED %",
    43: "HR_OPERATION_MODE (0 vent,1 heat,2 cool,3 auto)",
    44: "HR_SetTEMP C",
    45: "HR_SetRH %",
    46: "HR_SetCO2 ppm",
    49: "HR_TIMER_MODE",
    50: "HR_SetTIMER_TEMP",
    51: "HR_SetTIMER_TIME (h/min bytes)",
    52: "HR_SetTEMP_WinterSummer",
    53: "HR_SelTEMP_SENSOR (0 extract,1 panel,2 supply)",
    54: "HR_MainHEATER_TYPE (0 off,1 electric,2 water)",
    55: "HR_COOLER_TYPE",
    56: "HR_DEF_MODE",
    57: "HR_BPS_ROTOR_TYPE",
    58: "HR_SetFILTER_TIMER days",
    74: "HR_BPS_ROTOR_MODE (0 closed,1 open,2 auto)",
}
# Stop before HR124-125, the engineering menu password: it has no place in a
# terminal log or in a fixture committed to the repository.
HOLDING_COUNT = 124
COILS = [
    "CL_POWER",
    "CL_TIMER",
    "CL_WEEK",
    "CL_Boost_MODE",
    "CL_FPLC_MODE",
    "CL_IntRH_CTRL",
    "CL_ExtRH_CTRL",
    "CL_IntCO2_CTRL",
    "CL_ExtCO2_CTRL",
    "CL_IntPM2_5_CTRL",
    "CL_ExtPM2_5_CTRL",
    "CL_IntVOC_CTRL",
    "CL_ExtVOC_CTRL",
    "CL_BoostSWITCH_CTRL",
    "CL_FplcSWITCH_CTRL",
    "CL_FireALARM_CTRL",
    "CL_10V_SENSOR_CTRL",
    "(17 reset filter, W)",
    "(18 reset alarm, W)",
    "(19 factory reset, W)",
    "CL_CLOUD_CTRL",
    "CL_MinSuAirOutTEMP_CTRL",
    "CL_WaterPRESS_CTRL",
    "CL_WaterFLOW_CTRL",
    "CL_WaterHeaterAutoRestart",
    "CL_AutoReductionAirFlow",
]
DI = [
    "DI_CurBoostSWITCH",
    "DI_CurFplcSWITCH",
    "DI_CurFireALARM",
    "DI_StatusRH",
    "DI_StatusCO2",
    "DI_StatusPM2_5",
    "DI_StatusVOC",
    "DI_StatusHEATER",
    "DI_StatusCOOLER",
    "DI_StatusFanBLOWING",
    "DI_CurPreHeaterThermostat",
    "DI_CurMainHeaterThermostat",
    "DI_CurSuFilterPRESS",
    "DI_CurExFilterPRESS",
    "DI_CurWaterPRESS",
    "DI_CurWaterFLOW",
    "DI_CurSuFanPRESS",
    "DI_CurExFanPRESS",
    "DI_WaterPreheatingStatus",
]


class ModbusError(Exception):
    pass


class Client:
    def __init__(self, host, port, unit, timeout):
        self.addr, self.unit, self.timeout = (host, port), unit, timeout
        self.sock, self.tid = None, 0

    def connect(self):
        self.close()
        self.sock = socket.create_connection(self.addr, self.timeout)
        self.sock.settimeout(self.timeout)

    def close(self):
        if self.sock:
            try:
                self.sock.close()
            except OSError:
                pass
        self.sock = None

    def _recv(self, n):
        buf = b""
        while len(buf) < n:
            chunk = self.sock.recv(n - len(buf))
            if not chunk:
                raise ConnectionError("connection closed by device")
            buf += chunk
        return buf

    def read(self, func, address, count):
        self.tid = (self.tid + 1) & 0xFFFF
        self.sock.sendall(
            struct.pack(">HHHBBHH", self.tid, 0, 6, self.unit, func, address, count)
        )
        tid, _, length, _unit = struct.unpack(">HHHB", self._recv(7))
        pdu = self._recv(length - 1)
        if tid != self.tid:
            raise ModbusError(f"transaction id mismatch ({tid} != {self.tid})")
        if pdu[0] & 0x80:
            codes = {
                1: "illegal function",
                2: "illegal data address",
                3: "illegal data value",
                4: "device failure",
            }
            raise ModbusError(f"exception {pdu[1]} ({codes.get(pdu[1], '?')})")
        data = pdu[2 : 2 + pdu[1]]
        if func in (1, 2):
            return [(data[i // 8] >> (i % 8)) & 1 for i in range(count)]
        return list(struct.unpack(f">{count}H", data))


def s16(v):
    return v - 0x10000 if v & 0x8000 else v


def temp(v):
    v = s16(v)
    if v == -32768:
        return "no sensor"
    if v == 32767:
        return "short circuit"
    return f"{v / 10:.1f} C"


def section(title):
    print(f"\n=== {title} ===")


def safe(label, fn):
    try:
        return fn()
    except ModbusError as e:
        print(f"  {label}: {e}")
    return None


def read_each(c, func, count):
    """Read addresses one by one, skipping those the unit rejects."""
    values = {}
    for address in range(count):
        try:
            values[address] = c.read(func, address, 1)[0]
        except ModbusError:
            pass
    return values


def dump(c, func, count):
    """Read a whole register space as {address: value} for the test fixture.

    One request first; if the unit rejects it, fall back to single addresses
    so one unsupported register does not lose the whole space.
    """
    try:
        values = dict(enumerate(c.read(func, 0, count)))
    except ModbusError:
        values = read_each(c, func, count)
    if func in (1, 2):
        return {str(a): bool(v) for a, v in values.items()}
    return {str(a): v for a, v in values.items()}


def write_fixture(c, path):
    """Save what the unit answers in the format tests/conftest.py loads."""
    data = {
        "input": dump(c, 4, 54),
        "holding": dump(c, 3, HOLDING_COUNT),
        "coil": dump(c, 1, 26),
        "discrete": dump(c, 2, 72),
    }
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
        f.write("\n")
    sizes = ", ".join(f"{k} {len(v)}" for k, v in data.items())
    print(f"Wrote {path} ({sizes})")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("host", help="IP address or hostname of the unit")
    ap.add_argument("--port", type=int, default=502)
    ap.add_argument("--unit", type=int, default=1)
    ap.add_argument("--timeout", type=float, default=5.0)
    ap.add_argument(
        "--loops", type=int, default=20, help="stability test iterations (0 = skip)"
    )
    ap.add_argument("--interval", type=float, default=1.0)
    ap.add_argument(
        "--json",
        metavar="PATH",
        help="only save a register dump for the tests (e.g. tests/probe_YYYY_MM_DD.json)",
    )
    a = ap.parse_args()

    c = Client(a.host, a.port, a.unit, a.timeout)
    t0 = time.time()
    try:
        c.connect()
    except OSError as e:
        sys.exit(
            f"TCP connect to {a.host}:{a.port} failed: {e}\n"
            "Is another Modbus client connected? The unit allows only one."
        )
    print(
        f"Connected to {a.host}:{a.port} in {(time.time() - t0) * 1000:.0f} ms, unit id {a.unit}"
    )

    if a.json:
        write_fixture(c, a.json)
        c.close()
        return

    section("Input registers 0-53 (fn 4)")
    ir = safe("read", lambda: c.read(4, 0, 54))
    if ir:
        for i, v in enumerate(ir):
            name, desc, kind = IR.get(i, (f"IR{i}", "", "u"))
            if kind == "t":
                val = temp(v)
            elif kind == "x":
                val = f"hi={v >> 8} lo={v & 0xFF} (0x{v:04X})"
            else:
                val = str(v)
            print(f"  {i:3d} {name:26s} {val:24s} {desc}")

    section(f"Holding registers 0-{HOLDING_COUNT - 1} (fn 3), raw unsigned")
    hr = safe("read", lambda: c.read(3, 0, HOLDING_COUNT))
    if hr:
        for i, v in enumerate(hr):
            if i in HR:
                print(f"  {i:3d} {v:6d}  {HR[i]}")
        print("  all:", " ".join(str(v) for v in hr))

    section("Coils 0-25 (fn 1)")
    co = safe("read", lambda: c.read(1, 0, 26))
    if co:
        for i, v in enumerate(co):
            print(f"  {i:3d} {v}  {COILS[i]}")

    section("Discrete inputs 0-71 (fn 2)")
    di = safe("read", lambda: c.read(2, 0, 72))
    if di:
        for i, name in enumerate(DI):
            print(f"  {i:3d} {di[i]}  {name}")
        alarms = [i - 19 for i in range(19, 72) if di[i]]
        print(f"  active alarm codes: {alarms or 'none'}")

    if a.loops:
        section(
            f"Stability: {a.loops} reads of 54 input registers, {a.interval}s apart"
        )
        ok, times, errors = 0, [], 0
        for n in range(a.loops):
            t = time.time()
            try:
                if c.sock is None:
                    c.connect()
                c.read(4, 0, 54)
                ok += 1
                times.append((time.time() - t) * 1000)
            except (OSError, ModbusError) as e:
                errors += 1
                print(f"  #{n + 1}: {type(e).__name__}: {e}")
                c.close()
            time.sleep(a.interval)
        if times:
            times.sort()
            print(
                f"  ok {ok}/{a.loops}, errors {errors}, response ms: "
                f"min {times[0]:.0f} / median {times[len(times) // 2]:.0f} / max {times[-1]:.0f}"
            )
        else:
            print(f"  ok 0/{a.loops}")
    c.close()


if __name__ == "__main__":
    main()
