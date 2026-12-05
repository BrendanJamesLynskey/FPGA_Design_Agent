# 248_pblock: does a pblock on the latency-critical path help?

A pre-registered experiment (brief 248, Vivado 2026.1, part xck26-sfvc784-2LV-c, out of context at 6.2061 ns) that compares the placer's free placement (arm A) with one pblock holding the fast-path cells, sized by the closure recipe's own fit rule (arm B), and the same region at 1.5 times the area (arm C), on three committed designs with five placement settings each. 45 runs finished. By the rule fixed in `PREREG.md` before the first run, a pblock does not help: arm B met the rule on 0 of 3 designs, and the rule needs two.

## Records

| File | What it is |
|---|---|
| `PREREG.md` | the designs, arms, seeds, metrics and the decision rule, committed before any run |
| `decision.json` | the rule applied: per design and arm the medians, ranges, gains and the verdict |
| `runs.json`, `summary.csv` | one row per run (all of them, failed or not): delay, WNS, Fmax estimate, LUT and FF counts, run time, pblock roots |
| `design_inputs.json` | per design the cell patterns, the LUT count they hold, the start and end events, and the regions of arms B and C |
| `raw/<design>/<arm>_<seed>/` | per run: `run.tcl` (what Vivado executed), `plan.json`, `timing_summary.rpt`, `utilization.rpt`, `fastpath_top50.rpt.gz` (the 50 worst fast-path endpoints, gzipped), `fastpath_cells.txt`, `pblock_check.txt`, `errors.txt`, `done.txt` (seconds) |
| `raw/<design>/synth/` | the post-synthesis hierarchical utilisation, the cell counts per pattern and the clock constraint every run of that design started from |
| `dev/` | the device query that fixed the region's columns (`q.tcl` writes the site list; `slice_columns.txt` is its per-clock-region summary) |

## Reproduce

Heavy: Vivado, one place-and-route at a time (take a heavy slot first, `_handoff/take_heavy_slot.sh`; the runs are under `systemd-run --user --scope -p MemoryMax=5G`, one thread, nice 15). About 4 to 8 minutes a run for b96 and b119 and 7 to 15 for b110 on this workstation.

```
python3 -m tools.pblock248.prepare <design>          # synthesise once, keep the post-synthesis checkpoint (b96_kr260_10g, b110_itch_ouch, b119_tcp_fast)
python3 -m tools.pblock248.run_matrix <design>        # 3 arms x 5 placement settings; resumes; build/248_pblock/STOP stops it
python3 -m tools.pblock248.collect                    # runs.json, summary.csv, decision.json, raw/
python3 -m tools.pblock248.readme                     # this file
python3 -m pytest -q agent/tests/test_248_pblock.py   # the recipe's lines against the real runs' Tcl (no Vivado)
```

## Measured

Fast-path delay is the largest data-path delay (ns) between two registers of the fast-path cells, from `report_timing -from -to` on the routed design; median and range over the five placement settings. WNS is at the committed clock. Fmax is `1000 / (6.2061 - WNS)`, a WNS-derived estimate and not a closed-clock measurement. Gain is the median delay of arm A minus that of the arm, over A's.

### b96_kr260_10g (receive-to-transmit chain, no GT)

| Arm | Runs ok | Median delay (ns) | Range (ns) | Median WNS (ns) | Median Fmax est. (MHz) | Median run (s) |
|---|---|---|---|---|---|---|
| A | 5 | 5.829 | 0.351 | 0.373 | 171.4 | 290 |
| B | 5 | 5.917 | 0.077 | 0.286 | 168.9 | 306 |
| C | 5 | 5.828 | 0.298 | 0.375 | 171.5 | 284 |

Arm B gain -1.51 %, spread not wider: True, arm B helps: False. Arm C gain 0.02 %.

### b110_itch_ouch (parser to order)

| Arm | Runs ok | Median delay (ns) | Range (ns) | Median WNS (ns) | Median Fmax est. (MHz) | Median run (s) |
|---|---|---|---|---|---|---|
| A | 5 | 5.977 | 0.17 | 0.075 | 163.1 | 449 |
| B | 5 | 5.784 | 0.24 | 0.266 | 168.3 | 419 |
| C | 5 | 5.84 | 0.133 | 0.213 | 166.9 | 393 |

Arm B gain 3.23 %, spread not wider: False, arm B helps: False. Arm C gain 2.29 %.

### b119_tcp_fast (go to segment)

| Arm | Runs ok | Median delay (ns) | Range (ns) | Median WNS (ns) | Median Fmax est. (MHz) | Median run (s) |
|---|---|---|---|---|---|---|
| A | 5 | 4.332 | 0.396 | 1.707 | 222.3 | 247 |
| B | 5 | 4.167 | 0.516 | 1.911 | 232.8 | 269 |
| C | 5 | 4.352 | 0.381 | 1.687 | 221.3 | 257 |

Arm B gain 3.81 %, spread not wider: False, arm B helps: False. Arm C gain -0.46 %.

## Decision

Rule (fixed in `PREREG.md`): arm B helps a design when its median fast-path delay is at least 5 % below arm A's and its range is no wider; a pblock helps when arm B helps on at least two of the three designs. Result: arm B helped on 0 of 3. The agent keeps the recipe but offers it last, citing this folder (`agent/graph/closure_search.py`, `PBLOCK_WEIGHT`).

## Known gaps and limits

- Out of context: no pins and no transceiver pull, so the region's location (SLICE columns X23 to X40 from row Y60) is arbitrary; a real design's fast path is held where its ends are. The result is about compactness, not location.
- b96_kr260_10g is the receive-to-transmit chain of the default build without the GT, host registers and PS (`tools/pblock248/b96_fast_wrap.sv`), not the board build. Its transmit path includes `frame_src`, the self-test traffic generator, which sits in the pblock with the rest of `tx_path` and holds the worst path in arm A: the fast-path delay metric covers every register-to-register path inside the pre-registered cell set, not only the tick-to-trade registers.
- The cell set of b119_tcp_fast and b110_itch_ouch is the whole block (b110: five sub-blocks), so the worst path is often a control or reset path inside it and not the latency chain alone; this follows the pre-registration and was not changed after the results.
- The designs close at the committed clock with slack, so the placer does less work than it would on a miss; a tighter clock is not part of this experiment.
- Placement variety is five `place_design -directive` settings, not random seeds. Explore placed exactly as Default in some arms (see `arms_where_explore_equals_default` in `decision.json`), so fewer than five distinct placements exist there; the registered five were kept.
- The Fmax estimate is derived from one WNS per run and is not a closed-clock figure. Latency in clocks is unchanged by construction (same post-synthesis netlist, no `phys_opt_design`); the check is the flip-flop count equal to arm A's for every run (`ff_equals_arm_A` in `runs.json`), not a simulation.
- Vivado reports a CRITICAL WARNING list per run in `errors.txt`; none is an ERROR (a test checks this).


## Note from brief 284 (2026-12-04): four distinct placement settings, not five

Added after the fact; nothing above is edited. `Default` and `Explore` gave identical timing summaries and identical 50-worst-path reports in all nine design-and-arm groups, so each arm had four distinct settings (a hint from the reports, not a fingerprint). The pre-registered rule re-applied with the duplicate counted once still has arm B helping on 0 of 3 designs (medians over four settings: b96 -1.51 %, b110 1.28 %, b119 -2.41 %; the b119 figure above, 3.81 %, changes sign). The null stands. See [results/284_placement_fingerprint](../284_placement_fingerprint/README.md).
