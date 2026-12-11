#!/usr/bin/env python3
"""Brief 309 item 6: re-evaluate the routing and matching step of 307's four stopped runs with the code before (main at fbc877c7c) and after this branch.

Read only: no agent run, no model call, no Vivado. Each row takes the recorded failure text of the run (results/307_failed_pilots_cc/<design>/run<k>/summary.json
and agent_stdout.log), or, where the record does not hold the text, the checker's own message for the recorded cause (said in the row), and asks the old and the new
``classify`` / ``route_failure`` / ``check_xdc`` / ``check_top_ports`` where it goes. ``before`` modules are loaded from ``git show fbc877c7c:<file>``.

    python3 results/309_pilot_stop_causes/recheck.py          # writes recheck.json beside this file, prints the table
"""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
BASE = "fbc877c7c"
R307 = ROOT / "results" / "307_failed_pilots_cc"


def before(rel: str, name: str):
    """A module loaded from the file as it was on main at BASE (its own imports resolve to the working tree)."""
    src = subprocess.run(["git", "show", f"{BASE}:{rel}"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    p = Path(tempfile.mkdtemp()) / f"{name}.py"
    p.write_text(src)
    spec = importlib.util.spec_from_file_location(name, p)
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m


old_st = before("agent/graph/stages.py", "stages_before")
old_con = before("agent/core/constraints.py", "constraints_before")
from agent.core import constraints as new_con  # noqa: E402
from agent.graph import stages as new_st  # noqa: E402


def route(mod, n: int, fails: list[str]) -> dict:
    stage = mod.MACHINE[n]
    cause = mod.classify(stage, fails)
    return {"cause": cause, "to_stage": mod.route_failure(stage, cause)}


def rows() -> list[dict]:
    out = []
    # ---- p6 run 1: the clock mux the architecture does not declare (stage 2, STD-CLK-01) -------------------------------------------------
    from flow import standards_check as sc
    from flow.tests.test_standards_check import MUX_ARCH, MUX_RTL, run
    tmp = Path(tempfile.mkdtemp())
    res = run(tmp, MUX_RTL, MUX_ARCH)
    msgs = [f"standards STD-CLK-01: {f['file']}:{f['line']}: {f['message']}" for f in res["STD-CLK-01"]["findings"]]
    s1 = json.loads((R307 / "p6_glitchfree_mux/run1/summary.json").read_text())
    other = ("standards STD-CLK-01: rtl/gt_clk_b.sv:41: module gt_clk_b: clock gt_ref is driven inside the module (clock-primitive output not accepted as a clock source): "
             "a derived or gated clock; use a clock enable")
    out.append({"run": "p6 r1", "stop": s1["stop"], "failure": "stage 2 STD-CLK-01 on an undeclared clock mux (the checker's own message, taken from a BUFGMUX_CTRL fixture of flow/tests/test_standards_check.py; the run's "
                "primitive was a BUFGCTRL, whose message has the same wording; the record keeps only the agent's last message, not the finding text)", "text": msgs,
                "before": route(old_st, 2, msgs), "after": route(new_st, 2, msgs),
                "note": "alone, the finding now goes to stage 1 (the architecture stage declares the mux and the approval step runs again). With a second, RTL-side finding (the agent said the "
                        "checker also refused the BUFG_GT fed from the reference-clock buffer) the mixed failure still goes to stage 2 first, as designed; there the agent's write of "
                        "architecture.yaml is still refused, but the refusal now says to write ARCH_CHANGE_REQUEST.yaml, which sends the run to stage 1 at the end of the visit",
                "mixed_finding_constructed": other,      # not from the record: written to stand for the second finding the agent described
                "mixed_before": route(old_st, 2, msgs + [other]), "mixed_after": route(new_st, 2, msgs + [other])})
    # ---- p4 run 2: the predicted ranges that the frozen file would not let the agent change ------------------------------------------------
    s2 = json.loads((R307 / "p4_fir_dsp/run2/summary.json").read_text())
    res_f = ["post_synth:post_synth_resources_in_range",
             "resources: lut used 2922 outside the predicted [400.0, 1300.0] by more than 2x (above; allowed [200.0, 2600.0])",
             "resources: bram_tile used 0 outside the predicted [2.0, 4.0] by more than 2x (below; allowed [1.0, 8.0])"]
    out.append({"run": "p4 r2", "stop": s2["stop"], "failure": "stage 4 resources_in_range (recorded text, summary.json)", "text": res_f,
                "before": route(old_st, 4, res_f), "after": route(new_st, 4, res_f),
                "note": "the route is unchanged and right: a block RAM that did not map while LUTs are over is the RTL's. What ended the run was the agent's block-RAM attempt "
                        "failing in the flow's CDC step (item 2: now finds the pins, see the Vivado table) and the predicted range it could not amend (item 1: a change request now reaches "
                        "stage 1 from stage 2)"})
    # ---- p5 run 3: clk25 against clk_25 (FDA-CON-7 / FDA-CON-8) -----------------------------------------------------------------------------
    board = ROOT / "boards" / "kr260"
    xdc = ("set_property -dict { PACKAGE_PIN C3 IOSTANDARD LVCMOS18 } [get_ports { clk25 }]\ncreate_clock -name clk25 -period 40.000 [get_ports clk25]\n")
    xdc_board = xdc.replace("clk25", "clk_25")
    def rules(fs, which):
        return sorted({f["rule"] for f in fs if f["rule"] in which})
    spec_ports = ["clk25"]
    before_a = rules(old_con.check_xdc(xdc, board), ("FDA-CON-7",))
    after_a = rules(new_con.check_xdc(xdc, board, spec_ports=spec_ports), ("FDA-CON-7",))
    before_b = rules(old_con.check_top_ports("top", {"clk_25"}, spec_ports, None, board, shell=False), ("FDA-CON-8",))
    after_b = rules(new_con.check_top_ports("top", {"clk_25"}, spec_ports, None, board, shell=False), ("FDA-CON-8",))
    from tools.inventory_check import parse_xdc
    mp = new_con.match_board_ports(spec_ports, set(parse_xdc((board / "kr260-pins.xdc").read_text())[0]))
    s3 = json.loads((R307 / "p5_async_fifo/run3/summary.json").read_text())
    out.append({"run": "p5 r3", "stop": s3["stop"], "failure": "spec port clk25 against the KR260 board file's clk_25 (boards/kr260/kr260-pins.xdc)",
                "text": ["XDC names the port clk25", "top names the port clk_25"],
                "before": {"xdc_with_spec_name": before_a, "top_with_board_name": before_b},
                "after": {"xdc_with_spec_name": after_a, "top_with_board_name": after_b, "mapping_recorded": mp["mapped"], "ambiguous": mp["ambiguous"]},
                "note": "both names now pass: the match is unique (clk25 -> clk_25) and is written to build/constraints_port_map.json by check_constraints. The other cause in this run, the block-RAM FIFO "
                        "in the CDC step (item 2), and the EXC-IGNORED finding the agent also met (not one of the four causes) are separate"})
    # ---- p6 run 3: RPT-LL-02 with a 0.0 ns requirement and a Gray-code path -----------------------------------------------------------------
    s4 = json.loads((R307 / "p6_glitchfree_mux/run3/summary.json").read_text())
    fails = s4["stop_detail"]["last_fails"]
    out.append({"run": "p6 r3", "stop": s4["stop"], "failure": "stage 2 report gate RPT-LL-02 (the last four recorded finding lines, cut at 300 characters by the record)", "text": fails,
                "before": route(old_st, 2, fails), "after": route(new_st, 2, fails),
                "note": "the findings are a 0.0 ns requirement into an asynchronous-set pin and a Gray-pointer path: constraint-side. They now go to stage 3, which owns design.xdc and builds, "
                        "instead of burning stage 2 visits 4 to 6 (and the stale-report loop of the agent's last message). Whether stage 3 then closes them was not run"})
    return out


if __name__ == "__main__":
    r = rows()
    (Path(__file__).parent / "recheck.json").write_text(json.dumps({"base": BASE, "rows": r}, indent=1) + "\n")
    for x in r:
        print(f"{x['run']}: before {x['before']} -> after {x['after']}")
