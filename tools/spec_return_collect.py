"""Brief 229: one row per seeded-gap run, read from the run directory (summary.json, build/requirements/spec_returns.json, the design's frozen.json).

    python tools/spec_return_collect.py runs/<run_id> [...]   -> CSV on stdout
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

COLS = ["run", "name", "spec_return", "stop", "clean_stop", "reached", "returns", "gaps_confirmed", "claims_rejected", "found_at_stage", "answer_by", "frozen_version",
        "rewound_to", "kept_files", "rewritten_files", "tests_rerun", "tests_kept", "locked_edits", "tokens", "plan_cost_usd", "wall_s", "stage2_visits"]


def row(run: Path) -> dict:
    s = json.loads((run / "summary.json").read_text())
    cfg = json.loads((run / "config.json").read_text())
    design = next((p for p in run.iterdir() if p.is_dir() and (p / "spec.yaml").is_file()), None)
    st = {}
    fr = {}
    if design:
        for f, d in (("spec_returns.json", st), ("frozen.json", fr)):
            try:
                d.update(json.loads((design / "build" / "requirements" / f).read_text()))
            except (OSError, ValueError):
                pass
    ev = [e for e in st.get("events") or [] if e.get("verdict") in ("gap", "tool")]
    imp = [e.get("impact") or {} for e in ev]
    gates = s.get("gates_last") or {}
    reached = max([i for i, v in enumerate(gates.values()) if v] + [-1]) if gates else None
    return {"run": run.name, "name": cfg.get("name"), "spec_return": cfg.get("spec_return"), "stop": s.get("stop"), "clean_stop": s.get("clean_stop"),
            "reached": reached, "returns": st.get("returns", 0), "gaps_confirmed": len(ev), "claims_rejected": sum(1 for e in st.get("events") or [] if e.get("verdict") in ("covered", "unreadable")),
            "found_at_stage": ",".join(str(e["gap"]["stage"]) for e in ev), "answer_by": ",".join(str(e.get("answered_by")) for e in ev), "frozen_version": fr.get("version"),
            "rewound_to": ",".join(str(i.get("rewind_to")) for i in imp), "kept_files": ",".join(str(len(i.get("keep") or [])) for i in imp),
            "rewritten_files": ",".join(str(len(i.get("redo") or [])) for i in imp), "tests_rerun": ",".join(str(len(i.get("tests_rerun") or [])) for i in imp),
            "tests_kept": ",".join(str(len(i.get("tests_kept") or [])) for i in imp), "locked_edits": len(st.get("locked_edits_flagged") or []),
            "tokens": s.get("tokens"), "plan_cost_usd": s.get("plan_cost_estimate_usd"), "wall_s": s.get("wall_s"), "stage2_visits": list(s.get("stages_visited") or []).count(2)}


def main(argv: list[str]) -> int:
    w = csv.DictWriter(sys.stdout, COLS)
    w.writeheader()
    for a in argv:
        try:
            w.writerow(row(Path(a)))
        except (OSError, ValueError, KeyError, StopIteration) as e:
            print(f"# {a}: {type(e).__name__}: {e}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
