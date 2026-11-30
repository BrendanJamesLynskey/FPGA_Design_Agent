#!/usr/bin/env python3
"""Brief 248: write results/248_pblock/README.md from decision.json and runs.json (every number in its Measured section occurs in those files)."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "results" / "248_pblock"
NAMES = {"b96_kr260_10g": "b96_kr260_10g (receive-to-transmit chain, no GT)", "b110_itch_ouch": "b110_itch_ouch (parser to order)", "b119_tcp_fast": "b119_tcp_fast (go to segment)"}


def main() -> int:
    dec = json.loads((OUT / "decision.json").read_text())
    runs = json.loads((OUT / "runs.json").read_text())
    nruns = sum(1 for r in runs if r["status"] == "ok")
    L = []
    L.append("# 248_pblock: does a pblock on the latency-critical path help?")
    L.append("")
    verdict = "does not help" if not dec["pblock_helps"] else "helps"
    L.append(f"A pre-registered experiment (brief 248, Vivado 2026.1, part xck26-sfvc784-2LV-c, out of context at 6.2061 ns) that compares the placer's free placement (arm A) with "
             f"one pblock holding the fast-path cells, sized by the closure recipe's own fit rule (arm B), and the same region at 1.5 times the area (arm C), on three "
             f"committed designs with five placement settings each. {nruns} runs finished. By the rule fixed in `PREREG.md` before the first run, a pblock {verdict}: "
             f"arm B met the rule on {dec['designs_where_B_helps']} of {dec['designs_with_runs']} designs, and the rule needs two.")
    L.append("")
    L.append("## Records")
    L.append("")
    L.append("| File | What it is |")
    L.append("|---|---|")
    L.append("| `PREREG.md` | the designs, arms, seeds, metrics and the decision rule, committed before any run |")
    L.append("| `decision.json` | the rule applied: per design and arm the medians, ranges, gains and the verdict |")
    L.append("| `runs.json`, `summary.csv` | one row per run (all of them, failed or not): delay, WNS, Fmax estimate, LUT and FF counts, run time, pblock roots |")
    L.append("| `design_inputs.json` | per design the cell patterns, the LUT count they hold, the start and end events, and the regions of arms B and C |")
    L.append("| `raw/<design>/<arm>_<seed>/` | per run: `run.tcl` (what Vivado executed), `plan.json`, `timing_summary.rpt`, `utilization.rpt`, `fastpath_top50.rpt.gz` (the 50 worst fast-path endpoints, gzipped), `fastpath_cells.txt`, `pblock_check.txt`, `errors.txt`, `done.txt` (seconds) |")
    L.append("| `raw/<design>/synth/` | the post-synthesis hierarchical utilisation, the cell counts per pattern and the clock constraint every run of that design started from |")
    L.append("| `dev/` | the device query that fixed the region's columns (`q.tcl` writes the site list; `slice_columns.txt` is its per-clock-region summary) |")
    L.append("")
    L.append("## Reproduce")
    L.append("")
    L.append("Heavy: Vivado, one place-and-route at a time (take a heavy slot first, `_handoff/take_heavy_slot.sh`; the runs are under `systemd-run --user --scope -p MemoryMax=5G`, one thread, nice 15). About 4 to 8 minutes a run for b96 and b119 and 7 to 15 for b110 on this workstation.")
    L.append("")
    L.append("```")
    L.append("python3 -m tools.pblock248.prepare <design>          # synthesise once, keep the post-synthesis checkpoint (b96_kr260_10g, b110_itch_ouch, b119_tcp_fast)")
    L.append("python3 -m tools.pblock248.run_matrix <design>        # 3 arms x 5 placement settings; resumes; build/248_pblock/STOP stops it")
    L.append("python3 -m tools.pblock248.collect                    # runs.json, summary.csv, decision.json, raw/")
    L.append("python3 -m tools.pblock248.readme                     # this file")
    L.append("python3 -m pytest -q agent/tests/test_248_pblock.py   # the recipe's lines against the real runs' Tcl (no Vivado)")
    L.append("```")
    L.append("")
    L.append("## Measured")
    L.append("")
    L.append("Fast-path delay is the largest data-path delay (ns) between two registers of the fast-path cells, from `report_timing -from -to` on the routed design; median and range over the five "
             "placement settings. WNS is at the committed clock. Fmax is `1000 / (6.2061 - WNS)`, a WNS-derived estimate and not a closed-clock measurement. Gain is the median delay of arm A minus that of the arm, over A's.")
    L.append("")
    for d, e in dec["designs"].items():
        L.append(f"### {NAMES.get(d, d)}")
        L.append("")
        L.append("| Arm | Runs ok | Median delay (ns) | Range (ns) | Median WNS (ns) | Median Fmax est. (MHz) | Median run (s) |")
        L.append("|---|---|---|---|---|---|---|")
        for a in "ABC":
            x = e[a]
            if x["ok"]:
                L.append(f"| {a} | {x['ok']} | {x['median_delay_ns']} | {x['range_delay_ns']} | {x['median_wns_ns']} | {x['median_fmax_est_mhz']} | {x['median_run_s']} |")
            else:
                L.append(f"| {a} | {x['ok']} | n/a | n/a | n/a | n/a | n/a |")
        if "B_gain_vs_A_pct" in e:
            L.append("")
            L.append(f"Arm B gain {e['B_gain_vs_A_pct']} %, spread not wider: {e['B_spread_not_wider']}, arm B helps: {e['B_helps']}. Arm C gain {e.get('C_gain_vs_A_pct', 'n/a')} %.")
        L.append("")
    L.append("## Decision")
    L.append("")
    L.append(f"Rule (fixed in `PREREG.md`): arm B helps a design when its median fast-path delay is at least 5 % below arm A's and its range is no wider; a pblock helps when arm B helps on at least two of the three designs. Result: arm B helped on {dec['designs_where_B_helps']} of {dec['designs_with_runs']}. "
             + ("The agent keeps the recipe but offers it last, citing this folder (`agent/graph/closure_search.py`, `PBLOCK_WEIGHT`)." if not dec["pblock_helps"] else "See the agent change."))
    L.append("")
    L.append("## Known gaps and limits")
    L.append("")
    L.append("- Out of context: no pins and no transceiver pull, so the region's location (SLICE columns X23 to X40 from row Y60) is arbitrary; a real design's fast path is held where its ends are. The result is about compactness, not location.")
    L.append("- b96_kr260_10g is the receive-to-transmit chain of the default build without the GT, host registers and PS (`tools/pblock248/b96_fast_wrap.sv`), not the board build. Its transmit path includes `frame_src`, the self-test traffic generator, which sits in the pblock with the rest of `tx_path` and holds the worst path in arm A: the fast-path delay metric covers every register-to-register path inside the pre-registered cell set, not only the tick-to-trade registers.")
    L.append("- The cell set of b119_tcp_fast and b110_itch_ouch is the whole block (b110: five sub-blocks), so the worst path is often a control or reset path inside it and not the latency chain alone; this follows the pre-registration and was not changed after the results.")
    L.append("- The designs close at the committed clock with slack, so the placer does less work than it would on a miss; a tighter clock is not part of this experiment.")
    L.append("- Placement variety is five `place_design -directive` settings, not random seeds. Explore placed exactly as Default in some arms (see `arms_where_explore_equals_default` in `decision.json`), so fewer than five distinct placements exist there; the registered five were kept.")
    L.append("- The Fmax estimate is derived from one WNS per run and is not a closed-clock figure. Latency in clocks is unchanged by construction (same post-synthesis netlist, no `phys_opt_design`); the check is the flip-flop count equal to arm A's for every run (`ff_equals_arm_A` in `runs.json`), not a simulation.")
    L.append("- Vivado reports a CRITICAL WARNING list per run in `errors.txt`; none is an ERROR (a test checks this).")
    L.append("")
    (OUT / "README.md").write_text("\n".join(L) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
