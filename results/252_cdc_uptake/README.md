# results/252_cdc_uptake: pulse spacing, configuration applied at a point, and the time value across a crossing (brief 252)

Brief 252 took the three gaps that the planner's reading of Edwards (2026) chapter 5 left against FPGA Force (the book is private study material; it is cited by section and restated in our words, never copied). This folder
holds the records of the three: the closest spacing of pulses across `xpm_cdc_pulse` (item aa), a configuration value that takes effect at a defined point (item bb), and a time value crossing into a fast domain, for which
the repository had no block (item cc, `ip_lib/ts_cross`). Everything here was run on the owner's workstation on 2026-11-30 (Icarus Verilog 12 and cocotb 2.0.1 for simulation; Vivado 2026.1 for the synthesis run).

Status: items aa and bb are checks (advisory where they could touch a design that passes today) with fixtures and benches; item cc is a new library block, simulated and synthesised out of context, not placed and routed, not run on a board.

## What changed, item by item

| Item | Change | Test that failed before the change | False-positive scan |
|---|---|---|---|
| aa | `flow/pulse_spacing.py` (the formula), standards rule `STD-CDC-04` (an unknown or too short spacing fails; unstated or under 3 destination periods warns), the interview question with default `unknown` (`agent/graph/interview.py`), a cocotb pulse-count monitor and an SVA template, a bench with a seeded fault | `flow/tests/test_252_pulse_spacing.py`, `agent/tests/test_252_pulse_intake.py` (no module on origin/main; the bench: pulses at 2 source clocks pass a zero-delay run and are lost under the delay model) | `false_positive_scan.json`: no committed design fails; none states a spacing, so every pulse crossing warns |
| bb | `flow/config_apply.py`, standards rule `STD-CDC-03` (advisory), the `applied` block on a crossing in architecture.yaml (`docs/cdc_config_apply.md`), the 188 design declares its commit | `flow/tests/test_252_config_apply.py`: a limit that changes mid-frame is flagged and its bench fails; the 188 design passes; the 188 design with its commit guard removed is flagged | `false_positive_scan.json`: no failure, because the rule only warns |
| cc | `ip_lib/ts_cross` (RTL on `xpm_cdc_handshake`, model, bench, datasheet, nine seeded faults), added as a bank CDC primitive, KB prompt text | `ip_lib/ts_cross/tb/test_ts_cross_rtl.py` | not a check |

On origin/main (2f49433e) the four new test files fail at collection (the modules they import do not exist). The pairs that carry the evidence are inside the tests: zero-delay against delay model (aa), the 188 RTL with and without its guard (bb), the correct block against nine faults (cc).

## Item cc, step 1: how the b96 design gets its time value (evidence)

`designs/b96_kr260_10g/rtl/tx_path.sv` lines 42 to 43: `logic [31:0] ts; always_ff @(posedge clk) ts <= rst ? 32'd0 : ts + 32'd1;`. It is one free-running 32-bit counter in TXUSRCLK2 (161.1328125 MHz), never crossed, with no
relation to PTP or any time of day; TX events are stamped by it directly, and since brief 96C the receive path is in the same clock, so RX stamps need no crossing either (header comment of the same file, lines 6 to 8). The
variant `rm_gp_itch/rtl/tx_path.sv` lines 58 to 59 is the same. A search of `designs` and `ip_lib` for `ptp`, `1588` and `timestamp` finds one library statement: `ip_lib/eth_mac_rgmii/ip.yaml` says it offers no IEEE 1588
timestamps beyond the start-of-frame pulses. So there was no library answer, and `ip_lib/ts_cross` was added.

## Measured

Every number below is in `summary.md`, which `summarise.py` writes from the other records of this folder.

- **Pulse spacing** (`pulse_sweep.json`; 120 pulses a run; four clock pairs; zero-delay run and delay-model seeds 1 to 8): rows at or above the UG974 minimum: 8; delay-model runs that lost a pulse among them: 0. Rows below it: 8; of those, 4 lost a pulse in at
  least one seed (in every seed) and 4 did not. Zero-delay runs that failed: 0 of 16. AMD's minimum is conservative in this model: a 10 ns source into a 20 ns destination lost pulses at 20 and 30 ns and not at 40 ns (minimum 50 ns), and
  20 ns into 7 ns lost none at 40 ns (minimum 60 ns).
