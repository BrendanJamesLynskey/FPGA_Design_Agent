"""Brief 248: the arms. Arm A: no pblock. Arm B: one pblock for the fast-path cells, sized by the closure recipe's own fit rule (region LUTs >= 1.3 x the
cells' LUTs, closure_recipes._pre_pblock). Arm C: the same region at about 1.5x the area. The plans go through ``apply_recipe`` so the recipe's own
pre-check (name, overlap, capacity fit) is the one that accepts them; the Tcl comes from ``render_impl_tcl`` unchanged."""
from __future__ import annotations

import math

from agent.graph import closure_recipes as R

#: five placement settings, the same for every arm: ``place_design -directive``. opt_design and route_design stay at their defaults, no phys_opt_design step.
SEEDS = ["Default", "Explore", "ExtraTimingOpt", "WLDrivenBlockPlacement", "AltSpreadLogic_medium"]
#: the region's columns: SLICE_X23..X40 is the X1 clock-region column of the xck26 (18 slice columns, 11 SLICEM and 7 SLICEL of every 18 on average);
#: rows start at SLICE_Y60 (the bottom of clock-region row 1). Rows are added to meet the capacity rule. OOC has no pins, so the location is arbitrary; it is the same for all designs.
X0, X1, Y0 = 23, 40, 60
WIDTH = X1 - X0 + 1
LUT_PER_SLICE = 8


def region_for(lut_need: float, scale: float) -> tuple[str, int]:
    """The site range holding at least ``scale`` x 1.3 x ``lut_need`` LUTs; returns (range, slices)."""
    slices_min = math.ceil(1.3 * lut_need * scale / LUT_PER_SLICE)
    rows = math.ceil(slices_min / WIDTH)
    return f"SLICE_X{X0}Y{Y0}:SLICE_X{X1}Y{Y0 + rows - 1}", rows * WIDTH


def plan_for(arm: str, seed: str, cells: list[str], lut_need: float) -> R.ImplPlan:
    ctx = R.Context(family="ultrascale+", capacity={"lut": lut_need})
    p = R.ImplPlan()
    p = R.apply_recipe(p, "impl_directive", {"step": "place", "directive": seed}, ctx) if seed != "Default" else p
    if arm in ("B", "C"):
        reg, _ = region_for(lut_need, 1.0 if arm == "B" else 1.5)
        p = R.apply_recipe(p, "pblock", {"name": "fast_path", "regions": [reg], "cells": cells}, ctx)
    return p
