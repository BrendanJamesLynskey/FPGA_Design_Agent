"""Screenshot fixture for the generated documents (brief 267): the navigator on a scratch run directory with one finished run whose design folder holds the three generated documents of
``arith/div_nr`` (copied; the requirements document is left unapproved so the Approve button shows). A FAKE spawner and board transport are used as in demo_stage2 (nothing starts).

    python3 -m navigator.tests.demo_267 --port 8795 --workdir /tmp/x
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

from navigator.tests import demo_stage2

ROOT = Path(__file__).resolve().parents[2]
RID = "20261201-120000-docs"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8795)
    ap.add_argument("--workdir", type=Path, required=True)
    a = ap.parse_args()
    runs = a.workdir / "docs_runs"
    if runs.exists():
        shutil.rmtree(runs)
    rd = runs / RID
    d = rd / "div_nr"
    for sub in ("docs", "verif", "rtl"):
        shutil.copytree(ROOT / "arith" / "div_nr" / sub, d / sub, ignore=shutil.ignore_patterns("__pycache__", "results"))
    for f in ("spec.yaml", "verified.json"):
        shutil.copyfile(ROOT / "arith" / "div_nr" / f, d / f)
    (d / "build").mkdir()
    (d / "build" / "audit.jsonl").write_text("")
    (rd / "config.json").write_text(json.dumps({"name": "div_nr", "run_limits": {"usd": 3.0}, "harness": "claude_code"}))
    (rd / "summary.json").write_text(json.dumps({"stop": "done"}))
    (rd / "role_usage.jsonl").write_text(json.dumps({"stage": "clarify", "visit": 1, "role": "clarify"}) + "\n")
    sys.argv = [sys.argv[0], "--port", str(a.port), "--workdir", str(a.workdir), "--runs", str(runs)]
    return demo_stage2.main()


if __name__ == "__main__":
    sys.exit(main())
