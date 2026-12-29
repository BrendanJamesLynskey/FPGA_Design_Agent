"""Brief 396: two rules that keep the second read (``agent/graph/judge.py``) from losing a run or from sending an invented limit to the Designer.

1. :func:`settle`: when the only failures left are tests written for the judge's findings, and one repair has not made a test pass or no stage-2
   visit is left, the test leaves the gate and the finding is open for the person. The run goes on and is never a plain pass.
2. :func:`route`: when the failing check is one the bench read marked ``beyond_request`` (same file and test), the failure goes to the Verifier
   alone for one visit. Only if it still fails, with the check kept and its statement cited, does ordinary routing take it."""

from __future__ import annotations

import ast
import hashlib
import re
import shutil
from pathlib import Path
from typing import Any, Callable

from agent.graph import judge, switches, visit_cost
from flow import failure_kind

#: visits the Verifier gets alone when it keeps the check without citing a statement; after that ordinary routing takes it
VERIFIER_ONLY_MAX = 2
CITES = re.compile(r"\b(?:CUST-\d+[a-p]?|REQ-\w+)\b")
BENCH_FIRST_NOTE = ("[the bench's own check] A second read of the request found no statement that asks for the check that is failing:\n{rows}\n"
                    "Only you have been given this failure. If the request does not ask for it, remove or loosen the check. If it does, keep it and "
                    "cite the statement (its CUST or REQ id) in a comment beside the check. Do not change anything else.")
_LOC = re.compile(r'File "([^"]+\.py)", line (\d+)|\b([\w./-]+\.py):(\d+)\b|\b([\w./-]+\.py)\((\d+)\)')


def typed(kind: str, place: str, message: str) -> dict:
    """A typed failure reason (brief 394, docs/failure_kind.md): only ``kind`` and ``place`` reach the run record."""
    return {"kind": kind, "message": message, "place": place, "details": {}}


def reasons(rt: Any, state: dict, sim: dict, fails: list[str]) -> list[dict]:
    """The typed reason of a failed stage-2 visit whose failing simulation is a disagreement these rules know: a judge test that still fails after
    its repair (``missing_evidence``: the run does not say whether the test or the design is wrong), or a check the bench read found no statement
    for (``agent_bench``, on that read's word). ``[]`` when anything else failed too: a typed reason replaces the reading of the visit's wording."""
    if not judge.on(rt.cfg) or sim.get("ok") or sim.get("not_run") or any(not (x.startswith("simulate") or failure_kind._CONSEQUENCE.search(x)) for x in fails):
        return []
    if sim.get("invented_check"):
        return [typed("agent_bench", f"bench_check:{sim['invented_check']}", "no statement asks for the failing check")]
    ff = sim.get("first_failure") or {}
    said = "\n".join([str(ff.get("test") or ""), str(ff.get("where") or ""), str(sim.get("text") or "")])
    return [typed("missing_evidence", f"judge_test:{f['id']}", "the judge's test still fails after its repair")
            for f in judge.load_state(rt)["findings"] if f.get("test") and f["status"] == judge.FAILS and repaired_since(state, f)
            and re.search(rf"\b{re.escape(Path(f['test']).stem)}\b", said)][:1]


# ---- 1. a judge test never loses a run -------------------------------------------------------------------------------------------------

def _visit(state: dict) -> int:
    return int((state.get("visits") or {}).get("2", 1))


def repaired_since(state: dict, finding: dict) -> bool:
    """A stage-2 gate has been judged since the one that made the finding's test: its row, at the least, is in the history now. A visit number
    would not do: stage 2's start again after a route back."""
    at = finding.get("at")
    return at is not None and len(state.get("history") or []) > int(at)


def settle(rt: Any, state: dict, sim: dict, rerun: Callable[[], dict]) -> dict:
    """``sim`` is the stage-2 simulation of this visit; ``rerun`` runs it again. Returns the simulation the gate is to use. Never raises."""
    if not judge.on(rt.cfg) or not switches.on(rt.cfg, "set_aside") or sim.get("ok"):
        return sim
    try:
        return _settle(rt, state, sim, rerun)
    except Exception as e:                                    # noqa: BLE001 (the judge must never stop a run)
        judge._log(rt, "judge_error", error=f"settle: {type(e).__name__}: {e}"[:300])
        return sim


