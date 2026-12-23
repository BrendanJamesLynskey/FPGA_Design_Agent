#!/usr/bin/env python3
"""Can this test fail? Per-requirement mutation check of a design's customer-linked simulation requirements (brief 346).

    python3 -m flow.can_fail <design directory> [--only REQ-02,REQ-56] [--json OUT] [--max-mutants 120] [--wall-s 600]

A ``# req:`` tag is a claim written by the same model that wrote the test. This check asks for evidence: change the design in a way the requirement is about and see
whether a test linked to the requirement notices. The rules (which mutants count, how a linked test is run, what each verdict needs, the budget) are fixed in
results/346_can_fail/DESIGN.md. Mutants come from flow/mutation_blind.py (its operators, plus the opt-in dropped-action mutant); equivalence, when no test of the bench
tells a mutant apart, is decided by flow/mutation_equiv.py. Nothing is judged by hand and nothing is written to the design directory except by the caller.

Verdicts: ``can_fail``, ``cannot_fail``, ``undecided`` (with the reason), ``not_applicable`` (the requirement is proved only by hardware, analysis or formal).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from flow import mutation_blind, mutation_equiv  # noqa: E402

SCHEMA = "fpga-design-agent/can-fail/v1"
MAX_MUTANTS, WALL_S = 120, 600

# ---- the words of a requirement and the names of the RTL ---------------------------------------------------------------

#: words that are in most requirements or most RTL names and so say nothing about which part is meant
GENERIC = set("""a an and any are as at be been bit bits by clk clock cycle data design does each every for from give gives has have hold holds if in into is it its no not
of on once one only or per read reads register registers reset resets rst same set sets shows than that the then this to until value values when while with within
word words write writes written after before still its through used uses using equals equal appear appears stays stay times time number driven drives drive take takes
called named""".split())
SAME = [{"count", "cnt", "counter"}, {"error", "err", "errs", "errors"}, {"address", "addr", "addresse"}, {"control", "ctrl"}, {"length", "len"}, {"select", "sel"},
        {"enable", "en"}, {"status", "stat"}, {"sync", "synchroniser", "synchronizer"}]


def _norm(w: str) -> str:
    w = w.lower()
    return w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w


def _forms(w: str) -> set[str]:
    return next((s | {w} for s in SAME if w in s), {w})


def terms(text: str) -> list[str]:
    """The names a requirement's text mentions: identifiers kept whole (``PUSH_N``), plain words made singular, generic words left out."""
    out = []
    for tok in re.findall(r"(?<![0-9A-Za-z_])[A-Za-z_]\w*", text):
        t = _norm(tok)
        if len(t) >= 3 and t not in GENERIC and tok.lower() not in GENERIC and t not in out:
            out.append(t)
    return out


def parts(ident: str) -> set[str]:
    return {_norm(p) for p in re.split(r"_|(?<=[a-z])(?=[A-Z])", ident) if len(p) >= 2}


def matching(term: str, names: set[str]) -> set[str]:
    """The names (identifiers) a term stands for: the whole name, or a name holding every part of the term; failing that, for a compound term, any part of three
    letters or more."""
    tparts = [p for p in term.split("_") if len(p) >= 2]
    hit = {n for n in names if _norm(n) == term or (tparts and all(_forms(_norm(p)) & parts(n) for p in tparts))}
    if not hit and "_" in term:
        hit = {n for n in names for p in tparts if len(p) >= 3 and _forms(_norm(p)) & parts(n)}
    return hit


_IDENT = re.compile(r"(?<![0-9A-Za-z_'$.])[A-Za-z_]\w*")
_KEYWORDS = set("if else begin end case casez unique priority endcase always always_ff always_comb always_latch posedge negedge assign logic wire reg for int return "
                "default function localparam parameter or and not".split())


def idents(code: str) -> set[str]:
    return {w for w in _IDENT.findall(code) if w not in _KEYWORDS}


