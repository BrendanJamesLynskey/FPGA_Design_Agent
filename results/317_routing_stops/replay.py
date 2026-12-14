#!/usr/bin/env python3
"""Brief 317: replay the new routing and stop text over the nine 310 run records. A replay of saved records, not a live run.

    python3 results/317_routing_stops/replay.py            (from the repo root; writes results/317_routing_stops/replay.json)

What a 310 record holds (results/310_failed_pilots_rerun/<design>/run<k>/summary.json): the stop text, ``stop_detail`` (the last failed gate's stage, visit and
its failing lines, cut at 200 characters), ``gates_last``. It holds no per-visit history, no gate names and no ``fail_stage``. So each replay rebuilds the one
state that matters (the last failed gate and the stage that was refused) from ``stop_detail`` and runs the new code on it:
  * routing: ``stages.route_lines`` / ``classify`` over the recorded lines at the recorded stage, and the visit count the old route met;
  * stop text: ``repair.stop_diagnosis`` over the same state, with the leftovers the old code read (``sig``, ``owners``) put back as they were, so the new
    text is shown to ignore them.
Where a record lacks what the new code needs, the replay says so instead of guessing.
"""
from __future__ import annotations

import json
from pathlib import Path

from agent.graph.repair import stop_diagnosis
from agent.graph.stages import MACHINE, classify, route_failure, route_lines, visit_limit, RUN_LIMITS

HERE = Path(__file__).resolve().parent
SRC = HERE.parent / "310_failed_pilots_rerun"


def one(design: str, run: int) -> dict:
    d = SRC / design / f"run{run}"
    s = json.loads((d / "summary.json").read_text())
    sd = s.get("stop_detail") or {}
    out = {"run": f"{design} r{run}", "stop_recorded": (s.get("stop") or "")[:300], "gates_last_recorded": s.get("gates_last")}
    lf = sd.get("last_failed_gate")
    if not lf or "visited more than" not in (s.get("stop") or ""):
        out["note"] = "no visit-limit stop in this run (it reached the programming pause): nothing to replay"
        return out
    n_fail = int(lf["stage"])
    fails = lf["fails"]
    rows = route_lines(MACHINE[n_fail], fails)
    cause = classify(MACHINE[n_fail], fails)
    target = route_failure(MACHINE[n_fail], cause)
    routed_old = (lf.get("routed_to") or {}).get("stage")
    # the stage the old run refused is the one named in the stop text ("stage N visited more than L times")
    refused = int(sd["stage"])
    out["failed_stage"] = {"stage": n_fail, "name": lf.get("stage_name"), "visit": lf.get("visit"), "lines": len(fails)}
    out["routing_old"] = {"routed_to": routed_old, "refused_stage": refused, "stage_limit": sd.get("limit")}
    out["routing_new"] = {"target_stage": target, "cause": cause,
                          "by_line": [{"stage": r["target"], "cause": r["cause"], "line": r["line"][:90]} for r in rows]}
    out["routing_changed"] = routed_old != target
    # the visit the new route would need: if it is the refused stage, the run would stop on the owner naming (route_exhausted) instead of an unnamed refusal
    if target == refused and target != n_fail:
        out["routing_new"]["note"] = f"stage {target} has no visits left: the run stops there with 'no visits left', naming stage {n_fail}'s line"
    elif routed_old == refused and target != refused:
        out["routing_new"]["note"] = (f"the route no longer goes to stage {refused}: the failure stays with stage {target}; "
                                      "what that stage's further visit finds is not in the record")
    # stop text: the state the old code read, with its leftovers, and the new code's reading of it
    state = {"sig": "rtl:report_gates" if "report gates" in sd.get("gates", [""])[0] else ("rtl:sim|rtl:standards" if "simulate" in sd.get("gates", []) else ""),
             "owners": {r: [""] for r in sd.get("roles", [])}, "repeat": 0, "fails": sd.get("last_fails") or fails,
             "history": [{"n": n_fail, "stage": lf.get("stage_name"), "passed": False, "visit": lf.get("visit"), "fails": fails, "routed_to": lf.get("routed_to")}],
             "evidence": {}}
    ev_assert = sd.get("last_failing_assertion")
    if ev_assert:
        state["evidence"] = {"simulate": {"first_failure": {"test": ev_assert.split(":")[0], "message": [ev_assert.partition(": ")[2][:120]]}}}
    why_new, d_new = stop_diagnosis(refused, int(sd.get("limit") or visit_limit(refused, RUN_LIMITS)), state)
    out["stop_text_new"] = why_new[:400]
    out["stop_gate_old"] = sd.get("gates")
    out["stop_gate_new"] = d_new["gates"]
    out["stop_role_old"] = sd.get("roles")
    out["stop_role_new"] = d_new["roles"]
    out["stop_text_changed"] = (sd.get("gates") != d_new["gates"]) or (sd.get("roles") != d_new["roles"])
    return out


def gates_last_note() -> dict:
    """F12: p4 r1 and r2 carry a stale stage 2 false (310's report: RPT-LL-02 blocked the first visit, later gates passed). The records hold no gate names, so the
    rewrite is shown on the gate named in 310's own report (the report gate), as an assumption."""
    from agent.graph.run import gates_last
    res = {}
    for k in (1, 2):
        s = json.loads((SRC / "p4_fir_dsp" / f"run{k}" / "summary.json").read_text())
        hist = [{"n": i, "stage": MACHINE[i].name, "passed": ok, "gated": True, **({} if ok else {"fail_gates": ["report_gates"], "fails": ["x"]})}
                for i, ok in enumerate(s["gates_last"].values())]
        res[f"p4 r{k}"] = {"recorded": s["gates_last"], "stage_2_if_it_failed_only_on_report_gates": gates_last({"history": hist})[MACHINE[2].name],
                           "stages_all_true_after": all(gates_last({"history": hist}).values())}
    return res


if __name__ == "__main__":
    runs = [one(dsg, k) for dsg in ("p4_fir_dsp", "p5_async_fifo", "p6_glitchfree_mux") for k in (1, 2, 3)]
    out = {"note": "replay of saved 310 records, not a live run; it does not show that any run would have passed",
           "runs": runs, "gates_last_p4": gates_last_note()}
    (HERE / "replay.json").write_text(json.dumps(out, indent=2) + "\n")
    for r in runs:
        print(r["run"], "| routing changed:", r.get("routing_changed"), "| stop text changed:", r.get("stop_text_changed"), "|", r.get("note", ""))
