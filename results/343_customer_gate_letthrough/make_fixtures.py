#!/usr/bin/env python3
"""Brief 343 step 3: slim fixtures for the CI tests, one per planted drop (and one per unplanted base design): the customer ledger, spec.yaml (all of it: the convention check searches the whole spec for names)
and the parts of the stage-9 trace it reads, taken from the scratch copies the plants ran in (runs/plant_P*, runs/base_*). Usage: make_fixtures.py (from the worktree root)
       make_fixtures.py designs <rate run folder>/runs    (brief 346: P03 and P08 with their design and tests, for the "can this test fail" check)."""
import json
import shutil
import sys
from pathlib import Path
import yaml

HERE = Path(__file__).resolve().parent
OUT = HERE / "fixtures"
OUT.mkdir(exist_ok=True)

#: brief 346: the plant, and the kept run (333 attempt 3) it is applied to
DESIGNS = {"P03": ("20261220-215925-f959", "p3_crc_engine_r1"), "P08": ("20261221-013304-1121", "p5_async_fifo_r1")}
KEEP = ("rtl", "tests", "data", "verif/testplan.yaml", "spec.yaml", "model.py", "__init__.py")


def designs(runs: Path) -> None:
    """only the files the simulation and the requirement links read; the customer ledger and the run's records stay out"""
    sys.path.insert(0, str(HERE))
    import plants
    for pid, (run, name) in DESIGNS.items():
        src, dst = runs / run / name, OUT / "designs" / f"plant_{pid}" / name
        shutil.rmtree(dst, ignore_errors=True)
        for rel in KEEP:
            s = src / rel
            (dst / rel).parent.mkdir(parents=True, exist_ok=True)
            if s.is_dir():
                shutil.copytree(s, dst / rel, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "test_*_hw.py"))
            elif s.is_file():
                shutil.copy(s, dst / rel)
        plan = dst / "verif" / "testplan.yaml"                  # the run names its files from its own run id
        plan.write_text(plan.read_text().replace(f"runs/{run}/{name}/", ""))
        plants.apply(pid, dst)
        print(pid, dst)


if sys.argv[1:2] == ["designs"]:
    designs(Path(sys.argv[2]))
    raise SystemExit(0)
for d in sorted(Path("runs").glob("plant_P*")) + sorted(Path("runs").glob("base_*")):
    spec = yaml.safe_load((d / "spec.yaml").read_text())
    tr = json.loads((d / "build/trace/trace.json").read_text())
    slim = {"spec": spec,
            "ledger": json.loads((d / "build/trace/customer_ledger.json").read_text()),
            "trace": {"defer": tr.get("defer"), "change": tr.get("change"),
                      "requirements": [{"id": r["id"], "methods": [{k: m.get(k) for k in ("method", "status", "awaiting")} for m in r["methods"]]} for r in tr["requirements"]]}}
    (OUT / f"{d.name}.json").write_text(json.dumps(slim, indent=None, separators=(",", ":")) + "\n")
    print(d.name, (OUT / f"{d.name}.json").stat().st_size)
