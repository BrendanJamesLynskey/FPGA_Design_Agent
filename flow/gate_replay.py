"""Brief 342: a standing gate-replay corpus. Re-run the stage gate, the router and the customer gate of the CURRENT checkout over the saved evidence of every
kept scored run, with no model call, no simulation, no Vivado and no write to a run folder, and say what changed.

    python -m flow.gate_replay --corpus results/gate_replay/corpus.yaml [--baseline results/gate_replay/baseline.json] [--expect expect.yaml]
                               [--code-root DIR] [--json out.json] [--runs id,id] [--no-verify] [--write-baseline]

What is replayed, per run and per stage gate the run evaluated (every visit, from the run's LangGraph checkpoints, which keep the gate's evidence ``ev``):

* the stage verdict: ``stages.exit_check`` over the recorded evidence, with the stage's gate list adjusted as ``_node_gate`` adjusts it (services off, stage 9 without the
  hardware approval), and the first failing gate (``stages.failed_gates``);
* the route a failure takes (``stages.classify`` and ``stages.route_failure``);
* the customer gate. A stage 2 or stage 9 gate that is the LAST one of its stage in the run is recomputed from the run's kept design files (``run.trace_record`` and
  ``customer_ledger.gate_for_design`` at that stage) on a scratch copy; every other visit uses the customer-gate result the run recorded. The kept design files are the
  run's END state, not the moment of an earlier visit, so a recomputed gate is exact for a run that stopped at that stage and an approximation for one that went on.

Not replayed (the evidence is a live tool, not a file): ``reverify_built`` (an event whose only failing gate is that is listed as skipped), the concurrent-verification
snapshot gates of brief 265, the independent spec-test bench, the regrade arm. A stage 9 gate is "deferred" when its only failure is the wait for hardware approval.

Two comparisons are printed. ``vs recorded``: the replayed verdict against the one the run recorded (a difference is explained in ``corpus.yaml`` or is flagged
UNEXPLAINED). ``vs baseline``: the replayed verdict against the replay at the corpus baseline commit (``baseline.json``). With ``--expect`` a brief names the verdicts
it predicts to change; any other change against the baseline exits 1, and a predicted change that does not happen exits 3. A run folder whose evidence hash differs
from the manifest exits 2 (it is reported, not replayed, unless ``--no-verify``).

``--code-root DIR`` runs the replay with the gate code of another checkout (for example a commit before a fix), by re-running this file with ``PYTHONPATH=DIR``.
Never raises on one run: a run that cannot be replayed is listed with the reason.
"""
from __future__ import annotations

import argparse
import dataclasses
import fnmatch
import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
COMPARED = ("verdict", "first_failing_gate", "n_fails", "route", "customer_ok", "customer_problems")
AWAITING = "hardware: awaiting approval before programming"
RUN_EVIDENCE = ("checkpoints.sqlite", "trace.jsonl", "config.json")


# --------------------------------------------------------------------------------------------------------------------------------- hashes
def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def tree_digest(root: Path) -> str:
    """One sha256 over every file under ``root`` (relative path and content), in sorted order, ignoring caches. A changed, added or removed file changes it."""
    h = hashlib.sha256()
    for p in sorted(root.rglob("*")):
        if "__pycache__" in p.parts or not p.is_file() or p.is_symlink():
            continue
        h.update(str(p.relative_to(root)).encode() + b"\0" + sha256_file(p).encode() + b"\n")
    return h.hexdigest()


def evidence_hashes(run: Path, design: str) -> dict:
    """What the replay reads of a run folder, hashed: the run-level files and the design tree."""
    out = {name: sha256_file(run / name) for name in RUN_EVIDENCE if (run / name).is_file()}
    if (run / design).is_dir():
        out["design_tree"] = tree_digest(run / design)
    return out


# ------------------------------------------------------------------------------------------------------------------- the recorded gate events
def recorded_events(run: Path) -> list[dict]:
    """One row per stage-gate evaluation in the run's checkpoints: ``stage``, ``visit`` (that stage's visit count), the recorded ``fails``, ``fail_gates`` and
    ``evidence``, in the order the gates ran."""
    from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
    ser = JsonPlusSerializer()
    con = sqlite3.connect(f"file:{run / 'checkpoints.sqlite'}?mode=ro", uri=True)
    rows: dict[tuple[int, int], dict] = {}
    try:
        for i, (_cid, t, b) in enumerate(con.execute("select checkpoint_id,type,checkpoint from checkpoints order by checkpoint_id")):
            v = ser.loads_typed((t, b))["channel_values"]
            n = v.get("fail_stage")
            if n is None:
                continue
            visit = int((v.get("visits") or {}).get(str(n), (v.get("visits") or {}).get(n, 0)) or 0)
            # The visit counter rises when a stage is entered, before its gate has run, so the checkpoints at the entry still carry the PREVIOUS gate's result under the new visit
            # number. The gate's own result is the last checkpoint that has this stage and this visit.
            rows[(int(n), visit)] = {"stage": int(n), "visit": visit, "fails": [str(f) for f in (v.get("fails") or [])], "fail_gates": [str(g) for g in (v.get("fail_gates") or [])],
                                     "evidence": v.get("evidence") or {}, "_i": i}
    finally:
        con.close()
    return sorted(rows.values(), key=lambda r: r["_i"])


