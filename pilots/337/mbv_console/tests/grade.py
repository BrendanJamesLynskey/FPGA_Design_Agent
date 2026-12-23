#!/usr/bin/env python3
"""Grade a design against pilots/337/mbv_console/spec.md, black box, in xsim (brief 337A).

    python3 grade.py <design dir> --work <dir> [--jobs 4] [--tests a,b] [--stop-on-fail] [--no-build]

The design dir holds `sim_build.sh <work> <testbench>`: it compiles the design (its own firmware image included) and the
testbench, and elaborates one xsim snapshot per entry of SNAPSHOTS (tb generic HB). Each test is one xsim run in its own
directory under <work>/run. Writes <work>/grade.json; exit 0 only when every test run passed.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
VIVADO_BIN = Path(os.environ.get("VIVADO_BIN", "/opt/Xilinx/2026.1/Vivado/bin"))
SNAPSHOTS = {"tb_def": 0, "tb_hb1": 1}     # snapshot -> the testbench generic HB (0: the design's default)
TESTS = {                                              # test -> snapshot
    "banner": "tb_def", "leds": "tb_def", "leds_digits": "tb_def", "bad_arg": "tb_def", "bad_cmd": "tb_def",
    "echo": "tb_def", "long_line": "tb_def", "line_ends": "tb_def", "back_to_back": "tb_def", "waiting_120": "tb_def",
    "uptime": "tb_def",
    "heartbeat": "tb_hb1", "heartbeat_busy": "tb_hb1", "reset_midline": "tb_def", "reset_midreply": "tb_def",
}
RESULT = re.compile(r"^RESULT (\S+) (PASS|FAIL)(.*)$", re.M)


def verdict(test: str, text: str) -> tuple[bool, str]:
    """Pass only on an explicit PASS line for this test and no FAIL line: a crash or a hang is a fail."""
    lines = [m for m in RESULT.finditer(text) if m.group(1) == test]
    if not lines:
        return False, "no RESULT line (crash, time limit or elaboration problem)"
    bad = [m for m in lines if m.group(2) == "FAIL"]
    if bad:
        return False, bad[0].group(3).lstrip(": ")
    return True, lines[0].group(3).strip()


def run_test(work: Path, test: str) -> dict:
    d = work / "run" / test
    d.mkdir(parents=True, exist_ok=True)
    for f in work.iterdir():                              # the memory images, by link
        if f.is_file() and f.suffix in (".mem", ".coe", ".hex"):
            link = d / f.name
            if link.is_symlink() or link.exists():
                link.unlink()
            link.symlink_to(f.resolve())
    # each run gets its own copy of its snapshot: xsim writes its script and logs into xsim.dir/<snapshot>, so runs that share
    # it take each other's plusargs (seen in brief 337A: five concurrent runs all ran the last one's test)
    snap = d / "xsim.dir" / TESTS[test]
    shutil.rmtree(d / "xsim.dir", ignore_errors=True)
    shutil.copytree(work / "xsim.dir" / TESTS[test], snap)
    if (work / "xsim.dir" / "xsim.ini").is_file():
        shutil.copy(work / "xsim.dir" / "xsim.ini", d / "xsim.dir")
    t0 = time.time()
    try:
        p = subprocess.run([str(VIVADO_BIN / "xsim"), TESTS[test], "-R", "-testplusarg", f"TEST={test}",
                            "-testplusarg", "PROGRESS",
                            "-log", "xsim.log"], cwd=d, capture_output=True, text=True, timeout=7200)
        out = p.stdout
    except subprocess.TimeoutExpired as e:
        out = (e.stdout or b"").decode(errors="replace") if isinstance(e.stdout, bytes) else (e.stdout or "")
    ok, why = verdict(test, out)
    r = {"test": test, "pass": ok, "why": why, "wall_s": round(time.time() - t0, 1)}
    print(f"{'PASS' if ok else 'FAIL'} {test} ({r['wall_s']} s) {why}", flush=True)
    return r


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("design", type=Path)
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--tests", default=",".join(TESTS))
    ap.add_argument("--stop-on-fail", action="store_true", help="start no further test once one has failed")
    ap.add_argument("--no-build", action="store_true")
    a = ap.parse_args(argv)
    tests = [t for t in a.tests.split(",") if t]
    unknown = [t for t in tests if t not in TESTS]
    if unknown:
        ap.error(f"unknown tests: {unknown}")
    work = a.work.resolve()
    work.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    if not a.no_build:
        env = dict(os.environ, SNAPSHOTS=" ".join(f"{n}:{v}" for n, v in SNAPSHOTS.items()))
        p = subprocess.run(["bash", str(a.design.resolve() / "sim_build.sh"), str(work), str(HERE / "tb_mbv.sv")], env=env)
        if p.returncode:
            print("grade: the simulation build failed")
            (work / "grade.json").write_text(json.dumps({"pass": False, "build_failed": True}, indent=1) + "\n")
            return 2
    build_s = round(time.time() - t0, 1)
    results: list[dict] = []
    failed = False

    def one(t: str) -> dict | None:
        nonlocal failed
        if failed and a.stop_on_fail:
            return None
        r = run_test(work, t)
        failed = failed or not r["pass"]
        return r

    with ThreadPoolExecutor(max_workers=max(1, a.jobs)) as pool:
        results = [r for r in pool.map(one, tests) if r]
    out = {"pass": all(r["pass"] for r in results) and len(results) == len(tests), "tests_asked": len(tests),
           "tests_run": len(results), "failed": [r["test"] for r in results if not r["pass"]], "jobs": a.jobs,
           "build_s": build_s, "wall_s": round(time.time() - t0, 1), "results": results}
    (work / "grade.json").write_text(json.dumps(out, indent=1) + "\n")
    print(f"grade: {'PASS' if out['pass'] else 'FAIL'} {out['tests_run']}/{out['tests_asked']} run, failed {out['failed']}, "
          f"build {build_s} s, total {out['wall_s']} s")
    return 0 if out["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
