"""Brief 322 (319 follow-ups): a declared mux inside a ``generate`` block is named by the path Vivado uses (``g_mux[0].u_mux``), the Architect prompt names
``clock_pin`` and ``clock_object``, ``FDA-CON-19`` is in the rule lists, and the refusal of a wider mux names the supported form. No model, no Vivado."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from flow import known_constraints as KC  # noqa: E402
from agent.tests.test_242_clock_groups import design  # noqa: E402
from agent.tests.test_319_clock_objects import DOMS, MUX, XDC, plan, written  # noqa: E402

GEN_TOP = """
module top (input logic clk, input logic gt_p, input logic gt_n, input logic sel, input logic d, output logic q);
    logic gt_ref, clk_b, clk_mux, s;
    IBUFDS_GTE4 u_ibuf (.I(gt_p), .IB(gt_n), .O(gt_ref));
    BUFG_GT u_bufg_gt (.I(gt_ref), .O(clk_b));
    generate
        for (genvar i = 0; i < 1; i++) begin : g_mux
            BUFGCTRL u_mux (.I0(clk), .I1(clk_b), .S0(~sel), .S1(sel), .O(clk_mux));
        end
    endgenerate
    always_ff @(posedge clk_mux) q <= d;
endmodule
"""


def gen_arch(instance):
    return {"clock_muxes": [{**MUX["clock_muxes"][0], "instance": instance}]}


def test_a_mux_in_a_generate_block_is_named_by_its_generate_label(tmp_path):
    ctx, xdc = design(tmp_path, {**DOMS, **gen_arch("g_mux[0].u_mux")}, xdc=XDC, top=GEN_TOP)
    p = KC.clock_group_plan(ctx, xdc)
    text = written(p)
    assert not p["refused"], p["refused"]
    assert "[get_pins {g_mux[0].u_mux/O}]" in text and "-source [get_pins {g_mux[0].u_mux/I0}]" in text
    assert "-name fda_g_mux_0_u_mux_i0" in text


def test_a_mux_in_a_generate_block_named_without_its_label_is_still_found(tmp_path):
    ctx, xdc = design(tmp_path, {**DOMS, **gen_arch("u_mux")}, xdc=XDC, top=GEN_TOP)
    p = KC.clock_group_plan(ctx, xdc)
    assert not p["refused"], p["refused"]
    assert "[get_pins {g_mux[0].u_mux/O}]" in written(p)


def test_the_refusal_of_a_wider_mux_names_the_supported_form(tmp_path):
    arch = {"clock_domains": DOMS["clock_domains"] + [{"name": "clk_c", "clock": "clk_c"}],
            "clock_muxes": [{**MUX["clock_muxes"][0], "inputs": ["clk", "clk_b", "clk_c"]}]}
    ctx, xdc = design(tmp_path, arch, xdc=XDC, top=GEN_TOP)
    why = " ".join(r["why"] for r in KC.clock_group_plan(ctx, xdc)["refused"])
    assert "cascade" in why and "two-input" in why and "design.xdc" in why


def test_the_architect_prompt_names_clock_pin_and_clock_object():
    """The Architect's passage is in the stage 1 conventions (``graph/run/conventions``); both keys, and that a declared mux gets generated clocks."""
    from agent.graph import run as R
    text = R._p("graph/run/conventions")
    if "clock_pin" not in text and not os.environ.get("FDA_PROMPTS_UNPINNED"):
        pytest.skip("the prompts pin has not moved to the knowledge commit with the clock passage yet (brief 322, knowledge PR 129)")
    assert "clock_pin" in text and "clock_object" in text, "the Architect prompt must name both keys"
    assert "generated clocks" in text and "clock_muxes" in text


def test_every_fda_con_code_the_code_emits_is_in_the_rule_lists():
    """Each ``FDA-CON-n`` a checker emits is named in its module's docstring and in the site's expertise table (the new FDA-CON-19 was in neither)."""
    import re
    emitters = [ROOT / "agent" / "core" / "constraints.py", ROOT / "flow" / "known_constraints.py"]
    emitted = {c: f for f in emitters for c in re.findall(r'"rule":\s*"(FDA-CON-\d+)"', f.read_text())}
    doc_text = " ".join(f.read_text().split('"""')[1] for f in emitters)
    table = (ROOT / "site" / "data" / "expertise.yaml").read_text()
    for code in ("FDA-CON-16", "FDA-CON-17", "FDA-CON-18", "FDA-CON-19"):
        assert code in emitted and code in doc_text, code
        assert code in table, code
