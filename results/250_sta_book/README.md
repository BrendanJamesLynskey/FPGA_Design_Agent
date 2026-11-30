# 250: static-timing textbook uptake

Private study notes are not in this repository. This directory holds the evidence of the three rules and the measurement that came out of the reading.

## Rules (code: `agent/core/constraints.py`, tests: `agent/tests/test_250_sta_rules.py`)

| Rule | Fires on | Why (section of Bhasker and Chadha, 2009) |
|---|---|---|
| `FDA-CON-16` | `create_clock` on a register's `Q` pin | a clock made in fabric is a generated clock of its source; a new primary clock starts an unrelated domain (7.3) |
| `FDA-CON-17` | register-to-register `set_false_path` whose comment says the path is sampled every N clocks, or stable for N cycles | such a path is a multicycle path; a false path removes it from timing and optimisation (8.4, 10.11) |
| `FDA-CON-18` | `set_multicycle_path` from one clock to another of a different period (both periods stated in the file) with neither `-start` nor `-end` | the cycle count is taken on the default clock of the option, which differs between fast-to-slow and slow-to-fast (8.8) |

Each test failed before the code was written (3 failed on the first run) and passes after.

## False-positive scan

`false_positive_scan.py` runs the three rules over every committed `.xdc` file except the boards' master files, the held-out benchmark and run records:
`false_positive_scan.json`: 123 files read, 0 with a new finding, 0 errors. (A first version of `FDA-CON-17` fired on the five designs whose slow output
ports carry a commented false path, the house rule of brief 20; it now looks at register-to-register lines only, and the port case is a test.)

## Measurement: clock groups that name an MMCM's clocks wrongly (Vivado 2026.1, xc7a100t, out of context, synthesis only)

Fixture: `flow/tests/fixtures/clock_group_objects/` (one MMCM, outputs 100 and 150 MHz, one unsynchronised crossing). `run_all.sh` makes one Vivado run per variant;
`golden/` keeps the reports and the filtered log (`log_filtered.txt`); `flow/tests/test_250_clock_group_objects.py` reads them and checks what `flow/exceptions_check.py` says.

| Variant | What the XDC names | Vivado | Crossing (o0 to o1) | Exceptions gate |
|---|---|---|---|---|
| g0 | no group (control) | | Clean, Timed, setup window 3.33 ns | passes |
| g1 | nets that do not exist, both groups | CRITICAL WARNING 12-4739, 18-4644 | Timed | fails: EXC-XDC-MSG |
| g2 | one group resolves, one names a net that does not exist | CRITICAL WARNING 12-4739, 12-5201 | Timed | fails: EXC-XDC-MSG |
| g3 | clock names that do not exist | CRITICAL WARNING 12-4739, 18-4644 | Timed | fails: EXC-XDC-MSG |
| g4 | both MMCM output pins (`-of_objects [get_pins u_mmcm/CLKOUTn]`) | none | Ignored, Asynchronous Groups | fails: TIMING-47 (one MMCM's outputs are synchronous: do not group them) |
| g5 | the input clock only (`get_clocks clk_in`), twice | Warning 12-3521 | **Timed** | fails: EXC-IGNORED (both group rows "Non-existent path") |
| g6 | the input clock and one MMCM output | none | **Timed** | fails: EXC-IGNORED |

The case the reading raised (groups that name only a primary clock, leaving the clocks the MMCM derives from it ungrouped, so a crossing is silently timed as related) is real in Vivado
(g5, g6: no Critical Warning, the crossing stays timed), but `EXC-IGNORED` already fails it after synthesis. No new post-synthesis check was added. Not covered: detection before
synthesis (needs the RTL traced from a port through its buffer to the MMCM), and the flow's own groups (`flow/known_constraints.py`, brief 242), which name a port's primary clock or a
`create_clock -name` clock and never an MMCM output, so a domain on an MMCM output is refused or skipped, not mis-grouped.

## Records

- `false_positive_scan.json`: the scan's output (files read, findings per file, errors).
- `flow/tests/fixtures/clock_group_objects/golden/`: per variant, the Vivado reports and `log_filtered.txt` the regression test reads.
- Tests: `agent/tests/test_250_sta_rules.py` (the three rules), `flow/tests/test_250_clock_group_objects.py` (the seven variants).

## Known gaps and limits

- One part (xc7a100t), one Vivado version (2026.1), synthesis only, one run per variant for the clock-group measurement.
- `FDA-CON-17` reads comments, so a register-to-register false path with no comment, or a differently worded reason, is not flagged.
- `FDA-CON-18` fires only when both clock periods are stated in the same file.
- A clock group that names only a primary clock is caught after synthesis (`EXC-IGNORED`), not before it.
- Half-cycle (falling-to-rising) paths are not linted: a rule would fire on the passing RGMII designs.

## Reproduce

`python -m pytest agent/tests/test_250_sta_rules.py flow/tests/test_250_clock_group_objects.py`; scan: `python3 results/250_sta_book/false_positive_scan.py <out.json>`;
Vivado runs (a heavy slot, `_handoff/take_heavy_slot.sh`): `flow/tests/fixtures/clock_group_objects/run_all.sh <out dir>`.
