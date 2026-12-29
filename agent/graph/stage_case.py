"""Stage-level cases (brief 394): start a run again from a kept snapshot in a known failing state, so that one question costs one stage and not a
whole run, and can be asked several times.

A case names a kept run, a stage and the failed visit after which the case starts. The kept run folder is **copied** (never written); the design
is restored to that visit's snapshot; the graph continues from the checkpoint whose next step is the repair, and stops when the stage passes, the
run stops, or a question is asked. See docs/stage_cases.md for what this proves without a model and what only a live run shows.

    python -m agent.graph.stage_case list
    python -m agent.graph.stage_case probe CASE --runs DIR [--runs DIR ...]
    python -m agent.graph.stage_case run   CASE --runs DIR --repeats 5 --out DIR
"""

from __future__ import annotations

import argparse
import json
import shutil
import sqlite3
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Callable

from agent.core.session import ROOT
from flow import failure_kind

CATALOGUE = ROOT / "results" / "394_stage_cases" / "cases.json"
SCHEMA = "fpga-design-agent/stage-case/v1"


class CaseError(Exception):
    """The case cannot be set up as described: nothing is run."""


def catalogue(path: Path = CATALOGUE) -> dict[str, dict]:
    data = json.loads(Path(path).read_text())
    if data.get("schema") != SCHEMA:
        raise CaseError(f"{path}: schema {data.get('schema')!r}, expected {SCHEMA!r}")
    return {c["id"]: c for c in data["cases"]}


def source_run(case: dict, roots: list[Path]) -> Path:
    for r in roots:
        if (Path(r) / case["run_id"] / "checkpoints.sqlite").is_file():
            return (Path(r) / case["run_id"]).resolve()
    raise CaseError(f"{case['id']}: run {case['run_id']} is in none of {[str(r) for r in roots]}")


def pick(saved, stage: int, visit: int, row: int | None = None) -> tuple[str, dict]:
    """Of ``saved`` (checkpoint id, state values), the one whose next node is the repair of the failed visit. Visit numbers start again after a route
    back, so (stage, visit) can name several failures: ``row``, the failed visit's place in the run's history, says which. Without it, several are
    refused rather than guessed."""
    found: dict[int, tuple[str, dict]] = {}
    for cid, v in saved:
        hist = v.get("history") or []
        if not hist or not ({"branch:to:work", "branch:to:route_skills"} & set(v)):
            continue
        last = hist[-1]
        if (last.get("n"), last.get("visit"), last.get("passed")) == (stage, visit, False) and (row is None or len(hist) - 1 == row):
            found.setdefault(len(hist) - 1, (cid, last))
    if not found:
        raise CaseError(f"no repair step follows a failed visit {visit} of stage {stage}{'' if row is None else f' at history row {row}'} "
                        "(the run stopped there, or the visit passed)")
    if len(found) > 1:
        raise CaseError(f"visit {visit} of stage {stage} failed more than once (history rows {sorted(found)}): the case must name its row")
    return next(iter(found.values()))


def start_point(run: Path, stage: int, visit: int, row: int | None = None) -> tuple[str, dict]:
    """(checkpoint id, history row) of :func:`pick`, from a copy of the run's checkpoint database."""
    from langgraph.checkpoint.sqlite import SqliteSaver
    with tempfile.TemporaryDirectory() as tmp:                   # opening sqlite writes beside the file: read a copy
        for f in run.glob("checkpoints.sqlite*"):
            shutil.copy(f, tmp)
        con = sqlite3.connect(Path(tmp) / "checkpoints.sqlite", check_same_thread=False)
        try:
            saved = ((t.config["configurable"]["checkpoint_id"], t.checkpoint["channel_values"])
                     for t in SqliteSaver(con).list({"configurable": {"thread_id": run.name}}))
            try:
                return pick(saved, stage, visit, row)
            except CaseError as e:
                raise CaseError(f"{run.name}: {e}") from None
        finally:
            con.close()


