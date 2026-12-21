#!/usr/bin/env python3
"""Brief 343 step 3: slim fixtures for the CI tests, one per planted drop (and one per unplanted base design): the customer ledger, spec.yaml (all of it: the convention check searches the whole spec for names)
and the parts of the stage-9 trace it reads, taken from the scratch copies the plants ran in (runs/plant_P*, runs/base_*). Usage: make_fixtures.py (from the worktree root)."""
import json
from pathlib import Path
import yaml

OUT = Path(__file__).resolve().parent / "fixtures"
OUT.mkdir(exist_ok=True)
for d in sorted(Path("runs").glob("plant_P*")) + sorted(Path("runs").glob("base_*")):
    spec = yaml.safe_load((d / "spec.yaml").read_text())
    tr = json.loads((d / "build/trace/trace.json").read_text())
    slim = {"spec": spec,
            "ledger": json.loads((d / "build/trace/customer_ledger.json").read_text()),
            "trace": {"defer": tr.get("defer"), "change": tr.get("change"),
                      "requirements": [{"id": r["id"], "methods": [{k: m.get(k) for k in ("method", "status", "awaiting")} for m in r["methods"]]} for r in tr["requirements"]]}}
    (OUT / f"{d.name}.json").write_text(json.dumps(slim, indent=None, separators=(",", ":")) + "\n")
    print(d.name, (OUT / f"{d.name}.json").stat().st_size)