def trace_verdicts(run: Path) -> dict:
    """``(stage, visit) -> passed`` from the run's own ``stage_end`` events (what the run logged as it went)."""
    out: dict = {}
    p = run / "trace.jsonl"
    if p.is_file():
        for line in p.read_text().splitlines():
            try:
                j = json.loads(line)
            except ValueError:
                continue
            if j.get("event") == "stage_end" and "n" in j and "visit" in j:
                out[(int(j["n"]), int(j["visit"]))] = bool(j.get("passed"))
    return out


def _verdict(fails: list[str], stage: int) -> str:
    if not fails:
        return "passed"
    if stage == 9 and fails == [AWAITING]:
        return "deferred"
    return "failed"


def recorded_view(e: dict) -> dict:
    cg = (e["evidence"].get("customer_reqs") or {}) if e["stage"] in (2, 9) else {}
    return {"verdict": _verdict(e["fails"], e["stage"]), "first_failing_gate": (e["fail_gates"] or [None])[0], "n_fails": len(e["fails"]),
            "customer_ok": cg.get("ok") if cg else None, "customer_problems": len(cg.get("problems") or []) if cg else None}


# ------------------------------------------------------------------------------------------------------------------------ the replay itself
def _services(run: Path) -> tuple[str, ...]:
    try:
        return tuple(re.findall(r"'(\w+)'", str(json.loads((run / "config.json").read_text()).get("services") or "")))
    except (OSError, ValueError):
        return ("req", "design", "verif")


def _asked_sim_only(run: Path) -> bool:
    """Brief 455: the run was started with ``--sim-only`` (all services on, no Vivado)."""
    try:
        return str(json.loads((run / "config.json").read_text()).get("sim_only")) == "True"
    except (OSError, ValueError):
        return False


def _checked_stage(st, n: int, ev: dict, svc: tuple[str, ...], no_vivado: bool = False):
    """The stage with the gate list ``_node_gate`` checks (agent/graph/run.py): a service off, a run with ``--sim-only``, the stage 9 board gates."""
    no_build, sim_only, given = len(svc) < 3 or no_vivado, "design" not in svc, "verif" not in svc
    if n == 2 and no_build:
        drop = {"stage_rtl", "report_gates"} | ({"standards_rtl", "constants"} if sim_only else set()) | ({"model_contract", "verif_v3"} if given else set())
        return dataclasses.replace(st, gates=tuple(g for g in st.gates if g not in drop))
    if n == 9:
        jtag = "gates_ila" not in ev
        if "bringup" not in ev:                               # no board run in this evidence: the approval was not given
            return dataclasses.replace(st, gates=tuple(g for g in st.gates if g not in ("bringup", "signoff") and not (g == "bitstream_ila" and jtag)))
        return dataclasses.replace(st, gates=tuple(g for g in st.gates if not (g == "bitstream_ila" and jtag)))
    return st


def replay_event(e: dict, svc: tuple[str, ...], live_customer: dict | None, no_vivado: bool = False) -> dict:
    from agent.graph import stages as S
    n, ev = e["stage"], dict(e["evidence"])
    if e["fail_gates"] == ["reverify_built"]:
        return {"skipped": "reverify_built: needs the live design files of that moment"}
    if live_customer is not None:
        ev["customer_reqs"] = live_customer
    st = S.MACHINE[n]
    checked = _checked_stage(st, n, ev, svc, no_vivado)
    ok, fails = S.exit_check(checked, ev)
    if n == 9 and "bringup" not in ev and ok:
        ok, fails = False, [AWAITING]
    if n == 2 and ok and (ev.get("spec_test") or {}).get("blocks"):
        ok, fails = False, ["spec test: an independent bench written from the request alone fails against the design"]
    gates = [] if ok else S.failed_gates(checked, ev)
    route = None if ok else S.route_failure(st, S.classify(st, fails))
    cg = (ev.get("customer_reqs") or {}) if n in (2, 9) else {}      # only stages 2 and 9 have the gate (evidence keeps the last result in between)
    return {"verdict": _verdict([] if ok else fails, n), "first_failing_gate": (gates or [None])[0], "fail_gates": gates, "n_fails": len(fails), "route": route,
            "customer_ok": cg.get("ok") if cg else None, "customer_problems": len(cg.get("problems") or []) if cg else None,
            "customer_gate": "recomputed from the kept design" if live_customer is not None else "as recorded", "fails": [f[:160] for f in fails[:12]],
            "customer_lines": [str(p)[:160] for p in (cg.get("problems") or [])[:12]]}


