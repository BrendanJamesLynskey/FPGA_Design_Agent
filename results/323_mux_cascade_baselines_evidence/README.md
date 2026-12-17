# Brief 323: clock-mux cascade, baseline rule for crossings and rigour depth, `translate_off` in xvlog, the b96 junit record

Executor: Sonnet 5.5, 2026-12-17 (stamps from `date`). Report: [reports/323_mux_cascade_baselines_evidence_report.md](../../reports/323_mux_cascade_baselines_evidence_report.md). Progress: `_handoff/fpga_agent/progress/323.log`.

## 1. Three-input clock-mux cascade (Vivado 2026.1, out-of-context synthesis, xc7a35tcpg236-1)

- Design: [vivado/p323_cascade.v](vivado/p323_cascade.v): clk0 and clk1 through BUFGCTRL `u_mux0`; its output and clk2 through BUFGCTRL `u_mux1`. A register on each source clock is sampled by a register on the muxed clock (deliberately unsynchronised, so the crossings have something to show).
- Constraints: [vivado/p323_cascade.xdc](vivado/p323_cascade.xdc): three `create_clock` lines and the lines the flow wrote (`known_post_xdc` of `flow/known_constraints.py`) for an architecture declaring the two stages in `clock_muxes` (output domain `clk_m0` of stage 0 is an input of stage 1). The generator is the flow, not hand-written.
- Probe: [vivado/cascade_probe.tcl](vivado/cascade_probe.tcl); log of the run on the fixed lines: [vivado/cascade_probe.log](vivado/cascade_probe.log). Slot 1 (`heavy_slot.lock`), declared peak 4G (`vivado_peak.py` default, no samples), `MemoryMax=5G`, 49 s wall for the second run, 54 s for the first.
- **First run found a bug** the unit tests could not: Vivado 12-672 "Cannot specify -master_clock without specifying -add" on the first clock of stage 1 (so `fda_u_mux1_i0_0` was never created and the group over it matched nothing, Vivado 12-4739). [vivado/run1_before_fix_critical_warnings.txt](vivado/run1_before_fix_critical_warnings.txt). The flow now writes `-add` with every `-master_clock`. The unit test was changed to say so (commit before the fix fails).
- Second run, no critical warnings or errors:
  - `report_clocks`: five generated clocks, each with its master: `fda_u_mux0_i0` (master clk0, 10 ns), `fda_u_mux0_i1` (clk1, 8 ns), `fda_u_mux1_i0_0` (master `fda_u_mux0_i0`, 10 ns), `fda_u_mux1_i0_1` (master `fda_u_mux0_i1`, 8 ns), `fda_u_mux1_i1` (clk2, 6.4 ns).
  - `check_timing -verbose`: `checking generated_clocks (0)`: "There are 0 generated clocks that are not connected to a clock source"; `no_clock (0)`.
  - `report_clock_interaction`: every source clock to every last-stage generated clock is a row (clk0, clk1, clk2 to `fda_u_mux1_*`, status `Clean` where the pair shares a master and `No Common Clock` where it does not): the crossings through the cascade stay visible. The three last-stage clocks against each other are `Ignored` (the exclusive group), and nothing is grouped on the sources or on stage 0's generated clocks.
  - `report_cdc -details`: 6 CDC-1 (unknown circuitry, the deliberately unsynchronised data paths) and 3 CDC-13 (select register on the mux select pins) rows, with source and destination clocks named (for example `clk1` to `fda_u_mux1_i0_0`, `clk0` to `fda_u_mux0_i1`).
  - `report_exceptions -ignored`: none.
- Not measured: a cascade of more than two stages or a tree of four sources; BUFGMUX (CE-switched, not a supported primitive for a declared mux); a routed build; timing of a mux whose select changes at run time.

## 2. Baseline rule for `crossings` and the `depth` of `*.rigour.yaml`

No run. Tests: `flow/tests/test_320_waiver_trust.py` (the tests with `crossing` and `depth` in the name). Failing-test commit `e5d0501b5`.

