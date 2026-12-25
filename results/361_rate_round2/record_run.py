#!/usr/bin/env python3
"""Brief 361: one finished run's record (333's recorder, repaired). Usage (from the worktree root): record_run.py <pilot|bench> <id> <k> [<run dir>]

Keeps the run's records under results/361_rate_round2/records/<id>_r<k>/ (private prompt text cut, as 327's redact.py), writes run_record.json with the
pre-registered primary and secondary outcomes, the 327 trace counts of the customer's statements (carried/changed/lost), the 332 customer gate, and, for a
benchmark task, the benchmark's own grader result on the run's final rtl/. No model is used and nothing here produces a score from a model.

Changes against results/333_rate_baseline/record_run.py (333's file and records are not edited):
- the grader's own ``grade`` (passed, failed, not graded), ``built``, ``error``, ``design_fault``, ``reason`` and ``replaced_modules`` are carried. A run
  "not graded" has ``grader_pass`` null, and ``bench_success`` null when its own gates passed (false when they did not: both parts are needed);
- at the stage 9 pause of a run made before brief 355 (no ``paused.approval`` in summary.json), the waiting visit is counted for stage 9 by the agent's own
  ``pending_visit`` and ``gates_last``, from a copy of the run's checkpoint. Other stages stay as summary.json has them;
- ``R361_COMMIT`` must name the agent commit: there is no default;
- run_record.json passes through the same cut of private prompt wording as the other kept files (333's did not: one record was cut by hand).

Environment: R361_COMMIT (needed), R361_OUT (default results/361_rate_round2), R361_LOGS (where the run's log and peak are read, default runs/_logs),
R361_SCORE_LOCK (the grader's lock, default runs/_logs/score.lock: live runs score one at a time).
"""
from __future__ import annotations
import fcntl, json, os, re, shutil, sqlite3, subprocess, sys, tempfile
from pathlib import Path

PAUSE_STOP = "paused: awaiting the owner's approval to program the board"
STAGE9 = "configuration-and-debug"


def saved_state(run: Path) -> dict | None:
    """The last checkpoint's state, read from a copy of the run's checkpoint database (the run folder is only read)."""
    from langgraph.checkpoint.sqlite import SqliteSaver
    if not (run / "checkpoints.sqlite").is_file():
        return None
    with tempfile.TemporaryDirectory() as t:
        for x in run.glob("checkpoints.sqlite*"):
            shutil.copyfile(x, Path(t) / x.name)
        con = sqlite3.connect(Path(t) / "checkpoints.sqlite")
        saved = list(SqliteSaver(con).list(None, limit=1))
        con.close()
    return saved[0].checkpoint["channel_values"] if saved else None


def gates_at_pause(summary: dict, run: Path) -> tuple[dict | None, str]:
    """(``gates_last``, where its stage 9 entry comes from). Only a hardware pause recorded by code from before brief 355 is recomputed."""
    was = summary.get("gates_last")
    paused = summary.get("paused") or {}
    if not str(summary.get("stop") or "").startswith(PAUSE_STOP) or "approval" in paused:
        return was, "summary"
    state = saved_state(run)
    if state is None:
        raise SystemExit(f"{run}: paused at stage 9 by code from before brief 355 and no checkpoint to read the waiting visit from: not scored")
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from agent.graph import run as gr
    visit = gr.pending_visit(state, {"hardware": True})
    if visit is None:
        return was, "summary: no visit is waiting"
    return {**(was or {}), STAGE9: gr.gates_last({**state, "pending_visit": visit})[STAGE9]}, "checkpoint: the waiting visit (brief 355)"


def grader_record(score: dict | None, returncode: int, output: str) -> dict:
    """The run record's ``grader`` block from the grader's JSON (None when it wrote none)."""
    if score is None:
        return {"grade": "not graded", "pass": False, "tests": 0, "tests_passed": 0, "failed": [], "reason": f"scorer rc {returncode}: {output[-300:]}"}
    tests = score.get("tests") or {}
    grade = score.get("grade") or (("passed" if score.get("pass") else "failed") if tests else "failed" if score.get("design_fault") else "not graded")
    out = {"grade": grade, "pass": grade == "passed", "built": score.get("built"), "tests": len(tests), "tests_passed": sum(1 for v in tests.values() if v is True),
           "failed": sorted(x for x, v in tests.items() if v is not True)[:12]}
    for x in ("error", "design_fault", "reason"):
        if score.get(x):
            out[x] = str(score[x])[:600]
    if score.get("replaced_modules"):
        out["replaced_modules"] = score["replaced_modules"]
    return out


