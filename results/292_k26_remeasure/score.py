#!/usr/bin/env python3
"""Brief 292: compare the 20 K26 characterisation rows measured with the clock buffer modelled (new) against the committed rows (old, brief 283), and the 12 that
brief 289 also measured against its own figures.

    python3 results/292_k26_remeasure/score.py [--build build/ipchar292]

Reads  ip_lib/<block>/char/xck26-sfvc784-2LV-c.json   (old = the row, or its before_clock_source once the char file has been rewritten)
       <build>/batch_<block>_<part>/vivado.log and the job folders
       results/289_k26_clock_insertion/records/rows.json   (brief 289's figures for 12 rows)
Writes results/292_k26_remeasure/records/rows.json, summary.json, ooc_boundary_lines.txt and worst_setup/. No Vivado needed.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from flow import ipchar, ipvariants as iv  # noqa: E402

PART = "xck26-sfvc784-2LV-c"
BLOCKS = ["icmp_echo", "igmp_join", "ipv4_udp_rx", "arp_responder", "ipv4_udp_tx", "sg_dma"]
NEW8 = ["icmp_echo", "igmp_join", "ipv4_udp_rx"]
R289 = ROOT / "results" / "289_k26_clock_insertion" / "records" / "rows.json"


def key(r):
    return (r["variant"], json.dumps(r["params"], sort_keys=True))


def chunks(log: Path, n: int) -> list[str]:
    return re.split(r"^ipchar: \S+ finished in \d+ s$", log.read_text(errors="replace"), flags=re.M)[:n]


def insertion(c: str) -> dict:
    ref = re.findall(r"^ooc_boundary_refine: insertion (-?[\d.]+) ns", c, re.M)
    return {"insertion_ns": float(ref[-1]) if ref else None}


def pct(old, new):
    return round(100.0 * (new - old) / old, 1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--build", default=str(ROOT / "build" / "ipchar292"))
    a = ap.parse_args()
    r289 = {(r["block"], *key(r)): r for r in json.loads(R289.read_text())}
    rows, lines = [], []
    (HERE / "records" / "worst_setup").mkdir(parents=True, exist_ok=True)
    for b in BLOCKS:
        old = json.loads(iv.char_file(b, PART).read_text())
        oldrows = {key(r): r.get("before_clock_source", r) for r in old["results"]}
        clock = old["clock_ns"]
        ipchar.BUILD = Path(a.build)
        js = ipchar.jobs(b, PART, set(), clock)
        log = Path(a.build) / f"batch_{b}_{PART}" / "vivado.log"
        cs = chunks(log, len(js))
        for j, c in zip(js, cs):
            new = ipchar.parse(j["wd"], clock, PART, True)
            o = oldrows.get(key(j))
            rec = {"block": b, "variant": j["variant"], "params": j["params"], "clock_ns": clock, "in_289": (b, *key(j)) in r289,
                   "old": {k: o.get(k) for k in ("lut", "ff", "wns_ns", "fmax_mhz", "worst_path_port")} if o else None,
                   "new": {k: new.get(k) for k in ("status", "lut", "ff", "wns_ns", "fmax_mhz", "worst_path_port")}, **insertion(c)}
            x = r289.get((b, *key(j)))
            if x:
                rec["r289"] = {"wns_ns": x["new"]["wns_ns"], "fmax_mhz": x["new"]["fmax_mhz"], "insertion_ns": x["insertion_ns"], "lut": x["new"]["lut"]}
                rec["reproduces_289"] = (x["new"]["wns_ns"], x["new"]["lut"], x["new"]["ff"], x["insertion_ns"]) == (new["wns_ns"], new["lut"], new["ff"], rec["insertion_ns"])
            rows.append(rec)
            lines += [f"# {b} {j['variant']} {json.dumps(j['params'], sort_keys=True)}"] + [
                l for l in c.splitlines() if l.startswith(("ooc_boundary:", "ooc_boundary_refine:", "ooc clock source"))]
            rpt = j["wd"] / "timing_worst_setup.rpt"
            if rpt.exists():
                name = f"{b}__{j['variant']}_" + "_".join(f"{k}{v}" for k, v in sorted(j["params"].items()))
                shutil.copy(rpt, HERE / "records" / "worst_setup" / (name + ".rpt"))
    ok = [r for r in rows if r["old"] and r["new"]["status"] == "ok" and r["old"]["fmax_mhz"] and r["new"]["fmax_mhz"]]
    for r in ok:
        r["dwns_ns"] = round(r["new"]["wns_ns"] - r["old"]["wns_ns"], 3)
        r["dfmax_pct"] = pct(r["old"]["fmax_mhz"], r["new"]["fmax_mhz"])
        r["netlist_differs"] = (r["new"]["lut"], r["new"]["ff"]) != (r["old"]["lut"], r["old"]["ff"])

    def summ(rs):
        d = [r["dfmax_pct"] for r in rs]
        return {"rows": len(rs), "insertion_ns": {"min": min(r["insertion_ns"] for r in rs), "max": max(r["insertion_ns"] for r in rs),
                                                   "median": statistics.median(r["insertion_ns"] for r in rs)},
                "dfmax_pct": {"min": min(d), "max": max(d), "median": statistics.median(d)},
                "rows_below_minus3": sum(1 for x in d if x < -3), "rows_above_plus3": sum(1 for x in d if x > 3), "rows_within_3": sum(1 for x in d if abs(x) <= 3),
                "rows_netlist_differs": sum(1 for r in rs if r["netlist_differs"]),
                "worst_path_kind_changed": sum(1 for r in rs if r["old"]["worst_path_port"] != r["new"]["worst_path_port"]),
                "old_input_started": sum(1 for r in rs if r["old"]["worst_path_port"] in ("input", "input and output")),
                "old_input_started_and_wns_lower": sum(1 for r in rs if r["old"]["worst_path_port"] in ("input", "input and output") and r["dwns_ns"] < 0),
                "old_internal": sum(1 for r in rs if r["old"]["worst_path_port"] == "none"),
                "old_internal_within_3": sum(1 for r in rs if r["old"]["worst_path_port"] == "none" and abs(r["dfmax_pct"]) <= 3)}
    summary = {"rows_all": len(rows), "rows_ok": len(ok), "all_20": summ(ok), "new_8": summ([r for r in ok if not r["in_289"]]),
               "rerun_12": {"rows": sum(1 for r in rows if r["in_289"]), "reproduce_289_exactly": sum(1 for r in rows if r.get("reproduces_289"))}}
    (HERE / "records" / "rows.json").write_text(json.dumps(rows, indent=1) + "\n")
    (HERE / "records" / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    (HERE / "records" / "ooc_boundary_lines.txt").write_text("\n".join(lines) + "\n")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
