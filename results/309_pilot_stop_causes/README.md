# Brief 309: the four stop causes of brief 307, fixed, and the login recorded on every Claude Code call

Result: **the routing or matching step of each of 307's four stopped runs now gives a different answer at the recorded failure in three runs (p6 run 1, p5 run 3, p6 run 3) and the same, correct answer in the fourth (p4 run 2), whose stop came from the block-RAM constraint step and from a range the agent could not amend, both now handled. This is a re-evaluation of the routing and matching step on the saved failures, not a new agent run: whether the runs would then have reached the pause for the programming approval was not measured.**

## What was run

- `recheck.py` (read only; no agent run, no model call): for each stopped run of [307](../307_failed_pilots_cc/README.md), the failure text recorded in its `summary.json` (or, where the record keeps only the agent's last message, the checker's own message for the cause it names, as the row says) put through the code as it was on main (`fbc877c7c`, loaded from `git show`) and through this branch. Output: [recheck.json](recheck.json).
- `run_fifo_ooc.sh` with `xpm_fifo_ram/fifo_top.sv` and `fifo_ooc.tcl`: out-of-context synthesis of a small `xpm_fifo_async` (two clocks) with the memory in block RAM and in distributed RAM, on an UltraScale+ part (`xck26-sfvc784-2LV-c`) and a 7-series part (`xc7a100tcsg324-1`), Vivado 2026.1, with `flow/xpm_cdc.tcl` as on main ("before"), as on this branch ("after"), and with the step not applied ("none"). The records are in [xpm_fifo_ram/records](xpm_fifo_ram/records).

## Re-check on the four stopped runs of 307

| Run | Recorded failure | Before (main `fbc877c7c`) | After (this branch) |
|---|---|---|---|
| p6 run 1 | stage 2 `STD-CLK-01`, an undeclared clock mux (the checker's own message for it, from a fixture) | `rtl`, stage 2 | `arch`, stage 1. Mixed with a second RTL-side finding (constructed): `rtl`, stage 2 as before; there the refused write of `architecture.yaml` now names `ARCH_CHANGE_REQUEST.yaml`, which sends the run to stage 1 at the end of the visit |
| p4 run 2 | stage 4 `resources_in_range`: 2922 LUT against 400 to 1300, 0 BRAM against 2 to 4 (recorded) | `rtl`, stage 2 | `rtl`, stage 2: unchanged and right (a RAM that did not map while logic is over is the RTL's). The stop came from the block-RAM attempt failing in the CDC step (item 2) and a range the agent could not amend (item 1) |
| p5 run 3 | spec port `clk25` against the KR260 board file's `clk_25` | XDC with `clk25`: FDA-CON-7; top with `clk_25`: FDA-CON-8 | neither; mapping `clk25` to `clk_25` recorded in `build/constraints_port_map.json`. The `EXC-IGNORED` finding the run also met is none of the four causes |
| p6 run 3 | stage 2 `RPT-LL-02`: a 0.0 ns requirement into an asynchronous-set pin, and a Gray-pointer path (the four recorded lines) | `rtl`, stage 2 (visits 4 to 6 spent) | `constraints`, stage 3 |


## Item 2: the CDC constraint step on a FIFO in block and distributed RAM

Stubbed Tcl output, before and after ([stub_before_after.txt](xpm_fifo_ram/records/stub_before_after.txt)): on main the step raises `xpm_cdc: FIFO ...: no RAM clock or output pins found` for a RAMB36E2 and for a RAMB36E1 memory; with this branch it applies `set_max_delay -datapath_only -from CLKBWRCLK ...` and reports "1 FIFO memories"; a RAM32M16 and a RAM64X1D memory give the same output before and after. The Vivado measurement on a real FIFO (synthesis only) had not run when this was written: the heavy slots were taken (slot 1 by another lane, slot 2 needs more than 12 GiB free).

## Records

- [recheck.json](recheck.json): the four re-check rows (recorded failure text, routing or matching before and after, notes); [recheck.py](recheck.py) produces it from 307's records and `git show fbc877c7c`.
- [xpm_fifo_ram/fifo_top.sv](xpm_fifo_ram/fifo_top.sv), [fifo_ooc.tcl](xpm_fifo_ram/fifo_ooc.tcl), [run_fifo_ooc.sh](run_fifo_ooc.sh): the fixture, its Vivado driver and the runner (one held slot, two runs at once under a 2 GiB cap each).
- [xpm_fifo_ram/records/stub_before_after.txt](xpm_fifo_ram/records/stub_before_after.txt): the step's Tcl output before and after with the Vivado commands stubbed under tclsh (no Vivado), for a RAMB36E2, a RAMB36E1, a RAM32M16 and a RAM64X1D memory.

## Known gaps and limits

- Routing and matching were re-evaluated on the recorded failures; no run of the agent was made, so no claim is made that a run now reaches stage 9.
- p6 run 1: the record keeps the agent's last message but not the standards finding text; the first row uses the checker's own message for an undeclared clock mux, built from a fixture, and says so. The second finding the agent described (a clock buffer fed from a reference-clock buffer, which the checker did not accept) is written into the table as constructed, not recorded.
- The change path was tested on its parts (the request file, the routing at the end of a visit, the diff record at approval) and not in a live run of the stage machine through stage 1 and its approval step.
- Item 2 was measured out of context, on a 512 x 32 block-RAM FIFO and a 16 x 32 distributed-RAM FIFO; synthesis only, no place and route, no board.
- Item 5 records where the login comes from by asking the Claude Code CLI (`claude auth status --json`, no model call) once per process; a text call's own JSON result carries no session init event. It was tested with a stubbed CLI and on the live CLI's answer for the isolated environment the calls use; no live model call was made.

## Reproduce

Run these from the repository root with the Python environment of the repository (`python3 -m pytest` needs `FDA_PROMPTS_DIR` pointing at the pinned prompts, as CI sets it).

```
python3 results/309_pilot_stop_causes/recheck.py      # re-evaluate the four stopped runs of 307 on the recorded failures; writes recheck.json
python3 -m pytest agent/tests/test_309_stop_causes.py flow/tests/test_309_xpm_fifo_ram_pins.py      # the tests written before the fixes
git show fbc877c7c:flow/xpm_cdc.tcl > /path/outside/repo/xpm_cdc_before.tcl      # main's version of the CDC step, for the before run
results/309_pilot_stop_causes/run_fifo_ooc.sh "$PWD" /path/outside/repo/out /path/outside/repo/xpm_cdc_before.tcl      # item 2 in Vivado 2026.1; takes a heavy slot first
```
