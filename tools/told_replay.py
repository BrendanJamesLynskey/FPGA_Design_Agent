#!/usr/bin/env python3
"""Brief 411: which failing lines were in the messages of kept runs, and which would be now. Offline: no model call, no tool, no gate.

``python tools/told_replay.py dump <code root> <out.json> <scratch dir> <run folder> ...`` rebuilds, with the code of ``<code root>``, the messages of
every visit that followed a failed gate, from a copy of the run's checkpoints and design. ``compare <before.json> <after.json>`` counts the lines that
no message of the visit holds. A run recorded only the end of each log, so what the new code keeps of a long log is not measured here. The note on the
customer's statements is rebuilt from the ledger as the run left it at its end, so lines that this note would have held are not counted (``missing``)."""

from __future__ import annotations

import json
import shutil
import sqlite3
import sys
from pathlib import Path


def states(run: Path, scratch: Path) -> list[dict]:
    from langgraph.checkpoint.sqlite import SqliteSaver
    shutil.rmtree(scratch, ignore_errors=True)
    scratch.mkdir(parents=True)
    for p in run.glob("checkpoints.sqlite*"):
        shutil.copy(p, scratch / p.name)
    con = sqlite3.connect(scratch / "checkpoints.sqlite", check_same_thread=False)
    try:
        tid = con.execute("select distinct thread_id from checkpoints").fetchone()[0]
        return [c.checkpoint["channel_values"] for c in SqliteSaver(con).list({"configurable": {"thread_id": tid}})][::-1]
    finally:
        con.close()


def _runtime(gr, run: Path, cfg: dict, scratch: Path):
    from agent.core.runner import RunResult

    class Nothing:
        def run(self, *a, **k):
            return RunResult(0, "", "", 0.0)
    design = run / cfg["name"]
    gr.RUNS = gr.ROOT / "runs" / "_told_replay"
    made = gr.new_runtime(gr.Config(spec_md=design / "spec.md", name=cfg["name"], board=cfg["board"], interview="off", judge=cfg.get("judge") or "off",
                                    verif_level=cfg.get("verif_level") or "V3", hdl=cfg.get("hdl") or "sv",
                                    no_shell=str(cfg.get("no_shell")) == "True"), lambda *a, **k: None, runner=Nothing())
    shutil.rmtree(made.design)
    shutil.copytree(design, made.design, ignore=shutil.ignore_patterns("build", "__pycache__"))
    for keep in ("trace", "verif"):
        if (design / "build" / keep).is_dir():
            shutil.copytree(design / "build" / keep, made.design / "build" / keep, ignore=shutil.ignore_patterns("sim*", "*.vcd"))
    return made


