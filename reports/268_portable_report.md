# Brief 268 report: a portable target (IP sub-blocks for systems that are not FPGAs)

## Headline (plain)
- All 4 portable runs passed the portable check, Yosys generic synthesis and their tests (stage 2, V2 gates). The same scan over the 4 default (FPGA) runs finds 1 portable: `sync_fifo` has its memory in the top, `uart_rx` and `async_fifo` use XPM macros (and fail Yosys), `fir4` happens to be clean.
- Cost on the FPGA (Vivado 2026.1 out of context, xc7a100tcsg324-1, 4.0 ns), portable minus fpga: LUT -1, +13, -10, 0; FF 0, -1, -13, 0; block RAM and DSP 0 everywhere; WNS 0.03 to 0.51 ns better for portable. One run per cell, so this mixes portability with the agent's own variation; no interval.
- Library scan: 2 of 31 `ip_lib` blocks and 5 of 27 design folders are portable today; most fail for initial blocks, attributes, memories outside wrappers, XPM macros.

## Done
Setting `rtl.target` / `rtl.reset_style` (flow/portable_setting.py; `--target`; interview question; Navigator switch); checks `portable` and `portable_synth` (flow/checks/portable.py; HDL-PORT-01..06, FDA-HDL v1.18); stage-2 gate for portable runs (stages.portable_stage); run summary says which evidence applies; library scan (flow/portable_scan.py, ip_lib/*/portable.json, results/268_portable/library_scan.json); KB skill and private prompt (KB PR 122, not merged; pending golden equals the b265 golden); docs/agent.md, check_suite.md, hdl_coding_standard.md; results/268_portable (PREREG, README, records, table); README row; site Why drawer `ipblocks` updated with counts read from files, changes.yaml and merged_prs.json (PR 395), site rebuilt.
Two patterns the Arm lane reported (async-reset block with `|| flush`, hierarchical reference): `portable_synth` already fails on both; fixture tests added; fix text names the portable forms.

## How it was verified
- New no-model tests: flow/tests/test_268_portable.py (23), agent/tests/test_268_portable.py (12): primitive refused; initial value refused under portable and allowed under fpga; memory outside its wrapper found; crossing outside `_sync` found; state register without reset found and data register not; clock gate; Yosys finds latch, unknown module, loop; default run unchanged (request goldens pass, every hash equal; `all` run leaves the checks out for fpga).
- Targeted suites (flow check suite, standards, agent/, navigator/, site/): after fixing test-double attribute errors I introduced, the 8 failures found by the first targeted run pass again; site tests 188 passed. A full-repo pytest was not completed locally (a mutation test takes very long under load); CI is the full gate. `flow/tests/test_125_lean_tier.py` fails locally only because `lake` is missing.
- 8 live runs (Claude Code 2.1.321, Sonnet 5.5, medium) by run268.sh; records in results/268_portable/records; Vivado in heavy slot 2.

## What is illustrative
Gate-equivalent figures (illustrative weights); Vivado numbers (single run, tiny blocks, DSP/BRAM columns 0 in both arms); the cost of portability (see headline caveat).

## Known gaps
No open-PDK estimate (no liberty file on the machine; follow-up). Heuristic structural rules with stated limits (README). Reset style `async_assert_sync_release`, the interview question and the Navigator switch are covered by fixtures, not live runs. Run 1 started at 12:51 while my own pytest was loading the machine (load check had passed); runs 2 to 8 did not overlap my tests. First `ooc268.py` attempt failed on a script variable before Vivado started; slot 1 was granted several times and released at once; Vivado ran only in slot 2.

## Gotchas
take_heavy_slot.sh hands out slot 1 first; the driver released it and retried every 10 min until slot 2 (about 70 min). The leak gate caught a rule sentence copied from the prompt; reworded.

## Follow-ups for the planner
Merge KB PR 122 then re-pin (golden after pin: results/268_portable/b268_request_golden_after_kb_pin.json); a live run with `async_assert_sync_release`; a sky130 area/clock estimate where a liberty file exists; a DSP-heavy design to test the DSP column; consider `variant` status (none found).

## Course impact
none (no new measured FPGA fact for a lesson; the portable result is about checks, not device behaviour).

## Interview note
Portable RTL is checked by open tools (text scan, Yosys elaboration, generic synthesis) and simulation, not ASIC sign-off. Four portable runs passed; unconstrained FPGA output was portable in one of four.