def _with_stage(fn, *args, stage):
    """Call ``fn`` with the stage when this checkout's function takes one (brief 340 added it); an older checkout's function is called without, as it behaved then."""
    import inspect
    return fn(*args, stage) if "stage" in inspect.signature(fn).parameters else fn(*args)


def live_customer_gates(run: Path, design: str, stages: set[int]) -> dict[int, dict]:
    """The customer gate recomputed from the kept design files at each of ``stages`` (on a scratch copy; the run folder is never written). The testplan names its files
    from the repo root (``runs/<id>/<design>``), so the copy goes there under a scratch root."""
    from agent.graph import run as gr
    from flow import customer_ledger as CL
    src = run / design
    plan = src / "verif" / "testplan.yaml"
    m = re.search(r"^spec:\s*(\S+)", plan.read_text(), re.M) if plan.is_file() else None
    rel = Path(m.group(1)).parent if m and not Path(m.group(1)).is_absolute() and str(Path(m.group(1)).parent) != "." else Path("runs") / run.name / design
    out: dict[int, dict] = {}
    with tempfile.TemporaryDirectory(prefix="gate_replay_") as tmp:
        root = Path(tmp)
        d = root / rel
        d.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(src, d, symlinks=True, ignore=shutil.ignore_patterns("__pycache__", ".git"))
        from flow import verif_gates as _vg
        code_root = Path(_vg.ROOT)
        moved = [m for n_, m in list(sys.modules.items()) if n_.startswith(("flow.", "agent.")) and getattr(m, "ROOT", None) == code_root]
        for m in moved:                                       # the gate code resolves the testplan's paths against its own ROOT: point it at the scratch copy
            m.ROOT = root
        here = os.getcwd()
        os.chdir(root)
        try:
            for n in sorted(stages):
                r = _with_stage(gr.trace_record, d, root, stage=n)
                if "error" in r:
                    out[n] = {"ok": None, "problems": [], "error": r["error"]}
                    continue
                g = _with_stage(CL.gate_for_design, d, stage=n)
                out[n] = {"ok": g["ok"], "problems": list(g["problems"]), "applies": g.get("applies")}
        finally:
            os.chdir(here)
            for m in moved:
                m.ROOT = code_root
    return out


def replay_run(entry: dict, base: Path) -> dict:
    """Replay one corpus entry. ``entry`` is a corpus.yaml run record."""
    run, design = Path(os.path.expanduser(entry["path"])), entry["design"]
    res: dict = {"id": entry["id"], "events": {}}
    try:
        events = recorded_events(run)
        trace_v = trace_verdicts(run)
        svc = _services(run)
        last = {n: max(x["visit"] for x in events if x["stage"] == n) for n in {x["stage"] for x in events}}
        want = {n for n in (2, 9) if n in last and "verif" in svc and "design" in svc}
        live: dict[int, dict] = {}
        if want:
            try:
                live = live_customer_gates(run, design, want)
            except Exception as e:                                    # noqa: BLE001 (one run never stops the replay)
                res["customer_gate_error"] = f"{type(e).__name__}: {e}"[:300]
        for e in events:
            key = f"{entry['id']}/{e['stage']}.{e['visit']}"
            lc = live.get(e["stage"]) if e["visit"] == last[e["stage"]] else None
            if lc is not None and lc.get("ok") is None:
                lc = None
            rec = recorded_view(e)
            rec["trace_passed"] = trace_v.get((e["stage"], e["visit"]))
            now = replay_event(e, svc, lc, _asked_sim_only(run))
            res["events"][key] = {"stage": e["stage"], "visit": e["visit"], "recorded": rec, "now": now}
    except Exception as e:                                             # noqa: BLE001
        res["error"] = f"{type(e).__name__}: {e}"[:300]
    return res


# ------------------------------------------------------------------------------------------------------------------------------ comparisons
def diff_views(a: dict, b: dict, fields=COMPARED) -> list[str]:
    return [f for f in fields if a.get(f) != b.get(f)]