def aliases(texts: list[str]) -> dict[str, set[str]]:
    """identifier -> the other names it carries: a read-mux arm ``A_CRC: rd = crc_q ^ x;`` names ``crc_q`` CRC, and ``assign do_init = sel_ctrl && d[0];`` gives
    ``do_init`` the names of ``sel_ctrl`` (two steps)."""
    lines = [l.split("//", 1)[0] for t in texts for l in t.splitlines()]
    out: dict[str, set[str]] = {}
    for l in lines:
        m = re.match(r"\s*(?:ADDR|A|OFF|REG)_(\w+)\s*:\s*(.*)", l)
        if m:
            for i in idents(m.group(2).split("=", 1)[-1]):
                out.setdefault(i, set()).add(m.group(1))
    direct: dict[str, set[str]] = {}
    for l in lines:
        m = re.match(r"\s*(?:assign|wire|logic)\s+(?:\[[^\]]*\]\s*)?(\w+)\s*=\s*(.*);", l)
        if m:
            direct.setdefault(m.group(1), set()).update(idents(m.group(2)))
    for name, used in direct.items():
        more = set(used)
        for u in used:
            more |= direct.get(u, set())
        out.setdefault(name, set()).update(re.sub(r"^(?:ADDR|A|OFF|REG)_", "", u) for u in more if re.match(r"(?:ADDR|A|OFF|REG)_|sel_", u))
    return out


def guards(lines: list[str], line: int, col: int) -> str:
    """The conditions around a line (1-based), by indentation: every line above with a smaller indent, and what stands before the statement on its own line."""
    own = lines[line - 1].split("//", 1)[0]
    found = [own[:col]] if re.search(r"\b(if|case)\b|:", own[:col]) else []
    indent = len(own) - len(own.lstrip())
    for raw in reversed(lines[:line - 1]):
        code = raw.split("//", 1)[0]
        if not code.strip():
            continue
        i = len(code) - len(code.lstrip())
        if i < indent:
            indent = i
            if re.match(r"\s*(module|always)", code):
                break
            found.append(code)
    return "\n".join(found)


def relevance(req_terms: list[str], mutants: list[dict], info: dict[str, dict]) -> tuple[list[str], list[str]]:
    """(relevant mutants, focus mutants) by name, for one requirement's terms. ``info[name]`` = {line: names on the changed line, guard: names in the conditions,
    target: names of the assigned signal (dropped-action mutants only)}."""
    every = set().union(*[i["line"] | i["guard"] for i in info.values()]) if info else set()
    hits = {t: matching(t, every) for t in req_terms}
    named = set().union(*hits.values()) if hits else set()
    rel = [m["name"] for m in mutants if (info[m["name"]]["line"] | info[m["name"]]["guard"]) & named]
    focus = []
    for m in mutants:
        i = info[m["name"]]
        if m["class"] != "dropped_action":
            continue
        at_target = {t for t, h in hits.items() if h & i["target"]}
        at_guard = {t for t, h in hits.items() if h & i["guard"]}
        if at_target and at_guard - at_target:
            focus.append(m["name"])
    return rel, focus


# ---- the design: which requirements, which tests -----------------------------------------------------------------------

def requirements(design: Path) -> list[dict]:
    """The customer-linked requirements with the cocotb tests that verify them by simulation (``tests`` empty: not this check's business)."""
    import yaml
    from flow import traceability as tr
    from flow import verif_gates as vg
    spec = yaml.safe_load((design / "spec.yaml").read_text()) or {}
    plan = yaml.safe_load((design / "verif" / "testplan.yaml").read_text()) or {}
    reqs = [r for r in spec.get("requirements") or [] if isinstance(r, dict) and r.get("id")]
    known = {str(r["id"]) for r in reqs}
    bench = plan.get("bench") or {}
    named = str(bench.get("dir") or "tests")
    if f"{design.name}/" in named:                       # an agent run names its files from its checkout: runs/<run>/<design>/tests
        named = named.split(f"{design.name}/", 1)[1]
    arts = tr.bench_artefacts(design / named, bench.get("modules") or [], known)
    tests = {a["name"] for a in arts if a["kind"] == "test"}
    entries = [e for e in plan.get("proof") or [] if isinstance(e, dict)]
    replanned = [e for e in vg.replan_entries(plan, reqs)[0] if (e.get("replan") or {}).get("to") == "simulation"]
    out = []
    for r in reqs:
        if not r.get("from"):
            continue
        rid, proof = str(r["id"]), r.get("proof") or []
        linked = []
        if "simulation" in proof:
            linked += [a["name"] for a in arts if a["kind"] == "test" and rid in a["cites"]]
            linked += [str(e.get("artefact")) for e in entries if e.get("requirement") == rid and e.get("method") == "simulation"]
        linked += [str(e.get("artefact")) for e in replanned if e.get("requirement") == rid]
        out.append({"id": rid, "text": str(r.get("text") or ""), "tests": [t for t in dict.fromkeys(linked) if t in tests],
                    "simulation": "simulation" in proof or any(e.get("requirement") == rid for e in replanned)})
    return out


