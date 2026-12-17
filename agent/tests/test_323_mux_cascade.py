"""Brief 323 (322 item 4 (a)): a clock mux of three inputs declared as a cascade of two-input BUFGCTRLs is constrained the way UG949 shows: generated clocks on each
stage's output (the second of each pair with ``-add`` and its master clock), an exclusive group over the last stage's generated clocks only, never a group on the
source clocks (brief 208). A mux of more than two inputs in one entry is still refused (brief 322's text). No model, no Vivado: fixtures in a temporary tree."""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from flow import known_constraints as KC  # noqa: E402
from agent.tests.test_242_clock_groups import design  # noqa: E402
from agent.tests.test_319_clock_objects import XDC, written  # noqa: E402

CASCADE_TOP = """
module top (input logic clk, input logic clk_b, input logic clk_c, input logic sel0, input logic sel1, input logic d, output logic q);
    logic clk_m0, clk_mux;
    BUFGCTRL u_mux0 (.I0(clk), .I1(clk_b), .S0(~sel0), .S1(sel0), .O(clk_m0));
    BUFGCTRL u_mux1 (.I0(clk_m0), .I1(clk_c), .S0(~sel1), .S1(sel1), .O(clk_mux));
    always_ff @(posedge clk_mux) q <= d;
endmodule
"""
DOMS = {"clock_domains": [{"name": n, "clock": n} for n in ("clk", "clk_b", "clk_c", "clk_m0", "clk_mux")]}
STAGES = {"clock_muxes": [
    {"instance": "u_mux0", "primitive": "BUFGCTRL", "inputs": ["clk", "clk_b"], "output": "clk_m0", "condition": "static", "reason": "test"},
    {"instance": "u_mux1", "primitive": "BUFGCTRL", "inputs": ["clk_m0", "clk_c"], "output": "clk_mux", "condition": "static", "reason": "test"}]}


def plan(tmp_path, arch=STAGES, top=CASCADE_TOP):
    ctx, xdc = design(tmp_path, {**DOMS, **arch}, xdc=XDC, top=top)
    return KC.clock_group_plan(ctx, xdc), ctx, xdc


def test_a_three_input_cascade_gets_generated_clocks_per_stage_and_one_group_on_the_last_stage(tmp_path):
    p, _, _ = plan(tmp_path)
    text = written(p)
    assert not p["refused"], p["refused"]
    assert len(p["written"]) == 1, "one row for the cascade, not one per pair of its inputs"
    lines = [ln for ln in text.splitlines() if ln.startswith("create_generated_clock")]
    stage0 = [ln for ln in lines if "{u_mux0/O}" in ln]
    stage1 = [ln for ln in lines if "{u_mux1/O}" in ln]
    assert len(stage0) == 2 and len(stage1) == 3
    # Vivado 2026.1 (results/323_*/vivado/cascade_probe.log): "-master_clock" needs "-add" (Vivado 12-672), even on the first clock of an output; without it the clock is not created
    assert "-add" not in stage0[0] and "-add" in stage0[1] and all("-add" in ln and "-master_clock" in ln for ln in stage1)
    # stage 1 takes both of stage 0's generated clocks on I0 (each as the master of one clock), and clk_c on I1
    names0 = [re.search(r"-name (\S+)", ln).group(1) for ln in stage0]
    assert all(f"-master_clock [get_clocks {n}]" in " ".join(stage1) for n in names0)
    assert any("-source [get_pins {u_mux1/I1}]" in ln and "-master_clock [get_clocks -of_objects [get_pins {u_mux1/I1}]]" in ln for ln in stage1)
    assert sum("-source [get_pins {u_mux1/I0}]" in ln for ln in stage1) == 2
    groups = [ln for ln in text.splitlines() if ln.startswith("set_clock_groups")]
    names1 = [re.search(r"-name (\S+)", ln).group(1) for ln in stage1]
    assert len(groups) == 1 and "-physically_exclusive" in groups[0] and groups[0].count("-group") == 3
    assert all(n in groups[0] for n in names1) and not any(n in groups[0] for n in names0), "the group is over the last stage's clocks only"
    assert not re.search(r"-group \[get_clocks (-of_objects \[get_ports \{?clk\w*\}?\]|clk|clk_b|clk_c)\]", groups[0]), "never a group on the source clocks (208)"


def test_a_cascade_of_two_stages_gives_distinct_clock_names(tmp_path):
    p, _, _ = plan(tmp_path)
    names = re.findall(r"create_generated_clock -name (\S+)", written(p))
    assert len(names) == 5 and len(set(names)) == 5


def test_a_stage_that_is_not_a_two_input_bufgctrl_refuses_the_cascade(tmp_path):
    arch = {"clock_muxes": [{**STAGES["clock_muxes"][0], "inputs": ["clk", "clk_b", "clk_c"]}, STAGES["clock_muxes"][1]]}
    p, _, _ = plan(tmp_path, arch)
    assert not p["written"] and any("two-input" in r["why"] for r in p["refused"])


def test_a_stage_the_flow_cannot_find_in_the_rtl_refuses_the_cascade(tmp_path):
    arch = {"clock_muxes": [STAGES["clock_muxes"][0], {**STAGES["clock_muxes"][1], "instance": "u_nowhere"}]}
    p, _, _ = plan(tmp_path, arch)
    assert not p["written"] and any("u_nowhere" in r["why"] for r in p["refused"])


def test_a_single_wider_mux_is_still_refused_with_the_322_text(tmp_path):
    arch = {"clock_muxes": [{**STAGES["clock_muxes"][0], "inputs": ["clk", "clk_b", "clk_c"], "output": "clk_mux"}]}
    p, _, _ = plan(tmp_path, arch)
    why = " ".join(r["why"] for r in p["refused"])
    assert "cascade" in why and "two-input" in why and "design.xdc" in why
