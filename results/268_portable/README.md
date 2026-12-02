# Brief 268: portable RTL (`--target portable`) for systems that are not FPGAs

Result first. Four designs, each requested twice with the same text, once with `--target portable` and once with `--target fpga` (the default): 8 live runs, stages 0 to 2, one run per cell. Pre-registration: [PREREG.md](PREREG.md), stamped before any run.

- **All four portable runs passed the portable check and Yosys generic synthesis, and their tests** (stage 2 passed, simulation and the V2 verification gates; the stage-2 portable gate had no open finding). They took 4, 3, 2 and 2 stage-2 visits.
- **The same scan over the four FPGA-arm runs: one of four is portable.** `sync_fifo` has its memory in the top module (`PORT-MEM`), `uart_rx` instantiates `xpm_cdc_single` and has a shift register with feedback and no reset (`PORT-PRIM`, `PORT-RST`), `async_fifo` instantiates `xpm_cdc_gray` three times and keeps its memory in the top (`PORT-PRIM`, `PORT-MEM`); the last two fail Yosys generic synthesis too (the XPM macros are unknown modules). `fir4` happens to be clean. Unconstrained FPGA output is therefore not portable by accident.
- **Cost on the FPGA (Vivado 2026.1, out of context, xc7a100tcsg324-1, 4.0 ns): small, and mixed in sign.** Portable minus fpga: `sync_fifo` -1 LUT, 0 FF; `uart_rx` +13 LUT, -1 FF; `async_fifo` -10 LUT, -13 FF; `fir4` 0 LUT, 0 FF. Block RAM and DSP are 0 in every build (the memories were small enough for LUT RAM, and the 12-bit constant multipliers of `fir4` mapped to LUTs in both arms, so this set says nothing about the DSP column). Every build met timing; WNS differs by 0.03 to 0.51 ns, always better for the portable RTL. With one run per cell the differences mix the cost of portability with the agent's own variation (for example `async_fifo`'s two arms are different structures, not the same one with and without attributes); no interval is claimed and these are observations, not a measured price.
- Plan-cost estimates per run (Claude Code plan estimate, not provider-billed) were 1.08 to 2.62 USD; the portable arm cost more in two pairs and less in two (table below). Not a result at this n.

Not in scope, and not claimed: ASIC sign-off (no scan or DFT insertion, no power intent, no library-cell clock-crossing sign-off, no physical design, no foundry PDK). The claim is portable, synthesisable RTL that open tools accept, verified in simulation.

## What was built

