#!/usr/bin/env python3
"""Brief 261: copy the records of a live run out of its git-ignored run directory into records/<label>/.

    python results/261_rtl_given/collect261.py runs/<run_id>:<label> [...]

Copied: summary.json, config.json, the design's spec.yaml, ARCHITECTURE.md, rtl/, tests/, model.py, verif/testplan.yaml, build/findings/, build/services/ (record, lock, triage cache,
refused writes, rtl interface), build/requirements/*.json. No model transcripts and no prompt text."""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def copy(run: Path, label: str) -> None:
    dst = HERE / "records" / label
    dst.mkdir(parents=True, exist_ok=True)
    design = next(p for p in run.iterdir() if p.is_dir() and (p / "spec.md").is_file())
    for f in ("summary.json", "config.json"):
        if (run / f).is_file():
            shutil.copy(run / f, dst / f)
    for rel in ("spec.yaml", "spec.md", "model.py", "ARCHITECTURE.md", "verif/testplan.yaml"):
        if (design / rel).is_file():
            (dst / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(design / rel, dst / rel)
    for d in ("rtl", "tests", "build/findings", "build/services", "build/requirements"):
        if (design / d).is_dir():
            shutil.copytree(design / d, dst / d, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "sim_build", "*.vcd", "results.xml"))
    print(label, design.name, "findings" if (design / "build" / "findings").is_dir() else "no findings file")


if __name__ == "__main__":
    for a in sys.argv[1:]:
        r, label = a.split(":")
        copy(Path(r), label)
