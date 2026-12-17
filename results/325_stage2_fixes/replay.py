#!/usr/bin/env python3
"""Brief 325: replay the stage 2 RTL-record fix over the three stop records that ended on ``rtl: did not run``. A replay of saved records, not a live run.

    python3 results/325_stage2_fixes/replay.py        (from the repo root; writes results/325_stage2_fixes/replay.json)

What a record holds: ``stop_detail.last_fails`` (the failing lines of the last visit) and the visit counts. All three have exactly one failing line, the rtl one, so lint,
standards, constants and simulation passed on that visit and the gates record had no RTL stage run. It does not hold the RTL or the build directory, so what the
elaboration would have found is not known: the replay runs ``agent.graph.run.ensure_rtl_record`` twice on the recorded state, once with an elaboration that passes and
once with one that fails, and says which stops change under each. Records: 310 p4 r3 (results/310_failed_pilots_rerun) and, when brief 324's records are present (PR 454),
324 p5 r3 and p6 r3 (results/324_p5r3_p6r3_rerun).
"""
from __future__ import annotations

import dataclasses
import json
from pathlib import Path

from agent.graph import run as gr
from agent.graph.stages import MACHINE, exit_check

HERE = Path(__file__).resolve().parent
RES = HERE.parent
RECORDS = [("p4_fir_dsp r3 (310)", RES / "310_failed_pilots_rerun" / "p4_fir_dsp" / "run3" / "run_record.json"),
           ("p5_async_fifo r3 (324)", RES / "324_p5r3_p6r3_rerun" / "p5_async_fifo" / "run3" / "run_record.json"),
           ("p6_glitchfree_mux r3 (324)", RES / "324_p5r3_p6r3_rerun" / "p6_glitchfree_mux" / "run3" / "run_record.json")]
NO_RTL = {"stages": {"rtl": {"ran": False, "gates": {}}}}
WITH_RTL = {"stages": {"rtl": {"ran": True, "gates": {"rtl_methodology_no_critical": True}}}}
RTL_ONLY = dataclasses.replace(MACHINE[2], gates=("stage_rtl",))


class Rt:
    last_build_output = ""


def replay_one(label: str, path: Path) -> dict:
    if not path.is_file():
        return {"run": label, "note": f"record not present in this tree ({path.relative_to(RES.parent)})"}
    r = json.loads(path.read_text())
    sd = r.get("stop_detail") or {}
    fails = list(sd.get("last_fails") or [])
    only_rtl = len(fails) == 1 and fails[0].startswith("rtl: did not run")
    out = {"run": label, "stop_recorded": r.get("stop"), "visits_recorded": r.get("visits"), "last_fails_recorded": fails, "only_the_rtl_line": only_rtl}
    if not only_rtl:
        out["note"] = "the last visit failed on more than the rtl line: not replayed"
        return out
    for name, builds in (("elaboration passes", lambda rt, until, variant="base": {"build": {"ok": True}, "gates": WITH_RTL}),
                         ("elaboration fails", None)):
        ev = {"lint": {"ok": True}, "simulate": {"ok": True}, "gates_base": NO_RTL}
        rt = Rt()
        if builds is None:
            def builds(rt, until, variant="base"):
                rt.last_build_output = "ERROR: [Synth 8-439] module 'x' not found"
                return {"build": {"ok": False}, "gates": NO_RTL}
        calls = []
        gr._build, saved = (lambda rt, until, variant="base": (calls.append(until), builds(rt, until, variant))[1]), gr._build
        try:
            gr.ensure_rtl_record(rt, ev, False)
        finally:
            gr._build = saved
        ok, why = exit_check(RTL_ONLY, ev)
        out[name] = {"harness_builds": calls, "stage_rtl_gate_passes": ok, "failing_line": why[0] if why else None}
    out["reading"] = ("the harness now builds until rtl on that visit; if the elaboration passes the gate passes and this stop line cannot recur; "
                      "if it fails the line carries the error and names build(until=\"rtl\")")
    return out


if __name__ == "__main__":
    rows = [replay_one(a, b) for a, b in RECORDS]
    (HERE / "replay.json").write_text(json.dumps(rows, indent=1) + "\n")
    for x in rows:
        print(x["run"], "->", x.get("note") or {k: v["stage_rtl_gate_passes"] for k, v in x.items() if isinstance(v, dict) and "stage_rtl_gate_passes" in v})