- **ts_cross accuracy** (`ts_cross_sweep.json`): 36 runs; inside the bound: 36. Closest to its bound: 6406 ps of 6414 ps (STAGES 2, -100 ppm, update every 200 source clocks, no delay model).
- **ts_cross seeded faults** (`faults.json`): caught 9 of 9; `offset_ignores_late_resolution` is correct in a zero-delay run and outside the bound only under the delay model.
- **False-positive scan** (`false_positive_scan.json`): 23 designs read; failures: 0; STD-CDC-03 warnings: 36; STD-CDC-04 warnings: 68; designs with a warning: 20.
- **Synthesis of ts_cross** (xck26-sfvc784-2LV-c, Vivado 2026.1, out of context, synthesis only, `rig/ts_cross_ooc.tcl`; `raw/ts_cross_ooc/`; the data crossing is `xpm_cdc_handshake`, the flow's XPM constraints applied): W 64, STAGES 2: 92 LUT, 297 FF, 20 CARRY8, slack 4.510 ns to the counter; STAGES 3: 91 LUT, 297 FF, 20 CARRY8, 4.478 ns. `report_cdc`: CDC-3 Info x2 (synchronisers) and CDC-15 Warning x64 (clock enable controlled structure, the macro's data register, its Max Delay Datapath Only exception listed): **no Critical row**, so no waiver. `flow/cdc_structure.py`: handshake 64, xpm 2; none unsafe. Timing is a synthesis estimate only.
- **fault runner fix** (`ip_faults_recheck.json`): `hil/ip_faults.py` now counts only a failed test as caught; a pytest usage, collection or setup error is `error`. All nine fault tables that use it (axil_xbar, crc32_step, fir, adc_histogram, dds_awg, freq_duty_counter, frame_crc, logic_analyser, ce_sync) were re-run: no tally changed and none dropped; the per-block counts are in `ip_faults_recheck.json`.

## Records

- `pulse_sweep.json`, `pulse_sweep.py`: the pulse-spacing grid.
- `ts_cross_sweep.json`, `ts_cross_sweep.py`: the 36 accuracy runs.
- `faults.json`: the nine seeded faults of `ip_lib/ts_cross` (`hil/ip_faults.py --blocks ts_cross`).
- `ip_faults_recheck.json`: every `hil/ip_faults.py` fault table re-run with the fixed runner.
- `false_positive_scan.json`, `false_positive_scan.py`: STD-CDC-03 and STD-CDC-04 over every design with an architecture.yaml.
- `summary.md`, `summarise.py`: the numbers above, generated.
- `rig/ts_cross_ooc.tcl`, `raw/`: the synthesis script and its reports.
- `b252_request_golden_after_kb_pin.json`: the request golden for after the knowledge-bank prompt pin moved; installed unchanged as `agent/tests/fixtures/b252_kbpin_request_golden.json` by the planner re-pin to KB b255b24 (2026-11-30).

## Reproduce

`python3 results/252_cdc_uptake/pulse_sweep.py out.json`; `python3 results/252_cdc_uptake/ts_cross_sweep.py <dir>`; `python3 hil/ip_faults.py --blocks ts_cross --json faults.json`;
`python3 results/252_cdc_uptake/false_positive_scan.py out.json`; `python3 results/252_cdc_uptake/summarise.py`. Simulations need no heavy slot. The synthesis run needs a slot (declared peak 4G):
`_handoff/take_heavy_slot.sh "252: Vivado ... peak 4G"`, then Vivado `-mode batch -source results/252_cdc_uptake/rig/ts_cross_ooc.tcl -tclargs <repo> xck26-sfvc784-2LV-c <STAGES> <W> <out dir>` under `systemd-run --user --scope -p MemoryMax=5G`.

## Known gaps and limits

- A first synthesis attempt under the light-synthesis cap (2 GiB) was killed by the cap before Vivado finished loading the xck26 part; the recorded runs used a declared peak of 4G and a 5 GiB cap, one at a time. Only W 64 with STAGES 2 and 3 were run.
- The delay model is cycle-level (one extra destination clock at a first synchroniser stage, at random). It shows what a late resolution can do to a pulse or to a transit time, not how often one happens; no failure rate comes from it.
- `STD-CDC-04` fails only a stated spacing that is too short or `unknown`. No committed design states a spacing, so the 68 warnings are the pulse crossings of the committed designs, none of which is shown to be wrong. The minimum is AMD's (UG974) with no extra margin; the delay model loses pulses only well below it.
- `STD-CDC-03` is advisory and reads declarations: it sees that the RTL loads a working register from a staged value under a named qualifier, not that the qualifier is a commit or a frame boundary, nor that no other route reaches the datapath.
  The 188 design's 421-bit configuration vector is declared `immediate` with the reason the RTL shows (written word by word, not staged); that is a finding for the owner, not a pass.
- `ts_cross`: simulation against the simulation time, and synthesis out of context on one part. No place and route (so no timing of the macro's data register to the counter at speed), no board, no real PTP source. The bound is against the source counter, not UTC. The closest sweep run is 8 ps inside its bound (6406 of 6414 ps): the bound is tight, not loose.
  The first version of the block built the data handshake by hand; `report_cdc` raised 64 Critical CDC-1 rows on it, so it was rebuilt on `xpm_cdc_handshake` (planner decision) and all simulation, faults and synthesis were re-run. Nothing of the first version is in the records.
- The SVA template `flow/cdc_models/pulse_count_chk.sv` parses under xvlog 2025.2 (analysis only) and was not elaborated or simulated (Icarus has no concurrent assertions; Verilator is not installed here; an xsim run needs more free memory than was available under the sim-only rule). Its cocotb twin is what the benches use.
- The knowledge-bank prompt text (KB PR) is not in the committed request golden; it takes effect when the prompt pin moves, and that move needs its own golden (`b252_request_golden_after_kb_pin.json`; installed with the re-pin to KB b255b24).
