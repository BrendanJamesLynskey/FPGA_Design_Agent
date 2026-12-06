#!/usr/bin/env python3
"""Brief 248: turn the run directories into results/248_pblock/runs.json, summary.csv and SUMMARY.md, and apply the pre-registered decision rule.

    python3 -m tools.pblock248.collect [--build build/248_pblock] [--out results/248_pblock]
"""
from __future__ import annotations

import argparse
import csv
import gzip
import json
import re
import shutil
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from designs.b119_tcp_fast.ooc.ooc import parse as ooc_parse  # noqa: E402
from tools.pblock248 import distinct as D  # noqa: E402
from tools.pblock248.designs import CLOCK_NS, DESIGNS  # noqa: E402
from tools.pblock248.plans import SEEDS, region_for  # noqa: E402
from tools.pblock248.run_matrix import lut_need  # noqa: E402

DELAY = re.compile(r"Data Path Delay:\s+(-?\d+\.\d+)ns")
SLACK = re.compile(r"^\s*Slack \((?:MET|VIOLATED)\)\s*:\s*(-?\d+\.\d+)ns", re.M)
KEEP = ("timing_summary.rpt", "utilization.rpt", "run.tcl", "plan.json", "pblock_check.txt", "fastpath_cells.txt", "done.txt", "placement_id.json")


def run_row(design: str, arm: str, seed: str, wd: Path) -> dict:
    r = {"design": design, "arm": arm, "seed": seed, "clock_ns": CLOCK_NS}
    p = ooc_parse(wd, CLOCK_NS)
    r["status"] = p["status"]
    r["fingerprint"] = D.load_fingerprint(wd)              # brief 290: None for a run made before the fingerprint existed, or one that did not finish
    if p["status"] != "ok":
        log = wd / "vivado.log"
        err = next((ln for ln in log.read_text(errors="replace").splitlines() if ln.startswith(("ERROR:", "CRITICAL WARNING: [Place"))), "") if log.exists() else ""
        r["error"] = err[:300]
        return r
    r.update({k: p[k] for k in ("lut", "ff", "carry8", "wns_ns", "whs_ns", "wpws_ns", "build_seconds")})
    r["fmax_est_mhz"] = round(1000.0 / (CLOCK_NS - p["wns_ns"]), 1)
    txt = (wd / "fastpath_top50.rpt").read_text()
    d = [float(x) for x in DELAY.findall(txt)]
    r["fastpath_delay_ns"] = d[0] if d else None
    r["fastpath_top50_mean_ns"] = round(statistics.mean(d), 4) if d else None
    r["fastpath_paths"] = len(d)
    r["fastpath_slack_ns"] = float(SLACK.findall(txt)[0]) if SLACK.findall(txt) else None
    fc = (wd / "fastpath_cells.txt").read_text().split()
    r["fastpath_seq_cells"], r["fastpath_leaf_cells"] = int(fc[0]), int(fc[1])
    log = wd / "vivado.log"
    if log.exists():                       # Vivado's own statement of what the pblock holds: the hierarchy roots the patterns resolved to
        roots = re.findall(r"Changing the pblock assignment to ('[^']+(?:', ?'[^']+)*')", log.read_text(errors="replace"))
        if roots:
            r["pblock_assigned_roots"] = roots[0]
    pc = wd / "pblock_check.txt"
    if pc.exists():
        r["pblock_check"] = pc.read_text().strip()
    return r


def rng(v: list[float]) -> float:
    return round(max(v) - min(v), 4)


