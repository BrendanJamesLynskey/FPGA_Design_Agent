"""Brief 329: replay 326's p6 r4 stop under decisions A to D from the committed records, with no agent run, no model and no board.

    python results/329_p6_stop_replay/replay.py            # writes results/329_p6_stop_replay/replay.json

Inputs: results/326_p5r4_p6r4_rerun/p6_glitchfree_mux/run4 (stage_visits.json, architecture.yaml, summary.json) and the reconstruction of the design's top module in
flow/tests/test_329_gt_refclk.py (the run's own RTL files are not in the committed records). Nothing here is a measurement of the agent."""
from __future__ import annotations

import json
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from agent.graph import stages  # noqa: E402
from flow import standards_check as sc  # noqa: E402
from flow.tests import test_329_gt_refclk as fx  # noqa: E402

RUN = ROOT / "results" / "326_p5r4_p6r4_rerun" / "p6_glitchfree_mux" / "run4"
OLD_CLOCK_PRIMS = re.compile(r"^(MMCM\w*|PLL\w*|BUFG(?!CE|MUX)\w*|BUFH|BUFR|BUFIO|IBUFDS?|IBUF|BUFGCTRL|BUFGMUX_CTRL|DCM\w*)$")   # flow/standards_check.py before brief 329


def standards(buf: str, xdc: str | None, old: bool) -> dict:
    new_prims = sc.CLOCK_PRIMS
    if old:
        sc.CLOCK_PRIMS = OLD_CLOCK_PRIMS
    try:
        with tempfile.TemporaryDirectory() as t:
            d = fx.build(Path(t), buf, xdc=xdc)
            res = {r["id"]: r for r in sc.evaluate(d, Path(t), stages=("rtl",))["rules"]}
    finally:
        sc.CLOCK_PRIMS = new_prims
    out = {k: [f["message"] for f in res[k]["findings"]] for k in ("STD-CLK-01", "STD-CLK-05") if k in res}
    return {k: {"status": res[k]["status"], "findings": v} for k, v in out.items()}


def main() -> None:
    sv = json.loads((RUN / "stage_visits.json").read_text())["visits"]
    seen: dict[str, int] = {}
    prev = None
    refused = None
    for row in sv:
        n = row["n"]
        seen[str(n)] = seen.get(str(n), 0) + 1
        routed_in = bool(prev and prev["n"] != n and not prev["passed"])
        if seen[str(n)] > stages.entry_limit(n, stages.RUN_LIMITS, routed_in):
            refused = {"stage": n, "entry": row["visit"], "routed_in": routed_in, "limit": stages.entry_limit(n, stages.RUN_LIMITS, routed_in)}
            break
        prev = row
    out = {
        "source": "results/326_p5r4_p6r4_rerun/p6_glitchfree_mux/run4",
        "stage_entries_recorded": [f"{r['n']}:{r['visit']}:{'pass' if r['passed'] else 'fail'}" for r in sv],
        "A_gt_buffer_as_clock_source": {"visits_1_to_5_rtl_shape": {"before": standards(fx.GTE4, fx.XDC, old=True), "after": standards(fx.GTE4, fx.XDC, old=False)}},
        "B_visit_6_plain_ibufds_swap": {"with_xdc_pins": standards(fx.PLAIN, fx.XDC, old=False), "without_xdc_architecture_evidence": standards(fx.PLAIN, None, old=False)},
        "C_stage_2_entries": {"limit_own_loop": stages.entry_limit(2, stages.RUN_LIMITS, False), "limit_routed_in": stages.entry_limit(2, stages.RUN_LIMITS, True),
                              "recorded_run_refused_at": refused},
        "D_constraints_turns": {"before": 30, "after": stages.MACHINE[3].limits["turns"], "recorded_turns_used_stage_3_visit_1": 31},
        "note": "The RTL is a reconstruction of the committed architecture and the trace's description; the stage 2 entry walk uses the committed stage_visits.json only. What the agent would have written under the new rules is not replayed.",
    }
    (Path(__file__).with_name("replay.json")).write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
