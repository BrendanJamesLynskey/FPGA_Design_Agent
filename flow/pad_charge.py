#!/usr/bin/env python3
"""The pad charge model (brief 306): what a real pad costs a port, as absolute slow-corner delays, not a fraction of the clock period.

The char flow (briefs 274 and 276) gives every port of a block-alone run a quarter of the period on each side. A pad is not like that: the buffer delay is fixed in
nanoseconds and depends on the drive and slew of the output (brief 304: 1.51 ns for the input buffer, 3.03 to 4.28 ns for the output buffer on the Nexys A7's 7-series part,
at the slow corner), and packing the register into the pad's input/output logic removes the route between register and buffer (4.2 ns on the input side of the unpacked
build, 1.5 ns on the output side). This module holds that model, built only from brief 304's records (``flow/data/pad_charge_7series.json``, written by
``results/306_pad_charge/model_from_304.py``). It is **opt-in**: nothing here is used unless a block's build settings name pad-facing ports (see ``flow/ooc_clock_src.py``,
``pad_ports()``, and ``docs/ip_variants.md``); a block without pad ports gets exactly today's quarter-period constraints.

    python3 flow/pad_charge.py        # prints the table and the loop figure of the settings it holds

``port_charge(...)``: the delay given to a port in place of the period fraction, ``pad_ns + route_ns`` (``route_ns`` is zero when the port's register is packed). For an input
port it is the time the data takes after the pad to reach the block's port (``set_input_delay -max``); for an output port the time after the block's port to the pad
(``set_output_delay -max``). The register's own clock-to-output or setup stays in the block's path and is not charged. ``loop_fmax_mhz(...)``: the pad loop (fabric register to
pad to input buffer to register) as one period, ``Tmin = out.reg + out.route + out.pad + in.pad + in.route + in.reg + clock term``, ``Fmax = 1000 / Tmin``.
The table has measurements only for the settings of 304 (output: LVCMOS33 drive 4 slow, drive 12 fast; input: the buffer, which did not depend on either). Any other
output setting takes the pad delay of the entry with the same slew (hypothesis ``slew``) or the same drive (``drive``), and the result says so (``derived``).
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

TABLE = Path(__file__).resolve().parent / "data" / "pad_charge_7series.json"
ENV_TABLE = "FDA_PAD_CHARGE_TABLE"      # tests and what-ifs: another table file


def load(path: str | Path | None = None) -> dict:
    p = Path(path or os.environ.get(ENV_TABLE) or TABLE)
    t = json.loads(p.read_text())
    if t.get("schema") != 1 or not t.get("entries"):
        raise ValueError(f"{p}: not a pad charge table (schema 1)")
    return t


def lookup(direction: str, packed: bool, iostandard: str = "LVCMOS33", drive: int | None = None, slew: str | None = None,
           table: dict | None = None, assume: str = "slew") -> dict:
    """The table entry for a port, with ``derived`` set when the (drive, slew) is not a measured one. Raises KeyError when nothing applies."""
    if direction not in ("in", "out"):
        raise ValueError("direction must be 'in' or 'out'")
    if assume not in ("slew", "drive"):
        raise ValueError("assume must be 'slew' or 'drive'")
    t = table or load()
    rows = [e for e in t["entries"] if e["direction"] == direction and e["iostandard"] == iostandard and e["packed"] == bool(packed)]
    if direction == "in":                                            # the input buffer is not a function of drive or slew in the 304 data
        if rows:
            return dict(rows[0], derived=None)
        raise KeyError(f"no input entry for {iostandard}, packed={packed}")
    slew = slew.upper() if slew else slew
    for e in rows:
        if e["drive"] == drive and e["slew"] == slew:
            return dict(e, derived=None)
    key = "slew" if assume == "slew" else "drive"
    want = slew if key == "slew" else drive
    for e in rows:
        if e[key] == want:
            return dict(e, derived=f"H_{key}: pad delay of the measured entry with the same {key} ({e['drive']} mA, {e['slew']}), not measured at drive {drive}, slew {slew}")
    # the unpacked output has one entry (drive 4 slow); its packed pad delay is the same buffer, so a packed or unpacked row of the same setting gives the pad delay
    other = [e for e in t["entries"] if e["direction"] == "out" and e["iostandard"] == iostandard and e[key] == want]
    if other:
        e = other[0]
        return dict(e, packed=bool(packed), route_ns=0.0 if packed else e["route_ns"],
                    derived=f"H_{key}: pad delay of the {'packed' if e['packed'] else 'unpacked'} entry with the same {key}; fabric part of this packing taken from its own entry")
    raise KeyError(f"no output entry for {iostandard}, drive {drive}, slew {slew}, packed={packed}")


def port_charge(direction: str, packed: bool, iostandard: str = "LVCMOS33", drive: int | None = None, slew: str | None = None,
                table: dict | None = None, assume: str = "slew") -> float:
    """The absolute delay (ns, slow corner) a pad-facing port is given in place of the period fraction: pad delay plus the fabric part (zero when packed)."""
    e = lookup(direction, packed, iostandard, drive, slew, table, assume)
    return round(e["pad_ns"] + (0.0 if packed else e["route_ns"]), 3)


def loop_tmin_ns(packed: bool, iostandard: str = "LVCMOS33", drive: int | None = None, slew: str | None = None, table: dict | None = None, assume: str = "slew") -> float:
    t = table or load()
    o = lookup("out", packed, iostandard, drive, slew, t, assume)
    i = lookup("in", packed, iostandard, None, None, t)
    ct = t["clock_terms"]["packed_mean_ns" if packed else "unpacked_mean_ns"]
    return round(o["reg_ns"] + (0.0 if packed else o["route_ns"]) + o["pad_ns"] + i["pad_ns"] + (0.0 if packed else i["route_ns"]) + i["reg_ns"] + ct, 3)


def loop_fmax_mhz(packed: bool, iostandard: str = "LVCMOS33", drive: int | None = None, slew: str | None = None, table: dict | None = None, assume: str = "slew") -> float:
    """Fmax_loop = 1000 / Tmin (MHz), the model's figure to set against the tool's slow-corner ``1000 / (T - (S_out + S_in))``."""
    return round(1000.0 / loop_tmin_ns(packed, iostandard, drive, slew, table, assume), 1)


def pad_spec(text: str) -> dict:
    """Parse one pad-port setting ``<port>=<in|out>:<iostandard>:<drive|->:<slew|->:<packed|unpacked>`` (for example ``dout=out:LVCMOS33:12:FAST:packed``)."""
    port, _, rest = text.partition("=")
    f = rest.split(":")
    if not port or len(f) != 5 or f[0] not in ("in", "out") or f[4] not in ("packed", "unpacked"):
        raise ValueError(f"pad port setting '{text}': expected <port>=<in|out>:<iostandard>:<drive|->:<slew|->:<packed|unpacked>")
    return dict(port=port.strip(), direction=f[0], iostandard=f[1], drive=None if f[2] == "-" else int(f[2]), slew=None if f[3] == "-" else f[3].upper(), packed=f[4] == "packed")


def pad_delays(specs: list[dict], table: dict | None = None) -> dict[str, float]:
    """Port name to the absolute delay (ns) that replaces the period fraction for that port."""
    return {s["port"]: port_charge(s["direction"], s["packed"], s["iostandard"], s["drive"], s["slew"], table) for s in specs}


def main() -> int:
    t = load()
    print(f"pad charge table: {TABLE.name}, {t['part']}, {t['corner']}")
    for e in t["entries"]:
        print(f"  {e['direction']:3s} {e['iostandard']} drive {e['drive']} slew {e['slew']} packed {e['packed']}: pad {e['pad_ns']} reg {e['reg_ns']} route {e['route_ns']}  <- {e['source']}")
    for pk in (True, False):
        print(f"  loop, drive 4 slow, packed={pk}: {loop_fmax_mhz(pk, 'LVCMOS33', 4, 'SLOW')} MHz")
    return 0


if __name__ == "__main__":
    sys.exit(main())
