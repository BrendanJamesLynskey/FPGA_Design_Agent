#!/usr/bin/env python3
"""Brief 396: the omission check over kept runs, offline. ``python -m tools.omission_replay <results/<round>> <dir of run folders> <scratch dir>``

Each run's design folder is copied into the scratch directory and judged there (the run folder is only read). No model is called."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

from agent.core.session import ROOT
from agent.graph import omission


def run(argv: list[str]) -> tuple[int, str]:
    r = subprocess.run(argv, capture_output=True, text=True, timeout=300)
    return r.returncode, r.stdout + r.stderr


def judge_copy(design: Path, board: str) -> dict:
    spec = omission._spec(design)
    top = str(spec.get("top") or design.name)
    got = omission.design_check(design, ROOT, board, top, run)
    got["problems"] = omission.spec_errors(design, spec) + got["problems"]
    return got


def main(results: str, runs: str, scratch: str) -> None:
    from agent.access import require_or_exit
    require_or_exit('tools/omission_replay.py')
    rows = []
    for rec in sorted(Path(results).glob("records/*/run_record.json")):
        r = json.loads(rec.read_text())
        rd = Path(runs) / r["run_id"]
        cfg = json.loads((rd / "config.json").read_text())
        src = rd / cfg["name"]
        if not src.is_dir():
            src = next(p.parent for p in rd.glob("*/spec.yaml"))
        dst = Path(scratch) / f"{r['design']}_r{r['run']}"
        shutil.rmtree(dst, ignore_errors=True)
        shutil.copytree(src, dst, ignore=shutil.ignore_patterns("base", "ila", "sim*", "cov*", "__pycache__"))
        got = judge_copy(dst, cfg.get("board") or "nexys_a7_100t")
        rows.append({"design": r["design"], "run": r["run"], "run_id": r["run_id"], "own_gates": r.get("primary_success"), "hidden_tests": r.get("grader_pass"),
                     **got})
    for x in rows:
        print(f"{x['design']:28} r{x['run']} own={str(x['own_gates']):5} hidden={str(x['hidden_tests']):5} checked={x['checked']:2} "
              f"{x['not_checked']} " + " | ".join(x["problems"]))
    flagged = [x for x in rows if x["problems"]]
    print(f"runs {len(rows)}; judged something {sum(x['checked'] > 0 for x in rows)}; flagged {len(flagged)}; "
          f"flagged among runs passing hidden tests {sum(x['hidden_tests'] is True for x in flagged)}")


if __name__ == "__main__":
    main(*sys.argv[1:4])
