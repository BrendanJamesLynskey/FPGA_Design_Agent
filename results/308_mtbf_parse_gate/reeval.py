#!/usr/bin/env python3
"""Brief 308: re-run only the post-route CDC-margin gate evaluation on the saved reports of brief 307's stage-9 runs, with the parser before the fix
(flow/cdc_margin.py at the commit the brief branched from) and after it (the working tree). No Vivado, no model. Read-only on the 307 worktree.

    python3 results/308_mtbf_parse_gate/reeval.py <307 worktree> > results/308_mtbf_parse_gate/reeval.json      (run from the worktree root)
"""
from __future__ import annotations

import collections
import copy
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
BASE = "79143bab4"
W307 = Path(sys.argv[1]).resolve()
RUNS = [("p4_fir_dsp", 1, "20261209-224822-312a"), ("p5_async_fifo", 1, "20261210-010945-c829"), ("p5_async_fifo", 2, "20261210-060649-201c"),
        ("p6_glitchfree_mux", 2, "20261210-075631-6c16"), ("p4_fir_dsp", 3, "20261210-094932-b242")]

from flow import cdc_margin as AFTER, gates          # noqa: E402
from agent.graph.stages import MACHINE, exit_check    # noqa: E402

src = subprocess.run(["git", "show", f"{BASE}:flow/cdc_margin.py"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
spec = importlib.util.spec_from_loader("flow.cdc_margin_before", loader=None)
BEFORE = importlib.util.module_from_spec(spec)
exec(compile(src, f"flow/cdc_margin.py@{BASE}", "exec"), BEFORE.__dict__)


def margin(mod, d: Path) -> dict:
    import flow
    saved = sys.modules["flow.cdc_margin"], flow.cdc_margin
    sys.modules["flow.cdc_margin"] = flow.cdc_margin = mod
    try:
        return gates._cdc_margin(d, None, {"part": "xck26-sfvc784-2LV-c"})
    finally:
        sys.modules["flow.cdc_margin"], flow.cdc_margin = saved


out = []
for did, k, rid in RUNS:
    d = W307 / "runs" / rid / f"{did}_r{k}" / "build" / "base"
    rec = json.loads((d / "gates.json").read_text())
    b, a = margin(BEFORE, d), margin(AFTER, d)
    gl = lambda r: [f for f in r["findings"] if f["level"] == "gate"]
    chains = a["mtbf"]["chains"]
    g_rec = rec["stages"]["post_route"]["gates"]["post_route_bus_skew_met"]
    g_after = copy.deepcopy(rec)
    g_after["stages"]["post_route"]["gates"]["post_route_bus_skew_met"] = a["pass"]
    out.append({"design": did, "run": k, "recorded_gate": g_rec, "before_pass": b["pass"], "after_pass": a["pass"],
                "before_gate_findings": len(gl(b)), "after_gate_findings": len(gl(a)),
                "after_gate_finding_kinds": dict(collections.Counter((f["code"], f.get("mtbf")) for f in gl(a)).most_common(5)),
                "chains": len(chains), "chains_with_lower_bound": sum(1 for c in chains if c["mtbf_bound"] == ">"),
                "chains_undefined": sum(1 for c in chains if c["mtbf_years"] is None),
                "stage5_recorded": exit_check(MACHINE[5], {"gates_base": rec})[0], "stage6_recorded_with_new_rule": exit_check(MACHINE[6], {"gates_base": rec})[0],
                "stage5_recomputed": exit_check(MACHINE[5], {"gates_base": g_after})[0], "stage6_recomputed": exit_check(MACHINE[6], {"gates_base": g_after})[0],
                "other_false_post_route_gates": [n for n, v in rec["stages"]["post_route"]["gates"].items() if not v and n != "post_route_bus_skew_met"]})
print(json.dumps(out, indent=1))
