#!/usr/bin/env python3
"""Brief 289: compare the K26 characterisation rows measured with the clock-source property (new) against the committed rows (old).

    python3 results/289_k26_clock_insertion/score.py [--build build/ipchar289]

Reads  ip_lib/<block>/char/xck26-sfvc784-2LV-c.json   (the committed rows: no clock buffer modelled, brief 283)
       <build>/batch_<block>_<part>/vivado.log and the job folders (the re-run; the char files are never rewritten)
Writes results/289_k26_clock_insertion/records/rows.json and records/summary.json. No Vivado needed.
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from flow import ipchar, ipvariants as iv  # noqa: E402

PART = "xck26-sfvc784-2LV-c"
BLOCKS = ["arp_responder", "ipv4_udp_tx", "sg_dma"]       # pre-registered (PREREG.md)


def key(r):
    return (r["variant"], json.dumps(r["params"], sort_keys=True))


def insertions(log: Path, n: int) -> list[dict]:
    """Per job in the batch log: the boundary line's reference and the last refine value (the routed design's insertion)."""
    txt = log.read_text(errors="replace")
    chunks = re.split(r"^ipchar: \S+ finished in \d+ s$", txt, flags=re.M)[:n]
    out = []
    for c in chunks:
        ref = re.findall(r"^ooc_boundary_refine: insertion (-?[\d.]+) ns", c, re.M)
        first = re.search(r"^ooc_boundary: .*insertion ([\d.]+) ns \((\S+)\)", c, re.M)
        out.append({"insertion_ns": float(ref[-1]) if ref else None, "insertion_set_ns": float(first.group(1)) if first else None,
                    "clk_src": (re.search(r"HD.CLK_SRC", c) is not None)})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--build", default=str(ROOT / "build" / "ipchar289"))
    a = ap.parse_args()
    rows = []
    for b in BLOCKS:
        old = json.loads(iv.char_file(b, PART).read_text())
        oldrows = {key(r): r for r in old["results"]}
        clock = old["clock_ns"]
        ipchar.BUILD = Path(a.build)
        js = ipchar.jobs(b, PART, set(), clock)
        ins = insertions(Path(a.build) / f"batch_{b}_{PART}" / "vivado.log", len(js))
        for j, i in zip(js, ins):
            new = ipchar.parse(j["wd"], clock, PART, True)
            o = oldrows.get((j["variant"], json.dumps(j["params"], sort_keys=True)))
            rows.append({"block": b, "variant": j["variant"], "params": j["params"], "clock_ns": clock,
                         "old": {k: o.get(k) for k in ("lut", "ff", "wns_ns", "fmax_mhz", "worst_path_port")} if o else None,
                         "new": {k: new.get(k) for k in ("status", "lut", "ff", "wns_ns", "fmax_mhz", "worst_path_port")},
                         **i})
    ok = [r for r in rows if r["old"] and r["new"]["status"] == "ok" and r["old"]["fmax_mhz"] and r["new"]["fmax_mhz"]]
    for r in ok:
        r["dwns_ns"] = round(r["new"]["wns_ns"] - r["old"]["wns_ns"], 3)
        r["dfmax_pct"] = round(100.0 * (r["new"]["fmax_mhz"] - r["old"]["fmax_mhz"]) / r["old"]["fmax_mhz"], 1)
        r["netlist_differs"] = (r["new"]["lut"], r["new"]["ff"]) != (r["old"]["lut"], r["old"]["ff"])
    summ = {"rows": len(rows), "rows_ok": len(ok),
            "insertion_ns": {"min": min(r["insertion_ns"] for r in ok), "max": max(r["insertion_ns"] for r in ok),
                             "median": statistics.median(r["insertion_ns"] for r in ok)} if ok else None,
            "dfmax_pct": {"min": min(r["dfmax_pct"] for r in ok), "max": max(r["dfmax_pct"] for r in ok),
                          "median": statistics.median(r["dfmax_pct"] for r in ok)} if ok else None,
            "rows_dfmax_below_minus3": sum(1 for r in ok if r["dfmax_pct"] < -3), "rows_dfmax_above_plus3": sum(1 for r in ok if r["dfmax_pct"] > 3),
            "rows_netlist_differs": sum(1 for r in ok if r["netlist_differs"]),
            "worst_path_kind_changed": sum(1 for r in ok if r["old"]["worst_path_port"] != r["new"]["worst_path_port"])}
    (HERE / "records").mkdir(exist_ok=True)
    (HERE / "records" / "rows.json").write_text(json.dumps(rows, indent=1) + "\n")
    (HERE / "records" / "summary.json").write_text(json.dumps(summ, indent=1) + "\n")
    print(json.dumps(summ, indent=1))


if __name__ == "__main__":
    main()
