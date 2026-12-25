#!/usr/bin/env python3
"""Brief 337B2 item 5: the grader's own testbench (pilots/337/mbv_console/tests/tb_mbv.sv) in xsim, with the BEHAVIOURAL processor model in place of
the synthesised system: a check of the model against the 15 tests the real netlist passes, and its speed. Run from the repository root with a design
directory that has build/soc/sim (flow/softcpu/agent.py prepare_sim). Usage: model_grade.py <design> <work> [tests]."""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pilots/337/mbv_console/tests"))
import grade as G                                    # noqa: E402

design, work = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
tests = sys.argv[3].split(",") if len(sys.argv) > 3 else list(G.TESTS)
V = G.VIVADO_BIN
rows = []
for snap, hb in G.SNAPSHOTS.items():
    if not any(G.TESTS[t] == snap for t in tests):
        continue
    d = work / snap
    d.mkdir(parents=True, exist_ok=True)
    rtl = []
    for f in sorted((design / "rtl").glob("*.sv")):       # the grader synthesises with the generic; here the default is replaced in a copy
        text = f.read_text()
        if hb:
            text = text.replace("parameter int HEARTBEAT_MS = 500", f"parameter int HEARTBEAT_MS = {hb}")
        (d / f.name).write_text(text)
        rtl.append(d / f.name)
    srcs = [design / "build/soc/sim/fda_mbv_model.sv", design / "build/soc/sim/fda_mbv_soc.sv", *rtl,
            ROOT / "pilots/337/mbv_console/tests/tb_mbv.sv"]
    subprocess.run([str(V / "xvlog"), "-sv", *map(str, srcs)], cwd=d, check=True, capture_output=True, text=True)
    r = subprocess.run([str(V / "xelab"), "-O3", "--generic_top", f"HB={hb}", "--snapshot", snap, "-timescale", "1ns/1ps", "tb"], cwd=d, capture_output=True, text=True)
    if r.returncode:
        sys.exit(r.stdout[-3000:])
    for t in [t for t in tests if G.TESTS[t] == snap]:
        t0 = time.monotonic()
        p = subprocess.run([str(V / "xsim"), snap, "-R", "-testplusarg", f"TEST={t}", "-testplusarg", "NONCE=n1"], cwd=d, capture_output=True, text=True, timeout=3600)
        line = next((x for x in p.stdout.splitlines() if x.startswith("RESULT ")), "RESULT none")
        ms = G.SIM_MS.search(line)
        rows.append({"test": t, "passed": " PASS" in line, "wall_s": round(time.monotonic() - t0, 1), "sim_ms": float(ms.group(1)) if ms else None, "line": line[:200]})
        print(rows[-1], flush=True)
(work / "model_grade.json").write_text(json.dumps(rows, indent=1) + "\n")