def bench_outcome(rec: dict) -> tuple[bool | None, bool | None]:
    """(``grader_pass``, ``bench_success``). Null means not graded: never counted as a failed design."""
    g = rec["grader"]
    if g["grade"] == "not graded":
        return None, (None if rec["primary_success"] else False)
    ok = bool(g["grade"] == "passed" and g.get("tests") and g.get("tests_passed") == g.get("tests") and rec["timing_met"] and rec["bitstream_built"])
    return ok, bool(rec["primary_success"] and ok)


def redact(tx: str) -> str:
    """``tx`` with the private prompt wording that 333 found in records cut out."""
    MARK = "[register-map question text omitted: private prompt]"
    t2 = re.sub(r"Please confirm the register map \(offset.{0,160}?SCRATCH registers\.", MARK, tx, flags=re.S)
    t2 = re.sub(r"The model\s+and\s+the\s+RTL\s+need\s+an\s+integer\s+number\s+of\s+clock\s+cycles", "[integer-clock-cycles question wording omitted: private prompt]", t2)  # found in p3 r2 by leak_scan (21 Dec)
    t2 = re.sub(r"What is the register map: the offset, width, reset value and access.{0,200}?host interface\?", "[register-map question text omitted: private prompt]", t2, flags=re.S)  # found in t1_lfsr_dice r1 by leak_scan (21 Dec)
    t2 = re.sub(r"the request\s+names\s+a\s+host-visible\s+interface\s+but\s+gives\s+no\s+register\s+offsets.{0,120}?never\s+invented", "[register-map reason omitted: private prompt]", t2, flags=re.S)
    t2 = re.sub(r"registers\.map has registers at offsets the answered register map does not list", "[register-map reason wording omitted: private prompt]", t2)  # found in t2_pdm_vu r1 by leak_scan (22 Dec)
    t2 = re.sub(r"What\s+is\s+the\s+register\s+map\s*\(offset,.{0,160}?start\s+command\s+given\?", "[register-map question text omitted: private prompt]", t2, flags=re.S)  # found in t2_qspi_sfdp r1 of round 2 by leak_scan (24 Dec)
    return t2


