"""Brief 253: copy the records of live spec-return runs out of their (git-ignored) run directories into results/253_spec_return_live/records/<tag>/.

    python tools/spec_return_live_records.py runs/<run_id>:<label> [...]

Copied per run: summary.json, the design's build/requirements/spec_returns.json and frozen.json, the routing events of the spec return, the pause file
(REQUIREMENTS_NEEDED.md) and the answers file when they exist, and the stage events of the trace. Nothing else (no model transcripts).
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

OUT = Path("results/253_spec_return_live/records")


def copy(run: Path, label: str) -> None:
    dst = OUT / label
    dst.mkdir(parents=True, exist_ok=True)
    design = next((p for p in run.iterdir() if p.is_dir() and (p / "spec.yaml").is_file()), None)
    for src, name in ((run / "summary.json", "summary.json"), (run / "config.json", "config.json")):
        if src.is_file():
            shutil.copy(src, dst / name)
    if design:
        for rel in ("build/requirements/spec_returns.json", "build/requirements/frozen.json", "REQUIREMENTS_NEEDED.md", "requirements_answers.yaml", "spec.yaml"):
            if (design / rel).is_file():
                shutil.copy(design / rel, dst / Path(rel).name)
    ev = [l for l in (run / "routing_events.jsonl").read_text().splitlines() if "spec_return" in l] if (run / "routing_events.jsonl").is_file() else []
    (dst / "spec_return_events.jsonl").write_text("\n".join(ev) + ("\n" if ev else ""))
    rows = []
    for l in (run / "trace.jsonl").read_text().splitlines():
        d = json.loads(l)
        if d.get("event") in ("stage_start", "stage_end"):
            rows.append({k: d.get(k) for k in ("t", "event", "n", "visit", "passed")})
    (dst / "stage_events.json").write_text(json.dumps(rows, indent=1) + "\n")


if __name__ == "__main__":
    for a in sys.argv[1:]:
        r, label = a.split(":")
        copy(Path(r), label)