def _refused_tests(rt: Any, st: dict) -> list[tuple[dict, str]]:
    """The findings whose test in the bench the source scan refuses, with its lines."""
    from agent.core.tools import scan_sources
    bad = scan_sources(rt.session, python=True, hdl=True)
    out = [(f, "\n".join(x for x in bad if x.startswith(f"{f['test']}:"))) for f in st["findings"] if f.get("test") and (rt.design / f["test"]).is_file()]
    return [(f, why) for f, why in out if why]


def _settle(rt: Any, state: dict, sim: dict, rerun: Callable[[], dict]) -> dict:
    if sim.get("sim") in (None, "none") or sim.get("kind") in ("import_error", "firmware", "blocks", "reuse"):
        return sim
    st = judge.load_state(rt)
    if sim.get("not_run") and (refused := _refused_tests(rt, st)):          # brief 412: the scan refuses a judge's test: it leaves the bench, and the rest runs
        for f, why in refused:
            judge.reject(rt, f["test"])
            f.update(status=judge.REFUSED, failure=why[:600], moved_to=str(Path("rejected") / Path(f["test"]).name))
        judge.save_state(rt, st)
        judge._log(rt, "judge_test_refused", findings=[f["id"] for f, _ in refused])
        sim = rerun()
        if sim.get("ok"):
            return sim
    visit, left = _visit(state), judge._visits_left(rt, state)
    todo = [f for f in st["findings"] if f.get("test") and f["status"] == judge.FAILS and (rt.design / f["test"]).is_file()
            and (repaired_since(state, f) or not left)]
    if not todo:
        return sim
    ff = sim.get("first_failure") or {}
    said_by_sim = "\n".join([str(ff.get("test") or ""), str(ff.get("where") or ""), str(sim.get("text") or "")])
    results = {}
    for f in todo:                                            # each alone first: a failure that is not the judge's test sets nothing aside
        result, at, text = judge.run_test(rt, f["test"])
        if result == "refused":                               # another file of the design is refused: that is the bench's writer's, and nothing was run
            continue
        if result != "pass" or re.search(rf"\b{re.escape(Path(f['test']).stem)}\b", said_by_sim):
            results[f["id"], f["round"]] = (result, at, text)
    todo = [f for f in todo if (f["id"], f["round"]) in results]
    if not todo:
        return sim
    aside = judge.folder(rt) / "open"
    aside.mkdir(parents=True, exist_ok=True)

    def move(f: dict, out: bool) -> None:
        here, there = rt.design / f["test"], aside / Path(f["test"]).name
        src, dst = (here, there) if out else (there, here)
        if src.is_file():
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(dst))

    again: dict | None = None
    moved: list[dict] = []
    try:
        for f in todo:
            move(f, True)
            moved.append(f)
        again = rerun()
    finally:
        if again is None or not again.get("ok"):              # something else fails too: nothing is set aside, ordinary routing has it all
            for f in moved:
                move(f, False)
    if not again.get("ok"):
        return sim
    for f in todo:
        result, at, text = results[f["id"], f["round"]]
        said = " | ".join((at or {}).get("message", [])[:3]) or ("it fails in the whole bench, though it passes alone" if result == "pass"
                                                              else " ".join(text.split())[-300:])
        f.update(status=judge.OPEN_FAILS, moved_to=str(Path("open") / Path(f["test"]).name), failure=said[:600],
                 reason_kind=typed("missing_evidence", f"judge_test:{f['id']}", "the judge's test still fails: the test or the design is wrong"))
    judge.save_state(rt, st)
    judge._log(rt, "judge_test_set_aside", findings=[f["id"] for f in todo], visit=visit, visit_left=left)
    return again


# ---- 2. an invented limit does not reach the Designer first ---------------------------------------------------------------------------

def _function_at(tree: ast.Module, line: int) -> ast.AST | None:
    found = None
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.lineno <= line <= node.end_lineno:
            if found is None or node.lineno > found.lineno:
                found = node
    return found


