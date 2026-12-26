#!/usr/bin/env python3
"""Boundary probe (brief 254): does a test drive another input inside the window a requirement names?

A requirement that names a **timing window** ("h_rdata shows the addressed register within 2 clocks of h_re", "a write takes effect 1 clock after
h_we") or a **coincidence of inputs** ("INIT wins over a push in the same clock") leaves a corner: what happens when *another* input arrives while the
window is open? Brief 253 found that a design and its tests can settle that corner silently (the RTL sampled the read at ``h_re``, no test pushed one
clock after it) and no role raised a gap report. This probe is a no-model check that the tests stage or the Verifier can run on a design directory:

    python -m flow.boundary_probe <design dir> [--json OUT] [--yaml OUT]

For every requirement of ``spec.yaml`` it decides (from the text alone, by the patterns below) whether the requirement is a **window** (an anchor input,
a number of clocks N), a **coincidence** (two inputs in one clock), or neither. For a window or coincidence **anchored on an input port of the spec**
it reads the cocotb tests that trace to the requirement (``verif/testplan.yaml`` ``tests:``, else a ``# req: REQ-nn`` comment above a test, else every
test of the bench) and replays them *statically*: ``ast`` walks each test body, inlines the helper coroutines of the same module (``cyc``, ``wr``, ...),
and counts clock edges (``await RisingEdge``, ``ClockCycles``, a call of a helper that awaits one) to give every drive of an input a clock index.

The boundary is **covered** when some test drives another single-bit input (not the anchor, not a clock or reset) at a clock index ``t`` with
``s <= t <= s + N - 1`` of a drive ``s`` of the anchor (a coincidence: a second input in the same clock as the anchor). The window is read as the clocks
at which an input is still sampled before the answer must show: ``within 2 clocks of h_re`` is the clocks ``s`` and ``s + 1``. When no test does that, the
probe writes a **candidate** gap (``kind: not_covered``, the question, the evidence) to ``build/gap_candidates.yaml``. A candidate is not a report: it is
never written to ``GAP_REPORT.yaml`` and never reaches the checker; a role, or the planner, decides whether to raise it.

What it does not do (stated so nobody reads more into a pass): it is a pattern match on the requirement text and a static replay of the benches, not a
proof. A requirement with no anchor port in its text is **not assessed** (counted, not flagged). It does not know the RTL, does not run the simulation, and
does not check that the test *asserts* anything about the corner, only that the corner is *driven*. Loops are unrolled up to three times; a branch is read as
its first arm; an input driven with a name or an expression counts as driven (it may be 0 at run time).
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any

import yaml

from flow import spec_read

WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "1": 1, "2": 2, "3": 3, "4": 4}
CLK = r"(?:[A-Za-z0-9_]*\s+)?(?:clocks?|clks?|cycles?)"
WINDOW_PATS = [
    re.compile(r"\bwithin\s+(\d+)\s+" + CLK + r"\s+(?:of|after|from)\s+(.+)", re.I),
    re.compile(r"\b(?:at most|no more than)\s+(\d+)\s+" + CLK + r"\s+(?:of|after|from)\s+(.+)", re.I),
    re.compile(r"\b(\d+|one|two|three)\s+" + CLK + r"\s+(?:after|from|of)\s+(.+)", re.I),
    re.compile(r"\bthe\s+(next)\s+(?:clock|cycle)\s+(?:after|from)\s+(.+)", re.I),
]
COINC_PAT = re.compile(r"\b(same\s+(?:clock|cycle)|simultaneous(?:ly)?|at the same time|coincid\w*|wins over|has priority|takes priority|collid\w*)\b", re.I)
IGNORE_PORTS = re.compile(r"^(clk\w*|rst\w*|reset\w*|aresetn|areset\w*|sys_clk\w*)$", re.I)
UNROLL = 3
MAX_DEPTH = 4


# ---- classify a requirement ------------------------------------------------------------------------------------------------------------
@dataclass
class Req:
    id: str
    text: str
    kind: str = "none"                       # window | coincidence | none
    n: int = 0                               # window length in clocks
    anchors: list[str] = field(default_factory=list)
    assessed: bool = False
    why_not: str = ""


DATA_LIKE = re.compile(r"addr|data|word|din\b|value|count|len|bytes|mask|sel\b|idx|index|cfg|param", re.I)


def input_ports(spec: dict, design: Path | None = None) -> dict[str, int]:
    """The inputs the probe may treat as anchors or as "another input": the input ports of ``spec.yaml`` (with their widths) and every signal the bench itself
    drives (``<handle>.<name>.value = ...``), which covers a register-port protocol that the spec describes in prose. A bench-driven name the spec does not list is a
    single bit unless its name says data or address. (Version 2: the first scan, ``fp_scan_v1.json``, read the spec's ports only and assessed 4 of 49.)"""
    ports = {p["name"]: int(p.get("width") or 1) for p in spec.get("ports") or []
             if (spec_read.direction(p) == "in" or str(p.get("direction", "")).endswith("input")) and not IGNORE_PORTS.match(str(p["name"]))}
    if design is not None:
        for f in bench_files(design):
            for n in re.findall(r"\b(?:\w+\.)+(\w+)\.value\s*=", f.read_text(errors="replace")):
                if n not in ports and not IGNORE_PORTS.match(n):
                    ports[n] = 32 if DATA_LIKE.search(n) else 1
    return ports


def ports_in(text: str, ports: dict[str, int]) -> list[str]:
    return [p for p in ports if re.search(r"(?<![A-Za-z0-9_])" + re.escape(p) + r"(?![A-Za-z0-9_])", text)]


def classify(rid: str, text: str, ports: dict[str, int]) -> Req:
    r = Req(id=rid, text=" ".join(str(text).split()))
    for pat in WINDOW_PATS:
        m = pat.search(r.text)
        if m:
            g = m.group(1).lower()
            r.kind, r.n = "window", (1 if g == "next" else WORDS.get(g, int(g) if g.isdigit() else 1))
            r.anchors = ports_in(m.group(2), ports)
            break
    if r.kind == "none" and COINC_PAT.search(r.text):
        r.kind = "coincidence"
        r.anchors = ports_in(r.text, ports)
    if r.kind == "none":
        return r
    if not r.anchors:
        r.why_not = "no input port of the spec is named where the window or coincidence is stated"
    elif r.kind == "coincidence" and len(r.anchors) < 2:
        r.why_not = "a coincidence names fewer than two input ports"
    else:
        r.assessed = True
    return r


# ---- static replay of a cocotb bench ---------------------------------------------------------------------------------------------------
@dataclass
class Drive:
    port: str
    step: int
    line: int


class Replay:
    def __init__(self, module: ast.Module, ports: dict[str, int]):
        self.funcs = {n.name: n for n in module.body if isinstance(n, (ast.AsyncFunctionDef, ast.FunctionDef))}
        self.methods: dict[str, ast.AST] = {}                 # methods of the module's classes, by name (the first of a name wins): bus drivers are often classes
        for c in module.body:
            if isinstance(c, ast.ClassDef):
                for m in c.body:
                    if isinstance(m, (ast.AsyncFunctionDef, ast.FunctionDef)) and m.name not in self.methods and not m.name.startswith("__"):
                        self.methods[m.name] = m
        self.ports = ports
        self.step = 0
        self.drives: list[Drive] = []

    # value of an expression for "is it driven non-zero": True / False / None (unknown, treated as driven)
    def truth(self, e: ast.AST | None, env: dict[str, ast.AST]) -> bool | None:
        if e is None:
            return False
        if isinstance(e, ast.Constant):
            return bool(e.value)
        if isinstance(e, ast.Name) and e.id in env:
            return self.truth(env[e.id], {}) if env[e.id] is not e else None
        if isinstance(e, ast.UnaryOp) and isinstance(e.op, ast.Not):
            t = self.truth(e.operand, env)
            return None if t is None else (not t)
        return None

    def const_int(self, e: ast.AST | None, env: dict[str, ast.AST]) -> int | None:
        if isinstance(e, ast.Constant) and isinstance(e.value, int):
            return e.value
        if isinstance(e, ast.Name) and e.id in env and env[e.id] is not e:
            return self.const_int(env[e.id], {})
        return None

    def port_of(self, target: ast.AST) -> str | None:
        # dut.<port>.value
        if isinstance(target, ast.Attribute) and target.attr == "value" and isinstance(target.value, ast.Attribute):
            return target.value.attr
        return None

    def run_test(self, fn: ast.AST) -> None:
        self.step, self.drives = 0, []
        self.block(fn.body, {}, 0)

    def block(self, body: list[ast.stmt], env: dict[str, ast.AST], depth: int) -> None:
        for st in body:
            self.stmt(st, env, depth)

    def stmt(self, st: ast.stmt, env: dict[str, ast.AST], depth: int) -> None:
        if isinstance(st, ast.Assign):
            for t in st.targets:
                p = self.port_of(t)
                if p in self.ports and self.truth(st.value, env) is not False:
                    self.drives.append(Drive(p, self.step, st.lineno))
                elif isinstance(t, ast.Name):
                    env[t.id] = st.value
            self.expr(st.value, env, depth)
        elif isinstance(st, ast.Expr):
            self.expr(st.value, env, depth)
        elif isinstance(st, ast.For):
            n, lo = UNROLL, 1
            it = st.iter
            if isinstance(it, ast.Call) and isinstance(it.func, ast.Name) and it.func.id == "range" and it.args:
                k = self.const_int(it.args[-1] if len(it.args) < 2 else it.args[1], env)
                lo = (self.const_int(it.args[0], env) if len(it.args) > 1 else 0) or 0
                n = UNROLL if k is None else min(UNROLL, max(0, k - lo))
            elif isinstance(it, (ast.List, ast.Tuple)):
                n = min(UNROLL, len(it.elts))
            for i in range(n):
                e2 = dict(env)
                if isinstance(st.target, ast.Name):
                    e2[st.target.id] = ast.Constant(value=lo + i)       # the value of a constant range; otherwise 1, 2, 3 stand for it
                self.block(st.body, e2, depth)
        elif isinstance(st, ast.While):
            for _ in range(2):
                self.block(st.body, dict(env), depth)
        elif isinstance(st, (ast.If,)):
            self.block(st.body, env, depth)
        elif isinstance(st, (ast.With, ast.AsyncWith)):
            self.block(st.body, env, depth)
        elif isinstance(st, ast.Return) and st.value is not None:
            self.expr(st.value, env, depth)
        elif isinstance(st, ast.AugAssign) or isinstance(st, ast.AnnAssign):
            if getattr(st, "value", None) is not None:
                self.expr(st.value, env, depth)

    def expr(self, e: ast.AST, env: dict[str, ast.AST], depth: int) -> None:
        if isinstance(e, ast.Await):
            self.call(e.value, env, depth, awaited=True)
        elif isinstance(e, ast.Call):
            self.call(e, env, depth, awaited=False)
        else:
            for c in ast.iter_child_nodes(e):
                self.expr(c, env, depth)

    def call(self, c: ast.AST, env: dict[str, ast.AST], depth: int, awaited: bool) -> None:
        if not isinstance(c, ast.Call):
            if isinstance(c, ast.AST):
                for ch in ast.iter_child_nodes(c):
                    self.expr(ch, env, depth)
            return
        name = c.func.id if isinstance(c.func, ast.Name) else (c.func.attr if isinstance(c.func, ast.Attribute) else "")
        for a in list(c.args) + [k.value for k in c.keywords]:
            if isinstance(a, ast.Await):
                self.expr(a, env, depth)
        if awaited and name in ("RisingEdge", "FallingEdge"):
            self.step += 1
        elif awaited and name == "ClockCycles":
            k = self.const_int(c.args[1], env) if len(c.args) > 1 else None
            self.step += k if k is not None else 1
        elif ((isinstance(c.func, ast.Name) and name in self.funcs) or (isinstance(c.func, ast.Attribute) and name in self.methods)) and depth < MAX_DEPTH:
            is_method = isinstance(c.func, ast.Attribute)
            fn = self.methods[name] if is_method else self.funcs[name]
            args = fn.args
            names = [a.arg for a in args.args]
            defaults = {names[len(names) - len(args.defaults) + i]: d for i, d in enumerate(args.defaults)}
            if is_method and names and names[0] in ("self", "cls"):
                names = names[1:]
            inner: dict[str, ast.AST] = dict(defaults)
            for nm, a in zip(names, c.args):
                inner[nm] = self.bind(a, env)
            for k in c.keywords:
                if k.arg:
                    inner[k.arg] = self.bind(k.value, env)
            self.block(fn.body, inner, depth + 1)
            return
        for a in list(c.args) + [k.value for k in c.keywords]:
            if not isinstance(a, ast.Await):
                self.expr(a, env, depth)

    def bind(self, a: ast.AST, env: dict[str, ast.AST]) -> ast.AST:
        if isinstance(a, ast.Name) and a.id in env:
            return env[a.id]
        return a


def aliases(port: str) -> set[str]:
    return {port, re.sub(r"^h_", "", port)}


# ---- find the tests that trace to a requirement ---------------------------------------------------------------------------------------
def bench_files(design: Path) -> list[Path]:
    tdir = design / "tests"
    out = []
    for p in sorted(tdir.glob("*.py")) if tdir.is_dir() else []:
        s = p.read_text(errors="replace")
        if "cocotb.test" in s:
            out.append(p)
    return out


def tests_of(design: Path) -> dict[str, dict[str, Any]]:
    """every cocotb test: {'module.func': {'file', 'module', 'node', 'reqs': {ids from a '# req:' comment above it}, 'replay': Replay}}"""
    res: dict[str, dict[str, Any]] = {}
    for p in bench_files(design):
        src = p.read_text(errors="replace")
        try:
            tree = ast.parse(src)
        except SyntaxError:
            continue
        lines = src.splitlines()
        for n in tree.body:
            if isinstance(n, ast.AsyncFunctionDef) and any("cocotb.test" in ast.unparse(d) for d in n.decorator_list):
                top = min([d.lineno for d in n.decorator_list] + [n.lineno])
                reqs: set[str] = set()
                i = top - 2
                while i >= 0 and (lines[i].lstrip().startswith("#") or not lines[i].strip()):
                    m = re.search(r"#\s*req(?:s|uirements?)?\s*:\s*(.*)", lines[i], re.I)
                    if m:
                        reqs |= set(re.findall(r"[A-Z]+-\d+|R\d+", m.group(1)))
                    if not lines[i].strip() and i < top - 3:
                        break
                    i -= 1
                res[f"{p.stem}.{n.name}"] = {"file": p.name, "module": p.stem, "node": n, "reqs": reqs, "tree": tree}
    return res


def plan_tests(design: Path) -> dict[str, list[str]]:
    f = design / "verif" / "testplan.yaml"
    if not f.is_file():
        return {}
    try:
        d = yaml.safe_load(f.read_text()) or {}
    except yaml.YAMLError:
        return {}
    return {str(r.get("id")): [str(t) for t in (r.get("tests") or [])] for r in d.get("requirements") or [] if isinstance(r, dict)}


# ---- the probe ---------------------------------------------------------------------------------------------------------------------------
@dataclass
class Finding:
    id: str
    text: str
    kind: str
    n: int
    anchors: list[str]
    verdict: str                       # covered | candidate | not_assessed
    traced_tests: list[str] = field(default_factory=list)
    evidence: list[str] = field(default_factory=list)
    reason: str = ""


def probe_design(design: Path) -> dict[str, Any]:
    design = Path(design)
    spec = yaml.safe_load((design / "spec.yaml").read_text()) or {}
    ports = input_ports(spec, design)
    tests = tests_of(design)
    plan = plan_tests(design)
    replays: dict[str, Replay] = {}
    findings: list[Finding] = []
    counts = {"requirements": 0, "window": 0, "coincidence": 0, "assessed": 0, "covered": 0, "candidate": 0, "not_assessed": 0, "no_bench": 0}
    for q in spec.get("requirements") or []:
        if not isinstance(q, dict) or not q.get("id"):
            continue
        counts["requirements"] += 1
        r = classify(str(q["id"]), q.get("text", ""), ports)
        if r.kind == "none":
            continue
        counts[r.kind] += 1
        if not r.assessed:
            counts["not_assessed"] += 1
            findings.append(Finding(r.id, r.text, r.kind, r.n, r.anchors, "not_assessed", reason=r.why_not))
            continue
        counts["assessed"] += 1
        traced = [t for t in plan.get(r.id, []) if t in tests]
        if not traced:
            traced = [k for k, v in tests.items() if r.id in v["reqs"]]
        basis = "traced"
        if not traced:
            traced, basis = list(tests), "every test of the bench (the requirement is traced to none)"
        if not tests:
            counts["no_bench"] += 1
        ev: list[str] = []
        covered = False
        best: tuple | None = None
        n_anchor_tests = 0
        for tname in traced:
            t = tests[tname]
            rp = replays.get(tname) or Replay(t["tree"], ports)
            if tname not in replays:
                rp.run_test(t["node"])
                replays[tname] = rp
            anchors = [d for d in rp.drives if d.port in r.anchors]
            others = [d for d in rp.drives if d.port not in r.anchors and ports.get(d.port, 1) == 1]
            if r.kind == "window":
                for a in anchors:
                    hit = [o for o in others if a.step <= o.step <= a.step + r.n - 1]
                    if hit:
                        covered = True
                        ev.append(f"{tname}: {hit[0].port} driven at clock {hit[0].step} (line {hit[0].line}), anchor {a.port} at clock {a.step} (line {a.line})")
                        break
                for a in anchors:                                  # the closest other input after any drive of the anchor, over all traced tests
                    for o in others:
                        if o.step >= a.step and (best is None or o.step - a.step < best[0]):
                            best = (o.step - a.step, tname, o.port, a.port, o.line, a.line)
                n_anchor_tests += 1 if anchors else 0
            else:                                     # coincidence: two of the named inputs in one clock
                steps: dict[int, set[str]] = {}
                for d in rp.drives:
                    if d.port in r.anchors:
                        steps.setdefault(d.step, set()).add(d.port)
                both = [s for s, ps in steps.items() if len(ps) >= 2]
                if both:
                    covered = True
                    ev.append(f"{tname}: {sorted(steps[both[0]])} driven together at clock {both[0]}")
                else:
                    ev.append(f"{tname}: {sorted({p for ps in steps.values() for p in ps})} never driven in one clock")
            if covered:
                break
        if r.kind == "window" and not covered:
            ev.append(f"{len(traced)} test(s) read, {n_anchor_tests} drive {'/'.join(r.anchors)}; closest other input after a drive of the anchor: "
                      + (f"{best[2]} at +{best[0]} clocks in {best[1]} (line {best[4]}; anchor {best[3]} line {best[5]}), the window is 0..{r.n - 1}" if best else "none"))
        v = "covered" if covered else "candidate"
        counts[v] += 1
        findings.append(Finding(r.id, r.text, r.kind, r.n, r.anchors, v, traced_tests=traced if basis == "traced" else [basis], evidence=ev[:3]))
    return {"design": design.name, "inputs": sorted(ports), "counts": counts, "findings": [asdict(f) for f in findings]}


def candidates(result: dict[str, Any]) -> list[dict[str, Any]]:
    """The candidate gaps, in the shape of a gap report's entries (brief 229) with one more key, ``candidate: true``. Never written as ``GAP_REPORT.yaml``."""
    out = []
    for f in result["findings"]:
        if f["verdict"] != "candidate":
            continue
        a = "/".join(f["anchors"])
        if f["kind"] == "window":
            sit = (f"{f['id']} gives a window of {f['n']} clock(s) from {a}. No test drives another input in clocks 0 to {f['n'] - 1} of {a}, "
                   f"so what the design does when one arrives inside the window is settled by the RTL alone.")
            prop = f"State which value the observable shows when another input arrives inside the window of {a}, and test it."
        else:
            sit = f"{f['id']} names {a} in one clock; no test drives them together."
            prop = f"State which input wins when {a} arrive in the same clock, and test it."
        out.append({"candidate": True, "kind": "not_covered", "ids": [f["id"]], "situation": sit,
                    "why_blocks": "a test must assert one reading; the requirement text does not say which",
                    "proposed": prop, "evidence": "; ".join(f["evidence"]) or "no test traced"})
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("design", type=Path)
    ap.add_argument("--json", type=Path)
    ap.add_argument("--yaml", type=Path, help="write the candidates here (default: <design>/build/gap_candidates.yaml)")
    a = ap.parse_args(argv)
    res = probe_design(a.design)
    cands = candidates(res)
    out = a.yaml or (a.design / "build" / "gap_candidates.yaml")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(yaml.safe_dump({"schema": "fpga-design-agent/gap-candidates/v1", "note": "candidates, not reports: never GAP_REPORT.yaml", "candidates": cands}, sort_keys=False))
    if a.json:
        a.json.write_text(json.dumps(res, indent=1))
    c = res["counts"]
    print(f"{res['design']}: {c['requirements']} requirements, {c['window']} window, {c['coincidence']} coincidence, {c['assessed']} assessed, "
          f"{c['covered']} covered, {c['candidate']} candidate(s), {c['not_assessed']} not assessed")
    for x in cands:
        print(f"  CANDIDATE {x['ids'][0]}: {x['situation']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
