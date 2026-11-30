"""Brief 248: the pblock recipe against the measured experiment (results/248_pblock). No Vivado: the goldens are the Tcl and logs of the real runs.

- the recipe's generated pblock lines are exactly the lines Vivado accepted in the runs (golden from raw/<design>/<arm>_<seed>/run.tcl, with done.txt and no
  ERROR in the log excerpt);
- nothing changes unless the recipe is chosen: no committed design's build.yaml or the flow's build.tcl holds a pblock, the default plan renders none, and the
  closure order offers none without a latency-path definition;
- the ranking follows the measurement: the pblock call is offered last, with the evidence cited.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from agent.graph import closure_recipes as R
from agent.graph import closure_search as S
from tools.pblock248.designs import DESIGNS
from tools.pblock248.plans import SEEDS, plan_for

ROOT = Path(__file__).resolve().parents[2]
RES = ROOT / "results" / "248_pblock"
INPUTS = json.loads((RES / "design_inputs.json").read_text())
DECISION = json.loads((RES / "decision.json").read_text())
CMDS = ("create_pblock", "resize_pblock", "add_cells_to_pblock", "opt_design", "place_design", "route_design")


def _cmd_lines(tcl: str) -> list[str]:
    return [ln.strip() for ln in tcl.splitlines() if ln.strip().split(" ")[0] in CMDS]


def _runs():
    for design in sorted(INPUTS):
        for arm in "ABC":
            for seed in SEEDS:
                d = RES / "raw" / design / f"{arm}_{seed}"
                if (d / "done.txt").exists():
                    yield design, arm, seed, d


def test_the_experiment_has_runs_to_check():
    n = sum(1 for _ in _runs())
    assert n >= 30, n                                    # two complete designs at least


@pytest.mark.parametrize("design,arm,seed,d", list(_runs()), ids=lambda x: x if isinstance(x, str) else "")
def test_recipe_tcl_is_the_tcl_vivado_accepted(design, arm, seed, d):
    need = INPUTS[design]["lut_need"]
    plan = plan_for(arm, seed, DESIGNS[design]["cells"], need)
    mine = _cmd_lines(R.render_impl_tcl(plan, "/x/post_synth.dcp", "/o", write_dcp=False))
    golden = _cmd_lines((d / "run.tcl").read_text())
    assert mine == golden
    assert (d / "plan.json").read_text().strip() == json.dumps(plan.to_dict(), indent=1)
    errors = (d / "errors.txt").read_text() if (d / "errors.txt").exists() else ""
    assert "ERROR:" not in errors, errors                # Vivado ran the lines to the end; a CRITICAL WARNING list is kept in errors.txt for the reader
    if arm in ("B", "C"):
        assert any(ln.startswith("create_pblock fast_path") for ln in golden)
        region = INPUTS[design]["region_B" if arm == "B" else "region_C"][0]
        assert f"resize_pblock [get_pblocks fast_path] -add {{{region}}}" in golden
        assert region in (d / "pblock_check.txt").read_text()        # Vivado's own report of the pblock's ranges
    else:
        assert not any("pblock" in ln for ln in golden)


@pytest.mark.parametrize("design", sorted(INPUTS))
def test_region_obeys_the_recipes_fit_rule(design):
    need = INPUTS[design]["lut_need"]
    for key, scale in (("region_B", 1.0), ("region_C", 1.5)):
        region, slices = INPUTS[design][key]
        assert slices * 8 >= need * R.PBLOCK_HEADROOM * scale
        assert (slices - 18) * 8 < need * R.PBLOCK_HEADROOM * scale          # no more rows than the rule needs
        R.apply_recipe(R.ImplPlan(), "pblock", {"name": "p", "regions": [region], "cells": ["u/*"]}, R.Context(family="ultrascale+", capacity={"lut": need}))


# ---- nothing changes unless the recipe is chosen ----------------------------------------------------------------------------------------------
def test_no_committed_build_recipe_holds_a_pblock():
    assert "pblock" not in (ROOT / "flow" / "build.tcl").read_text().lower()
    for y in sorted((ROOT / "designs").glob("*/build.yaml")):
        assert "pblock" not in y.read_text().lower(), y


def test_the_default_plan_and_arm_a_render_no_pblock():
    for plan in (R.ImplPlan(), plan_for("A", "Explore", ["u/*"], 1000)):
        assert "pblock" not in R.render_impl_tcl(plan, "/x/a.dcp", "/o")


def test_pblock_is_offered_only_with_a_latency_path_definition():
    ctx = R.Context(family="ultrascale+")
    f = S.Features(wns_ns=-0.2, route_pct=60.0, logic_levels=3)
    assert all(c.recipe != "pblock" for c in S.order(f, R.ImplPlan(), ctx))
    for partial in (dict(fast_path_cells=("u/*",)), dict(fast_path_lut=100), dict(pblock_columns=(23, 40, 60)),
                    dict(fast_path_cells=("u/*",), fast_path_lut=100)):
        g = S.Features(wns_ns=-0.2, route_pct=60.0, logic_levels=3, **partial)
        assert all(c.recipe != "pblock" for c in S.order(g, R.ImplPlan(), ctx)), partial


# ---- the ranking follows the measurement ----------------------------------------------------------------------------------------------------------
def _with_path(**kw):
    return S.Features(wns_ns=-0.2, route_pct=60.0, logic_levels=3, fast_path_cells=("u_dut/*",), fast_path_lut=1611, pblock_columns=(23, 40, 60), **kw)


def test_the_verdict_in_the_code_is_the_verdict_of_the_experiment():
    assert DECISION["pblock_helps"] is False
    assert S.PBLOCK_WEIGHT < 20                                   # below every other rule, which start at 20
    assert "results/248_pblock" in S.PBLOCK_REASON


def test_pblock_is_ranked_last_with_the_evidence_cited():
    calls = S.order(_with_path(), R.ImplPlan(), R.Context(family="ultrascale+", capacity={"lut": 1611}))
    assert calls[-1].recipe == "pblock"
    assert sum(c.recipe == "pblock" for c in calls) == 1
    c = calls[-1]
    assert c.reason == S.PBLOCK_REASON
    assert c.args["cells"] == ["u_dut/*"]
    assert c.args["regions"] == [R.pblock_region(1611, 23, 40, 60)[0]]
    # a fixed prior from other designs never lifts it above the sweep: priors move a call by 40 x the mean gain, and none is recorded for pblock
    assert c.prior == 0.0 and c.n_prior == 0


def test_the_search_never_runs_it_before_the_sweep():
    ran: list[str] = []

    def runner(plan, nid):
        ran.append(plan.applied[-1] if plan.applied else "root")
        return {"status": "ok", "wns_ns": -0.2, "whs_ns": 0.05, "lut": 100, "ff": 100, "clock_ns": 5.0}

    root = {"status": "ok", "wns_ns": -0.2, "whs_ns": 0.05, "lut": 100, "ff": 100, "clock_ns": 5.0}
    S.search(root, _with_path(), R.Context(family="ultrascale+", capacity={"lut": 1611}), runner, budget=3, beam=3)
    assert "pblock" not in ran
