# Brief 312: the distributed-RAM FIFO exception no longer splits timing paths

Result: **for an `xpm_fifo_async` with its memory in distributed RAM, `flow/xpm_cdc.tcl` raised 8 `Constraints 18-514` critical warnings on `xck26` and 12 on `xc7a100t` (path segmentation); it now raises none, and the same write-clock-to-read-register paths are still constrained. The block-RAM case is unchanged. Synthesis only (out of context), Vivado 2026.1, a 16 x 32 FIFO.**

## Cause

The exception was `set_max_delay -datapath_only -from <RAM clock pins> -to <all_fanout -from <RAM output pins> -endpoints_only>`. `all_fanout -endpoints_only` also returns the RAM's own output pins that drive nothing (the write-port read-back of the single-port RAMS32 cells, and spare RAMD32 outputs): each is its own endpoint. A pin named in `-to` is forced to be a timing endpoint, which is path segmentation (`Constraints 18-514`, and `TIMING-13` "Timing paths ignored due to path segmentation" in `report_methodology`). On `xck26` the pins were `mem_reg_0_15_0_13/RAMH/O`, `.../RAMH_D1/O`, `mem_reg_0_15_14_27/RAMH/O`, `.../RAMH_D1/O`, `mem_reg_0_15_28_31/RAMC/O`, `.../RAMC_D1/O`, `.../RAMD/O`, `.../RAMD_D1/O` (all under `u_fifo/gnuram_async_fifo.xpm_fifo_base_inst/gen_sdpram.xpm_memory_base_inst/gen_wr_a.gen_word_narrow.`); the `xc7a100t` run names 12 such pins. The start pins also held the macro cell's own `WCLK` (RAM32M16 and the like), which Vivado refuses as a start point (`Constraints 18-402`, 3 on `xck26`, 7 on `xc7a100t`; a warning, not critical).

## Fix

`xpm_ram_read_endpoints` keeps only endpoints outside the RAM cells (the registers behind the memory); `xpm_ram_start_pins` drops a macro's own clock pin and keeps the leaf cells' `CLK`. Same period (the write clock's), same `-datapath_only`, no threshold changed. AMD ships no scoped constraint for the FIFO memory, so the exception is not redundant with one (309); a block-RAM FIFO still gets none, as 309 left it.

## Reproduce

`results/312_lutram_fifo_segmentation/run_fifo_ooc.sh <repo root> <out root> <main's xpm_cdc.tcl>` (the main file from `git show origin/main:flow/xpm_cdc.tcl`, taken before this change), then `python3 results/312_lutram_fifo_segmentation/collect.py <out root>`. It needs Vivado 2026.1 and a heavy slot (`_handoff/take_heavy_slot.sh`).

## What was run

`run_fifo_ooc.sh` (one held slot, one run at a time, `MemoryMax=5G`) with `fifo_ooc.tcl` and 309's `fifo_top.sv`: two parts, block and distributed RAM, `flow/xpm_cdc.tcl` as on main (before) and as on this branch (after), with and without the asynchronous clock groups; 16 runs. `collect.py` writes [records](records) (`summary.json`, and per run the apply line, the `xpm_cdc:` and critical-warning lines, the ignored-exception rows, the methodology codes and the timing reports). The test that failed on main first: `flow/tests/test_312_lutram_fifo_segmentation.py` (commit `f1369a26e`).

## Records

[records/summary.json](records/summary.json) and one folder per run under [records](records).

## Counts (distributed RAM; the block-RAM runs are identical before and after)

| Part, clock groups | 18-514 before / after | 18-402 before / after | Ignored exceptions before / after | Methodology codes before / after |
|---|---|---|---|---|
| xck26, none | 8 / 0 | 3 / 0 | 0 / 0 | TIMING-13 TIMING-18 / TIMING-18 |
| xck26, set | 8 / 0 | 3 / 0 | 5 / 6 | TIMING-13 TIMING-18 TIMING-24 / TIMING-18 TIMING-24 |
| xc7a100t, none | 12 / 0 | 7 / 0 | 0 / 0 | TIMING-18 / TIMING-18 |
| xc7a100t, set | 12 / 0 | 7 / 0 | 5 / 6 | TIMING-13 TIMING-18 TIMING-24 / TIMING-18 TIMING-24 |

With the clock groups set, the first fix left the FIFO exception as an ignored row ("Totally overridden path by CG"; 6 ignored against 5), and `flow/exceptions_check.py` fails a row the flow wrote itself (`EXC-IGNORED`). The follow-up below removes it. No new methodology code appears; `TIMING-13` goes away.

Timing through the RAM (`report_timing -through` a RAM output pin, to the read register), xck26, no groups, before and after identical: slack 5.432 ns (MET), `rdp_inst/count_value_i_reg[1]/C` to `doutb_reg_reg[...]/D`, requirement 6.206 ns, data path 0.771 ns (one `RAMD32` level). Files: `records/xck26-sfvc784-2LV-c_distributed_{before,after}_nogrp/timing_through_ram.txt`.

## Follow-up: no FIFO exception when set_clock_groups already covers the clocks

`xpm_clocks_in_groups` reads `report_exceptions` for a `clock_group` row whose From and To clock lists hold the FIFO's write clock and the clock of its read register; if there is one, no FIFO-memory exception is written (it would be overridden) and the `xpm_cdc:` line says `1 FIFO memories skipped (the write and read clocks are already asynchronous through set_clock_groups ...)`. Without clock groups the exception is written as before. Real Vivado 2026.1, the four distributed-RAM runs with clock groups, "before" being PR 441's file and "after" this one; records in [records_followup](records_followup), verdicts of `flow/exceptions_check.py` (stage synth, via `gate_verdict.py`) in [records_followup/gate_verdicts.json](records_followup/gate_verdicts.json):

| Part | Constraints 18-514 | Ignored rows before / after | FIFO-memory row failed by the gate before / after | Timing through the RAM |
|---|---|---|---|---|
| xck26 | 0 / 0 | 6 / 5 | yes / no | reported, same |
| xc7a100t | 0 / 0 | 6 / 5 | yes / no | reported, same |

The gate still fails these out-of-context runs (rows 4, 5, 7, 9, 11: the flow's synchroniser and Gray-pointer exceptions, overridden by the same artificial clock groups, and `TIMING-24` for them). Those rows are not the FIFO's, are unchanged by this work, and were present before it; the out-of-context runs set the groups before applying the flow's rules and have none of AMD's scoped XPM files. They are not changed here.

## Known gaps and limits

One FIFO of 16 x 32 per part; a deeper or wider distributed-RAM FIFO and RAM64 families were not run. Synthesis only: no placement, so a placed-and-routed distributed-RAM FIFO was not checked. A FIFO in UltraRAM is not covered.
