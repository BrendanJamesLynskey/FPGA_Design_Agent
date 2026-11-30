#!/usr/bin/env python3
"""Brief 254 item 2: run flow/boundary_probe.py over every committed package (a directory with spec.yaml and a cocotb bench under tests/) and keep the result.

    python results/254_roles_report_gaps/fp_scan.py [OUT.json]

Writes OUT.json (default fp_scan.json beside this file): per package the counts and every finding with its evidence, then totals. Needs only the standard library and PyYAML.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from flow import boundary_probe as bp  # noqa: E402


def packages() -> list[Path]:
    tracked = subprocess.run(["git", "ls-files", "spec.yaml", "*/spec.yaml"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()
    out = []
    for f in sorted(tracked):
        d = (ROOT / f).parent
        if (d / "tests").is_dir() and bp.bench_files(d):
            out.append(d)
    return out


def main() -> int:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name("fp_scan.json")
    res, tot = [], {}
    for d in packages():
        try:
            r = bp.probe_design(d)
        except Exception as e:                                   # a package the probe cannot read is recorded, not skipped
            r = {"design": d.name, "error": f"{type(e).__name__}: {e}", "counts": {}, "findings": []}
        r["path"] = str(d.relative_to(ROOT))
        res.append(r)
        for k, v in r["counts"].items():
            tot[k] = tot.get(k, 0) + v
    tot["packages"] = len(res)
    tot["errors"] = sum(1 for r in res if "error" in r)
    out.write_text(json.dumps({"totals": tot, "packages": res}, indent=1))
    print(json.dumps(tot))
    return 0


if __name__ == "__main__":
    sys.exit(main())
