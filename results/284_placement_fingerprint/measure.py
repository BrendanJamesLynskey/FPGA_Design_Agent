#!/usr/bin/env python3
"""Brief 284, part 3: which placer settings give the same placement? Out of context, xc7a100tcsg324-1, Vivado 2026.1, one thread.

    python3 results/284_placement_fingerprint/measure.py <work dir> [--only <fixture>,...]

Each fixture is an ip_lib block (flow/ipchar.py's sources and generics). It is synthesised once (out of context, clock on port clk) into a
post-synthesis checkpoint; every setting then runs from that checkpoint through the closure runner (flow/closure_recipe_run.py: opt, place, phys,
route, with the fingerprint dumps of flow/placement_id.tcl). The caller holds a heavy slot. Finished runs are kept and skipped on a rerun.
Writes <work dir>/measure.json (one row per run) and a progress line per run to the brief's progress log.
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from agent.graph import closure_recipes as R          # noqa: E402
from flow import closure_recipe_run as CR              # noqa: E402
from flow import ipchar, tournament as T               # noqa: E402

PART = "xc7a100tcsg324-1"
PROGRESS = Path("/home/brendan/Claude_sandbox/_handoff/fpga_agent/progress/284.log")
PEAK_G = 4.0

FIXTURES = {
    # name: (block, variant, params, clock_ns, settings)
    "udp_tx": ("ipv4_udp_tx", "lutram", {"MAX_PAYLOAD": 8972, "CSUM": 1, "TTL": 64}, 8.0, "all"),
    "fir16": ("fir", "lut_mult", {"TAPS": 16, "DATA_W": 16, "COEF_W": 16, "FOLD": 4}, 4.0, "all"),
    # the largest committed block (about 12 000 LUTs), default setting only, at a relaxed clock so that the run is a timing of the fingerprint and not a closure fight
    "fir64_8ns": ("fir", "lut_mult", {"TAPS": 64, "DATA_W": 12, "COEF_W": 12, "FOLD": 16}, 8.0, "default"),
}

SETTINGS = {
    "default": R.ImplPlan(),
    "default_again": R.ImplPlan(),                                          # determinism: the same setting twice
    "place_Explore": R.ImplPlan(directives=(("place", "Explore"),)),
    "place_WLDrivenBlockPlacement": R.ImplPlan(directives=(("place", "WLDrivenBlockPlacement"),)),
    "place_ExtraNetDelay_high": R.ImplPlan(directives=(("place", "ExtraNetDelay_high"),)),
    "opt_ExploreWithRemap+place_ExtraNetDelay_high": R.ImplPlan(directives=(("opt", "ExploreWithRemap"), ("place", "ExtraNetDelay_high"))),
}


def log(msg: str) -> None:
    PROGRESS.parent.mkdir(parents=True, exist_ok=True)
    with PROGRESS.open("a") as f:
        f.write(time.strftime("%F %T") + " " + msg + "\n")
    print(msg, flush=True)


def synth(name: str, block: str, variant: str, params: dict, clock_ns: float, wd: Path) -> Path:
    dcp = wd / "post_synth.dcp"
    if dcp.exists():
        return dcp
    wd.mkdir(parents=True, exist_ok=True)
    import yaml
    from flow import ipvariants as iv
    y = yaml.safe_load((iv.IP / block / "ip.yaml").read_text())
    srcs = " ".join("{" + s + "}" for s in ipchar.sources(y))
    full = iv.point(block, params, variant)
    gen = " ".join("{" + f"{k}=" + (f'"{v}"' if isinstance(v, str) else str(v)) + "}" for k, v in full.items())
    (wd / "clock.xdc").write_text(f"create_clock -period {clock_ns} -name clk [get_ports clk]\n")
    (wd / "synth.tcl").write_text(
        "set_param general.maxThreads 1\nset_param synth.maxThreads 1\nset t0 [clock seconds]\ncreate_project -in_memory -part " + PART + "\n"
        f"read_verilog -sv [list {srcs}]\nread_xdc -mode out_of_context {{{wd}/clock.xdc}}\n"
        f"synth_design -top {y['top']} -part {PART} -mode out_of_context -generic [list {gen}]\n"
        f"write_checkpoint -force {{{dcp}}}\nset f [open {{{wd}/synth_done.txt}} w]; puts $f [expr {{[clock seconds] - $t0}}]; close $f\n")
    t0 = time.time()
    subprocess.run(T._child_cmd(wd / "synth.tcl", wd / "synth.log", PEAK_G + 1), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3 * 3600)
    if not dcp.exists():
        raise SystemExit(f"synthesis of {name} failed: see {wd / 'synth.log'}")
    log(f"measure: {name} synthesised in {time.time() - t0:.0f} s")
    return dcp


def main() -> int:
    work = Path(sys.argv[1]).resolve()
    only = set(sys.argv[sys.argv.index("--only") + 1].split(",")) if "--only" in sys.argv else set(FIXTURES)
    out_f = work / "measure.json"
    rows = json.loads(out_f.read_text()) if out_f.exists() else []
    done = {(r["fixture"], r["setting"]) for r in rows if r.get("status") == "ok"}
    for name, (block, variant, params, clock_ns, which) in FIXTURES.items():
        if name not in only:
            continue
        dcp = synth(name, block, variant, params, clock_ns, work / name)
        todo = [s for s in SETTINGS if which == "all" or s == which]
        for i, s in enumerate(todo, 1):
            if (name, s) in done:
                continue
            t0 = time.time()
            r = CR.run_one(SETTINGS[s], dcp, work / name / s, PEAK_G, clock_ns)
            r = {"fixture": name, "block": block, "variant": variant, "params": params, "setting": s, **{k: v for k, v in r.items() if k != "plan"}}
            rows = [x for x in rows if (x["fixture"], x["setting"]) != (name, s)] + [r]
            out_f.write_text(json.dumps(rows, indent=1) + "\n")
            pid = (r.get("placement_id") or {}).get("route") or {}
            log(f"measure: {name} {s} [{i} of {len(todo)}]: {r['status']} WNS {r.get('wns_ns')} placement {str(pid.get('placement_sha256'))[:12]} "
                f"cells {pid.get('cells')} nets {pid.get('nets')} in {time.time() - t0:.0f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
