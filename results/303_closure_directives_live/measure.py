#!/usr/bin/env python3
"""Brief 303: the closure search's three placer directives, built for real on two designs that miss timing.

    python3 results/303_closure_directives_live/measure.py <work dir> [--slot-text "<text>"]

The caller holds ONE heavy slot (build.sh takes it). Each design is synthesised once (out of context, clock on port clk, Vivado 2026.1,
xc7a100tcsg324-1) into a post-synthesis checkpoint. Every arm then runs through the closure search's own runner, flow.closure_recipe_run.run_one
(opt, place, phys_opt, route with the placement-fingerprint dumps), with the plan the search would build for that candidate
(agent.graph.closure_recipes.apply_recipe of ``impl_directive``, step place; for the baseline the empty ImplPlan). The runner starts Vivado from the
checkpoint every time, so there is no build cache to switch off (FDA_BUILD_CACHE=0 is set as well, as the brief asks). Each Vivado child runs in a
named systemd scope whose peak memory is polled every 2 s. Finished runs are kept and skipped on a rerun. Writes <work dir>/measure.json.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "results" / "284_placement_fingerprint"))
os.environ["FDA_BUILD_CACHE"] = "0"
from agent.graph import closure_recipes as R          # noqa: E402
from agent.graph import closure_search as CS          # noqa: E402
from flow import closure_recipe_run as CR              # noqa: E402
from flow import tournament as T                       # noqa: E402
import measure as M284                                 # noqa: E402  (results/284: its synth() is reused unchanged)

PROGRESS = Path("/home/brendan/Claude_sandbox/_handoff/fpga_agent/progress/303.log")
M284.PROGRESS = PROGRESS
PEAK_G = 4.0

FIXTURES = {
    # name: (block, variant, params, clock_ns)
    "fir16": ("fir", "lut_mult", {"TAPS": 16, "DATA_W": 16, "COEF_W": 16, "FOLD": 4}, 4.0),
    "udp_tx_6p5ns": ("ipv4_udp_tx", "lutram", {"MAX_PAYLOAD": 8972, "CSUM": 1, "TTL": 64}, 6.5),
}
ARMS = ["baseline"] + list(CS.PLACE_CANDIDATES)          # Explore, AltSpreadLogic_high, ExtraNetDelay_high
# (fixture, arm, build number): the first build of every arm, then the second build of two arms on one design (the (f7) repeat)
JOBS = [(f, a, 1) for f in FIXTURES for a in ARMS] + [("udp_tx_6p5ns", "AltSpreadLogic_high", 2), ("udp_tx_6p5ns", "ExtraNetDelay_high", 2)]
CTX = R.Context(family="7series")


def log(msg: str) -> None:
    PROGRESS.parent.mkdir(parents=True, exist_ok=True)
    with PROGRESS.open("a") as f:
        f.write(time.strftime("%F %T") + " " + msg + "\n")
    print(msg, flush=True)


def plan_for(arm: str) -> R.ImplPlan:
    if arm == "baseline":
        return R.ImplPlan()
    return R.apply_recipe(R.ImplPlan(), "impl_directive", {"step": "place", "directive": arm}, CTX)


def _cg(unit: str) -> Path | None:
    p = subprocess.run(["systemctl", "--user", "show", "-p", "ControlGroup", "--value", unit], capture_output=True, text=True)
    cg = p.stdout.strip()
    return Path("/sys/fs/cgroup" + cg) if cg else None


def poll_peak(unit: str, stop: threading.Event, out: dict) -> None:
    """Peak anonymous memory (memory.stat anon, summed over the scope) and the kernel's memory.peak, polled every 2 s while the scope lives."""
    out.update(anon_mib=0.0, peak_mib=0.0)
    while not stop.is_set():
        cg = _cg(unit + ".scope")
        if cg and (cg / "memory.stat").exists():
            try:
                for ln in (cg / "memory.stat").read_text().splitlines():
                    if ln.startswith("anon "):
                        out["anon_mib"] = max(out["anon_mib"], int(ln.split()[1]) / 1048576)
                pk = cg / "memory.peak"
                if pk.exists():
                    out["peak_mib"] = max(out["peak_mib"], int(pk.read_text()) / 1048576)
            except (OSError, ValueError):
                pass
        stop.wait(2.0)


def run_job(dcp: Path, wd: Path, plan: R.ImplPlan, clock_ns: float, tag: str) -> dict:
    unit = f"b303_{tag}"
    orig = T._child_cmd
    def named(tcl, lg, peak_g):                           # the same command with a unit name so the scope's memory can be read
        c = orig(tcl, lg, peak_g)
        c.insert(c.index("--scope") + 1, f"--unit={unit}")
        return c
    T._child_cmd = named
    mem: dict = {}
    stop = threading.Event()
    th = threading.Thread(target=poll_peak, args=(unit, stop, mem), daemon=True)
    th.start()
    try:
        r = CR.run_one(plan, dcp, wd, PEAK_G, clock_ns, timeout_s=3600)
    finally:
        stop.set(); th.join(); T._child_cmd = orig
    r["scope_anon_peak_mib"], r["scope_memory_peak_mib"] = round(mem.get("anon_mib", 0)), round(mem.get("peak_mib", 0))
    return r


def main() -> int:
    work = Path(sys.argv[1]).resolve()
    out_f = work / "measure.json"
    rows = json.loads(out_f.read_text()) if out_f.exists() else []
    done = {(r["fixture"], r["arm"], r["build"]) for r in rows if r.get("status") == "ok"}
    dcps = {}
    for name, (block, variant, params, clock_ns) in FIXTURES.items():
        dcps[name] = M284.synth(name, block, variant, params, clock_ns, work / name)
    for i, (name, arm, n) in enumerate(JOBS, 1):
        if (name, arm, n) in done:
            continue
        block, variant, params, clock_ns = FIXTURES[name]
        t0 = time.time()
        r = run_job(dcps[name], work / name / f"{arm}_{n}", plan_for(arm), clock_ns, f"{name}_{arm}_{n}")
        r = {"fixture": name, "block": block, "variant": variant, "params": params, "arm": arm, "build": n,
             **{k: v for k, v in r.items() if k != "plan"}, "plan": plan_for(arm).to_dict()}
        rows = [x for x in rows if (x["fixture"], x["arm"], x["build"]) != (name, arm, n)] + [r]
        out_f.write_text(json.dumps(rows, indent=1) + "\n")
        pid = (r.get("placement_id") or {}).get("route") or {}
        log(f"303 measure [{i} of {len(JOBS)}] {name} {arm} #{n}: {r['status']} WNS {r.get('wns_ns')} placement {str(pid.get('placement_sha256'))[:12]} "
            f"in {time.time() - t0:.0f} s, scope anon peak {r['scope_anon_peak_mib']} MiB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
