# Brief 309: the four stop causes of brief 307, fixed, and the login recorded on every Claude Code call

Result: **the routing or matching step of each of 307's four stopped runs now gives a different answer at the recorded failure in three runs (p6 run 1, p5 run 3, p6 run 3) and the same, correct answer in the fourth (p4 run 2), whose stop came from the block-RAM constraint step and from a range the agent could not amend, both now handled. This is a re-evaluation of the routing and matching step on the saved failures, not a new agent run: whether the runs would then have reached the pause for the programming approval was not measured.**

## What was run

- `recheck.py` (read only; no agent run, no model call): for each stopped run of [307](../307_failed_pilots_cc/README.md), the failure text recorded in its `summary.json` (or, where the record keeps only the agent's last message, the checker's own message for the cause it names, as the row says) put through the code as it was on main (`fbc877c7c`, loaded from `git show`) and through this branch. Output: [recheck.json](recheck.json).
- `run_fifo_ooc.sh` with `xpm_fifo_ram/fifo_top.sv` and `fifo_ooc.tcl`: out-of-context synthesis of a small `xpm_fifo_async` (two clocks) with the memory in block RAM and in distributed RAM, on an UltraScale+ part (`xck26-sfvc784-2LV-c`) and a 7-series part (`xc7a100tcsg324-1`), Vivado 2026.1, with `flow/xpm_cdc.tcl` as on main ("before") and as on this branch ("after"), with and without asynchronous clock groups. The records are in [xpm_fifo_ram/records](xpm_fifo_ram/records).

## Re-check on the four stopped runs of 307

