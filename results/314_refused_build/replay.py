#!/usr/bin/env python3
"""Brief 314: replay the fixed visit counting over the two 310 runs whose builds were refused (p5 r3, p6 r3). A replay of the saved records, not a live run.

    python3 results/314_refused_build/replay.py            (run from the repo root; writes results/314_refused_build/replay.json)

What the saved records hold: per run, the stage entries in order (``stages_visited``), the visit counts, the stop, and the agent's last message with the
stage and visit it was written in. They do not hold per-visit tool results (the run's ``trace.jsonl`` was not kept), so the visits in which a build was
refused cannot all be located. The one that can: the agent's last message names the stage and visit whose builds it says were refused (the same stamp
and wall time as the build before). The replay applies the fixed rule at that visit: when a refusal outlasts the bounded wait, the run stops there as a
harness fault and the visit is given back (agent.graph.run.vivado_busy_stop). Any earlier visit with a refusal would stop the run earlier still, so the
counts below are the most visits each stage could have had under the fix, and they do not say what the run would have found had the wait succeeded.
"""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE.parent / "310_failed_pilots_rerun"
STAGE_NUMBER = {"clarify": 0, "board-and-device-planning": 1, "rtl-design-creation": 2, "constraints": 3}


def replay(design: str) -> dict:
    d = SRC / design / "run3"
    rec = json.loads((d / "run_record.json").read_text())
    summ = json.loads((d / "summary.json").read_text())
    last = summ["last_rtl_message"]
    n, v = STAGE_NUMBER[last["stage"]], int(last["visit"])
    order = rec["stages_visited"]
    before = {str(s): order.count(s) for s in sorted(set(order))}
    # entries in order: the k-th entry of stage n is its k-th visit; the visit named by the agent is the one the refusal stops
    seen, cut = {}, None
    for i, s in enumerate(order):
        seen[s] = seen.get(s, 0) + 1
        if s == n and seen[s] == v:
            cut = i
            break
    kept = order[:cut]                                   # the refused visit is given back: it is not counted
    after = {str(s): kept.count(s) for s in sorted(set(kept))}
    return {"design": design, "run": 3, "run_id": rec["run_id"], "refusals_in_the_run": rec["vivado_busy_refusals"], "distinct_busy_pids": rec["vivado_busy_distinct_pids"],
            "refused_visit_named_by_the_agent": {"stage": n, "stage_name": last["stage"], "visit": v},
            "stop_recorded": rec["stop"].split(";")[0], "visits_recorded": before, "entries_recorded": len(order),
            "visits_under_the_fix_at_most": after, "entries_under_the_fix_at_most": len(kept),
            "visits_not_counted": {k: before[k] - after.get(k, 0) for k in before if before[k] != after.get(k, 0)},
            "stop_under_the_fix": "harness fault, cause vivado_busy (visit not counted), not a stage limit"}


if __name__ == "__main__":
    out = {"note": "replay of saved records, not a live run; it does not show that either run would have passed", "runs": [replay("p5_async_fifo"), replay("p6_glitchfree_mux")]}
    (HERE / "replay.json").write_text(json.dumps(out, indent=2) + "\n")
    for r in out["runs"]:
        print(r["design"], "recorded", r["visits_recorded"], "-> at most", r["visits_under_the_fix_at_most"], "not counted", r["visits_not_counted"])