def vs_recorded(results: list[dict], corpus_runs: dict) -> list[dict]:
    """Every event whose replayed verdict differs from the recorded one, with the corpus's explanation (or None)."""
    rows = []
    for r in results:
        explained = corpus_runs.get(r["id"], {}).get("explained") or []
        for key, ev in r["events"].items():
            now, rec = ev["now"], ev["recorded"]
            if "skipped" in now:
                continue
            f = diff_views(rec, now, ("verdict", "first_failing_gate", "customer_ok", "customer_problems"))
            if f:
                why = next((x.get("reason") for x in explained if fnmatch.fnmatch(key, x["key"]) and set(f) <= set(x.get("fields") or f)), None)
                rows.append({"key": key, "fields": f, "recorded": {k: rec.get(k) for k in f}, "now": {k: now.get(k) for k in f}, "explained": why})
    return rows


def vs_baseline(results: list[dict], baseline: dict) -> list[dict]:
    rows = []
    base = baseline.get("events", {})
    for r in results:
        for key, ev in r["events"].items():
            now = ev["now"]
            if "skipped" in now:
                continue
            b = base.get(key)
            if b is None:
                rows.append({"key": key, "fields": ["new_event"], "baseline": None, "now": {k: now.get(k) for k in COMPARED}})
                continue
            f = diff_views(b, now)
            if f:
                rows.append({"key": key, "fields": f, "baseline": {k: b.get(k) for k in f}, "now": {k: now.get(k) for k in f},
                             "customer_lines": now.get("customer_lines", [])})
    return rows


def check_expect(changes: list[dict], expect: list[dict]) -> tuple[list[dict], list[dict]]:
    """(unexpected changes, predicted entries that matched nothing). An entry is ``{key: <fnmatch on run/stage.visit>, fields: [..] (optional), reason}``; a change
    is covered when the key matches and every field it changed is in ``fields`` (any field when ``fields`` is absent)."""
    used = [False] * len(expect)
    unexpected = []
    for c in changes:
        hit = False
        for i, x in enumerate(expect):
            if fnmatch.fnmatch(c["key"], x["key"]) and set(c["fields"]) <= set(x.get("fields") or c["fields"]):
                used[i] = hit = True
        if not hit:
            unexpected.append(c)
    return unexpected, [x for i, x in enumerate(expect) if not used[i]]


# ----------------------------------------------------------------------------------------------------------------------------------- driver
def load_yaml(p: Path):
    import yaml
    return yaml.safe_load(p.read_text()) or {}


def run_all(corpus: dict, only: set[str] | None, verify: bool) -> tuple[list[dict], list[dict]]:
    results, changed = [], []
    for entry in corpus["runs"]:
        if only and entry["id"] not in only:
            continue
        if not entry.get("replayable", True):
            results.append({"id": entry["id"], "events": {}, "not_replayable": entry.get("reason", "")})
            continue
        run = Path(os.path.expanduser(entry["path"]))
        if verify:
            now = evidence_hashes(run, entry["design"]) if run.is_dir() else {}
            bad = sorted(k for k in set(now) | set(entry.get("evidence", {})) if now.get(k) != entry.get("evidence", {}).get(k))
            if bad:
                changed.append({"id": entry["id"], "files": bad})
                results.append({"id": entry["id"], "events": {}, "evidence_changed": bad})
                continue
        results.append(replay_run(entry, run))
    return results, changed