def dump(root: Path, out: Path, scratch: Path, runs: list[Path]) -> None:
    sys.path.insert(0, str(root))
    from agent.graph import judge
    from agent.graph import run as gr
    try:
        from agent.graph import repair, told
    except ImportError:
        told = repair = None
    gr.tell_clarifier_pin_widths = lambda *a, **k: None
    gr.selfcheck_tests_role = lambda *a, **k: []
    gr.arch_mod.approval_status = lambda design: (True, "")
    rows = []
    for run in runs:
        cfg = json.loads((run / "config.json").read_text())
        try:
            seq = states(run, scratch / "db")
            rt = _runtime(gr, run, cfg, scratch)
        except Exception as e:                               # noqa: BLE001 (an unfinished folder is said, not hidden)
            rows.append({"run": run.name if run.name != "run" else run.parent.name, "error": f"{type(e).__name__}: {e}"[:200]})
            continue
        gr._rt = lambda state, rt=rt: rt
        final = judge.load_state(rt) if not (run / "judge" / "state.json").is_file() else json.loads((run / "judge" / "state.json").read_text())
        for before, after in zip(seq, seq[1:]):
            n = before.get("stage")
            if n is None or not before.get("fails") or before.get("stop") or after.get("stop"):
                continue
            if sum((after.get("visits") or {}).values()) <= sum((before.get("visits") or {}).values()):
                continue                                     # not a visit
            state = {k: v for k, v in before.items() if not k.startswith(("branch:", "__"))}
            noted = "\n".join(t for texts in (state.get("owners") or {}).values() for t in texts if "[stated nowhere]" in t)
            found = [b for b in final.get("bench") or [] if f"{b['file']} line {b['line']}: {b['what']} ({b['reason']})" in noted] if n == 2 else []
            if told is not None and n == 2 and state.get("owners") and state.get("fail_stage") in (None, 2) and not state["fails"][0].startswith("snapshot verification: "):
                # (a check again of stage 2 by a later stage recorded its owners and not its evidence: the recorded owners stand)
                ev = {**(state.get("evidence") or {}), "other_fails": told.stage2_rest(state["fails"])}
                state["owners"], _ = repair.stage2_owners(ev, repeat=int(state.get("repeat") or 0))
                if found:
                    judge.save_state(rt, {**judge.load_state(rt), "bench": [{**b, "delivered": False} for b in found]})
                    state["owners"] = judge.deliver_bench(rt, state["owners"])
            said: dict[str, str] = {}
            gr.run_subagent = lambda rt_, role, prompt, *a, said=said, **k: said.__setitem__(role, said.get(role, "") + prompt) or {}
            state["visits"] = {}
            rt.meter.run["turns"], rt.meter.stage = 0, dict.fromkeys(rt.meter.stage, 0)
            got = gr.node_work(state)
            events = [e for e in gr.routing_events(rt) if e["event"] in ("not_told", "told_cut")]
            (rt.run_dir / gr.ROUTING_EVENTS).unlink(missing_ok=True)
            rows.append({"run": run.name if run.name != "run" else run.parent.name, "stage": n, "fail_stage": state.get("fail_stage"), "visit": (after.get("visits") or {}).get(str(n)), "fails": state["fails"],
                         "bench": [f"{b['file']} line {b['line']}: {b['what']} ({b['reason']})" for b in found], "stop": got.get("stop"),
                         "messages": said, "events": events})
        shutil.rmtree(rt.run_dir, ignore_errors=True)
        out.write_text(json.dumps(rows))
    shutil.rmtree(scratch / "db", ignore_errors=True)


def missing(row: dict) -> tuple[list[str], list[str]]:
    """``(failing lines, bench findings)`` that no message of the visit holds."""
    from agent.graph import told
    said = "\n".join(row["messages"].values())
    return [f for f in told.lines_for(row, row["stage"]) if not told.holds(said, f) and not (row["stage"] == 0 and told._OWED.match(f))], [b for b in row["bench"] if told._flat(b) not in told._flat(said)]


def compare(before: list[dict], after: list[dict]) -> dict:
    out: dict = {"runs": len({r["run"] for r in before}), "not_read": [r for r in before + after if r.get("error")]}
    for name, rows in (("before", before), ("after", after)):
        rows = [r for r in rows if not r.get("error")]
        lost = [(r, *missing(r)) for r in rows]
        lost = [x for x in lost if x[1] or x[2]]
        out[name] = {"visits": len(rows), "visits_that_lost_something": len(lost), "failing_lines_lost": sum(len(x[1]) for x in lost),
                     "bench_findings_lost": sum(len(x[2]) for x in lost), "not_told_events": sum(e["event"] == "not_told" for r in rows for e in r["events"]),
                     "told_cut_events": sum(e["event"] == "told_cut" for r in rows for e in r["events"]),
                     "characters": sum(len(m) for r in rows for m in r["messages"].values()),
                     "roles_called": sum(len(r["messages"]) for r in rows),
                     "where": [{"run": r["run"], "stage": r["stage"], "visit": r["visit"], "lines": [x[:160] for x in a], "bench": [x[:100] for x in b]} for r, a, b in lost]}
    return out


if __name__ == "__main__":
    if sys.argv[1] == "dump":
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        from agent.access import require_or_exit
        require_or_exit("tools/told_replay.py")
        dump(Path(sys.argv[2]).resolve(), Path(sys.argv[3]), Path(sys.argv[4]), [Path(x) for x in sys.argv[5:]])
    else:
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        print(json.dumps(compare(*[json.loads(Path(x).read_text()) for x in sys.argv[2:4]]), indent=1))