def _locations(sim: dict) -> list[tuple[str, int]]:
    ff = sim.get("first_failure") or {}
    text = "\n".join([str(ff.get("where") or ""), *[str(x) for k in ("frames", "cause", "message") for x in ff.get(k) or []],
                      str(sim.get("text") or "")])
    out = []
    for m in _LOC.finditer(text):
        path, line = next((m[i], m[i + 1]) for i in (1, 3, 5) if m[i])
        if "site-packages" not in path:
            out.append((Path(path).name, int(line)))
    return out


def _match(design: Path, finding: dict, sim: dict) -> tuple[Path, str] | None:
    """The file and the source of the failing function, when the failing check is the finding's: the same file, and the same function (or, for a
    finding on a module-level constant, a function that uses the constant)."""
    name, line = Path(finding["file"]).name, int(finding.get("line") or 0)
    path = next((p for p in judge._bench_sources(design) if p.name == name and p.suffix == ".py"), None)
    if path is None or line < 1:
        return None
    src = path.read_text(errors="replace")
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return None
    at = _function_at(tree, line)
    constants = set()
    if at is None:
        constants = {t.id for n in tree.body if isinstance(n, (ast.Assign, ast.AnnAssign)) and n.lineno <= line <= n.end_lineno
                     for t in (n.targets if isinstance(n, ast.Assign) else [n.target]) if isinstance(t, ast.Name)}
    for other, where in _locations(sim):
        if other != name:
            continue
        failing = _function_at(tree, where)
        if failing is None:
            continue
        if (at is not None and failing.name == at.name) or constants & {n.id for n in ast.walk(failing) if isinstance(n, ast.Name)}:
            return path, "\n".join(src.split("\n")[failing.lineno - 1:failing.end_lineno])
    return None


def ran_and_failed(sim: dict) -> bool:
    """Brief 412: a check of the bench ran and failed. Not when the simulation was refused or stopped before it started, when the bench does not fit the
    top, or when it was cut at a time limit with nothing failed."""
    return not (sim.get("ok") or sim.get("not_run") or sim.get("no_parameter") or sim.get("kind") in ("time_limit", "firmware", "blocks", "reuse")
                or visit_cost.too_slow(sim))


def route(rt: Any, owners: dict[str, list[str]], sim: dict) -> dict[str, list[str]]:
    """The routing of a failed stage-2 visit under ``--judge on``: brief 390's bench note to the Verifier, then the invented-check rule."""
    owners = judge.deliver_bench(rt, owners)
    if not switches.on(rt.cfg, "bench_first") or not ran_and_failed(sim) or not owners or "verif" not in rt.cfg.services:
        return owners
    try:
        st = judge.load_state(rt)
        for b in st["bench"]:
            if b["kind"] != "beyond_request" or not (hit := _match(rt.design, b, sim)):
                continue
            path, body = hit
            tries, cited = int(b.get("verifier_only") or 0), bool(CITES.search(body))
            if tries >= VERIFIER_ONLY_MAX or (tries >= 1 and cited):
                judge._log(rt, "judge_bench_check_routed_ordinarily", file=b["file"], line=b["line"], cited=cited, verifier_visits=tries)
                continue
            sim["invented_check"] = f"{Path(b['file']).name}:{b['line']}"
            b["verifier_only"] = tries + 1
            b["function_sha256"] = hashlib.sha256(body.encode()).hexdigest()
            judge.save_state(rt, st)
            failures = [t for r in owners for t in owners[r] if t.startswith("[simulate]")]
            rest = {r: [t for t in texts if r == "tests" or not t.startswith("[simulate]")] for r, texts in owners.items()}
            rows = "- " + judge.row(b)
            rest["tests"] = [*[t for t in rest.get("tests", []) if t not in failures], *failures, BENCH_FIRST_NOTE.format(rows=rows)]
            judge._log(rt, "judge_bench_check_to_verifier_alone", file=b["file"], line=b["line"], verifier_visit=tries + 1)
            return {r: rest[r] for r in ("model", "tests", "rtl") if rest.get(r)} | {r: v for r, v in rest.items() if r not in ("model", "tests", "rtl") and v}
    except Exception as e:                                    # noqa: BLE001 (the judge must never stop a run)
        judge._log(rt, "judge_error", error=f"route: {type(e).__name__}: {e}"[:300])
    return owners
