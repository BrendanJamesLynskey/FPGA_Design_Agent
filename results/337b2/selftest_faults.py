#!/usr/bin/env python3
"""Brief 337B2 item 6: the simple self-test on some seeded faults of 337B1. Run from the repository root with the .venv on PATH.
Expected result: results/337b2/selftest_expected.md (written first). The faulty copies go to designs/_scratch_337b2_<id> and are removed."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "pilots/337/mbv_console/faults"))
import run_faults as F                               # noqa: E402

from flow.softcpu import agent as A                  # noqa: E402

rows = []
faults = {f["id"]: f for f in yaml.safe_load((ROOT / "pilots/337/mbv_console/faults/faults.yaml").read_text())}
for fid, want in [("none", "firmware"), ("H5", "rtl"), ("H7", "rtl"), ("H6", "rtl"), ("F1", "firmware"), ("F2", "firmware"), ("F3", "firmware")]:
    d = ROOT / "designs" / f"_scratch_337b2_{fid}"
    if fid == "none":
        shutil.rmtree(d, ignore_errors=True)
        shutil.copytree(F.REF, d, ignore=shutil.ignore_patterns("build"))
        (d / "build.yaml").write_text((d / "build.yaml").read_text().replace("pilots/337/mbv_console/ref/", d.relative_to(ROOT).as_posix() + "/"))
    else:
        F.prepare(faults[fid], d)
    r = A.prepare_sim(d, ROOT)
    if r["ok"]:
        p = subprocess.run([sys.executable, str(ROOT / "flow/softcpu/selftest/run.py"), str(d), "mbv_console_top"], cwd=ROOT, capture_output=True, text=True)
        verdict = {0: "firmware", 1: "rtl"}.get(p.returncode, "undecided")
    else:
        verdict = "firmware (does not compile)"
    rows.append({"fault": fid, "truth": want, "verdict": verdict, "right": verdict == want})
    print(rows[-1], flush=True)
    shutil.rmtree(d)
(ROOT / "results/337b2/selftest_faults.json").write_text(json.dumps(rows, indent=1) + "\n")