def prepare(case: dict, roots: list[Path], runs_dir: Path) -> dict:
    """Copy the kept run into ``runs_dir`` under its own run id (its files name that id) and restore the design to the failed visit's end.
    Refuses an existing folder. ``dcp_stale`` lists checkpoints a later visit of the same stage overwrote: they are removed, the repair rebuilds them."""
    from agent.graph.snapshot import Snapshots
    source = source_run(case, roots)
    checkpoint, row = start_point(source, case["stage"], case["visit"], case.get("row"))
    dest = Path(runs_dir) / case["run_id"]
    if dest.exists():
        raise CaseError(f"{dest} exists: remove it, or move it away, before preparing the case again")
    shutil.copytree(source, dest, symlinks=True)
    cfg = json.loads((dest / "config.json").read_text())
    snaps = Snapshots(dest, dest / cfg["name"])
    rec = next((r for r in snaps.records if r["commit"] == row["snapshot"]), None)
    if rec is None:
        raise CaseError(f"{case['id']}: the visit's snapshot {str(row['snapshot'])[:10]} is not in snapshots.json")
    res = snaps.restore(rec)
    stale = sorted(set(res.get("diff") or []) & set(rec["dcp"]))
    now = {str(d.relative_to(snaps.design)): d for d in (snaps.design / "build").glob("*/*.dcp")}
    for rel in list(rec["dcp"]):
        if rel in now and _sha(now[rel]) != rec["dcp"][rel]:
            now[rel].unlink()
            stale = sorted({*stale, rel})
    from agent.graph.snapshot import manifest
    exact = manifest(snaps.design) == rec["manifest"]
    return {"case": case["id"], "run_dir": str(dest), "design": str(snaps.design), "checkpoint_id": checkpoint, "files_exact": exact,
            "dcp_stale": stale, "failing_lines": list(row.get("fails") or []), "commit": rec["commit"]}


def _sha(p: Path) -> str:
    import hashlib
    return hashlib.sha256(p.read_bytes()).hexdigest()


def probe(case: dict, roots: list[Path], runs_dir: Path | None = None) -> dict:
    """What can be shown without a model or a tool: the case sets up, its files are the failed visit's, and the failure has the kind the case records."""
    with tempfile.TemporaryDirectory() as tmp:
        p = prepare(case, roots, Path(runs_dir or tmp))
        kind = failure_kind.of_visit(p["failing_lines"])
        out = {**{k: p[k] for k in ("case", "files_exact", "dcp_stale", "commit")}, "failing_lines": len(p["failing_lines"]), "kind": kind["kind"]}
        if runs_dir:
            shutil.rmtree(p["run_dir"])
    return out


def run_once(case: dict, roots: list[Path], runs_dir: Path, *, client: Callable | None = None, runner: Any = None,
             harness: str | None = None) -> dict:
    """One repeat: prepare, continue from the failing state with the stage as the last one, and say what happened."""
    from agent.__main__ import config_from_json, thread_config
    from agent.graph import run as gr
    p = prepare(case, roots, runs_dir)
    run_dir = Path(p["run_dir"])
    cfg = config_from_json(json.loads((run_dir / "config.json").read_text()))
    cfg.stop_after, cfg.review = case["stage"], "off"
    if harness:
        cfg.harness = harness
    usage = run_dir / "role_usage.jsonl"
    before = len(usage.read_text().splitlines()) if usage.is_file() else 0
    t0 = time.time()
    rt = gr.new_runtime(cfg, client, run_id=case["run_id"], runner=runner)
    graph = gr.build_graph(gr.checkpointer_for(run_dir), routing=cfg.skill_routing != "off", pages=cfg.customer_pages == "on")
    at = {"configurable": {"thread_id": case["run_id"], "checkpoint_id": p["checkpoint_id"], "checkpoint_ns": ""}}
    n_before = len(graph.get_state(at).values["history"])
    graph.invoke(None, at)
    state = graph.get_state(thread_config(at))
    hist = (state.values.get("history") or [])[n_before:]
    failed = [h for h in hist if h.get("gated", True) and not h.get("passed")]
    rows = [json.loads(x) for x in usage.read_text().splitlines()[before:] if x.strip()] if usage.is_file() else []
    return {"case": case["id"], "row": case.get("row"), "passed": any(h["n"] == case["stage"] and h.get("passed") for h in hist),
            "visits": [{"stage": h["n"], "visit": h.get("visit"), "passed": h.get("passed")} for h in hist],
            "asked": any(t.interrupts for t in state.tasks), "stop": state.values.get("stop"),
            "kind": failure_kind.of_visit(failed[-1].get("fails") or [])["kind"] if failed else None,
            "calls": len(rows), "tokens": sum(int(r.get("tokens") or 0) for r in rows), "wall_s": round(time.time() - t0, 1),
            "files_exact": p["files_exact"], "dcp_stale": p["dcp_stale"], "run_id": rt.run_id}


