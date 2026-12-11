# Brief 312 report: the distributed-RAM FIFO exception that split timing paths

Plain headline: **a FIFO whose memory is in distributed RAM raised 8 critical warnings on `xck26` and 12 on `xc7a100t` (`Constraints 18-514`, path segmentation) from the flow's own delay exception; it now raises none, and the read paths through the RAM are timed exactly as before. Synthesis only, Vivado 2026.1, one 16 x 32 FIFO per part.**

Interview note: a critical warning that was "the same before and after" the previous change was still a defect: the exception named the RAM's own unconnected output pins as end points, which forces a path break. The fix filters the end-point list to registers; the same paths stay constrained.
How to say it: "found the pins that triggered it, wrote the failing test first, fixed the end-point list, and re-ran the real tool on both parts, with and without clock groups."

Executor: Sonnet 5.5, 2026-12-11 (stamps from `date`). Branch `b312-lutramfifo` from main `da750a399`. Results: [results/312_lutram_fifo_segmentation/README.md](../results/312_lutram_fifo_segmentation/README.md).

## Done

1. **Reproduced** on main in 4 distributed-RAM runs (both parts, with and without clock groups): 8 (`xck26`) and 12 (`xc7a100t`) `Constraints 18-514` lines, plus `TIMING-13` in `report_methodology` and 3 and 7 `Constraints 18-402` warnings. Trigger: `set_max_delay -datapath_only -to <endpoints>`, where `all_fanout -from <RAM outputs> -endpoints_only` also returns the RAM's own output pins that drive nothing; pins named on `xck26`: `RAMH/O` and `RAMH_D1/O` of `mem_reg_0_15_0_13` and `mem_reg_0_15_14_27`, `RAMC/O`, `RAMC_D1/O`, `RAMD/O`, `RAMD_D1/O` of `mem_reg_0_15_28_31`. Varying the start pins (live leaf clock pins only, the write clock itself) left the 8 unchanged, which located the cause in the end points.
2. **Failing test committed first** (`f1369a26e`): `flow/tests/test_312_lutram_fifo_segmentation.py`, a Tcl-stub test whose `all_fanout` returns a register pin and two RAM-own output pins; 2 failed and 2 passed on main.
3. **Fix** (`27ae6cfe5`, `flow/xpm_cdc.tcl`): `xpm_ram_read_endpoints` keeps only end points outside the RAM cells; `xpm_ram_start_pins` drops a macro's own `WCLK` (refused as a start point, 18-402). Same period, same `-datapath_only`, no threshold change. AMD's scoped XPM constraints do not cover the FIFO memory (309), so the exception is not redundant; block RAM still gets none.
4. **Real-Vivado check**, 16 runs: distributed RAM 8 to 0 (`xck26`) and 12 to 0 (`xc7a100t`) `Constraints 18-514`; `TIMING-13` gone; no new methodology code; 0 ignored exceptions in the no-group runs (before and after); block-RAM runs identical before and after (0 18-514, 5 ignored with groups and 0 without, as 309 left it).
5. **Timing through the RAM kept** (xck26, no groups): `report_timing -through` a RAM output pin to the read register is identical before and after: slack 5.432 ns MET, `rdp_inst/count_value_i_reg[1]/C` to `doutb_reg_reg[..]/D`, requirement 6.206 ns, 0.771 ns, one `RAMD32` level.

## Needs the owner

Nothing.

## Not done

- With the asynchronous clock groups set, the distributed-RAM exception is "Totally overridden path by CG" (6 ignored rows, 5 before): as for the Gray-pointer and synchroniser rows beside it and as 309 recorded, so only the no-group runs show it exists. Before the fix the segmentation made the exception take effect at the RAM pins; that was the distortion, so this is not a regression. Whether the flow's own gate accepts the sixth overridden row in a full build was not run here (no implementation).
- Deeper or wider distributed-RAM FIFOs, RAM64 families, placed and routed designs and UltraRAM FIFOs were not run.

## Gotchas

- `PRIMITIVE_LEVEL` is read in `xpm_ram_start_pins`; where a part lacks it the start list falls back to the unfiltered pins.
