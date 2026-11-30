#!/usr/bin/env python3
"""Brief 248: run the arms x seeds of one design, one place-and-route at a time, from the design's post-synthesis checkpoint (prepare.py).

    python3 -m tools.pblock248.run_matrix <design> [--arms A B C] [--seeds ...] [--peak-g 4] [--dry-run]

The implementation Tcl is ``closure_recipes.render_impl_tcl`` unchanged (the pblock lines are the recipe's own); this script only appends the fast-path
timing report and a pblock check after the last line, and runs each job in its own memory-capped scope (one thread, nice 15). The caller holds a heavy slot.
A run whose ``done.txt`` exists is skipped, so the matrix resumes after an interruption.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from agent.graph import closure_recipes as R  # noqa: E402
from flow import tournament as T  # noqa: E402
from tools.pblock248.designs import CLOCK_NS, DESIGNS  # noqa: E402
from tools.pblock248.plans import SEEDS, plan_for, region_for  # noqa: E402

BUILD = ROOT / "build" / "248_pblock"


def lut_need(design: str) -> int:
    """The LUTs (Total LUTs, synthesis, hierarchical report) of the fast-path blocks: the capacity the recipe's fit rule is given."""
    rows = {}
    for ln in (BUILD / design / "synth" / "synth_utilization_hier.rpt").read_text().splitlines():
        c = [x.strip() for x in ln.split("|")]
        if len(c) > 11 and c[2] and c[3].isdigit() and c[1] != "Instance":
            rows[c[1]] = int(c[3])
    pats = DESIGNS[design]["cells"]
    need = 0
    for p in pats:
        inst = p[:-2]                                    # "u_dut/u_mold/*" -> "u_dut/u_mold"
        need += rows.get(inst.split("/")[-1], 0)             # the small crossing instances are not rows of the report (they hold 0 or 2 LUTs)
    return need


def measure_tcl(design: str, wd: Path, arm: str) -> list[str]:
    # recursive: the patterns name instances, and the registers of their sub-blocks are part of the path; "NAME =~ u_rx/*" matches the full hierarchical name.
    # One filter expression with ||, so $fp stays a list of cell objects (a Tcl list built with lappend loses the objects and report_timing refuses it).
    alt = " || ".join(f"NAME =~ {p}" for p in DESIGNS[design]["cells"])
    L = [f'set fp [get_cells -quiet -hier -filter {{IS_SEQUENTIAL && ({alt})}}]',
         f'set nleaf [llength [get_cells -quiet -hier -filter {{IS_PRIMITIVE && ({alt})}}]]',
         f"set f [open {wd}/fastpath_cells.txt w]; puts $f \"[llength $fp] $nleaf\"; close $f",
         f"report_timing -from $fp -to $fp -delay_type max -max_paths 50 -nworst 1 -path_type full -file {wd}/fastpath_top50.rpt"]
    if arm in ("B", "C"):
        L += [f"set pb [get_pblocks fast_path]",
              f"set f [open {wd}/pblock_check.txt w]; puts $f \"cells [llength [get_cells -quiet -of_objects $pb]] ranges [get_property GRID_RANGES $pb]\"; close $f"]
    return ["if {[catch {"] + L + [f"}} err]}} {{ set f [open {wd}/measure_error.txt w]; puts $f $err; close $f }}"]


def run_one(design: str, arm: str, seed: str, need: int, peak_g: int, dry: bool) -> dict:
    d = DESIGNS[design]
    wd = BUILD / design / f"{arm}_{seed}"
    wd.mkdir(parents=True, exist_ok=True)
    plan = plan_for(arm, seed, d["cells"], need)
    tcl = R.render_impl_tcl(plan, str(BUILD / design / "synth" / "post_synth.dcp"), str(wd), write_dcp=False)
    # insert the measurement before the closing done.txt line so it counts in the run time (it is a few seconds)
    lines = tcl.splitlines()
    k = max(i for i, ln in enumerate(lines) if "done.txt" in ln)
    lines = lines[:k] + measure_tcl(design, wd, arm) + lines[k:]
    (wd / "run.tcl").write_text("\n".join(lines) + "\n")
    (wd / "plan.json").write_text(json.dumps(plan.to_dict(), indent=1) + "\n")
    if dry or (wd / "done.txt").exists():
        return {"skipped": True}
    for mk in ("done.txt", "measure_error.txt", "fastpath_top50.rpt", "fastpath_cells.txt", "pblock_check.txt"):     # nothing stale from an earlier try
        (wd / mk).unlink(missing_ok=True)
    t0 = time.time()
    subprocess.run(T._child_cmd(wd / "run.tcl", wd / "vivado.log", peak_g), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3 * 3600)
    return {"wall_s": round(time.time() - t0, 1), "done": (wd / "done.txt").exists()}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("design", choices=sorted(DESIGNS))
    ap.add_argument("--arms", nargs="*", default=["A", "B", "C"])
    ap.add_argument("--seeds", nargs="*", default=SEEDS)
    ap.add_argument("--peak-g", type=int, default=5)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    need = lut_need(a.design)
    print(f"{a.design}: fast-path LUT need {need}; regions B {region_for(need, 1.0)} C {region_for(need, 1.5)}", flush=True)
    for seed in a.seeds:                       # seed-major: if the run stops early every arm has the same seeds
        for arm in a.arms:
            print(time.strftime("%H:%M:%S"), a.design, arm, seed, run_one(a.design, arm, seed, need, a.peak_g, a.dry_run), flush=True)
            if (BUILD / "STOP").exists():
                print("STOP file present"); return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
