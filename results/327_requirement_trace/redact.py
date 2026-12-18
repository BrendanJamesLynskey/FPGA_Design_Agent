#!/usr/bin/env python3
"""Brief 327: remove private prompt text from the kept records, then re-trace (run from the worktree root with PYTHONPATH=.).

The harness appends a 'Data files supplied with this request' section to spec.md (a private prompt): cut it. The register-map question text is a
private prompt: replaced where it appears in spec.yaml and summary.json. oracle_calls.jsonl repeats question text: not kept.
"""
import json, re, subprocess, sys
from pathlib import Path

R = Path("results/327_requirement_trace")
MARK = "[register-map question text omitted: private prompt]"
for d in sorted(R.iterdir()):
    if not (d / "trace.json").exists():
        continue
    oc = d / "oracle_calls.jsonl"
    if oc.exists():
        oc.unlink()
    md = d / "design" / "spec.md"
    if md.exists():
        t = md.read_text()
        k = t.find("## Data files supplied with this request")
        if k >= 0:
            md.write_text(t[:k].rstrip() + "\n")
    for f in (d / "design" / "spec.yaml", d / "summary.json"):
        if f.exists():
            t = f.read_text()
            t2 = re.sub(r"Please confirm the register map \(offset, width, reset value and access\s+of every register\), including the common ID, BUILD and SCRATCH registers\.", MARK, t)
            t2 = t2.replace("Please confirm the register map (offset, width, reset value and access of every register), including the common ID, BUILD and SCRATCH registers.", MARK)
            if t2 != t:
                f.write_text(t2)
    did = json.loads((d / "run_record.json").read_text())["design"]
    subprocess.run([sys.executable, "-m", "tools.requirement_trace.trace", "--run", str(d), "--request", f"pilots/209/{did}/spec.md",
                    "--hidden", f"results/227_requirements_readiness/pilot_hidden_specs/{did}.md", "--out", str(d)], check=True, stdout=subprocess.DEVNULL)