def main() -> None:
    kind, did, k = sys.argv[1], sys.argv[2], sys.argv[3]
    name = f"{did}_r{k}"
    agent_commit = os.environ.get("R361_COMMIT")
    if not agent_commit:
        sys.exit("R361_COMMIT is not set: a record names the agent commit its run used")
    OUT = Path(os.environ.get("R361_OUT", "results/361_rate_round2")) / "records" / name
    LOGS = Path(os.environ.get("R361_LOGS", "runs/_logs"))
    LOGP = LOGS / f"{name}.log"
    log = LOGP.read_text().splitlines() if LOGP.exists() else []
    def logval(key):
        v = [l.split("=", 1)[1] for l in log if l.startswith(key + "=")]
        return v[-1] if v else None
    if len(sys.argv) > 4:
        run = Path(sys.argv[4])
    else:
        ids = [m.group(1) for l in log for m in [re.search(r'"run_id":\s*"([0-9-]+-[0-9a-f]+)"', l)] if m]
        if not ids:
            sys.exit(f"no run_id in {LOGP}")
        run = Path("runs") / ids[-1]
    design = run / name
    S = json.loads((run / "summary.json").read_text())
    calls = [json.loads(l) for l in (run / "claude_code_calls.jsonl").read_text().splitlines() if l.strip()] if (run / "claude_code_calls.jsonl").exists() else []
    mc = [json.loads(l) for l in (run / "model_calls.jsonl").read_text().splitlines() if l.strip()] if (run / "model_calls.jsonl").exists() else []
    b = design / "build"
    stop = str(S.get("stop") or "")
    gates, gates_source = gates_at_pause(S, run)
    rec = {"kind": kind, "design": did, "run": int(k), "run_id": run.name, "agent_commit": agent_commit, "stop": S.get("stop"), "stop_detail": S.get("stop_detail"),
           "stages_visited": S.get("stages_visited"), "visits": {str(s): S["stages_visited"].count(s) for s in sorted(set(S.get("stages_visited") or []))},
           "truncated_calls": S.get("truncated_calls"), "turns": S.get("turns"), "wall_s_agent": S.get("wall_s"), "harness_fault": S.get("harness_fault"),
           "plan_cost_estimate_usd": round(sum(c.get("plan_cost_estimate_usd") or 0 for c in calls), 4), "cc_calls": len(calls), "tokens": S.get("tokens"),
           "gates_last": gates, "gates_last_source": gates_source,
           "reached_stage9_pause": stop.startswith("paused: awaiting the owner's approval to program"),
           "all_stage_gates_pass": all((gates or {"x": False}).values()),
           "api_key_source": sorted({str((c.get("init") or {}).get("apiKeySource")) for c in calls if c.get("init")}),
           "cli_versions": sorted({str(c.get("claude_code_version")) for c in calls}),
           "model_call_endpoints": sorted({str(c.get("endpoint")) for c in mc}),
           "usage_before_pct": logval("usage_before_launch"), "usage_after_pct": logval("usage_after"),
           "slot_line": next((l for l in log if l.startswith("slot ")), None), "start_line": next((l for l in log if l.startswith("start ")), None),
           "exit_line": next((l for l in reversed(log) if l.startswith("exit ")), None)}
    pk = LOGS / f"{name}.peak"
    rec["vivado_scope_peak_gib"] = round(int(pk.read_text()) / 2**30, 2) if pk.exists() else None
    rec["bitstream_built"] = bool(list(b.glob("base/*.bit"))) if b.exists() else False
    gj = None
    if (b / "base/gates.json").exists():
        gj = json.loads((b / "base/gates.json").read_text())
        rec["final_gates_json"] = {"pass": gj.get("pass"), "first_failed_stage": gj.get("first_failed_stage"), "failed_gates": [x for x, v in (gj.get("gates") or {}).items() if not v]}
    t = b / "base/timing_summary.rpt"
    if t.exists():
        m = re.search(r"WNS\(ns\).*?\n.*?\n\s*(-?[\d.]+)\s+(-?[\d.]+)\s+\d+\s+\d+\s+(-?[\d.]+)", t.read_text(), re.S)
        rec["wns_ns"], rec["tns_ns"], rec["whs_ns"] = (float(m.group(1)), float(m.group(2)), float(m.group(3))) if m else (None, None, None)
    # the first failing stage visit, per-visit results, report-gate blocks, and the stage reached
    tj = run / "trace.jsonl"
    rows = [json.loads(l) for l in tj.read_text().splitlines() if l.strip()] if tj.exists() else []
    vis = [{"stage": r["stage"], "n": r["n"], "visit": r["visit"], "passed": r["passed"]} for r in rows if r.get("event") == "stage_end"]
    rec["stage_visit_results"] = vis
    rec["first_failed_visit"] = next((v for v in vis if not v["passed"]), None)
    rec["report_gate_blocks"] = [{"stage": e.get("stage"), "visit": e.get("visit"), "codes": e.get("codes")} for e in (S.get("routing_events") or []) if e.get("event") == "report_gates_checked" and e.get("blocked")]
    rec["failed_gates_last"] = sorted(x for x, v in (gates or {}).items() if not v)
    rec["stage_reached"] = max(S.get("stages_visited") or [None], key=lambda x: -1 if x is None else x)
    # 332: the customer-requirements gate
    cg = b / "trace/customer_gate.json"; cl = b / "trace/customer_ledger.json"
    rec["customer_gate"] = json.loads(cg.read_text()) if cg.exists() else None
    if cl.exists():
        L = json.loads(cl.read_text())["entries"]
        rec["customer_ledger"] = {"entries": len(L), "by_kind": {x: sum(1 for e in L if e["kind"] == x) for x in sorted({e["kind"] for e in L})}}
    tr = b / "trace/trace.json"
    rec["customer_reqs_events"] = [{x: e.get(x) for x in ("event", "stage", "visit", "codes")} for e in (S.get("routing_events") or []) if "customer" in json.dumps(e)][:10]
    rec["customer_reqs_failed_visits_added"] = sum(1 for e in (S.get("routing_events") or []) if "customer_reqs" in json.dumps(e) and e.get("blocked", True) is not False and "fail" in json.dumps(e))
    # keep the records
    OUT.mkdir(parents=True, exist_ok=True)
    for f in ("summary.json", "model_calls.jsonl", "claude_code_calls.jsonl", "role_usage.jsonl", "config.json"):
        if (run / f).exists(): shutil.copy(run / f, OUT / f)
    if LOGP.exists(): shutil.copy(LOGP, OUT / "agent_stdout.log")
    for f in ("trace/trace.md", "trace/trace.json", "trace/customer_ledger.json", "trace/customer_gate.json", "verif/verif_gates.json", "base/timing_summary.rpt", "base/utilization.rpt", "base/gates.json", "bringup_ready.json"):
        if (b / f).exists(): shutil.copy(b / f, OUT / f.replace("/", "__"))
    D = OUT / "design"
    for rel in ("spec.yaml", "spec.md", "REQUIREMENTS_NEEDED.md", "verif/testplan.yaml", "design.xdc", "build.yaml"):
        if (design / rel).exists():
            (D / Path(rel).parent).mkdir(parents=True, exist_ok=True); shutil.copy(design / rel, D / rel)
    for sub, exts in (("rtl", (".sv", ".v", ".vhd")), ("tests", (".py", ".sv")), ("verif", (".py", ".sv"))):
        if (design / sub).is_dir():
            for f in sorted((design / sub).rglob("*")):
                if f.is_file() and f.suffix in exts and "checkers" not in f.parts or (f.is_file() and f.suffix in exts and sub == "verif"):
                    (D / f.relative_to(design)).parent.mkdir(parents=True, exist_ok=True); shutil.copy(f, D / f.relative_to(design))
    # redact: private prompt text is cut from the kept copies (as 327's redact.py)
    md = D / "spec.md"
    if md.exists():
        tx = md.read_text(); i = tx.find("## Data files supplied with this request")
        if i >= 0: md.write_text(tx[:i].rstrip() + "\n")
    for f in list(OUT.glob("*.json")) + list(OUT.glob("*.jsonl")) + list(OUT.glob("*.log")) + [D / "spec.yaml"]:
        if f.exists() and f.name != "run_record.json":
            tx = f.read_text(); t2 = redact(tx)
            if t2 != tx: f.write_text(t2)
    # 327 trace of the customer's statements (the request and each oracle answer): carried, changed, lost
    for f in ("summary.json", "role_usage.jsonl"):
        pass
    req = Path(f"pilots/209/{did}/spec.md") if kind == "pilot" else Path(f"benchmark/tasks/{did}/spec.md")
    if kind == "pilot":
        hid = Path(f"results/227_requirements_readiness/pilot_hidden_specs/{did}.md")
    else:
        hid = OUT / "_no_hidden.md"; hid.write_text("")
    tp = subprocess.run([sys.executable, "-m", "tools.requirement_trace.trace", "--run", str(OUT), "--request", str(req), "--hidden", str(hid), "--out", str(OUT / "trace327")],
                        capture_output=True, text=True, env={**os.environ, "PYTHONPATH": "."})
    if tp.returncode == 0:
        c = json.loads((OUT / "trace327/counts.json").read_text())
        rec["customer_statements_327"] = {x: c.get(x) for x in ("stated", "carried", "changed", "lost", "not_elicited", "items_given", "items_verbatim", "items_paraphrased", "items_dropped")}
    else:
        rec["customer_statements_327"] = {"error": tp.stderr[-300:]}
    if kind == "bench":
        hid.unlink(missing_ok=True)
    # benchmark: the benchmark's own grader on the final rtl/ (hidden tests; light lock, one at a time)
    if kind == "bench":
        rec["grader"] = {"grade": "failed", "pass": False, "tests": 0, "tests_passed": 0, "failed": [], "design_fault": "the run wrote no rtl/"}
        if (design / "rtl").is_dir():
            sj = OUT / "grader_score.json"; sj.unlink(missing_ok=True)
            Path("runs/_logs").mkdir(parents=True, exist_ok=True)
            with open(os.environ.get("R361_SCORE_LOCK", "runs/_logs/score.lock"), "w") as lk:
                fcntl.flock(lk, fcntl.LOCK_EX)
                r = subprocess.run([sys.executable, "benchmark/tools/run_task.py", f"benchmark/tasks/{did}", "--rtl", str(design / "rtl"), "--json", str(sj)], capture_output=True, text=True)
            rec["grader"] = grader_record(json.loads(sj.read_text()) if sj.exists() else None, r.returncode, r.stderr or r.stdout)
    # the pre-registered primary outcome
    # brief 396: a run whose own gates passed with findings open (a failing test taken out of the gate) is counted apart, never as a plain pass
    rec["findings_open"] = int((S.get("judge") or {}).get("findings_open") or 0)
    rec["primary_success"] = bool(not rec["findings_open"] and rec["reached_stage9_pause"] and rec["all_stage_gates_pass"] and (rec.get("final_gates_json") or {}).get("pass") is True
                                  and (rec.get("customer_gate") or {}).get("ok", True) is not False)
    rec["timing_met"] = (rec.get("wns_ns") is not None and rec["wns_ns"] >= 0 and (rec.get("whs_ns") is None or rec["whs_ns"] >= 0))
    if kind == "bench":
        rec["grader_pass"], rec["bench_success"] = bench_outcome(rec)
        if rec["grader"]["grade"] == "not graded":
            print(f"NOT GRADED: {name}: look before counting it: {rec['grader'].get('reason') or rec['grader'].get('error')}", file=sys.stderr)
    rec["stop_class"] = None      # set by hand after diagnosis
    if (OUT / "run_record.json").exists():
        old = json.loads((OUT / "run_record.json").read_text()); rec["stop_class"] = old.get("stop_class")
    (OUT / "run_record.json").write_text(redact(json.dumps(rec, indent=1)) + "\n")   # the stop line can quote a failing gate's prompt wording
    print(json.dumps({x: rec.get(x) for x in ("design", "run", "stop", "primary_success", "bench_success", "visits", "wall_s_agent", "plan_cost_estimate_usd", "wns_ns", "whs_ns", "usage_before_pct", "usage_after_pct")}))


if __name__ == "__main__":
    main()