def decide(rows: list[dict]) -> dict:
    out = {"designs": {}, "rule": "arm B helps a design if median fast-path delay is >= 5 % lower than A and range_B <= range_A; helps overall on >= 2 designs"}
    helped = 0
    counted = 0
    for design in DESIGNS:
        by = {a: [r for r in rows if r["design"] == design and r["arm"] == a] for a in "ABC"}
        if not any(by.values()):
            continue
        entry = {}
        for a, rs in by.items():
            ok = [r for r in rs if r["status"] == "ok" and r.get("fastpath_delay_ns") is not None]
            entry[a] = {"runs": len(rs), "ok": len(ok)}
            if ok:
                v = [r["fastpath_delay_ns"] for r in ok]
                w = [r["wns_ns"] for r in ok]
                entry[a].update({"median_delay_ns": round(statistics.median(v), 4), "range_delay_ns": rng(v), "min": min(v), "max": max(v),
                                 "median_top50_mean_ns": round(statistics.median(r["fastpath_top50_mean_ns"] for r in ok), 4),
                                 "median_wns_ns": round(statistics.median(w), 4), "range_wns_ns": rng(w),
                                 "median_fmax_est_mhz": round(statistics.median(r["fmax_est_mhz"] for r in ok), 1),
                                 "median_run_s": statistics.median(r["build_seconds"] for r in ok)})
        a, b = entry["A"], entry["B"]
        complete = a["ok"] == len(SEEDS) and b["ok"] == len(SEEDS)
        if "median_delay_ns" in a and "median_delay_ns" in b:
            gain = (a["median_delay_ns"] - b["median_delay_ns"]) / a["median_delay_ns"]
            entry["B_gain_vs_A"] = round(gain, 4)
            entry["B_gain_vs_A_pct"] = round(100 * gain, 2)
            entry["B_spread_not_wider"] = b["range_delay_ns"] <= a["range_delay_ns"]
            entry["B_helps"] = bool(complete and gain >= 0.05 and entry["B_spread_not_wider"])
            if "median_delay_ns" in entry["C"]:
                cg = (a["median_delay_ns"] - entry["C"]["median_delay_ns"]) / a["median_delay_ns"]
                entry["C_gain_vs_A"] = round(cg, 4)
                entry["C_gain_vs_A_pct"] = round(100 * cg, 2)
        else:
            entry["B_helps"] = False
        entry["complete"] = complete
        same = []                                    # does Explore place exactly as Default? (identical delay, WNS and LUT count)
        for arm in "ABC":
            d = next((r for r in by[arm] if r["seed"] == "Default" and r["status"] == "ok"), None)
            e = next((r for r in by[arm] if r["seed"] == "Explore" and r["status"] == "ok"), None)
            if d and e and all(d.get(k) == e.get(k) for k in ("fastpath_delay_ns", "wns_ns", "whs_ns", "lut", "ff", "fastpath_top50_mean_ns")):
                same.append(arm)
        entry["arms_where_explore_equals_default"] = same
        drows = [r for r in rows if r["design"] == design]               # brief 290: distinct placements by fingerprint, per arm and for the design
        for arm in "ABC":
            entry[arm]["distinct"] = D.summary([r for r in drows if r["arm"] == arm])
        entry["distinct"] = D.summary(drows)
        counted += 1
        helped += int(entry["B_helps"])
        out["designs"][design] = entry
    out["distinct"] = D.summary(rows)
    out["designs_with_runs"] = counted
    out["designs_where_B_helps"] = helped
    out["pblock_helps"] = helped >= 2
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--build", default=str(ROOT / "build" / "248_pblock"))
    ap.add_argument("--out", default=str(ROOT / "results" / "248_pblock"))
    a = ap.parse_args()
    build, out = Path(a.build), Path(a.out)
    rows = []
    for design in DESIGNS:
        for arm in "ABC":
            for seed in SEEDS:
                wd = build / design / f"{arm}_{seed}"
                if not wd.exists():
                    continue
                rows.append(run_row(design, arm, seed, wd))
                dst = out / "raw" / design / f"{arm}_{seed}"
                dst.mkdir(parents=True, exist_ok=True)
                for f in KEEP:
                    if (wd / f).exists():
                        shutil.copy2(wd / f, dst / f)
                if (wd / "fastpath_top50.rpt").exists():                    # 0.3 to 0.5 MB of text each: kept gzipped
                    with (wd / "fastpath_top50.rpt").open("rb") as fi, gzip.open(dst / "fastpath_top50.rpt.gz", "wb", 9) as fo:
                        shutil.copyfileobj(fi, fo)
                    (dst / "fastpath_top50.rpt").unlink(missing_ok=True)
                if (wd / "vivado.log").exists():          # the log is the only evidence of an error; keep its first errors only
                    errs = [ln for ln in (wd / "vivado.log").read_text(errors="replace").splitlines() if ln.startswith(("ERROR:", "CRITICAL WARNING:"))][:20]
                    (dst / "errors.txt").write_text("\n".join(errs) + "\n")
    D.mark_duplicates(rows)                          # brief 290: duplicate_of on a run whose fingerprint equals an earlier setting's (same design and arm)
    for r in rows:                                   # latency in clocks is unchanged by construction; check the register count against arm A, same design and seed
        a = next((x for x in rows if x["design"] == r["design"] and x["arm"] == "A" and x["seed"] == r["seed"] and x["status"] == "ok"), None)
        if r["status"] == "ok" and a:
            r["ff_equals_arm_A"] = r["ff"] == a["ff"]
            r["lut_minus_arm_A"] = r["lut"] - a["lut"]
    inputs = {}
    for design in DESIGNS:
        sy = build / design / "synth"
        if not (sy / "synth_utilization_hier.rpt").exists():
            continue
        need = lut_need(design)
        inputs[design] = {"lut_need": need, "cells": DESIGNS[design]["cells"], "clocks": DESIGNS[design]["clocks"], "start": DESIGNS[design]["start"],
                          "end": DESIGNS[design]["end"], "region_B": region_for(need, 1.0), "region_C": region_for(need, 1.5)}
        dst = out / "raw" / design / "synth"
        dst.mkdir(parents=True, exist_ok=True)
        for f in ("synth_utilization_hier.rpt", "cell_counts.json", "clock.xdc", "synth.tcl"):
            if (sy / f).exists():
                shutil.copy2(sy / f, dst / f)
    (out / "design_inputs.json").write_text(json.dumps(inputs, indent=1) + "\n")
    (out / "runs.json").write_text(json.dumps(rows, indent=1) + "\n")
    cols = ["design", "arm", "seed", "status", "fastpath_delay_ns", "fastpath_top50_mean_ns", "wns_ns", "whs_ns", "fmax_est_mhz", "lut", "ff", "build_seconds", "ff_equals_arm_A", "lut_minus_arm_A", "pblock_assigned_roots", "fingerprint", "duplicate_of", "error"]
    with (out / "summary.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    dec = decide(rows)
    (out / "decision.json").write_text(json.dumps(dec, indent=1) + "\n")
    print(json.dumps(dec, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
