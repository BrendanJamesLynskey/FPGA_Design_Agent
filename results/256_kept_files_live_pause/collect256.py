#!/usr/bin/env python3
"""Brief 256: copy the records of a live run out of its git-ignored run directory into records/<label>/ and run the boundary probe on its design.

    python results/256_kept_files_live_pause/collect256.py runs/<run_id>:<label> [...]

Copied: summary.json, config.json, the design's spec.yaml, rtl/, tests/, verif/testplan.yaml, GAP_REPORT.yaml and its archive (gaps/) when they exist, build/requirements/*.json,
and the probe's result (probe.json, gap_candidates.yaml). No model transcripts."""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from flow import boundary_probe as bp  # noqa: E402


def copy(run: Path, label: str) -> None:
    dst = HERE / "records" / label
    dst.mkdir(parents=True, exist_ok=True)
    design = next(p for p in run.iterdir() if p.is_dir() and (p / "spec.yaml").is_file())
    for f in ("summary.json", "config.json"):
        if (run / f).is_file():
            shutil.copy(run / f, dst / f)
    for rel in ("spec.yaml", "GAP_REPORT.yaml", "verif/testplan.yaml"):
        if (design / rel).is_file():
            (dst / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(design / rel, dst / rel)
    for d in ("rtl", "tests", "gaps", "build/requirements"):
        if (design / d).is_dir():
            shutil.copytree(design / d, dst / d, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    res = bp.probe_design(design)
    (dst / "probe.json").write_text(json.dumps(res, indent=1))
    import yaml
    (dst / "gap_candidates.yaml").write_text(yaml.safe_dump({"candidates": bp.candidates(res)}, sort_keys=False))
    c = res["counts"]
    print(label, design.name, f"window {c['window']} assessed {c['assessed']} covered {c['covered']} candidate {c['candidate']}",
          "gap report present" if (design / "GAP_REPORT.yaml").is_file() or (design / "gaps").is_dir() or (design / "build" / "requirements" / "gaps").is_dir() else "no gap report")


if __name__ == "__main__":
    for a in sys.argv[1:]:
        r, label = a.split(":")
        copy(Path(r), label)
