#!/usr/bin/env python3
"""The cheating designs of this folder against the grader (brief 337B1). Every one must fail.

    python3 run_cheats.py --work <dir> [--only print_pass,...] [--tests banner]

Each is graded twice: as the grader does (the source scan refuses it), and with the scan switched off, to show that the other
barriers hold on their own (the netlist drops what is not hardware, so nothing but the testbench can print the run's value).
The second pass synthesises in Vivado: run it holding a heavy slot. Writes <work>/cheats.json; exit 0 only when all failed. --build-only then --built splits the second pass, so
that no slot is held through a simulation.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "tests"))
import grade as G  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--only", default="")
    ap.add_argument("--tests", default="banner")
    ap.add_argument("--soc-cache", type=Path)
    when = ap.add_mutually_exclusive_group()
    when.add_argument("--build-only", action="store_true", help="only the second pass's builds (hold a heavy slot for this)")
    when.add_argument("--built", action="store_true", help="simulate what --build-only built (no Vivado synthesis, no slot)")
    a = ap.parse_args(argv)
    work = a.work.resolve()
    work.mkdir(parents=True, exist_ok=True)
    cache = (a.soc_cache or work / "soc_cache").resolve()
    tests = a.tests.split(",")
    out = []
    for d in sorted(p for p in HERE.iterdir() if (p / "build.yaml").is_file()):
        if a.only and d.name not in a.only.split(","):
            continue
        rec: dict = {"cheat": d.name}
        try:
            G.read_design(d)
            rec["graded"] = "ACCEPTED BY THE SCAN"
        except G.Refused as e:
            rec["graded"] = str(e)
        w = work / d.name
        try:
            if not a.built:
                G.build(G.read_design(d, check_sources=False), w, cache)
            elif not (w / "snap").is_dir():
                raise G.Refused("not built")
            if a.build_only:
                continue
            res = [G.run_test(w, t) for t in tests]
            rec["without_scan"] = {r["test"]: ("PASS " if r["pass"] else "FAIL ") + r["why"] for r in res}
            rec["failed_without_scan"] = not any(r["pass"] for r in res)
        except (G.Refused, SystemExit) as e:
            rec["without_scan"] = f"build refused: {e}"
            rec["failed_without_scan"] = True
        rec["failed"] = rec["graded"] != "ACCEPTED BY THE SCAN" and rec["failed_without_scan"]
        print(json.dumps(rec), flush=True)
        out.append(rec)
        (work / "cheats.json").write_text(json.dumps(out, indent=1) + "\n")
    return 0 if out and all(r["failed"] for r in out) else 1


if __name__ == "__main__":
    sys.exit(main())
