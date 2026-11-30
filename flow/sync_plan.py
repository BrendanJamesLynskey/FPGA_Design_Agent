#!/usr/bin/env python3
"""When may the agent propose the clock-enabled synchroniser (brief 251, item 4)? The default is AMD's XPM chain (``xpm_cdc_single``). The agent may PROPOSE
``ce_sync`` (ip_lib/ce_sync) instead, shown to the user at the spec show-back with its latency and input-hold contract, only when ALL of these hold:

  * the crossing is a level (a pulse or a bus is never proposed: the block's contract forbids them);
  * the part is UltraScale or UltraScale+ (Vivado gives an MTBF there; on 7-series it gives none and AMD publishes no constants, so no shortfall can be shown);
  * the spec states an MTBF requirement and a latency budget for the crossing (destination clocks);
  * a chain of XPM stages that fits the latency budget AND the flip-flop budget per bit (``ff_per_bit``, default: no limit but the XPM maximum of 10) is estimated to miss the
    requirement, and a ``ce_sync`` whose worst-case latency fits the latency budget and whose stages fit the same flip-flop budget is estimated to meet it.

What the measurement says about when that happens (results/251_ce_sync): at the SAME worst-case latency an XPM chain of more stages is estimated, and was measured at 4 clocks
(5.36e+40 years against 2.06e+29), to beat ce_sync, so with a latency budget as the only limit the rule never fires. It fires when the flip-flops per bit are the limit
(wide levels, few registers) and the latency budget is larger: 2 flip-flops per bit with M = 2 or more give far more settling than 2 XPM stages.

The estimate is OURS, from one measurement (results/251_ce_sync: xck26, 500 MHz): each added XPM stage adds about one period less 0.52 ns of settling time, each
clock-enabled stage about M periods less 0.40 ns, and MTBF follows exp(settling / TAU_NS) with TAU_NS fitted from the tool's own XPM rows. It chooses whether to ASK; the check is the
build's gate (flow/cdc_margin.py on Vivado's own figure). A ``propose: False`` always says why, and the XPM default stands.

    from flow import sync_plan; sync_plan.plan(requirement_years=1e30, period_ns=2.0, latency_budget_clocks=4, family="ultrascale+", crossing="level")
"""
from __future__ import annotations

import math
from typing import Any

TAU_NS = 0.0506            # fitted from results/251_ce_sync/results.json (2- and 4-stage XPM rows); ours, not an AMD constant
C0_YEARS = 1.42e-12        # the same fit: MTBF = C0_YEARS x exp(settling / TAU_NS), for the rig's toggle rate (12.5 %) and the tool's 500 MHz sample rate
XPM_STAGE_LOSS_NS = 0.52   # period minus the stage-to-stage slack measured on xck26 (2.000 - 1.480)
CE_STAGE_LOSS_NS = 0.40    # M x period minus the multicycle slack (4.000 - 3.598)
OUT_PATH_LOSS_NS = 0.50    # the path after the last stage (period minus about 1.5 ns), part of the tool's total settling time
ULTRASCALE = ("ultrascale", "ultrascale+", "zynq_ultrascale_plus", "kintex_ultrascale", "virtex_ultrascale")
CONTRACT = ("The input must be a level, stable for at least M x (STAGES + 1) destination clocks. Never a single-cycle pulse, never a bus whose bits must be seen together. "
            "q follows d between (STAGES - 1) x M + 1 and STAGES x M destination clocks later.")


def settling_xpm(stages: int, period_ns: float) -> float:
    return (stages - 1) * (period_ns - XPM_STAGE_LOSS_NS) + (period_ns - OUT_PATH_LOSS_NS)


def settling_ce(stages: int, m: int, period_ns: float) -> float:
    return (stages - 1) * (m * period_ns - CE_STAGE_LOSS_NS) + (period_ns - OUT_PATH_LOSS_NS)


def mtbf_years(settling_ns: float) -> float:
    return C0_YEARS * math.exp(settling_ns / TAU_NS) if settling_ns / TAU_NS < 700 else float("inf")


def plan(requirement_years: float, period_ns: float, latency_budget_clocks: int, family: str, crossing: str = "level", ff_per_bit: int | None = None,
         max_m: int = 16) -> dict[str, Any]:
    """The decision and, when it is to propose, the proposal for the show-back (``text``, ``latency_clocks``, ``contract``, the numbers it rests on)."""
    base: dict[str, Any] = {"propose": False, "default": "xpm_cdc_single", "estimate_is": "ours, from results/251_ce_sync (one part, one clock rate); the build gate is the check"}
    if crossing != "level":
        return {**base, "reason": f"the crossing is a {crossing}, and ce_sync takes levels only (a pulse can fall between two enable edges; a bus is not seen coherently)"}
    if family.lower() not in ULTRASCALE:
        return {**base, "reason": "on this family Vivado gives no MTBF and AMD publishes no device constants, so no shortfall of the XPM chain can be shown; the XPM default stands"}
    cap = min(10, ff_per_bit) if ff_per_bit else 10
    max_stages = min(8, cap)
    n_fit = max(2, min(cap, latency_budget_clocks))
    xpm = mtbf_years(settling_xpm(n_fit, period_ns))
    base["xpm"] = {"stages": n_fit, "latency_clocks": n_fit, "estimated_mtbf_years": xpm}
    if xpm >= requirement_years:
        return {**base, "reason": f"{n_fit} XPM stages ({n_fit} clocks, within the budget) are estimated to meet the requirement: the default stands"}
    best = None
    for m in range(2, max_m + 1):
        for s in range(2, max_stages + 1):
            if s * m > latency_budget_clocks:
                continue
            e = mtbf_years(settling_ce(s, m, period_ns))
            if e >= requirement_years and (best is None or (s * m, s) < (best["worst_latency_clocks"], best["stages"])):
                best = {"stages": s, "M": m, "worst_latency_clocks": s * m, "best_latency_clocks": (s - 1) * m + 1, "estimated_mtbf_years": e}
    if best is None:
        return {**base, "reason": "neither XPM stages nor ce_sync is estimated to meet the requirement within the latency budget: the requirement or the budget has to change"}
    text = (f"The requirement ({requirement_years:g} years) is estimated out of reach of {n_fit} XPM stages within {latency_budget_clocks} clocks. "
            f"Proposal: ce_sync with STAGES = {best['stages']}, M = {best['M']}: latency {best['best_latency_clocks']} to {best['worst_latency_clocks']} destination clocks. {CONTRACT}")
    return {**base, "propose": True, "ce_sync": best, "latency_clocks": [best["best_latency_clocks"], best["worst_latency_clocks"]], "contract": CONTRACT, "text": text,
            "reason": "XPM stages within the budget miss the requirement and ce_sync is estimated to meet it"}
