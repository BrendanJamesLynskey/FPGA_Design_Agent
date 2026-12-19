"""Brief 339, item 5: replay 333's three paused runs and 332's replay of 327's five runs through the new order and the new ledger rules, offline (no agent run, no model
call, no Vivado).

    .venv/bin/python results/339_gate_answer_timing/replay.py [<333 worktree runs folder>]

Per 333 run (p1 clkmeter r1, p2 bram_rom r1, p4 fir_dsp r1; the records are read-only, in the paused 333 worktree):

* ``timeline``: from the run's LangGraph checkpoints, one row each time the stage, the visit counts, the number of failing lines or whether the interview was known changed.
  It shows when the answers were known (``interview`` true, after the stage-0 gate of visit 1) and what each Clarifier visit was spent on. The ledger itself gained its
  answers only at the stage-2 exit: ``agent/graph/run.py`` at main d4c0326ba called ``_customer_ledger_refresh`` only there (the code, not a record, is the evidence).
* ``ledger``: the ledger rebuilt from spec.md and the interview answers with the new rules (``flow/customer_ledger.py``), by kind, against the ledger the run wrote.
* ``stage0_input``: what the Clarifier is shown on its first visit after the interview (the visit that follows the stage-0 exit): every answer entry with its CUST id,
  and the owed list (``link_gaps``) computed against the spec the run ended with. The spec of that visit is not kept, so the final spec is the stand-in: the owed list
  here is a lower bound on what the visit would have been shown.
* ``gate_problems``: the run's own ``customer_gate.json`` problems split into link problems and test or pass problems, then the link problems under the new rules.

Then 332's replay of 327's five runs is re-run with the new classification and compared with the recorded ``results/332_requirements_gate/replay.json``.
"""
import importlib.util
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from flow import customer_ledger as CL  # noqa: E402

RUNS333 = Path.home() / "Claude_sandbox" / "_worktrees" / "333-rate" / "runs"
PILOTS = {"p1_clkmeter_r1": "20261219-103014-820f", "p2_bram_rom_r1": "20261219-112843-76c0", "p4_fir_dsp_r1": "20261219-114952-caef"}
LINK = re.compile(r"customer requirement (CUST-\d+) has no spec requirement|customer requirement (CUST-\d+) is declined without a reason|names (CUST-\d+) in 'from'")


def timeline(run: Path) -> list[dict]:
    import sqlite3
    from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
    ser = JsonPlusSerializer()
    con = sqlite3.connect(f"file:{run / 'checkpoints.sqlite'}?mode=ro", uri=True)
    rows, last = [], None
    for _cid, t, b in con.execute("select checkpoint_id,type,checkpoint from checkpoints order by checkpoint_id"):
        v = ser.loads_typed((t, b))["channel_values"]
        f = v.get("fails") or []
        key = (v.get("stage"), json.dumps(v.get("visits"), sort_keys=True), len(f), bool(v.get("interview")))
        if key == last:
            continue
        last = key
        rows.append({"stage": key[0], "visits": v.get("visits"), "failing_lines": len(f), "interview_known": key[3],
                     "first_line": (f[0][:110] if f else "")})
    return rows


