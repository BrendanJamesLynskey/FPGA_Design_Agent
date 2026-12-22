#!/usr/bin/env python3
"""Run a benchmark task's hidden acceptance bench against an RTL directory.

    python3 benchmark/tools/run_task.py <task_dir> [--rtl DIR] [--sim icarus|verilator] [--seed N] [--json OUT]

<task_dir> holds spec.md (what the agent sees) and hidden/ (bench.yaml, model.py, the cocotb module, an optional
SystemVerilog wrapper). Without --rtl the task's reference RTL (ref/rtl) is used. The RTL under test is every *.sv
and *.v in the directory plus the test shell (shell/rtl); its top must be the one hidden/bench.yaml names, with the
parameters it lists. Results: per-test pass/fail from cocotb's results.xml, never from any agent output.

A module that both the design and the grader define (the test shell, a simulation stand-in, the bench wrapper) is compiled from the grader's file only,
and the result names it in ``replaced_modules`` (brief 356). ``grade`` is ``passed``, ``failed`` or ``not graded``; exit code 0, 1 or 2. ``not graded``
means the bench never ran and the design was not shown to be at fault; a design whose own RTL does not compile, or lacks the top module or ports the
task names, is ``failed`` with ``design_fault`` saying which.

The same entry scores an agent's design (--rtl <its rtl dir>), checks the reference, and runs mutants and trap
variants (benchmark/tools/mutants.py).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
# The shell a score is tied to. Normally this tree's; FDA_GRADER_SHELL names a checked-out frozen copy (a repository root that
# holds shell/) while the agent's own shell moves on (benchmark/tools/shell_freeze.py, brief 15).
SHELL_ROOT = Path(os.environ.get("FDA_GRADER_SHELL") or ROOT).resolve()
SIM_STUBS = ROOT / "benchmark" / "lib" / "sim"


def load_bench(task: Path) -> dict:
    return yaml.safe_load((task / "hidden" / "bench.yaml").read_text())


def sources(task: Path, rtl: Path) -> list[Path]:
    b = load_bench(task)
    src = sorted((SHELL_ROOT / "shell" / "rtl").glob("*.sv"))
    src += sorted(p for p in rtl.iterdir() if p.suffix in (".sv", ".v"))
    for stub in b.get("sim_stubs", []):
        src.append(SIM_STUBS / stub)
    if b.get("wrapper"):
        src.append(task / "hidden" / b["wrapper"])
    return src


_BLANK = re.compile(r'//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\\n])*"', re.S)
_MODULE = re.compile(r"(?<![\w$`])(?:macro)?module\s+(?:(?:automatic|static)\s+)?(\\\S+|[A-Za-z_][\w$]*)")
_ENDMODULE = re.compile(r"(?<![\w$`])endmodule(?![\w$])(?:\s*:\s*(?:\\\S+|[A-Za-z_][\w$]*))?")
_DIRECTIVE = re.compile(r"^[ \t]*`(?:ifdef|ifndef|elsif|else|endif|define|undef|default_nettype|timescale)\b")


def _code(text: str) -> str:
    """``text`` with comments and strings blanked, every character position and line kept."""
    return _BLANK.sub(lambda m: re.sub(r"[^\n]", " ", m.group(0)), text)


def _definitions(text: str) -> list[tuple[str, int, int]]:
    """(name, start, end) of every module definition; an escaped name (``\\X ``) is the same module as ``X``."""
    code, out, at = _code(text), [], 0
    while m := _MODULE.search(code, at):
        e = _ENDMODULE.search(code, m.end())
        at = e.end() if e else len(text)
        out.append((m.group(1).lstrip("\\"), m.start(), at))
    return out


def modules_in(text: str) -> list[str]:
    return [n for n, _, _ in _definitions(text)]


def use_grader_modules(srcs: list[Path], rtl: Path, work: Path) -> tuple[list[Path], list[dict]]:
    """``srcs`` with every module that a grader file (any source outside ``rtl``) defines taken out of the design's own files, and what was taken out.

    A design file with such a module is compiled from a copy under ``work``; its other modules, its compiler directives and its line numbers stay. The
    design's own files are never written. A definition this reader cannot see (made by a macro or an include) still clashes in the simulator, and the
    grade is then "not graded", never a pass."""
    own = {s for s in srcs if s.resolve().parent == rtl.resolve()}
    grader = {n: s.name for s in srcs if s not in own for n in modules_in(s.read_text(errors="replace"))}
    out, replaced = [], []
    for s in srcs:
        text = s.read_text(errors="replace") if s in own else ""
        hit = [d for d in _definitions(text) if d[0] in grader]
        if not hit:
            out.append(s)
            continue
        for name, a, z in reversed(hit):
            gone = "\n".join(line if _DIRECTIVE.match(line) else "" for line in text[a:z].split("\n"))
            text = text[:a] + gone + text[z:]
            replaced.insert(0, {"module": name, "design_file": s.name, "grader_file": grader[name]})
        work.mkdir(parents=True, exist_ok=True)
        (work / s.name).write_text(text)
        out.append(work / s.name)
    return out, replaced


def grade_of(r: dict) -> str:
    """``passed``, ``failed`` or ``not graded`` for a result of :func:`run`, or for a score file written before the key existed."""
    if r.get("grade"):
        return r["grade"]
    if r.get("tests"):
        return "passed" if r.get("pass") else "failed"
    return "failed" if r.get("design_fault") else "not graded"


#: the names of vendor primitives and macros (OBUF, RAMB36E1, xpm_cdc_single): a design may use one, and Icarus has no model of it unless a file gives one
_VENDOR = re.compile(r"xpm_\w+|[A-Z][A-Z0-9_]+")


def _compile_alone(own: list[Path], shell: list[Path], incdirs: list[Path], work: Path, sim: str) -> str:
    """The error text of compiling the design's own files with the test shell and nothing else of the grader's; empty when they compile."""
    work.mkdir(parents=True, exist_ok=True)
    if sim == "verilator":
        cmd = ["verilator", "--lint-only", "--timing", "-Wno-fatal", "-Wno-lint", "-Wno-style", "-Wno-TIMESCALEMOD", "-Wno-MULTITOP"]
    else:
        cmd = ["iverilog", "-g2012", "-o", os.devnull]
    r = subprocess.run([*cmd, *(f"-I{d}" for d in incdirs), *map(str, shell + own)], capture_output=True, text=True, cwd=work)
    return (r.stdout + r.stderr).strip() or f"exit {r.returncode}" if r.returncode else ""


def diagnose(task: Path, rtl: Path, build_log: Path, work: Path, sim: str) -> dict:
    """Why a build failed: ``{"design_fault": ...}`` when the design is shown to be at fault, else ``{"reason": ...}`` (not graded)."""
    if shutil.which("verilator" if sim == "verilator" else "iverilog") is None:
        return {"reason": f"the simulator ({sim}) is not installed"}
    b = load_bench(task)
    srcs = sources(task, rtl)
    own = [s for s in srcs if s.resolve().parent == rtl.resolve()]
    shell = [s for s in srcs if s.parent == SHELL_ROOT / "shell" / "rtl"]
    names = {n for s in own for n in modules_in(s.read_text(errors="replace"))}
    if not own:
        return {"design_fault": "there is no RTL file to compile"}
    # the design as its own flow compiles it: its own version of any stand-in, the shell's version of a shell module
    mine, _ = use_grader_modules([*shell, *own], rtl, work / "alone_rtl")
    mine = [s for s in mine if s not in shell]
    err = _compile_alone(mine, shell, sorted({s.parent for s in own + shell}), work / "alone", sim)
    unknown = set(re.findall(r"Unknown module type: (\S+)|Cannot find file containing module: '(\S+)'", err))
    given = {n for s in srcs if s not in own for n in modules_in(s.read_text(errors="replace"))}
    missing = sorted({a or c for a, c in unknown} - given)           # a primitive whose model the grader supplies is not missing
    other = [line for line in err.splitlines() if re.search(r"syntax error|error:|%Error", line, re.I) and not re.search(
        r"Unknown module type|Cannot find file containing module|error\(s\) during|Exiting due to|These modules were missing", line, re.I)]
    if missing and not other and all(_VENDOR.fullmatch(m) for m in missing):
        return {"reason": f"no simulation model of {', '.join(missing)}, which the design uses"}
    if err and (missing or other or not unknown):
        return {"design_fault": "its own RTL does not compile: " + "; ".join((other or err.splitlines())[:3])[:600]}
    top = b["toplevel"]
    if b.get("wrapper"):                                 # the bench's top is its wrapper; the design's is what the wrapper instantiates by name
        code = _code((task / "hidden" / b["wrapper"]).read_text())
        tops = [m for m in re.findall(r"^\s*([A-Za-z_]\w*_top)\s*(?:#\s*\(|\w+\s*\()", code, re.M) if m not in given]
        top = tops[0] if tops else ""
    if top and top not in names:
        return {"design_fault": f"it has no module {top}, the top the task names"}
    log = build_log.read_text(errors="replace") if build_log.is_file() else ""
    ports = re.findall(r"port\s+[`'\"]*(\w+)[`'\"]*\s+is not a port of|Pin not found: '(\w+)'", log)
    if ports:
        return {"design_fault": f"its top has no port {', '.join(sorted({a or c for a, c in ports}))}, which the task names"}
    lines = [line for line in log.splitlines() if "error" in line.lower() or "already declared" in line]
    return {"reason": "the design compiles alone but not with the grader's files: " + ("; ".join(lines[:3])[:600] or "see build.log")}


def parse_results(xml: Path) -> dict[str, bool]:
    out: dict[str, bool] = {}
    if not xml.exists():
        return out
    for tc in ET.parse(xml).getroot().iter("testcase"):
        name = tc.get("name", "?")
        bad = tc.find("failure") is not None or tc.find("error") is not None
        out[name] = not bad
    return out


def run(task: Path, rtl: Path | None = None, sim: str | None = None, seed: int = 1, tag: str = "ref",
        testcase: list[str] | None = None, build_root: Path | None = None) -> dict:
    from cocotb_tools.runner import get_runner

    task = task.resolve()
    rtl = (rtl or task / "ref" / "rtl").resolve()
    b = load_bench(task)
    simname = sim or os.environ.get("SIM", "icarus")
    runner = get_runner(simname)
    build_dir = (build_root or ROOT / "build" / "bench_sim") / f"{task.name}__{tag}__{simname}"
    if simname == "verilator":
        args = ["-Wno-fatal", "-Wno-lint", "-Wno-style", "-Wno-TIMESCALEMOD", "-j", "2"]
    else:
        args = ["-g2012"]
    for d in ("grader_rtl", "alone_rtl"):                            # copies an earlier run of the same tag left
        shutil.rmtree(build_dir / d, ignore_errors=True)
    srcs, replaced = use_grader_modules(sources(task, rtl), rtl, build_dir / "grader_rtl")
    args += [f"-I{d}" for d in sorted({str(s.parent) for s in srcs} | {str(rtl)})]
    params = dict(b.get("parameters") or {})
    result = {"task": task.name, "tag": tag, "sim": simname, "seed": seed, "rtl": str(rtl), "built": False,
              "tests": {}, "pass": False}
    if replaced:
        result["replaced_modules"] = replaced
    try:
        runner.build(sources=[str(s) for s in srcs], hdl_toplevel=b["toplevel"], parameters=params,
                     build_dir=build_dir, timescale=("1ns", "1ps"), always=True, build_args=args,
                     log_file=build_dir / "build.log")
    except (SystemExit, Exception) as e:          # no test ran: the design's fault only when that is shown
        result["error"] = f"build failed: {e}"
        result.update(diagnose(task, rtl, build_dir / "build.log", build_dir, simname))
        result["grade"] = grade_of(result)
        return result
    result["built"] = True
    pre = [str(ROOT)]
    if SHELL_ROOT != ROOT:                          # only the shell package comes from the frozen copy, not the whole tree
        link = build_dir / "grader_shell"
        link.mkdir(parents=True, exist_ok=True)
        target = SHELL_ROOT / "shell"
        if (link / "shell").is_symlink() and (link / "shell").resolve() != target:
            (link / "shell").unlink()
        if not (link / "shell").is_symlink():
            (link / "shell").symlink_to(target)
        pre.insert(0, str(link))
    env = {"PYTHONPATH": os.pathsep.join([*pre, str(task / "hidden"), os.environ.get("PYTHONPATH", "")]),
           "BENCH_TASK": str(task)}
    xml = build_dir / "results.xml"
    xml.unlink(missing_ok=True)
    try:
        runner.test(test_module=b.get("module", "acceptance"), hdl_toplevel=b["toplevel"], testcase=testcase,
                    seed=seed, build_dir=build_dir, test_dir=task / "hidden", extra_env=env, parameters=params,
                    timescale=("1ns", "1ps"), results_xml=str(xml), log_file=build_dir / "sim.log")
    except SystemExit:
        pass
    result["tests"] = parse_results(xml)
    result["pass"] = bool(result["tests"]) and all(result["tests"].values())
    result["log"] = str(build_dir / "sim.log")
    if not result["tests"]:
        result["reason"] = "the design built, but the simulation ended with no test result (see log)"
    result["grade"] = grade_of(result)
    return result


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("task", type=Path)
    ap.add_argument("--rtl", type=Path)
    ap.add_argument("--sim", default=None)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--tag", default="ref")
    ap.add_argument("--json", type=Path)
    a = ap.parse_args()
    r = run(a.task, a.rtl, a.sim, a.seed, a.tag)
    if a.json:
        a.json.write_text(json.dumps(r, indent=2) + "\n")
    for t, ok in r["tests"].items():
        print(f"  {'PASS' if ok else 'FAIL'}  {t}")
    for m in r.get("replaced_modules", []):
        print(f"  the grader's {m['module']} ({m['grader_file']}) was used, not the design's ({m['design_file']})")
    grade = grade_of(r)
    why = r.get("design_fault") or r.get("reason") or r.get("error")
    print(f"{r['task']} [{r['tag']}, {r['sim']}]: {({'passed': 'PASS', 'failed': 'FAIL'}).get(grade, 'NOT GRADED')}"
          f" ({sum(r['tests'].values())}/{len(r['tests'])} tests){'; ' + why if why else ''}")
    return {"passed": 0, "failed": 1}.get(grade, 2)


if __name__ == "__main__":
    raise SystemExit(main())