## 3. `translate_off` in xvlog (Vivado 2026.1, `xvlog -sv`)

Files: [t_off.sv](t_off.sv), [t_ctl.sv](t_ctl.sv), [t_ok.sv](t_ok.sv), [t_pragma.sv](t_pragma.sv). A deliberate syntax error sits inside each region.

| File | Content | xvlog output |
|---|---|---|
| `t_ctl.sv` | the same syntax error, no pragma (control) | `ERROR: [VRFC 10-4982] syntax error near '('` at line 3; module ignored |
| `t_off.sv` | the error inside `// synthesis translate_off`, `// pragma translate_off`, `// synopsys translate_off` | three `ERROR: [VRFC 10-4982]`, one per region (lines 4, 7, 10); module ignored |
| `t_ok.sv` | valid `initial $display` inside `// synthesis translate_off` and `/* synthesis translate_off */` | analysed, module compiled, no warning |
| `t_pragma.sv` | `(* synthesis, translate_off *)` attribute form | analysed, no warning |

xvlog compiles the lines in a `translate_off` region (no skip, no warning, all three comment forms). The flow's standards and portability scans skipped them (and hid them from the agent only when the file came with the design). They disagreed, so the scans now follow xvlog: `drop_translate_off` returns the text unchanged. What synthesis does with the region was not measured. Verilator is not installed: left as a follow-up.

## 4. Issue #326: the b96 record

[b96_junit_comparison.txt](b96_junit_comparison.txt). The committed record already has 162 tests (re-recorded on 2026-11-26, brief 236, PR #355), the same 162 as the fresh run: nothing is missing now. Three outcomes differ between the record and the scheduled run 50014159761 (tree `7600e1a1be`): `test_pyuvm_smoke_and_a_mutant_kill` committed skip, fresh pass; `test_uvm_smoke_in_xsim` and `test_lock_prefix_96f_is_what_the_bench_and_the_reservation_accept` committed pass, fresh skip (skip messages: "board script lives outside the repo" and "Vivado 2026.1 settings64.sh not found (XSIM_SETTINGS)"). The brief says to stop and report if a test result changed: nothing re-recorded, `Fixes #326` not used.

## Records

The files in this folder are the records: [vivado/](vivado/) (design, constraints written by the flow, probe script, log of the run on the fixed lines, the critical warnings of the first run), the four xvlog files, and [b96_junit_comparison.txt](b96_junit_comparison.txt). The baseline-rule tests are in `flow/tests/test_320_waiver_trust.py`, the cascade tests in `agent/tests/test_323_mux_cascade.py`.

## Reproduce

- Constraints: build the architecture of section 1 in a temporary design and call `flow.known_constraints.known_post_xdc` (the cascade tests do the same).
- Synthesis: `vivado -mode batch -source vivado/cascade_probe.tcl -tclargs vivado/p323_cascade.v vivado/p323_cascade.xdc` (Vivado 2026.1, about 50 s, well under 2 GiB resident).
- xvlog: `xvlog -sv t_off.sv` and the other three files.
- b96: `gh run download 50014159761 -n fresh-b96-pcs-rtl -n fresh-b96-rest`, merge the two junit parts with `flow.fresh_evidence.merge_junit`, compare with `flow.fresh_evidence.junit_outcomes`.

## Known gaps and limits

- Cascade: two stages and three sources only, synthesis only (no routed build), BUFGCTRL stages only.
- `translate_off`: xvlog only; Vivado synthesis and Verilator were not measured.
- #326: the three outcome differences are not explained beyond tool availability on the runner (xsim, board lock); the skip messages in the fresh junit say "board script lives outside the repo" and "Vivado 2026.1 settings64.sh not found (XSIM_SETTINGS): the UVM bench runs in xsim, not in CI"; the pass-in-fresh of the pyuvm smoke test was not investigated (its committed skip is from the owner's local re-record).