def repeat(case: dict, roots: list[Path], out: Path, repeats: int, runs_dir: Path | None = None, **kw) -> dict:
    """``repeats`` independent repeats, each from a fresh copy; each run folder is moved to ``out/<case>/r<k>`` when it ends."""
    from agent.graph import run as gr
    runs_dir = Path(runs_dir or gr.RUNS)
    home = Path(out) / case["id"]
    if home.exists():
        raise CaseError(f"{home} exists: give a new --out")
    home.mkdir(parents=True)
    results = []
    for k in range(1, repeats + 1):
        try:
            results.append({"repeat": k, **run_once(case, roots, runs_dir, **kw)})
        except CaseError:
            raise
        except Exception as e:                                   # a repeat that could not run is counted apart, not as a fail of the change
            results.append({"repeat": k, "case": case["id"], "error": f"{type(e).__name__}: {e}"[:300]})
        finally:
            made = runs_dir / case["run_id"]
            if made.exists():
                shutil.move(str(made), str(home / f"r{k}"))
        (home / "results.json").write_text(json.dumps(results, indent=1))
    scored = [r for r in results if "error" not in r]
    return {"case": case["id"], "runs": len(results), "faults": len(results) - len(scored), "scored": len(scored),
            "passed": sum(bool(r["passed"]) for r in scored), "tokens": [r["tokens"] for r in scored], "results": results}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m agent.graph.stage_case", description="Stage-level cases from kept runs (docs/stage_cases.md).")
    ap.add_argument("action", choices=("list", "probe", "run"))
    ap.add_argument("case", nargs="?", help="a case id; 'all' for probe")
    ap.add_argument("--runs", action="append", default=[], help="a folder of kept run folders (repeatable)")
    ap.add_argument("--cases", default=str(CATALOGUE))
    ap.add_argument("--repeats", type=int, default=5)
    ap.add_argument("--out", help="where the repeats' run folders and results.json go")
    a = ap.parse_args(argv)
    try:
        cases = catalogue(Path(a.cases))
        if a.action == "list":
            for c in cases.values():
                print(f"{c['id']:34} stage {c['stage']} visit {c['visit']}  {c['group']:8} {c['kept_outcome']:18} {c['kind']}")
            return 0
        if a.case != "all" and a.case not in cases:
            ap.error(f"no case {a.case!r}; see 'list'")
        roots = [Path(r) for r in a.runs]
        if a.action == "probe":
            bad = 0
            for c in (cases.values() if a.case == "all" else [cases[a.case]]):
                try:
                    r = probe(c, roots)
                    ok = r["files_exact"] and r["kind"] == c["kind"]
                except CaseError as e:
                    r, ok = {"case": c["id"], "error": str(e)}, False
                bad += not ok
                print(json.dumps({"ok": ok, **r}))
            return 1 if bad else 0
        if a.case == "all" or not a.out:
            ap.error("run needs one case and --out")
        from agent.access import require_or_exit      # brief 94: a live repeat runs the agent; list and probe call no model and run no tool
        require_or_exit("python -m agent.graph.stage_case run")
        print(json.dumps(repeat(cases[a.case], roots, Path(a.out), a.repeats), indent=1))
        return 0
    except CaseError as e:
        print(f"stage_case: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
