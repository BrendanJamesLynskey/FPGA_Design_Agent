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
| 361 round 2 | 2026-12-25 | one pin: 63012fb12 | 14 of 18, 77.8 % (54.8 to 91.0) | own gates 11 of 16, 68.8 % (44.4 to 85.8); with the benchmark's hidden tests, timing and a bitstream, 6 of 16, 37.5 % (18.5 to 61.4) | 25 of 34, 73.5 % (56.9 to 85.4) |

Per pilot design (k of 3), round 1: clkmeter 3, bram_rom 2, crc_engine 2, fir_dsp 3, async_fifo 2, glitchfree_mux 1.
Round 2: clkmeter 2, bram_rom 3, crc_engine 1, fir_dsp 3, async_fifo 3, glitchfree_mux 2.

## Does it succeed every time?

No. The rates above count runs. Asked for the same pilot design three times, the agent passed **all three times for 2 of 6 designs in round 1 and
3 of 6 in round 2**. It passed at least once for all 6 in both rounds. The 16 development tasks were run once each, so there is no such figure for
them.

| Round | Set | Runs | Faults | Scored | Passed (of all runs) | Designs that passed every time | Designs that passed at least once |
|---|---|---|---|---|---|---|---|
| round 1 | bench | 16 | 1 | 15 | 11 of 16 | no figure: 16 designs, one run each | no figure |
| round 1 | pilot | 18 | 2 | 16 | 13 of 18 | 2 of 6 | 6 of 6 |
| round 2 | bench | 16 | 3 | 13 | 11 of 16 | no figure: 16 designs, one run each | no figure |
| round 2 | pilot | 18 | 3 | 15 | 14 of 18 | 3 of 6 | 6 of 6 |

Faults are failed runs where the flow itself was at fault, or a tool or the machine ([failure kinds](failure_kind.md)). They stay in the pooled
rate: a user would have met them. "Scored" is the runs less the faults. A fault does not mean the run would otherwise have passed. From the run
records: [`results/394_reliability/`](../results/394_reliability/README.md).

**Round 2 against round 1.** The paired test compares round 2 with round 1 scored again by round 2's rules (25 of 34; 7 of 16 on
the stricter measure), not with the published row above. Neither measure is separable: 25 against 25 of 34, and 7 against 6 of 16
(now against then; no cause is claimed). Round 2's row comes from
[results/361_rate_round2/aggregate.py](../results/361_rate_round2/aggregate.py). Read the
[round 2 report](../reports/361_success_rate_round2_report.md).

The notes below are round 1's.

Labelled sensitivities, not part of the count: `t2_qspi_sfdp` r1 was not graded (the grader's build stopped on a module
name clash; with the duplicate removed on a copy, 5 of 5 hidden tests pass), and `t1_bcd_updown` r1 reached the pause with a
passing grader but is recorded as not successful because of the last visit's configuration-and-debug gate. Four customer
answers were discarded by the flow and replaced by the agent's default (disclosed, not shown to cause a failure). Read the
[report](../reports/333_success_rate_baseline_report.md) and the [run table](../results/333_rate_baseline/table.md).
