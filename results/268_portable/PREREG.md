# Brief 268 pre-registration: portable RTL (`--target portable`) against FPGA RTL, same request

Stamped 2026-12-02 12:48:06 GMT, before any live run. Usage 31 % used (`usage_check.sh`, Current week, all models). The code (setting, checks, gate, interview question, Navigator switch,
library scan), its no-model tests and the run, collect, measure and summarise scripts in this folder exist; no live run has been started and no Vivado run made for this brief.

## Question
When the agent is asked for the same block with `--target portable` and with `--target fpga` (the default), (1) does the portable run pass the portable check and Yosys generic
synthesis, (2) do the functional tests still pass, and (3) what does portability cost when the block is built on an FPGA?

## Designs (the request is the same text in both arms; `inputs/b268/<design>/spec.md`)
| Design | What it has | Language |
|---|---|---|
| `sync_fifo` | a memory (depth 8, first-word-fall-through, registered almost-full) | SystemVerilog |
| `uart_rx` | control logic, an asynchronous input taken by a synchroniser, no memory | SystemVerilog |
| `async_fifo` | two clock domains, a memory and a clock crossing (new in this brief) | SystemVerilog |
| `fir4` | a multiply-accumulate datapath for the DSP column (new in this brief) | SystemVerilog |

`sync_fifo` and `uart_rx` are brief 261's specifications unchanged.

## Arms and runs
8 live runs, one per cell (4 designs x 2 arms). Common arguments: `--no-shell --stop-after 2 --verif-level V2 --interview off --requirements loose --harness claude_code --cc-model claude-sonnet-5-5 --cc-effort medium --board nexys_a7_100t --review off --docs off --max-usd 12 --budget-scale 3.5`
(as brief 265), Claude Code CLI 2.1.321 pinned, prompts from the brief's own knowledge checkout (`FDA_PROMPTS_UNPINNED=1`, the pin moves when the knowledge PR merges). The arm adds `--target portable` or `--target fpga`.
The portable arm's reset style is the default (`sync`; the interview is off); the asynchronous style is covered by fixture tests, not by a live run. Order: designs in the order above, the fpga run first for `sync_fifo`
and `async_fifo`, the portable run first for `uart_rx` and `fir4`. Single run per cell: `n = 4` pairs, no repeats and no interval is claimed. A run is repeated only after an infrastructure fault
(CLI preflight fails, a tool crash, the machine rules refuse the run); the rerun takes one of the 8.

## Measures (computed by code from files in `records/`; nothing from a model)
1. **Portable check pass**: after the run, the design's RTL is scanned with `python -m flow.checks` rules HDL-PORT-01 to HDL-PORT-05 under `rtl.target: portable` (the same scan for both arms): number of blocking findings, by code. A portable-arm run also records its own stage-2 gate result.
2. **Yosys generic synthesis**: `portable_synth` status (pass, or the finding codes), cell counts, a gate-equivalent estimate (illustrative weights, flow/checks/portable.py), memory bits.
3. **Functional tests**: stage 2 passed (simulation, the Verifier's tests and the V2 gates the run reached), the number of stage-2 visits and the plan-cost estimate (Claude Code plan estimate, not provider-billed).
4. **Cost of portability on the FPGA**: each stage-2-passing RTL is built out of context with Vivado 2026.1 on xc7a100tcsg324-1 at a 4.0 ns clock (`ooc268.py`: synth_design, opt, place, route; one thread; clock on the clock port(s), the two clocks of `async_fifo` declared asynchronous): LUT, FF, LUT RAM, block-RAM tiles, DSP, WNS. Difference portable minus fpga per design.

## Comparisons and reading rules
- State nulls first. The portable arm is not expected to pass every time; a portable run that does not pass the gate by stage 2's visit limit is reported as not passed, with its findings.
- Run-to-run variation in what a non-deterministic agent writes is as large as the effect on some designs (briefs 261 and 265). With one run per cell, a difference in LUT, FF or WNS between the two RTLs mixes the cost of portability with the agent's own variation; no interval is claimed and differences are reported as observations.
- The FPGA-arm runs are scanned with the portable rules too: this says how often unconstrained FPGA-targeted output happens to be portable (the library scan, `library_scan.json`, says the same of the repository's existing blocks).
- Direction stated before the runs: the portable RTL uses the same or slightly more logic than the FPGA RTL (no attributes to steer block RAM, DSP or shift-register mapping; behavioural memories and synchronisers may map to different primitives), and any WNS change is small against the 4.0 ns clock. No size is predicted.
- Vivado runs only in heavy slot 2 (declared peak from `resources/vivado_peak.py` or an honest estimate, never a lower figure chosen to be admitted); simulation-only agent runs take no slot while the load is under 6 and more than 12 GB is free.

## Stopping rules
- No new live run is started at 45 % weekly usage or more; all work stops at 50 % (`BLOCKED:`).
- A run is stopped by the script's own timeout (4500 s); a run that hits it is reported as not passed.
- Runs are never repeated to get a better number.