def pilot(name: str, runid: str, base: Path) -> dict:
    run = base / runid
    design = run / name
    summ = json.loads((run / "summary.json").read_text())
    qs = ((summ.get("questions") or {}).get("questions")) or []
    import tempfile
    import yaml
    spec = yaml.safe_load((design / "spec.yaml").read_text()) or {}
    old = json.loads((design / "build" / "trace" / "customer_ledger.json").read_text())
    # the request's statements are the run's own (spec.md gained a data-files note after the ledger was written, so spec.md is not the base): re-classified with the new
    # rules, then the interview's answers added the way the run now does it (extend_ledger)
    with tempfile.TemporaryDirectory() as td:
        reqs = [{**e, "kind": CL.classify_statement(e["text"])} for e in old["entries"] if e["source"] == "request"]
        (Path(td) / CL.LEDGER).parent.mkdir(parents=True)
        (Path(td) / CL.LEDGER).write_text(json.dumps({"schema": CL.SCHEMA, "entries": reqs}))
        CL.extend_ledger(Path(td), qs)
        new = CL.load_ledger(Path(td))
    kinds = lambda led: {k: sum(e["kind"] == k for e in led["entries"]) for k in sorted({e["kind"] for e in led["entries"]})}      # noqa: E731
    answers = [e for e in new["entries"] if e["source"] != "request"]
    gaps = CL.link_gaps(new, spec)
    gate = json.loads((design / "build" / "trace" / "customer_gate.json").read_text())
    link_ids = []
    for p in gate["problems"]:
        m = LINK.search(p)
        if m:
            link_ids.append(next(g for g in m.groups() if g))
    by_id = {e["id"]: e for e in new["entries"]}
    old_by_id = {e["id"]: e for e in old["entries"]}
    conv = [i for i in link_ids if by_id.get(i, {}).get("kind") == "convention"]
    conv_unmet = [g["id"] for g in gaps if g["kind"] == "convention"]
    still = [i for i in link_ids if by_id.get(i, {}).get("kind") == "requirement"]
    tl = timeline(run)
    first_known = next((i for i, r in enumerate(tl) if r["interview_known"]), None)
    return {
        "run": runid, "stop": summ.get("stop"),
        "clarify_visits": [r for r in (tl or []) if r["stage"] == 0 and r["failing_lines"]][:0] or None,
        "timeline": tl, "interview_known_at_timeline_row": first_known,
        "ledger": {"entries_written_by_the_run": len(old["entries"]), "by_kind_written": kinds(old), "entries_with_the_new_rules": len(new["entries"]), "by_kind_new": kinds(new),
                   "ids_in_both_ledgers_with_the_same_text": all(old_by_id.get(i, {}).get("text") == e["text"] for i, e in by_id.items())},
        "stage0_input": {"answer_entries_shown_with_ids": [{"id": e["id"], "source": e["source"], "kind": e["kind"]} for e in answers],
                         "owed_against_the_final_spec": [{"id": g["id"], "kind": g["kind"], "source": g["source"]} for g in gaps]},
        "gate_problems": {"total": len(gate["problems"]), "link_problems": len(link_ids), "test_or_pass_problems": len(gate["problems"]) - len(link_ids),
                          "link_ids": link_ids,
                          "link_problems_that_are_conventions_under_the_new_rule": conv,
                          "of_those_the_final_spec_does_not_carry": [i for i in conv if i in conv_unmet],
                          "link_problems_left_behavioural": still,
                          "link_problems_left_other_kind": [i for i in link_ids if i not in conv and i not in still]},
    }


def replay_327() -> dict:
    spec = importlib.util.spec_from_file_location("replay332", ROOT / "results" / "332_requirements_gate" / "replay.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    rec = json.loads((ROOT / "results" / "332_requirements_gate" / "replay.json").read_text())
    out = {"runs": {}, "changes": []}
    for run in sorted(mod.SRC.glob("p*_loose")):
        now = mod.replay_one(run)
        was = rec["runs"][run.name]
        out["runs"][run.name] = {k: now[k] for k in ("ledger_entries", "by_kind", "requirement_entries", "literal_unlinked", "proxy_unlinked_ids", "proxy_stopped",
                                                      "lost_or_changed_after_spec_ids")}
        for k in ("ledger_entries", "by_kind", "requirement_entries", "proxy_unlinked_ids", "proxy_stopped", "lost_or_changed_after_spec_ids"):
            if now[k] != was[k]:
                out["changes"].append({"run": run.name, "field": k, "recorded_332": was[k], "now": now[k]})
    out["runs_the_link_check_would_stop_by_proxy"] = sum(v["proxy_stopped"] for v in out["runs"].values())
    out["recorded_332_runs_stopped"] = rec["totals"]["runs_the_link_check_would_stop_by_proxy"]
    return out


def main() -> int:
    base = Path(sys.argv[1]) if len(sys.argv) > 1 else RUNS333
    out = {"note": __doc__.strip().split("\n\n")[0], "source_333_runs": {k: str(base / v) for k, v in PILOTS.items()},
           "pilots": {k: pilot(k, v, base) for k, v in PILOTS.items()}, "replay_327_five_runs": replay_327()}
    (Path(__file__).parent / "replay.json").write_text(json.dumps(out, indent=1) + "\n")
    for k, v in out["pilots"].items():
        print(k, v["gate_problems"]["total"], "link", v["gate_problems"]["link_problems"], "conv", v["gate_problems"]["link_problems_that_are_conventions_under_the_new_rule"],
              "ledger", v["ledger"]["by_kind_written"], "->", v["ledger"]["by_kind_new"])
    r = out["replay_327_five_runs"]
    print("327:", r["runs_the_link_check_would_stop_by_proxy"], "of", len(r["runs"]), "(332 recorded", r["recorded_332_runs_stopped"], ")", "changes", len(r["changes"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
