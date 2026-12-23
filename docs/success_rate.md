# Success rate of the agent on the fixed set

One row per measured round, from [results/rate_tracker.json](../results/rate_tracker.json) (written by
[results/333_rate_baseline/aggregate.py](../results/333_rate_baseline/aggregate.py) from the run records). A run counts as a
success when it reaches the stage-9 pause (the point where it waits for approval to program a board) with every stage gate
passing, including the customer-requirements gate. These are coarse rates from small sets; the intervals are 95 % Wilson.
A later round can confirm a change only if it moves the rate by about 30 points or more on the whole set
([comparison rules](../results/333_rate_baseline/PREREG.md)); a smaller difference is "not separable".

| Round | Date | Agent code | Pilots (6 designs, 3 runs each) | Benchmark development tasks (16, once each) | Whole set |
|---|---|---|---|---|---|
| 333 round 1 (attempt 3, re-pinned) | 2026-12-23 | two pins: ad5cce61e (14 runs) and 0577d90a6 (20 runs) | 13 of 18, 72.2 % (49.1 to 87.5) | own gates 11 of 16, 68.8 % (44.4 to 85.8); with the benchmark's hidden tests, timing and a bitstream, 5 of 16, 31.2 % (14.2 to 55.6) | 24 of 34, 70.6 % (53.8 to 83.2) |

Per pilot design (k of 3): clkmeter 3, bram_rom 2, crc_engine 2, fir_dsp 3, async_fifo 2, glitchfree_mux 1.

Labelled sensitivities, not part of the count: `t2_qspi_sfdp` r1 was not graded (the grader's build stopped on a module
name clash; with the duplicate removed on a copy, 5 of 5 hidden tests pass), and `t1_bcd_updown` r1 reached the pause with a
passing grader but is recorded as not successful because of the last visit's configuration-and-debug gate. Four customer
answers were discarded by the flow and replaced by the agent's default (disclosed, not shown to cause a failure). Read the
[report](../reports/333_success_rate_baseline_report.md) and the [run table](../results/333_rate_baseline/table.md).
