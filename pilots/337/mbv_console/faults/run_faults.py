#!/usr/bin/env python3
"""Show that tests/ can fail: each fault of faults.yaml is applied to a copy of the reference design and graded (briefs 337A,
337B1).

    python3 run_faults.py --work <dir> [--ids H1,F2] [--cache <processor checkpoint cache>] [--build-only | --built]

For each fault: the named test is run and must FAIL; if it passes, every test is run, so a survivor is one that no test fails.
A refusal by tests/wiring.tcl at build time has its own verdict: the new grader turns such a design down before any test
runs, so it is not a catch by the named test. Any other build failure is not a catch. Writes <work>/faults_<ids|all>.json. The faulty copies are written under faults/build/ (inside
the repository, so that build.yaml's repo-relative paths hold). Every build runs Vivado (a bd fault a synthesis of the
processor): hold a heavy slot, or build them all first with --build-only inside one and then run with --built.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
TASK = HERE.parent
REF = TASK / "ref"
ROOT = TASK.parents[2]
GRADE = TASK / "tests" / "grade.py"
COMPONENT = ROOT / "flow" / "softcpu" / "mbv_soc.tcl"
REFUSED = "refused by the wiring check"
NOT_A_CATCH = "build failed (not a catch)"


def apply(text: str, fault: dict) -> str:
    for old, new in ((fault["old"], fault["new"]), (fault.get("old2"), fault.get("new2"))):
        if old is None:
            continue
        if text.count(old) != 1:
            raise SystemExit(f"{fault['id']}: the text to replace occurs {text.count(old)} times")
        text = text.replace(old, new)
    return text


def source_of(fault: dict) -> Path:
    """The file a fault changes, in the tree."""
    if fault["kind"] == "bd":
        return COMPONENT
    return REF / "rtl" / "mbv_console_top.sv" if fault["kind"] == "top" else REF / "fw" / fault["file"]


def prepare(fault: dict, d: Path) -> list[str]:
    """Write the faulty design under d; return the extra arguments of grade.py."""
    shutil.rmtree(d, ignore_errors=True)
    shutil.copytree(REF, d, ignore=shutil.ignore_patterns("build"))
    cfg = (d / "build.yaml").read_text().replace("pilots/337/mbv_console/ref/", d.relative_to(ROOT).as_posix() + "/")
    (d / "build.yaml").write_text(cfg)
    src = source_of(fault)
    if fault["kind"] == "bd":
        f = d / "mbv_soc.tcl"
        f.write_text(apply(src.read_text(), fault))
        return ["--component-tcl", str(f)]
    f = d / src.relative_to(REF)
    f.write_text(apply(f.read_text(), fault))
    return []


def grade(design: Path, work: Path, extra: list[str], tests: str | None, more: list[str]) -> dict:
    cmd = [sys.executable, str(GRADE), str(design), "--work", str(work), "--jobs", "1" if tests else "2", *extra, *more]
    cmd += ["--tests", tests] if tests else ["--stop-on-fail"]
    subprocess.run(cmd)
    f = work / "grade.json"
    return json.loads(f.read_text()) if f.is_file() else {"build_failed": True, "failed": []}


def build_failure(work: Path, g: dict) -> tuple[str, str | None]:
    """The verdict and reason of a design that did not build. After --build-only the --built run has no reason of its own, so
    it is read from the build's own log."""
    why = g.get("why")
    log = work / "netlist" / "netlist.out"
    text = why or (log.read_text(errors="replace") if log.is_file() else "")
    found = re.search(r"ERROR: wiring\.tcl: ([^|\n]+)" if why else r"^ERROR: wiring\.tcl: (.+)$", text, re.M)
    return (REFUSED, found.group(1).strip()) if found else (NOT_A_CATCH, why)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--ids", default="")
    ap.add_argument("--cache", type=Path)
    when = ap.add_mutually_exclusive_group()
    when.add_argument("--build-only", action="store_true")
    when.add_argument("--built", action="store_true", help="reuse the simulations a --build-only run made")
    a = ap.parse_args(argv)
    faults = yaml.safe_load((HERE / "faults.yaml").read_text())
    ids = [i for i in a.ids.split(",") if i]
    out = []
    a.work.mkdir(parents=True, exist_ok=True)
    cache = ["--soc-cache", str((a.cache or a.work / "soc_cache").resolve())]
    for fault in faults:
        if ids and fault["id"] not in ids:
            continue
        design = HERE / "build" / fault["id"]
        work = a.work.resolve() / fault["id"]
        extra = prepare(fault, design) + cache
        named = fault["expect"] if fault["expect"] != "selftest_unobservable" else None
        if a.build_only:
            subprocess.run([sys.executable, str(GRADE), str(design), "--work", str(work), "--build-only", *extra])
            continue
        g = grade(design, work, extra, named or "banner", ["--no-build"] if a.built else [])
        rec = {"id": fault["id"], "kind": fault["kind"], "what": fault["what"], "named": fault["expect"]}
        if g.get("build_failed"):
            verdict, why = build_failure(work, g)
            rec.update(verdict=verdict, why=why)
        elif named and g["failed"] == [named]:
            rec.update(verdict="caught by the named test", why=g["results"][0]["why"])
        else:
            g = grade(design, work, extra, None, ["--no-build"])
            if g["failed"]:
                rec.update(verdict="caught by another test", by=g["failed"],
                           why=next(r["why"] for r in g["results"] if not r["pass"]))
            else:
                rec.update(verdict="SURVIVED")
        print(json.dumps(rec), flush=True)
        out.append(rec)
        (a.work / f"faults_{'_'.join(ids) or 'all'}.json").write_text(json.dumps(out, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
