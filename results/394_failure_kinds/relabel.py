#!/usr/bin/env python3
"""Brief 394: the failure kind of the kept runs of a round, worked out afterwards (the records are read, never written).

    python3 results/394_failure_kinds/relabel.py --records results/361_rate_round2/records [--runs <folder of kept run folders>] --out <name>

Writes ``<name>.json`` and ``<name>.md`` beside this file. Without ``--runs`` only the last failed gate (``summary.json``) is read. With it, every
failed visit of the run comes from a copy of the run's checkpoint, and each refusal of the stage-0 spec gate is checked again with today's code
on that visit's own ``spec.yaml`` (from a copy of the run's snapshots): a refusal that today's check does not make is counted as our flow's.
That re-check is hindsight, and a live run cannot make it. The run folders are only read, and are not published. No model is used.
"""
from __future__ import annotations
import argparse, json, re, shutil, sqlite3, subprocess, sys, tempfile
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from flow import failure_kind as FK  # noqa: E402


def history_of(run: Path) -> list[dict] | None:
    """The run's ``history`` rows, from a copy of its checkpoint database (the run folder is only read)."""
    from langgraph.checkpoint.sqlite import SqliteSaver
    if not (run / "checkpoints.sqlite").is_file():
        return None
    with tempfile.TemporaryDirectory() as t:
        for x in run.glob("checkpoints.sqlite*"):
            shutil.copyfile(x, Path(t) / x.name)
        con = sqlite3.connect(Path(t) / "checkpoints.sqlite")
        saved = list(SqliteSaver(con).list(None, limit=1))
        con.close()
    return saved[0].checkpoint["channel_values"].get("history") if saved else None


def refusal_keys(line: str) -> set[tuple[str, str]]:
    """What a spec-gate line accuses, as (category, id). Works on a redacted line too."""
    m = re.match(r"requirement (\S+) is (compound|vague)", line)
    if m:
        return {(m.group(2), m.group(1))}
    if "remove them" in line:
        return {("extra register", x.lower()) for x in re.findall(r"0x[0-9A-Fa-f]+", line)}
    return set()


def keys_today(request: str, spec: dict) -> set[tuple[str, str]]:
    """The same keys from today's two spec-gate checks."""
    from agent.graph.interview import register_map_errors
    from agent.graph.spec_schema import requirement_quality_errors
    out: set[tuple[str, str]] = set()
    for line in requirement_quality_errors(spec):
        out |= refusal_keys(line)
    for line in register_map_errors(request, spec):
        offs = re.findall(r"0x[0-9A-Fa-f]+", line)
        if "remove them" in line:
            out |= {("extra register", x.lower()) for x in offs}
    return out


def refute(visit: dict, spec: dict | None, request: str) -> list[str]:
    """The lines of a failed stage-0 visit that today's checks do not make on that visit's spec (nothing when there is no spec to read)."""
    if visit.get("stage") != 0 or not isinstance(spec, dict):
        return []
    now = keys_today(request, spec)
    return [x for x in visit["fails"] if refusal_keys(x) and not refusal_keys(x) & now]


def spec_at(run: Path, design: str, commit: str) -> dict | None:
    with tempfile.TemporaryDirectory() as t:
        shutil.copytree(run / "snap.git", Path(t) / "snap.git")
        for path in (f"{design}/spec.yaml", "spec.yaml"):
            r = subprocess.run(["git", "--git-dir", str(Path(t) / "snap.git"), "show", f"{commit}:{path}"], capture_output=True, text=True)
            if r.returncode == 0:
                return yaml.safe_load(r.stdout)
    return None


def request_of(rec: dict, root: Path) -> str:
    p = root / (f"pilots/209/{rec['design']}/spec.md" if rec["kind"] == "pilot" else f"benchmark/tasks/{rec['design']}/spec.md")
    return p.read_text()


def one(folder: Path, runs: Path | None) -> dict:
    rec = json.loads((folder / "run_record.json").read_text())
    summary = json.loads((folder / "summary.json").read_text())
    for k in ("stop", "stop_detail", "gates_last"):
        summary[k] = rec.get(k)
    visits, source, refuted = None, "summary.json: the last failed gate only", 0
    run = runs / rec["run_id"] if runs else None
    hist = history_of(run) if run and run.is_dir() else None
    if hist:
        source = "the run's checkpoint: every failed visit"
        request = request_of(rec, HERE.parents[1])
        visits = FK.visits_of_history(hist)
        commits = {(h.get("n"), h.get("visit")): h.get("snapshot") for h in hist}
        for v in visits:
            if v["stage"] == 0 and commits.get((0, v["visit"])):
                v["refuted"] = refute(v, spec_at(run, folder.name, commits[(0, v["visit"])]), request)
                refuted += len(v["refuted"])
    gates = folder / "base__gates.json"
    gates_record = json.loads(gates.read_text()) if gates.is_file() else None
    f = FK.of_run(summary, visits=visits, gates_record=gates_record)
    g = rec.get("grader") or {}
    hidden_failed = rec["kind"] == "bench" and bool(rec.get("primary_success")) and rec.get("grader_pass") is False
    if hidden_failed and f["kind"] is None:           # own gates passed, the hidden tests did not: what was wrong is not recorded
        f = {**f, "kind": "unknown", "rule": "hidden_tests_failed", "evidence": [f"hidden tests passed {g.get('tests_passed')} of {g.get('tests')}"]}
    return {"design": rec["design"], "run": rec["run"], "own_gates": bool(rec.get("primary_success")), "hidden_tests_failed": hidden_failed,
            "source": source, "refusals_refuted": refuted, **{k: f[k] for k in ("kind", "rule", "also", "evidence", "flow_faults", "unnamed_false_gates")}}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--records", type=Path, required=True)
    ap.add_argument("--runs", type=Path)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    rows = [one(p.parent, a.runs) for p in sorted(a.records.glob("*/run_record.json"))]
    counts = {k: sum(r["kind"] == k for r in rows) for k in FK.KINDS}
    (HERE / f"{a.out}.json").write_text(json.dumps({"schema": FK.SCHEMA, "records": str(a.records), "runs": len(rows), "counts": counts, "rows": rows}, indent=1) + "\n")
    md = [f"Failure kind of each run that has one, from `{a.records}` ({len(rows)} runs; a run that passed and had no failure is not listed).", "",
          "| Run | Own gates | Kind | Also | Rule | Flow faults seen | False gates not named |", "|---|---|---|---|---|---|---|"]
    md += [f"| {r['design']} r{r['run']} | {'passed' if r['own_gates'] else 'failed'} | {r['kind'] or 'none'} | {', '.join(r['also']) or '-'} | {r['rule'] or '-'} | {len(r['flow_faults'])} | {', '.join(r['unnamed_false_gates']) or '-'} |"
           for r in rows if r["kind"] or r["flow_faults"]]
    md += ["", "Counts: " + ", ".join(f"{k} {n}" for k, n in counts.items() if n) + "."]
    (HERE / f"{a.out}.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