| Run | Recorded failure | Before (main `fbc877c7c`) | After (this branch) |
|---|---|---|---|
| p6 run 1 | stage 2 `STD-CLK-01`, an undeclared clock mux (the checker's own message for it, from a fixture) | `rtl`, stage 2 | `arch`, stage 1. Mixed with a second RTL-side finding (constructed): `rtl`, stage 2 as before; there the refused write of `architecture.yaml` now names `ARCH_CHANGE_REQUEST.yaml`, which sends the run to stage 1 at the end of the visit |
| p4 run 2 | stage 4 `resources_in_range`: 2922 LUT against 400 to 1300, 0 BRAM against 2 to 4 (recorded) | `rtl`, stage 2 | `rtl`, stage 2: unchanged and right (a RAM that did not map while logic is over is the RTL's). The stop came from the block-RAM attempt failing in the CDC step (item 2) and a range the agent could not amend (item 1) |
| p5 run 3 | spec port `clk25` against the KR260 board file's `clk_25` | XDC with `clk25`: FDA-CON-7; top with `clk_25`: FDA-CON-8 | neither; mapping `clk25` to `clk_25` recorded in `build/constraints_port_map.json`. The `EXC-IGNORED` finding the run also met is none of the four causes |
| p6 run 3 | stage 2 `RPT-LL-02`: a 0.0 ns requirement into an asynchronous-set pin, and a Gray-pointer path (the four recorded lines) | `rtl`, stage 2 (visits 4 to 6 spent) | `constraints`, stage 3 |


## Item 2: the CDC constraint step on a FIFO in block and distributed RAM

Real Vivado 2026.1, out-of-context synthesis of a 512 x 32 block-RAM FIFO and a 16 x 32 distributed-RAM FIFO (`xpm_fifo_async`, two clocks), on `xck26-sfvc784-2LV-c` and `xc7a100tcsg324-1`, each with `flow/xpm_cdc.tcl` as on main ("before") and as on this branch ("after"), with and without the asynchronous clock groups the flow's constraints set (with the groups, every FIFO exception shows "Totally overridden path by CG", so the no-group runs are the ones that show whether an exception exists). Records: [xpm_fifo_ram/records](xpm_fifo_ram/records) (`summary.json`, and per run the apply line, the `xpm_cdc:` log lines, the ignored-exception rows and the methodology codes).

| Memory, part | Before | After |
|---|---|---|
| block RAM (RAMB18E2), xck26 | `apply_xpm_cdc_constraints ERROR: xpm_cdc: FIFO u_fifo/gnuram_async_fifo: no RAM clock or output pins found` | OK; "0 FIFO memories, 1 block-RAM FIFO memories (no exception: no write-clock to output path)"; 0 ignored exceptions, 0 critical warnings |
| block RAM (RAMB18E1), xc7a100t | the same error | the same as the xck26 row |
| distributed RAM (RAM32M16 and others), xck26 | OK, 1 FIFO exception, applied (not ignored) | identical to before |
| distributed RAM (RAM32M and others), xc7a100t | OK, applied | identical to before |

- **The first fix was wrong and was replaced.** The first version of the change took `CLKBWRCLK` as the block RAM's write clock and wrote `set_max_delay -datapath_only -from CLKBWRCLK ... ` to the read-side registers. In real Vivado that step no longer raised an error, but the exception is reported by `report_exceptions -ignored` as **"Non-existent path"**: a block RAM has no write-clock to output timing arc (the output changes only on the read clock), so no path crosses the memory. An ignored exception is what the flow's exception gate reports (`EXC-IGNORED`, which p5 run 3 met), so it would have moved the stop, not removed it. The stub test could not show this; only the real run did.
- **What the code does now:** a block-RAM memory is recognised (it has a `CLKBWRCLK` pin and output pins) and counted, and no exception is written for it. The distributed-RAM exception is unchanged. With the groups left out, the block-RAM runs show the same five exception rows before and after and `report_methodology` shows no `TIMING-7` (only `TIMING-18`) without any FIFO-memory exception, so nothing is lost by writing none.
- **Pre-existing, not changed here:** for the distributed-RAM FIFO the flow's `set_max_delay -datapath_only` from `WCLK` raises critical warnings `Constraints 18-514` ("Path segmentation by forcing ... ") in both before and after (8 on xck26, 12 on xc7a100t), and `report_methodology` lists `TIMING-13`. Same count before and after, so this branch neither adds nor removes them; it is a follow-up.

## Records

- [recheck.json](recheck.json): the four re-check rows (recorded failure text, routing or matching before and after, notes); [recheck.py](recheck.py) produces it from 307's records and `git show fbc877c7c`.
- [xpm_fifo_ram/fifo_top.sv](xpm_fifo_ram/fifo_top.sv), [fifo_ooc.tcl](xpm_fifo_ram/fifo_ooc.tcl), [run_fifo_ooc.sh](run_fifo_ooc.sh): the fixture, its Vivado driver and the runner (one held slot, one run at a time under a 5 GiB cap; a first attempt under 2 GiB was killed, the synthesis peaks near 3.1 GB, so these runs are not the light class), [xpm_fifo_ram/collect.py](xpm_fifo_ram/collect.py) (summarises the output into `records/`).
- [xpm_fifo_ram/records/stub_before_after.txt](xpm_fifo_ram/records/stub_before_after.txt): the step's Tcl output before and after with the Vivado commands stubbed under tclsh (no Vivado), for a RAMB36E2, a RAMB36E1, a RAM32M16 and a RAM64X1D memory.

## Known gaps and limits

- Routing and matching were re-evaluated on the recorded failures; no run of the agent was made, so no claim is made that a run now reaches stage 9.
- p6 run 1: the record keeps the agent's last message but not the standards finding text; the first row uses the checker's own message for an undeclared clock mux, built from a fixture, and says so. The second finding the agent described (a clock buffer fed from a reference-clock buffer, which the checker did not accept) is written into the table as constructed, not recorded.
- The change path was tested on its parts (the request file, the routing at the end of a visit, the diff record at approval) and not in a live run of the stage machine through stage 1 and its approval step.
- Item 2 was measured out of context, on a 512 x 32 block-RAM FIFO and a 16 x 32 distributed-RAM FIFO; synthesis only, no place and route, no board; a FIFO in true dual-port block RAM or UltraRAM was not tried.
- Item 5 records where the login comes from by asking the Claude Code CLI (`claude auth status --json`, no model call) once per process; a text call's own JSON result carries no session init event. It was tested with a stubbed CLI and on the live CLI's answer for the isolated environment the calls use; no live model call was made.

## Reproduce

Run these from the repository root with the Python environment of the repository (`python3 -m pytest` needs `FDA_PROMPTS_DIR` pointing at the pinned prompts, as CI sets it).

```
python3 results/309_pilot_stop_causes/recheck.py      # re-evaluate the four stopped runs of 307 on the recorded failures; writes recheck.json
python3 -m pytest agent/tests/test_309_stop_causes.py flow/tests/test_309_xpm_fifo_ram_pins.py      # the tests written before the fixes
git show fbc877c7c:flow/xpm_cdc.tcl > /path/outside/repo/xpm_cdc_before.tcl      # main's version of the CDC step, for the before run
results/309_pilot_stop_causes/run_fifo_ooc.sh "$PWD" /path/outside/repo/out /path/outside/repo/xpm_cdc_before.tcl      # item 2 in Vivado 2026.1; takes a heavy slot first
```
