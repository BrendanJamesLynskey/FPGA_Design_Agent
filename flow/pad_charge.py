#!/usr/bin/env python3
"""The pad charge model (brief 306): what a real pad costs a port, as absolute slow-corner delays, not a fraction of the clock period.

The char flow (briefs 274 and 276) gives every port of a block-alone run a quarter of the period on each side. A pad is not like that: the buffer delay is fixed in
nanoseconds and depends on the drive and slew of the output (brief 304: 1.51 ns for the input buffer, 3.03 to 4.28 ns for the output buffer on the Nexys A7's 7-series part,
at the slow corner), and packing the register into the pad's input/output logic removes the route between register and buffer (4.2 ns on the input side of the unpacked
build, 1.5 ns on the output side). This module holds that model: brief 304's records (``results/306_pad_charge/model_from_304.py``), extended after the results by brief 306's three builds
(``results/306_pad_charge/table_v2.py`` writes ``flow/data/pad_charge_7series.json``; the pre-registered first table is in that brief's records). It is **opt-in**: nothing here is used unless a block's build settings name pad-facing ports (see ``flow/ooc_clock_src.py``,
``pad_ports()``, and ``docs/ip_variants.md``); a block without pad ports gets exactly today's quarter-period constraints.

    python3 flow/pad_charge.py        # prints the table and the loop figure of the settings it holds

``port_charge(...)``: the delay given to a port in place of the period fraction, ``pad_ns + route_ns`` (``route_ns`` is zero when the port's register is packed). For an input
port it is the time the data takes after the pad to reach the block's port (``set_input_delay -max``); for an output port the time after the block's port to the pad
(``set_output_delay -max``). The register's own clock-to-output or setup stays in the block's path and is not charged. ``loop_fmax_mhz(...)``: the pad loop (fabric register to
pad to input buffer to register) as one period, ``Tmin = out.reg + out.route + out.pad + in.pad + in.route + in.reg + clock term``, ``Fmax = 1000 / Tmin``.
The table holds measurements only (``results/306_pad_charge/table_v2.py``): output LVCMOS33 at drive 4 and 12, slew SLOW and FAST, packed, on bank 15, the unpacked drive 4 slow output, and the input
buffer (which did not depend on drive or slew); bank 35 was measured at drive 12 fast only. A setting that is not in the table raises ``KeyError``: brief 306 tested the assumption that only the slew moves
the output delay and it failed, so the table is not extrapolated. The bank is a key (default 15; the one bank-35 pin measured was 0.05 ns faster in both buffers).
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

TABLE = Path(__file__).resolve().parent / "data" / "pad_charge_7series.json"
ENV_TABLE = "FDA_PAD_CHARGE_TABLE"      # tests and what-ifs: another table file
DEFAULT_BANK = 15                       # the bank of Pmod JA, where brief 304 measured


def load(path: str | Path | None = None) -> dict:
    p = Path(path or os.environ.get(ENV_TABLE) or TABLE)
    t = json.loads(p.read_text())
    if t.get("schema") != 1 or not t.get("entries"):
        raise ValueError(f"{p}: not a pad charge table (schema 1)")
    return t


def lookup(direction: str, packed: bool, iostandard: str = "LVCMOS33", drive: int | None = None, slew: str | None = None, table: dict | None = None, bank: int = DEFAULT_BANK) -> dict:
    """The measured table entry for a port. Raises KeyError when the setting was not measured (nothing is derived)."""
    if direction not in ("in", "out"):
        raise ValueError("direction must be 'in' or 'out'")
    t = table or load()
    slew = slew.upper() if slew else slew
    for e in t["entries"]:
        if (e["direction"], e["iostandard"], e["packed"], e.get("bank", DEFAULT_BANK)) != (direction, iostandard, bool(packed), bank):
            continue
        if direction == "in" or (e["drive"], e["slew"]) == (drive, slew):     # the input buffer is not a function of drive or slew in the 304 data
            return dict(e)
    have = sorted({(e["iostandard"], e["drive"], e["slew"], e.get("bank", DEFAULT_BANK)) for e in t["entries"] if e["direction"] == direction and e["packed"] == bool(packed)}, key=str)
    raise KeyError(f"no measured {direction} entry for {iostandard}, drive {drive}, slew {slew}, bank {bank}, packed={packed}; measured: {have}")


def port_charge(direction: str, packed: bool, iostandard: str = "LVCMOS33", drive: int | None = None, slew: str | None = None,
                table: dict | None = None, bank: int = DEFAULT_BANK) -> float:
    """The absolute delay (ns, slow corner) a pad-facing port is given in place of the period fraction: pad delay plus the fabric part (zero when packed)."""
    e = lookup(direction, packed, iostandard, drive, slew, table, bank)
    return round(e["pad_ns"] + (0.0 if packed else e["route_ns"]), 3)


def loop_tmin_ns(packed: bool, iostandard: str = "LVCMOS33", drive: int | None = None, slew: str | None = None, table: dict | None = None, bank: int = DEFAULT_BANK) -> float:
    t = table or load()
    o = lookup("out", packed, iostandard, drive, slew, t, bank)
    i = lookup("in", packed, iostandard, None, None, t, bank)
    ct = t["clock_terms"]["packed_mean_ns" if packed else "unpacked_mean_ns"]
    return round(o["reg_ns"] + (0.0 if packed else o["route_ns"]) + o["pad_ns"] + i["pad_ns"] + (0.0 if packed else i["route_ns"]) + i["reg_ns"] + ct, 3)


def loop_fmax_mhz(packed: bool, iostandard: str = "LVCMOS33", drive: int | None = None, slew: str | None = None, table: dict | None = None, bank: int = DEFAULT_BANK) -> float:
    """Fmax_loop = 1000 / Tmin (MHz), the model's figure to set against the tool's slow-corner ``1000 / (T - (S_out + S_in))``."""
    return round(1000.0 / loop_tmin_ns(packed, iostandard, drive, slew, table, bank), 1)


def pad_spec(text: str) -> dict:
    """Parse one pad-port setting ``<port>=<in|out>:<iostandard>:<drive|->:<slew|->:<packed|unpacked>[:<bank>]`` (for example ``dout=out:LVCMOS33:12:FAST:packed:35``; the bank defaults to 15)."""
    port, _, rest = text.partition("=")
    f = rest.split(":")
    if not port or len(f) not in (5, 6) or f[0] not in ("in", "out") or f[4] not in ("packed", "unpacked") or (len(f) == 6 and not f[5].isdigit()):
        raise ValueError(f"pad port setting '{text}': expected <port>=<in|out>:<iostandard>:<drive|->:<slew|->:<packed|unpacked>[:<bank>]")
    return dict(port=port.strip(), direction=f[0], iostandard=f[1], drive=None if f[2] == "-" else int(f[2]), slew=None if f[3] == "-" else f[3].upper(), packed=f[4] == "packed",
                bank=int(f[5]) if len(f) == 6 else DEFAULT_BANK)


def pad_delays(specs: list[dict], table: dict | None = None) -> dict[str, float]:
    """Port name to the absolute delay (ns) that replaces the period fraction for that port."""
    return {s["port"]: port_charge(s["direction"], s["packed"], s["iostandard"], s["drive"], s["slew"], table, s["bank"]) for s in specs}


def main() -> int:
    t = load()
    print(f"pad charge table: {TABLE.name}, {t['part']}, {t['corner']}")
    for e in t["entries"]:
        print(f"  {e['direction']:3s} {e['iostandard']} drive {e['drive']} slew {e['slew']} packed {e['packed']} bank {e.get('bank', DEFAULT_BANK)}: pad {e['pad_ns']} reg {e['reg_ns']} route {e['route_ns']}  <- {e['source']}")
    for pk in (True, False):
        print(f"  loop, drive 4 slow, packed={pk}: {loop_fmax_mhz(pk, 'LVCMOS33', 4, 'SLOW')} MHz")
    return 0


if __name__ == "__main__":
    sys.exit(main())
