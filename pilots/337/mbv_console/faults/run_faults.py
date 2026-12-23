#!/usr/bin/env python3
"""Show that tests/ can fail: each fault of faults.yaml is applied to a copy of the reference design and graded (brief 337A).

    python3 run_faults.py --work <dir> [--ids H1,F2] [--cache <netlist cache dir>] [--build-only | --built]

For each fault: the named test is run and must FAIL; if it passes, every test is run, so a survivor is one that no test fails.
A build failure is not a catch. Writes <work>/faults_<ids|all>.json. Every build runs Vivado (a bd fault a synthesis): hold a heavy slot, or build them
all first with --build-only inside one and then run with --built.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))
from grade import SNAPSHOTS  # noqa: E402

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
REF = ROOT / "ref"
GRADE = ROOT / "tests" / "grade.py"


def apply(text: str, fault: dict) -> str:
    for old, new in ((fault["old"], fault["new"]), (fault.get("old2"), fault.get("new2"))):
        if old is None:
            continue
        if text.count(old) != 1:
            raise SystemExit(f"{fault['id']}: the text to replace occurs {text.count(old)} times")
        text = text.replace(old, new)
    return text


def prepare(fault: dict, d: Path) -> dict[str, str]:
    """Write the faulty copy under d and return the environment that makes ref/sim_build.sh use it."""
    shutil.rmtree(d / "src", ignore_errors=True)
    (d / "src").mkdir(parents=True)
    kind = fault["kind"]
    if kind == "bd":
        f = d / "src" / "soc_bd.tcl"
        f.write_text(apply((REF / "bd" / "soc_bd.tcl").read_text(), fault))
        return {"MBV_BD_TCL": str(f)}
    if kind == "top":
        f = d / "src" / "mbv_console_top.sv"
        f.write_text(apply((REF / "rtl" / "mbv_console_top.sv").read_text(), fault))
        return {"MBV_TOP_SV": str(f)}
    shutil.copytree(REF / "fw", d / "src" / "fw")
    f = d / "src" / "fw" / fault["file"]
    f.write_text(apply(f.read_text(), fault))
    return {"MBV_FW_DIR": str(d / "src" / "fw")}


def grade(d: Path, env: dict, tests: str | None, no_build: bool) -> dict:
    cmd = [sys.executable, str(GRADE), str(REF), "--work", str(d / "work"), "--jobs", "1" if tests else "4"]
    if tests:
        cmd += ["--tests", tests]
    else:
        cmd += ["--stop-on-fail"]
    if no_build:
        cmd += ["--no-build"]
    subprocess.run(cmd, env=dict(os.environ, **env))
    return json.loads((d / "work" / "grade.json").read_text())


def build(d: Path, env: dict) -> None:
    (d / "work").mkdir(parents=True, exist_ok=True)
    snaps = " ".join(f"{n}:{v}" for n, v in SNAPSHOTS.items())
    p = subprocess.run(["bash", str(REF / "sim_build.sh"), str(d / "work"), str(ROOT / "tests" / "tb_mbv.sv")],
                       env=dict(os.environ, SNAPSHOTS=snaps, **env))
    print(f"{d.name}: build {'ok' if p.returncode == 0 else 'FAILED'}", flush=True)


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
    for fault in faults:
        if ids and fault["id"] not in ids:
            continue
        d = a.work.resolve() / fault["id"]
        env = prepare(fault, d)
        if a.cache:
            env["MBV_SOC_CACHE"] = str(a.cache.resolve())
        named = fault["expect"] if fault["expect"] != "selftest_unobservable" else None
        if a.build_only:
            build(d, env)
            continue
        g = grade(d, env, named or "banner", a.built)
        rec = {"id": fault["id"], "kind": fault["kind"], "what": fault["what"], "named": fault["expect"]}
        if g.get("build_failed"):
            rec.update(verdict="build failed (not a catch)")
        elif named and g["failed"] == [named]:
            rec.update(verdict="caught by the named test", why=g["results"][0]["why"])
        else:
            g = grade(d, env, None, True)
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
