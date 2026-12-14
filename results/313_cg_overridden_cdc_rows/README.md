# Brief 313: the flow's synchroniser and Gray-pointer exceptions are not written when clock groups already cover the clocks

Result: **with `set_clock_groups -asynchronous` between a FIFO's write and read clocks, `flow/xpm_cdc.tcl` used to write five exceptions that Vivado lists as "Totally overridden path by CG" (the first-stage false path of the reset synchronisers and the four Gray-pointer `set_max_delay -datapath_only` rows), and the exception gate failed them (`EXC-IGNORED`, `TIMING-24`). It now writes none of them there: 0 ignored exceptions and a passing gate on both parts. Without clock groups the same exceptions are written and applied, 6 rows on both parts, as before. Synthesis only (out of context), Vivado 2026.1, one 16 x 32 distributed-RAM FIFO per part.**

## Rows, writer, and cause

All five rows come from procedure `apply_xpm_cdc_constraints` in `flow/xpm_cdc.tcl`:

| Row (position in `report_exceptions -ignored`) | Written by | What it is |
|---|---|---|
| 4 | the `xpm_cdc_single` / `xpm_cdc_sync_rst` rule | `set_false_path -to <first synchroniser stage D pins>` (here `xpm_fifo_rst_inst/gen_rst_ic.rrst_wr_inst` and `wrst_rd_inst`) |
| 5, 7, 9, 11 | the `xpm_cdc_gray` rule (one per Gray instance: `rd_pntr_cdc_dc_inst`, `rd_pntr_cdc_inst`, `wr_pntr_cdc_dc_inst`, `wr_pntr_cdc_inst`) | `set_max_delay -datapath_only` at the source clock period |

The FIFO-memory row of brief 312 is the sixth rule of the same kind and was already skipped. `xpm_cdc_handshake` has the same shape of max delay; the fix covers it, but the test FIFO has none, so it is tested only with the Tcl stub.

## Fix

`xpm_async_grouped` (new, `flow/xpm_cdc.tcl`) is true only when the clock of every start point and the clock of every end cell are known and every start/end pair is covered by a `clock_group` row (brief 312's `xpm_clocks_in_groups`). In that case the false path or max delay is not written, and the `xpm_cdc:` line counts it (`N synchroniser, Gray and handshake exceptions skipped`). A pair that cannot be shown to be grouped (a start point with no clock such as a port, a clock in no group, the same clock on both sides) keeps its exception. Nothing in `flow/exceptions_check.py` changed; no row is excused; no threshold changed.

Kept deliberately: the Gray (and handshake) `set_bus_skew`. It is not an exception row (it is not in `report_exceptions`, so it cannot be "overridden"), and a clock group removes the timing relation, not the bound on skew between the bits of a bus. Whether Vivado reports a bus-skew check for it in a synthesis-only run was not measured.

A first version failed to skip row 4 in real Vivado (the stub test passed): the synchroniser cell was passed by name, and a name with `[0]` in it did not resolve to its clock pin. The destination cell is now taken from the D pin, as the Gray rule does. The first-pass "after" runs were discarded; the records here are the second pass (the "before" runs are from the first pass, same main file).

## Test written first

`flow/tests/test_313_cg_overridden_cdc_rows.py` (Tcl stub, no Vivado). On main (commit `f2f25b5aa`, test only): 2 failed, 4 passed (no false path and no Gray max delay with groups; the skip is logged). After the fix: 6 passed. The four passing ones guard what must stay: the exceptions are written without groups, with a destination clock in no group, and with a source that has no clock, and the bus skew stays.

## Real Vivado 2026.1, distributed-RAM `xpm_fifo_async` (309's `fifo_top.sv`), both parts

## Records

Records: [records](records) (per run: `apply.txt`, `xpm_cdc_lines.txt`, `exceptions_ignored_rows.txt`, the synth-stage report files, `methodology_codes.txt`, timing reports) and [records/gate_verdicts.json](records/gate_verdicts.json) (`flow/exceptions_check.py`, stage synth, via [gate_verdict.py](gate_verdict.py)).

| Part | Clock groups | Ignored rows before / after | Gate verdict before / after | Exception rows before / after | Methodology codes before / after |
|---|---|---|---|---|---|
| xck26 | set | 5 / 0 | fail (EXC-IGNORED rows 4, 5, 7, 9, 11; TIMING-24) / pass | 2 / 2 | TIMING-18 TIMING-24 / TIMING-18 |
| xc7a100t | set | 5 / 0 | fail (same rows) / pass | 2 / 2 | TIMING-18 TIMING-24 / TIMING-18 |
| xck26 | none | 0 / 0 | pass / pass | 6 / 6 | TIMING-18 / TIMING-18 |
| xc7a100t | none | 0 / 0 | pass / pass | 6 / 6 | TIMING-18 / TIMING-18 |

With groups the two remaining rows are the clock groups themselves. Without groups the 6 rows are the first-stage false path, 4 Gray max delays and the FIFO memory, as before; the `xpm_cdc:` lines are identical (`false path to 2 first stages, 4 Gray instances, ... 1 FIFO memories`) and the rows differ only in how Vivado prints the lists (the new code builds them from explicit cells). No new methodology code; no `Constraints 18-514`; no critical warning. The timing through the RAM and to the read register is unchanged (slack 5.432 ns on xck26 in the before-without-groups and the after-with-groups runs).

## 310's p5 r3 (group C): not the same row

No. The row that stopped p5 r3 (and 307's p5 r3) is `EXC-IGNORED` position 9 with From `[get_clocks -of_objects [get_ports clk_25]]`, To `[get_clocks gt_refclk]`, Setup `max_dpo=6.4`. Rows here have cells in From and To and come from `xpm_cdc.tcl`; that row names two clocks and is the clock-pair bound `flow/known_constraints.py` writes to `known_post.xdc` for a pair whose crossing macros carry their own max delay (brief 242). Its Status text is cut off in the saved record (`Totally o`), so what overrode it is not recorded; the agent said it had not grouped `gt_refclk`, so a group on that pair is not the likely cause. This change does not touch it, and it was not re-run. Same family, different writer; it needs its own brief.

## Reproduce

`results/313_cg_overridden_cdc_rows/run_ooc.sh <repo root> <out root> <main's xpm_cdc.tcl>` (`CASES=after` for the four "after" runs only; needs Vivado 2026.1 and a heavy slot), then `python3 results/312_lutram_fifo_segmentation/collect.py <out root> ../313_cg_overridden_cdc_rows/records` and `python3 results/313_cg_overridden_cdc_rows/gate_verdict.py <run folders> --write`.

## Known gaps and limits

One FIFO per part, distributed RAM, synthesis only, out of context (the groups are set by hand before the flow's rules, and AMD's scoped XPM files are not present). A placed-and-routed design with clock groups, block-RAM FIFOs with groups, the handshake rule and a mixed design (some pairs grouped, some not) were not run in Vivado; the last two are covered by the Tcl stub only.
