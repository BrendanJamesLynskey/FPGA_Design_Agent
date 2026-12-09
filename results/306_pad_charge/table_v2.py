"""Writes flow/data/pad_charge_7series.json, the table after PREREG.md amendment 1: the pre-registered table (records/pad_charge_table_v1_from_304.json, brief 304's records only)
plus the three new arms' measured pad delays (brief 306's own slow-corner pad-path reports), and a bank on every entry.

    python3 results/306_pad_charge/table_v2.py

The predictions of PREREG.md were made from the first table and are in records/predictions.json; this table is made after the results and is in-sample for the three new arms: its
loop figures for D, E and F are not a test. The assumption H_slew is gone: a setting that is not in the table raises an error.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import model_from_304 as m  # noqa: E402

OUT = ROOT / "flow/data/pad_charge_7series.json"
P306 = HERE / "records/paths"
NEW = {"D_a": ("LVCMOS33", 4, "FAST", 15), "E_a": ("LVCMOS33", 12, "SLOW", 15), "F_a": ("LVCMOS33", 12, "FAST", 35)}


def main() -> None:
    v1 = json.loads((HERE / "records/pad_charge_table_v1_from_304.json").read_text())
    entries = [dict(e, bank=15) for e in v1["entries"]]
    rel = lambda b, s: f"results/306_pad_charge/records/paths/b306_pt_{b}_{s}.rpt"       # noqa: E731
    terms = dict(v1["clock_terms"]["packed_builds"])
    for b, (ios, drv, slew, bank) in NEW.items():
        r = m.read(b, P306, "b306_pt_")
        entries.append(dict(direction="out", iostandard=ios, drive=drv, slew=slew, packed=True, bank=bank, pad_ns=r["obuf"], reg_ns=r["tco"], route_ns=0.0,
                            reg_what="clock-to-output of the register (OLOGIC FDRE)", pad_what="OBUFT delay", route_what="0.0 when packed", source=rel(b, "out"), brief=306))
        if bank == 35:            # the input buffer of bank 35 was measured on arm F only; bank 15's is brief 304's
            entries.append(dict(direction="in", iostandard=ios, drive=None, slew=None, packed=True, bank=bank, pad_ns=r["ibuf"], reg_ns=r["setup"], route_ns=0.0,
                                reg_what="setup of the capturing register (ILOGIC)", pad_what="IBUF delay, bank 35", route_what="0.0 when packed", source=rel(b, "in"), brief=306))
        terms[f"{b}"] = r["clock_term"]
    packed_mean = round(sum(terms.values()) / len(terms), 4)
    doc = dict(v1)
    doc.update(
        what="Absolute slow-corner delays of a pad crossing (ns), keyed by iostandard, drive, slew, direction, packed (IOB TRUE) and bank. Briefs 304 and 306 (table after PREREG amendment 1).",
        **{"from": "brief 304's records (the pre-registered table) and brief 306's three builds D_a, E_a, F_a; built by results/306_pad_charge/table_v2.py"},
        entries=entries)
    doc["clock_terms"] = dict(v1["clock_terms"], packed_builds=terms, packed_mean_ns=packed_mean,
                              what=v1["clock_terms"]["what"] + "; the packed builds are 304's four and 306's three")
    doc["rules"] = dict(v1["rules"], missing_setting="none: a setting that is not in the table raises KeyError. Brief 306 tested the assumption that only the slew moves the output buffer's delay (H_slew) "
                        "and it failed (arm D's prediction was 15.5 % above the tool's figure, arm E's 11.4 % below; see results/306_pad_charge/README.md): the four (drive, slew) pairs of LVCMOS33 on bank 15 are measured, drive matters about as much as slew. "
                        "The bank is a key: the one bank-35 pin measured (K1) was 0.05 ns faster in both buffers.",
                        loop=v1["rules"]["loop"] + " The bank defaults to 15 in flow/pad_charge.py.")
    OUT.write_text(json.dumps(doc, indent=1) + "\n")
    print("wrote", OUT.relative_to(ROOT), "packed clock term", packed_mean, "entries", len(entries))


if __name__ == "__main__":
    main()
