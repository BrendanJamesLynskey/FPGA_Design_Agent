"""Writes records/pad_charge_table_v1_from_304.json (the model as pre-registered) from brief 304's pad-path reports only (brief 306, PREREG.md).

    python3 results/306_pad_charge/model_from_304.py

Every figure is read from a slow-corner `report_timing` of a routed build (results/304_boundary_real_pin/records/paths/*_out.rpt and *_in.rpt) and the entry names the report. Nothing from
brief 306's own builds goes in: this is the model as it stood before them. Delays are absolute (ns), not a fraction of a period.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
P304 = ROOT / "results/304_boundary_real_pin/records/paths"
OUT = ROOT / "results/306_pad_charge/records/pad_charge_table_v1_from_304.json"      # the model as pre-registered; flow/data/pad_charge_7series.json is the amended one (table_v2.py)
# 304 builds: id -> (iostandard, drive, slew, packed)
BUILDS = {"A_b": ("LVCMOS33", 4, "SLOW", False), "B_b": ("LVCMOS33", 4, "SLOW", True), "C_b": ("LVCMOS33", 12, "FAST", True),
          "A_a": ("LVCMOS33", 4, "SLOW", False), "B_a": ("LVCMOS33", 4, "SLOW", True), "C_a": ("LVCMOS33", 12, "FAST", True)}


def num(t: str, pat: str) -> float:
    return float(re.search(pat, t).group(1))


def read(b: str, base: Path = P304, prefix: str = "b304_pt_") -> dict:
    o = (base / f"{prefix}{b}_out.rpt").read_text()
    i = (base / f"{prefix}{b}_in.rpt").read_text()
    tco = num(o, r"Prop_\w+_C_Q\)\s+([\d.]+)")
    obuf = num(o, r"Prop_obuft_I_O\)\s+([\d.]+)")
    dpo = num(o, r"Data Path Delay:\s+([\d.]+)ns")
    dpi = num(i, r"Data Path Delay:\s+([\d.]+)ns")
    ibuf = num(i.split("input delay")[1], r"Prop_ibuf_I_O\)\s+([\d.]+)")        # the data IBUF (after the port), not the clock buffer
    return dict(tco=tco, obuf=obuf, rout=round(dpo - tco - obuf, 3), ibuf=ibuf, rin=round(dpi - ibuf, 3), setup=num(i, r"Setup_\w+_C_D\)\s+(-?[\d.]+)"),
                clock_term=round(2 * num(o, r"Clock Uncertainty:\s+([\d.]+)ns") - num(o, r"Clock Path Skew:\s+(-?[\d.]+)ns") - num(i, r"Clock Path Skew:\s+(-?[\d.]+)ns"), 3),
                unc=num(o, r"Clock Uncertainty:\s+([\d.]+)ns"))


def main(out: Path = OUT) -> None:
    r = {b: read(b) for b in BUILDS}
    rel = lambda b, s: f"results/304_boundary_real_pin/records/paths/b304_pt_{b}_{s}.rpt"     # noqa: E731
    entries = []
    # output side: one entry per setting measured; the unpacked route is A_b's
    for b in ("B_b", "C_b", "A_b"):
        ios, drv, slew, pk = BUILDS[b]
        entries.append(dict(direction="out", iostandard=ios, drive=drv, slew=slew, packed=pk, pad_ns=r[b]["obuf"], reg_ns=r[b]["tco"], route_ns=0.0 if pk else r[b]["rout"],
                            reg_what="clock-to-output of the register (OLOGIC FDRE when packed, fabric FDRE otherwise)", pad_what="OBUFT delay",
                            route_what="route from the register to the output buffer, 0.0 when packed (304 reports 0.001)", source=rel(b, "out")))
    # input side: the input buffer does not depend on drive or slew (1.510 ns in all three builds); the key says so
    for b in ("B_b", "A_b"):
        ios, drv, slew, pk = BUILDS[b]
        entries.append(dict(direction="in", iostandard=ios, drive=None, slew=None, packed=pk, pad_ns=r[b]["ibuf"], reg_ns=r[b]["setup"], route_ns=0.0 if pk else r[b]["rin"],
                            reg_what="setup of the capturing register (negative: ILOGIC and fabric FDRE)", pad_what="IBUF delay (same in the three 304 arms: not a function of drive or slew)",
                            route_what="route from the input buffer to the register, 0.0 when packed (304 reports 0.028 for the packed D pin)", source=rel(b, "in")))
    packed_terms = [r[b]["clock_term"] for b in ("B_a", "C_a", "B_b", "C_b")]
    unpacked_terms = [r[b]["clock_term"] for b in ("A_a", "A_b")]
    doc = {
        "schema": 1,
        "what": "Absolute slow-corner delays of a pad crossing (ns), keyed by iostandard, drive, slew, direction and packed (IOB TRUE). Brief 306.",
        "part": "xc7a100tcsg324-1", "family": "7series", "corner": "Slow (report_timing -corner Slow)", "vivado": "2026.1 (as recorded by brief 304)",
        "from": "brief 304 records only (results/304_boundary_real_pin/records/paths); built by results/306_pad_charge/model_from_304.py",
        "entries": entries,
        "clock_terms": {
            "what": "2 x clock uncertainty - (clock path skew of the out side + clock path skew of the in side), per 304 build; the loop's clock-related terms in the period",
            "packed_builds": {b: r[b]["clock_term"] for b in ("B_a", "C_a", "B_b", "C_b")},
            "packed_mean_ns": round(sum(packed_terms) / len(packed_terms), 4),
            "unpacked_builds": {b: r[b]["clock_term"] for b in ("A_a", "A_b")},
            "unpacked_mean_ns": round(sum(unpacked_terms) / len(unpacked_terms), 4),
        },
        "rules": {
            "missing_setting": "slew_only: an output (drive, slew) not in the table takes the pad delay of the entry with the same slew (any drive). 304 changed drive and slew together "
                               "in arm C, so it cannot say which one moves the delay; this is an assumption (hypothesis H_slew), and the other one (H_drive, same drive) is "
                               "available as assume='drive'.",
            "port_charge": "pad_ns + route_ns (route_ns is 0.0 when packed); the register's own clock-to-output or setup is part of the block, not of the charge",
            "loop": "Tmin_ns = out.reg_ns + out.route_ns + out.pad_ns + in.pad_ns + in.route_ns + in.reg_ns + clock term (packed_mean_ns when both ends are packed, "
                    "unpacked_mean_ns otherwise); Fmax_loop_MHz = 1000 / Tmin_ns",
        },
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, indent=1) + "\n")
    print("wrote", out.relative_to(ROOT), "clock terms", doc["clock_terms"]["packed_mean_ns"], doc["clock_terms"]["unpacked_mean_ns"])


if __name__ == "__main__":
    main()