def render(results: list[dict]) -> str:
    lines = [f"{'run/stage.visit':44} {'recorded':9} {'now':9} {'first failing gate':28} {'customer':14} route  vs recorded"]
    for r in results:
        if r.get("not_replayable") is not None and not r["events"]:
            lines.append(f"{r['id']:44} not replayable: {r['not_replayable']}")
        elif r.get("evidence_changed"):
            lines.append(f"{r['id']:44} EVIDENCE CHANGED: {', '.join(r['evidence_changed'])}")
        elif r.get("error"):
            lines.append(f"{r['id']:44} replay error: {r['error']}")
        for key, ev in r["events"].items():
            now, rec = ev["now"], ev["recorded"]
            if "skipped" in now:
                lines.append(f"{key:44} {rec['verdict']:9} skipped: {now['skipped']}")
                continue
            cust = "-" if now["customer_ok"] is None else f"{'ok' if now['customer_ok'] else 'FAIL'}/{now['customer_problems']}"
            same = not diff_views(rec, now, ("verdict", "first_failing_gate", "customer_ok", "customer_problems"))
            lines.append(f"{key:44} {rec['verdict']:9} {now['verdict']:9} {str(now['first_failing_gate'] or '-'):28} {cust:14} {str(now['route'] if now['route'] is not None else '-'):5}  "
                         + ("same" if same else "DIFFERS"))
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--corpus", default=str(REPO / "results" / "gate_replay" / "corpus.yaml"))
    ap.add_argument("--baseline", default=str(REPO / "results" / "gate_replay" / "baseline.json"))
    ap.add_argument("--expect")
    ap.add_argument("--code-root")
    ap.add_argument("--json", dest="json_out")
    ap.add_argument("--runs")
    ap.add_argument("--no-verify", action="store_true")
    ap.add_argument("--write-baseline", action="store_true")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args(argv)
    if a.code_root:                                                   # the gate code of another checkout: re-run this file with it first on the path
        env = dict(os.environ, PYTHONPATH=str(Path(a.code_root).resolve()))
        rest = [x for i, x in enumerate(sys.argv[1:] if argv is None else argv)]
        skip, args2 = False, []
        for i, x in enumerate(rest):
            if skip:
                skip = False
            elif x == "--code-root":
                skip = True
            elif not x.startswith("--code-root="):
                args2.append(x)
        return subprocess.call([sys.executable, str(Path(__file__).resolve()), *args2], env=env, cwd=str(REPO))
    sys.path.insert(0, str(REPO)) if str(REPO) not in sys.path and not os.environ.get("PYTHONPATH") else None
    corpus = load_yaml(Path(a.corpus))
    results, changed = run_all(corpus, set(a.runs.split(",")) if a.runs else None, not a.no_verify)
    runs_by_id = {r["id"]: r for r in corpus["runs"]}
    rec_diff = vs_recorded(results, runs_by_id)
    out: dict = {"corpus": a.corpus, "events": {k: {**v["now"], "stage": v["stage"], "visit": v["visit"]} for r in results for k, v in r["events"].items()},
                 "vs_recorded": rec_diff, "not_replayable": {r["id"]: r["not_replayable"] for r in results if r.get("not_replayable") is not None and not r["events"]}}
    if a.write_baseline:
        from_commit = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=REPO).stdout.strip()
        slim = {k: {f: v.get(f) for f in (*COMPARED, "stage", "visit")} for k, v in out["events"].items() if "skipped" not in v}
        Path(a.baseline).write_text(json.dumps({"commit": from_commit, "baseline_commit_of_corpus": corpus.get("baseline_commit"), "events": slim}, indent=1, sort_keys=True) + "\n")
    base = json.loads(Path(a.baseline).read_text()) if Path(a.baseline).is_file() else {"events": {}}
    base_diff = vs_baseline(results, base)
    out["vs_baseline"] = base_diff
    code = 0
    if not a.quiet:
        print(render(results))
        print(f"\nevents replayed: {len(out['events'])}; differ from the recorded verdict: {len(rec_diff)} "
              f"({sum(1 for x in rec_diff if x['explained'])} explained, {sum(1 for x in rec_diff if not x['explained'])} UNEXPLAINED)")
        for x in rec_diff:
            print(f"  vs recorded {x['key']}: {x['fields']} recorded {x['recorded']} now {x['now']} -- {x['explained'] or 'UNEXPLAINED'}")
        print(f"changed against the baseline replay (commit {str(base.get('commit', ''))[:9] or 'none'}): {len(base_diff)}")
        for x in base_diff:
            print(f"  vs baseline {x['key']}: {x['fields']} was {x['baseline']} now {x['now']}")
            for ln in x.get("customer_lines", [])[:5]:
                print(f"      customer gate: {ln}")
    if changed:
        print("EVIDENCE CHANGED in: " + "; ".join(f"{c['id']} ({', '.join(c['files'])})" for c in changed), file=sys.stderr)
        code = 2
    if a.expect:
        expect = (load_yaml(Path(a.expect)).get("expect") or [])
        unexpected, unseen = check_expect(base_diff, expect)
        out["unexpected"], out["predicted_not_seen"] = unexpected, unseen
        for u in unexpected:
            print(f"UNEXPECTED change {u['key']}: {u['fields']}", file=sys.stderr)
        for u in unseen:
            print(f"PREDICTED change not seen: {u['key']} {u.get('fields', '')}", file=sys.stderr)
        code = code or (1 if unexpected else 3 if unseen else 0)
    elif base_diff and not a.write_baseline:
        print(f"{len(base_diff)} change(s) against the baseline and no --expect file: exit 1", file=sys.stderr)
        code = code or 1
    if a.json_out:
        Path(a.json_out).write_text(json.dumps(out, indent=1, default=str) + "\n")
    return code


if __name__ == "__main__":
    sys.exit(main())