def design_hashes(design: Path) -> str:
    h = hashlib.sha256()
    for sub in ("rtl", "tests", "verif", "data"):
        for p in sorted((design / sub).rglob("*")):
            if p.is_file() and "__pycache__" not in p.parts:
                h.update(str(p.relative_to(design)).encode() + b"\0" + p.read_bytes())
    h.update((design / "spec.yaml").read_bytes())
    return h.hexdigest()


# ---- running the bench -------------------------------------------------------------------------------------------------

class Bench:
    """Runs the design's own pytest entry on a scratch copy of the design, one test (or all) at a time, against the RTL or a mutant of it."""

    def __init__(self, design: Path, work: Path, log=lambda *_: None):
        self.design = work / "runs" / design.name
        shutil.copytree(design, self.design, ignore=shutil.ignore_patterns("build", "__pycache__", ".git", "*.pyc"))
        self.work, self.log = work, log
        self.entries = sorted((self.design / "tests").glob("test_*_rtl.py"))
        self.builds: list[dict] = []
        self.cache: dict[tuple[str, str], str] = {}
        self.seconds: dict[str, float] = {}           # test (or "" for all) -> its unmutated wall time
        self.alone_unsafe: set[str] = set()           # tests that do not pass alone on the unmutated design: judged from a run of the whole bench
        self.n_runs = 0

    def run(self, test: str, mutant_dir: Path | None, timeout_s: float) -> tuple[dict[str, str], str]:
        """(test name -> pass | fail, how the run ended: done | timeout | no_result). ``test`` '' runs the whole bench."""
        self.n_runs += 1
        out = self.work / "out" / str(self.n_runs)
        out.mkdir(parents=True)
        env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(ROOT), os.environ.get("PYTHONPATH", "")]), FDA_SIM_RESULTS_DIR=str(out / "sim"),
                   FDA_CANFAIL_BUILDS=str(out / "builds.jsonl"), PYTHONDONTWRITEBYTECODE="1")
        for k in ("FDA_MUTANT_ORIG", "FDA_MUTANT_DIR", "COCOTB_TEST_FILTER", "COCOTB_TESTCASE", "FDA_SIM_JOURNAL", "FDA_LOCKSTEP", "FDA_FSM_TRACE"):
            env.pop(k, None)
        if mutant_dir:
            env |= {"FDA_MUTANT_ORIG": str(self.design / "rtl"), "FDA_MUTANT_DIR": str(mutant_dir)}
        if test:
            env["COCOTB_TEST_FILTER"] = f"^{re.escape(test)}$"
        p = subprocess.Popen([sys.executable, "-m", "pytest", "-q", "-x", "--no-header", "-p", "no:cacheprovider", "-p", "flow.can_fail_plugin", *map(str, self.entries)],
                             cwd=self.design, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, start_new_session=True)
        how = "done"
        try:
            text, _ = p.communicate(timeout=timeout_s)
        except subprocess.TimeoutExpired:
            os.killpg(p.pid, signal.SIGKILL)
            text, _ = p.communicate()
            how = "timeout"
        res: dict[str, str] = {}
        for x in sorted((out / "sim").glob("seed*/results.xml")):
            for tc in ET.parse(x).getroot().iter("testcase"):
                if tc.find("skipped") is None:
                    name = f"{tc.get('classname')}.{tc.get('name')}"
                    res[name] = "fail" if tc.find("failure") is not None or tc.find("error") is not None else "pass"
        if (out / "builds.jsonl").is_file() and not self.builds:
            self.builds = [json.loads(l) for l in (out / "builds.jsonl").read_text().splitlines()]
        if how == "done" and not res:
            how = "no_result"
        self.last_output = text[-2000:]
        shutil.rmtree(out, ignore_errors=True)
        return res, how

    def outcome(self, mutant: dict, mdir: Path, test: str) -> str:
        """``fail`` | ``pass`` | ``timeout`` | ``invalid`` of one test on one mutant, run alone (or, for a test that cannot run alone, with the whole bench)."""
        solo = "" if test in self.alone_unsafe else test
        key = (mutant["name"], solo)
        if key not in self.cache:
            res, how = self.run(solo, mdir, max(60.0, 6 * self.seconds.get(solo, 60.0)))
            self.cache[key] = json.dumps([res, how])
            self.log(f"  {mutant['name']:52s} {solo or '(whole bench)':40s} {how} {sum(v == 'fail' for v in res.values())} failing")
        res, how = json.loads(self.cache[key])
        if test:
            if test in res:
                return res[test]
            return "timeout" if how == "timeout" else "invalid"
        if "fail" in res.values():
            return "fail"
        return "pass" if how == "done" else ("timeout" if how == "timeout" else "invalid")


