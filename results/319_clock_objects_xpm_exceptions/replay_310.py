#!/usr/bin/env python3
"""Brief 319: replay the 310 stop records with the new code, no live run, and say which stop changes. Old code = main (aecacc20a), read with `git show`.
Usage: python3 results/319_clock_objects_xpm_exceptions/replay_310.py > results/319_clock_objects_xpm_exceptions/replay_310.json

What can and cannot be replayed (310's run directories were removed; only run records, summaries and the pilots' saved design files are in the repository):
  p5 r3 (group C): the gate rows (From, To, Setup, Status) are in run_record.json; the build directory is not. Replayed on the rows as Vivado numbers them and shifted.
  p6 r2 (groups B, D): the visit sequence (summary.json stages_visited), the spec's port names (pilots/209 p6 run 1, the one saved spec with `clk`), the domains and mux.
  p6 r1, p6 r3, p4 r3, p5 r3's refusals: the cause is not in the code this brief changes; stated as unchanged, not replayed.
"""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
BASE = "aecacc20a"


def old_module(path: str, name: str):
    src = subprocess.run(["git", "-C", str(ROOT), "show", f"{BASE}:{path}"], check=True, capture_output=True, text=True).stdout
    f = Path(tempfile.mkdtemp()) / f"{name}.py"
    f.write_text(src)
    spec = importlib.util.spec_from_file_location(name, f)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


from agent.core import constraints as con_new  # noqa: E402
from flow import exceptions_check as exc_new  # noqa: E402
from agent.graph import stages as st_new  # noqa: E402

out: dict = {"base": BASE}

# ---- p5 r3: EXC-IGNORED positions 9 and 10 ---------------------------------------------------------------------------------------------------------------
sys.path.insert(0, str(ROOT / "agent" / "tests"))
from agent.tests import test_319_xpm_exceptions as T  # noqa: E402

exc_old = old_module("flow/exceptions_check.py", "exceptions_check_old")
rows = {}
for shift in (0, 1, 2, -1):
    res = {}
    for label, mod in (("main", exc_old), ("319", exc_new)):
        d = Path(tempfile.mkdtemp())
        b = T.build(d, T.rows(shift))
        r = mod.evaluate(b["d"], "synth", [b["xdc"]])
        res[label] = {"pass": r["pass"], "failures": [f["rule"] for f in r["failures"]], "information": [i["rule"] for i in r["info"]]}
    rows[f"positions {9 + shift} and {10 + shift} (reader counts 9 and 10)"] = res
out["p5_r3_exceptions_gate"] = rows

# ---- p6 r2: the visit sequence --------------------------------------------------------------------------------------------------------------------------
seq = json.loads((ROOT / "results/310_failed_pilots_rerun/p6_glitchfree_mux/run2/summary.json").read_text())["stages_visited"]
limit = 4


def stage1_entries(after_request: bool) -> dict:
    v: dict = {}
    n1 = 0
    stopped_at = None
    request_done = False
    for i, s in enumerate(seq):
        if s == 1 and request_done and after_request:
            pass
        v[str(s)] = v.get(str(s), 0) + 1
        if s == 2 and v["2"] == 2 and not request_done:        # the request is made at the second stage 2 visit (arch_change_requested, visit 2)
            request_done = True
            v = st_new.visits_after_arch_change(v, 2) if after_request else st_new.visits_after_route(v, 2, 1)
        if v.get("1", 0) > limit and stopped_at is None:
            stopped_at = i
    return {"visits_at_end": v, "stage_1_limit": limit, "stage_1_limit_exceeded_at_entry_index": stopped_at}


out["p6_r2_visits"] = {"sequence": seq, "main": stage1_entries(False), "319": stage1_entries(True)}

# ---- p6 r2: the port name -------------------------------------------------------------------------------------------------------------------------------
spec = yaml.safe_load((ROOT / "pilots/209/p6_glitchfree_mux/run1/design/spec.yaml").read_text())
master = {"clk_25", "led[0]", "led[1]", "sfp_tx_disable"}
ports = con_new.spec_port_names(spec)
out["p6_r2_port_name"] = {"spec_ports": ports, "clock_role_ports": con_new.spec_clock_port_names(spec),
                          "match_without_319_arguments (main's call)": con_new.match_board_ports(ports, master),
                          "match_with_319_arguments": con_new.match_board_ports(ports, master, con_new.spec_clock_port_names(spec), "clk_25")}
for k in ("run2", "run3"):
    s = yaml.safe_load((ROOT / f"pilots/209/p6_glitchfree_mux/{k}/design/spec.yaml").read_text())
    out[f"p6_{k}_spec_port_name"] = {"clock_role_ports": con_new.spec_clock_port_names(s),
                                      "mapped": con_new.match_board_ports(con_new.spec_port_names(s), master, con_new.spec_clock_port_names(s), "clk_25")["mapped"]}

print(json.dumps(out, indent=1))