[docs/agent.md](../../docs/agent.md#portable-rtl-for-systems-that-are-not-fpgas-brief-268---target-portable-rtltarget-fpga-is-the-default) has the setting, the checks and the settings order; [docs/hdl_coding_standard.md](../../docs/hdl_coding_standard.md) has HDL-PORT-01 to HDL-PORT-06 (v1.18); [docs/check_suite.md](../../docs/check_suite.md) has the `portable` and `portable_synth` rows. Designer guidance is a private prompt and a knowledge-bank skill (`portable-rtl-coding`) in the knowledge repository (PR 122, not merged); the pending request golden is `b268_request_golden_after_kb_pin.json` and equals the b265 golden (the one new prompt is used only by a portable run).

## Records

`records/<run>/` holds, per run: `metrics.json` (stage-2 result, visits, plan-cost estimate, the stage-2 portable gate record), `portable_eval.json` (the portable scan and generic synthesis of the final RTL, the same for both arms), `ooc.json` (Vivado), the run's `summary.json`, `config.json`, `role_usage.jsonl`, `claude_calls.jsonl`, `spec.yaml`, `rtl_settings.yaml`, `rtl/`, `tests/`, `model.py`. No transcript and no prompt text. `table.md` and `summary.json` are generated from them by `summarise268.py`; every number above is in them. `library_scan.json` is the library scan below.

## Runs: tests, the portable check and Yosys generic synthesis

| run | design | arm | stage 2 passed | visits | plan-cost est. USD (run) | stage-2 portable gate (open findings) | portable scan of the RTL (blocking, by code) | generic synthesis | gate equivalents (illustrative) | memory bits |
|---|---|---|---|---|---|---|---|---|---|---|
| r1_fifo_fpga | sync_fifo | fpga | yes | 2 | 1.1082 | n/a | 1: PORT-MEM x1 | pass | 735.5 | 64 |
| r2_fifo_portable | sync_fifo | portable | yes | 4 | 1.8989 | 0 | 0: none | pass | 722.9 | 64 |
| r4_uart_fpga | uart_rx | fpga | yes | 3 | 1.9494 | n/a | 2: PORT-PRIM x1, PORT-RST x1 | fail (PORT-SYNTH-UNKNOWN) | 0.0 | None |
| r3_uart_portable | uart_rx | portable | yes | 3 | 1.8414 | 0 | 0: none | pass | 400.9 | 0 |
| r5_afifo_fpga | async_fifo | fpga | yes | 5 | 2.6173 | n/a | 4: PORT-MEM x1, PORT-PRIM x3 | fail (PORT-SYNTH-UNKNOWN) | 0.0 | None |
| r6_afifo_portable | async_fifo | portable | yes | 2 | 1.2941 | 0 | 0: none | pass | 849.8 | 64 |
| r8_fir4_fpga | fir4 | fpga | yes | 3 | 1.4755 | n/a | 0: none | pass | 1995.5 | 0 |
| r7_fir4_portable | fir4 | portable | yes | 2 | 1.0785 | 0 | 0: none | pass | 1997.8 | 0 |

## Cost of portability on the FPGA (Vivado 2026.1, out of context, xc7a100tcsg324-1, 4.0 ns clock; portable minus fpga)

| design | arm | LUT | FF | LUT RAM | block-RAM tiles | DSP | WNS ns |
|---|---|---|---|---|---|---|---|
| sync_fifo | fpga | 19.0 | 11.0 | 6.0 | 0.0 | 0.0 | 1.447 |
| sync_fifo | portable | 18.0 | 11.0 | 6.0 | 0.0 | 0.0 | 1.501 |
| uart_rx | fpga | 16.0 | 31.0 | 0.0 | 0.0 | 0.0 | 0.46 |
| uart_rx | portable | 29.0 | 30.0 | 0.0 | 0.0 | 0.0 | 0.515 |
| async_fifo | fpga | 31.0 | 45.0 | 6.0 | 0.0 | 0.0 | 0.829 |
| async_fifo | portable | 21.0 | 32.0 | 6.0 | 0.0 | 0.0 | 1.34 |
| fir4 | fpga | 112.0 | 190.0 | 0.0 | 0.0 | 0.0 | 0.341 |
| fir4 | portable | 112.0 | 190.0 | 0.0 | 0.0 | 0.0 | 0.367 |

| design | dLUT | dFF | dLUT RAM | dBRAM | dDSP | dWNS ns |
|---|---|---|---|---|---|---|
| sync_fifo | -1.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.054 |
| uart_rx | 13.0 | -1.0 | 0.0 | 0.0 | 0.0 | 0.055 |
| async_fifo | -10.0 | -13.0 | 0.0 | 0.0 | 0.0 | 0.511 |
| fir4 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.026 |

## Library scan

`python -m flow.portable_scan --write` over the repository (generated `ip_lib/<name>/portable.json`, never by hand; `library_scan.json`): of the 31 `ip_lib` blocks, 2 are portable (status `yes`) and 29 are not (`no`); none is `variant`. Of the 27 design folders with an `rtl/` folder, 5 are portable. The commonest reasons are an `initial` block (power-up state), synthesis attributes, memories not behind a `_mem` wrapper, and vendor primitives or XPM macros. `yes` means the text scan and the Yosys elaboration found nothing and generic synthesis passed; it is not a claim about the block's tests.

## Known gaps and limits

- One run per cell and four designs: no interval, no claim about a rate. The FPGA-cost differences include the agent's own run-to-run variation.
- Run 1 (`r1_fifo_fpga`) started at 12:51 while a full pytest run of mine was loading the machine (the load check had passed at that moment); runs 2 to 8 started with load under 6 and were not run beside my tests. The runs are simulation only, so no heavy slot was taken.
- The Vivado builds are out of context with no I/O constraints; the two clocks of `async_fifo` are declared asynchronous in both arms, so the crossing paths are not timed. The first attempt to run `ooc268.py` failed on a script error before Vivado started; nothing was built until the corrected rerun in heavy slot 2.
- Block RAM and DSP columns are 0 throughout: this set does not test the cost of leaving out `ram_style` and `use_dsp` attributes.
- The reset style `async_assert_sync_release` is covered by fixture tests, not by a live run (the interview was off, so the default `sync` applied). The interview question and the Navigator switch are covered by fixture tests, not driven by a person.
- Heuristics, stated: a state register is one on a feedback cycle through its own data inputs (a pipeline register is data); any array Yosys infers as a memory must sit in a `<name>_mem` module, however small; a register-to-register path between two internal clocks is seen, an asynchronous input taken by an unwrapped register is not; a reset's style is judged from the net's name when it comes from outside the module; VHDL is read by the text scan and the ghdl plugin elaboration, with generic synthesis of VHDL reported "not checked" when the plugin is missing; a mixed-language design is judged one language at a time. Yosys also rejects an asynchronous-reset block written `if (!rst_n || flush)` ("condition cannot be matched to any signal from the event list") and a hierarchical reference such as `u_x.sig`; `portable_synth` fails on both (fixture tests), so they surface as `PORT-SYNTH-CHECK` rather than as their own text-scan codes.
- No open-PDK area or clock estimate (Yosys `abc -liberty`, OpenSTA) was run: no liberty file is on this machine and none was downloaded. Follow-up: run it on sky130 where a liberty file is available.
- The gate-equivalent figures use fixed illustrative weights (flow/checks/portable.py), not a library; memory wrappers' cells are mapped to flip-flops and multiplexers, so they are not an SRAM macro's area.
- The `lake` (Lean) test `flow/tests/test_125_lean_tier.py::test_the_driver_feeds_the_checker_back_and_stops_when_it_builds` needs a tool this machine lacks and fails here for that reason; it is unrelated to this brief.

## Reproduce

Run the eight agent runs with the script, copy each run's safe records, judge the RTL with the portable rules, build every record in Vivado inside heavy slot 2, then regenerate the table. The knowledge checkout in `run268.sh` must contain the portable prompt (knowledge PR 122) until the pin moves.

```
# the 8 runs (simulation only; paths are this machine's: edit the header of run268.sh)
results/268_portable/run268.sh r2_fifo_portable sync_fifo portable        # <tag> <design> <portable|fpga>
python results/268_portable/collect268.py runs/<run_id>:<label>:<design>:<portable|fpga> ...
python results/268_portable/eval268.py                                      # portable scan and generic synthesis of each record's RTL
# Vivado: heavy slot 2 only, declared peak 4G (vivado_peak.py has no sample for these designs)
python results/268_portable/ooc268.py                                       # out of context, one thread, xc7a100tcsg324-1, 4.0 ns
python results/268_portable/summarise268.py                                 # table.md, summary.json
python -m flow.portable_scan --write                                        # the library scan
python -m pytest -q flow/tests/test_268_portable.py agent/tests/test_268_portable.py
```