def reachable(files: list[Path], top: str) -> list[Path]:
    """The files that hold ``top`` and every module it instantiates, so that no mutant is made in code the simulation does not run."""
    text = {f: re.sub(r"//[^\n]*|/\*.*?\*/", "", f.read_text(errors="replace"), flags=re.S) for f in files}
    where = {m: f for f, t in text.items() for m in re.findall(r"^\s*module\s+(\w+)", t, re.M)}
    seen, todo = [], [top]
    while todo:
        m = todo.pop()
        if m in seen or m not in where:
            continue
        seen.append(m)
        todo += [o for o in where if o != m and re.search(rf"(?<![\w.]){o}\s*(?:#|\w+\s*(?:\[[^\]]*\]\s*)?\()", text[where[m]])]
    return sorted({where[m] for m in seen})


# ---- the check ---------------------------------------------------------------------------------------------------------

def _short(tests: list[str]) -> str:
    return ", ".join(t.split(".")[-1] for t in tests)


def check(design: Path, only: list[str] | None = None, max_mutants: int = MAX_MUTANTS, wall_s: float = WALL_S, formal: bool = True, log=lambda *_: None) -> dict[str, Any]:
    """The record of one design: ``requirements`` (id -> verdict, reason, tests, and for ``cannot_fail`` the mutant and the message), ``problems`` (one plain line per
    ``cannot_fail``), counts and wall time. ``ran`` is False, with a ``note``, when the bench does not pass unmutated: the simulation gate reports that."""
    t0 = time.monotonic()
    design = Path(design).resolve()
    rec: dict[str, Any] = {"schema": SCHEMA, "design": design.name, "design_sha256": design_hashes(design), "ran": False, "note": "", "requirements": {}, "problems": [],
                           "budget": {"max_mutants": max_mutants, "wall_s": wall_s}}
    reqs = [r for r in requirements(design) if not only or r["id"] in only]
    open_: dict[str, dict] = {}
    for r in reqs:
        if not r["tests"]:
            rec["requirements"][r["id"]] = {"verdict": "not_applicable", "reason": "no simulation test verifies it" if r["simulation"] else "not proved by simulation", "tests": []}
        else:
            open_[r["id"]] = r
    work = Path(tempfile.mkdtemp(prefix="can_fail_"))
    try:
        bench = Bench(design, work, log)
        res, how = bench.run("", None, 3600)
        bench.seconds[""] = time.monotonic() - t0
        if how != "done" or "fail" in res.values() or not bench.builds:
            rec["note"] = f"the bench does not pass on the unmutated design ({how}; failing: {[k for k, v in res.items() if v == 'fail']}): nothing is checked"
            rec["wall_seconds"] = round(time.monotonic() - t0, 1)
            return rec
        for test in sorted({t for r in open_.values() for t in r["tests"]}):
            s = time.monotonic()
            res, how = bench.run(test, None, max(60.0, 6 * bench.seconds[""]))
            bench.seconds[test] = time.monotonic() - s
            if res.get(test) != "pass":
                bench.alone_unsafe.add(test)

        build = bench.builds[0]
        rtl = bench.design / "rtl"
        sources = [p for p in (Path(s) for s in build["sources"]) if p.parent.resolve() == rtl.resolve() and p.suffix in (".sv", ".v")]
        files = [f for f in reachable(sources, build["toplevel"]) if "stub" not in f.name]
        mutants = mutation_blind.candidates(files) + mutation_blind.drop_candidates(files)
        names = aliases([f.read_text(errors="replace") for f in files])
        lines = {f.name: f.read_text(errors="replace").splitlines() for f in files}

        def named(code: str) -> set[str]:
            ids = idents(code)
            return ids | {a for i in ids for a in names.get(i, ())}

        info = {}
        for m in mutants:
            g = "\n".join(l for l in guards(lines[m["file"]], m["line"], m["col"]).splitlines() if not re.search(r"\b\w*(rst|reset)\w*\b", l))
            info[m["name"]] = {"line": named(m["old_line"]), "guard": named(g), "target": named(m.get("target", ""))}
        by_name = {m["name"]: m for m in mutants}
        for rid, r in open_.items():
            r["terms"] = terms(r["text"])
            r["relevant"], r["focus"] = relevance(r["terms"], mutants, info)

        dirs: dict[str, Path | None] = {}

        def mutant_dir(name: str) -> Path | None:
            if name not in dirs:
                m = by_name[name]
                new = mutation_blind.apply(m, (rtl / m["file"]).read_text(errors="replace"))
                if new is None:
                    dirs[name] = None
                else:
                    dirs[name] = work / "mutants" / name
                    dirs[name].mkdir(parents=True)
                    (dirs[name] / m["file"]).write_text(new)
            return dirs[name]

        simulated: set[str] = set()

        def spent(name: str) -> bool:
            return time.monotonic() - t0 > wall_s or (name not in simulated and len(simulated) >= max_mutants)

        def linked(name: str, r: dict) -> tuple[str, str]:
            """(``fail`` | ``pass`` | ``unknown`` | ``budget``, the failing test): do the requirement's tests notice this mutant? Cheapest test first, stop at a failure."""
            d, unknown = mutant_dir(name), False
            for test in sorted(r["tests"], key=lambda t: bench.seconds.get(t, 1e9)):
                if spent(name):
                    return "budget", ""
                if d is None:
                    return "unknown", ""
                simulated.add(name)
                o = bench.outcome(by_name[name], d, test)
                if o == "fail":
                    return "fail", test
                unknown = unknown or o != "pass"
            return ("unknown" if unknown else "pass"), ""

        equivalence: dict[str, str] = {}

        def differs(name: str) -> str:
            """``not_equivalent`` | ``equivalent`` | ``undecided`` | ``budget``: any failing test of the whole bench proves the mutant differs; only when none fails is
            the formal miter asked."""
            if name not in equivalence:
                if spent(name):
                    return "budget"
                simulated.add(name)
                o = bench.outcome(by_name[name], mutant_dir(name), "")
                if o == "fail":
                    equivalence[name] = "not_equivalent"
                elif o != "pass" or not formal:
                    equivalence[name] = "undecided"
                else:
                    m = by_name[name]
                    target = {"top": build["toplevel"], "clocks": [c for c in ("clk",) if c in idents("\n".join(sum(lines.values(), [])))],
                              "extra_sources": [p for p in sources if p not in files]}
                    mut = [dirs[name] / f.name if f.name == m["file"] else f for f in files]
                    v = mutation_equiv.classify(files, mut, target, {"params": build["parameters"]}, bmc_depth=20, bmc_s=30, prove_s=60)
                    equivalence[name] = v["verdict"] if v["verdict"] in ("equivalent", "not_equivalent") else "undecided"
            return equivalence[name]

        def verdict(rid: str, v: str, reason: str, mutant: str | None = None, test: str = "") -> None:
            r = open_.pop(rid)
            row: dict[str, Any] = {"verdict": v, "reason": reason, "tests": r["tests"], "relevant_mutants": len(r["relevant"]), "focus_mutants": len(r["focus"])}
            if mutant:
                m = by_name[mutant]
                row["mutant"] = {"name": mutant, "file": m["file"], "line": m["line"], "change": f"`{m['old_line']}` became `{m['new_line']}`", "why": m["why"]}
            if test:
                row["killed_by"] = test
            if v == "cannot_fail":
                c = row["mutant"]
                row["message"] = (f"requirement {rid} (\"{r['text'][:140]}\"): its linked test(s) {_short(r['tests'])} all pass with {c['file']} line {c['line']} changed: "
                                  f"{c['change']} ({c['why']}). Make one of them fail on that change, or move the req tag to a test that does check {rid}.")
                rec["problems"].append(row["message"])
            rec["requirements"][rid] = row

        for rid in [rid for rid, r in open_.items() if not r["relevant"]]:
            verdict(rid, "undecided", "no mutant touches what the requirement names (" + ", ".join(open_[rid]["terms"][:8]) + ")")

        # focus mutants first: the action the requirement names is dropped
        for rid in list(open_):
            r, doubt, killed = open_[rid], "", None
            for name in r["focus"]:
                o, test = linked(name, r)
                if o == "fail":
                    killed = killed or (name, test)
                elif o == "pass":
                    e = differs(name)
                    if e == "not_equivalent":
                        verdict(rid, "cannot_fail", "a linked test never notices the dropped action", name)
                        break
                    if e != "equivalent":
                        doubt = f"a dropped action the linked tests miss could not be decided ({name}: {e})"
                else:
                    doubt = "budget ended" if o == "budget" else f"a focus mutant gave no result ({name})"
            else:
                if doubt:
                    verdict(rid, "undecided", doubt)
                elif killed:
                    verdict(rid, "can_fail", "a linked test fails on a relevant mutant", killed[0], killed[1])

        # then one kill per requirement: the mutants that serve the most requirements still open first
        tried: dict[str, set[str]] = {rid: set() for rid in open_}
        blurred: set[str] = set()
        while open_:
            left = {rid: [n for n in r["relevant"] if n not in tried[rid]] for rid, r in open_.items()}
            left = {rid: ns for rid, ns in left.items() if ns}
            if not left:
                break
            rid = min(left, key=lambda k: (len(tried[k]), k))
            share = {n: sum(n in ns for ns in left.values()) for n in left[rid]}
            done = {k[0] for k in bench.cache}
            name = max(left[rid], key=lambda n: (n in done, share[n], by_name[n]["class"] == "dropped_action"))
            tried[rid].add(name)
            o, test = linked(name, open_[rid])
            if o == "fail":
                verdict(rid, "can_fail", "a linked test fails on a relevant mutant", name, test)
            elif o == "budget":
                verdict(rid, "undecided", "budget ended before a linked test failed on a relevant mutant")
            elif o == "unknown":
                blurred.add(rid)
        for rid in list(open_):
            r = open_[rid]
            if rid in blurred:
                verdict(rid, "undecided", "no kill, and a relevant mutant timed out or did not build")
                continue
            found = None
            for name in sorted(r["relevant"], key=lambda n: by_name[n]["class"] != "dropped_action"):
                e = differs(name)
                if e in ("not_equivalent", "budget"):
                    found = name if e == "not_equivalent" else None
                    break
            if found:
                verdict(rid, "cannot_fail", "the linked tests kill none of the relevant mutants", found)
            else:
                verdict(rid, "undecided", "the linked tests kill no relevant mutant and none is shown to differ from the design")

        rec.update(ran=True, mutants={"made": len(mutants), "dropped_action": sum(m["class"] == "dropped_action" for m in mutants), "simulated": len(simulated),
                                      "simulator_runs": bench.n_runs}, files=[f.name for f in files], alone_unsafe=sorted(bench.alone_unsafe))
    finally:
        shutil.rmtree(work, ignore_errors=True)
    rec["counts"] = {v: sum(x["verdict"] == v for x in rec["requirements"].values()) for v in ("can_fail", "cannot_fail", "undecided", "not_applicable")}
    rec["wall_seconds"] = round(time.monotonic() - t0, 1)
    return rec


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("design")
    ap.add_argument("--only", default="")
    ap.add_argument("--json", default="")
    ap.add_argument("--max-mutants", type=int, default=MAX_MUTANTS)
    ap.add_argument("--wall-s", type=float, default=WALL_S)
    ap.add_argument("--no-formal", action="store_true")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args(argv)
    rec = check(Path(a.design), only=[x for x in a.only.split(",") if x] or None, max_mutants=a.max_mutants, wall_s=a.wall_s, formal=not a.no_formal,
                log=(lambda *_: None) if a.quiet else (lambda s: print(s, flush=True)))
    if a.json:
        Path(a.json).write_text(json.dumps(rec, indent=1) + "\n")
    if not rec["ran"]:
        print(rec["note"])
        return 2
    for rid, x in rec["requirements"].items():
        if x["verdict"] != "not_applicable":
            print(f"{rid:10s} {x['verdict']:12s} {x['reason']}")
    for p in rec["problems"]:
        print(p)
    print(f"{rec['counts']}; {rec['mutants']['simulated']} of {rec['mutants']['made']} mutants simulated; {rec['wall_seconds']} s")
    return 1 if rec["problems"] else 0


if __name__ == "__main__":
    sys.exit(main())
