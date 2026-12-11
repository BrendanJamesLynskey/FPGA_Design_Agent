# Traceability matrix: p4_fir_dsp_r3

Generated 2026-12-11T18:03:09Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: computed record; flow commit `77c331e24bd9` (dirty tree); knowledge-bank pin `eaf6794`; 22 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** Output equals sat16((sum h[k]*x[n-k] + 0x4000) >>> 15) bit for bit for an impulse input. | - | simulation | test_fir32.test_impulse (tag): pass | pass | - |
|  |  | hardware | uart_tests:impulse (testplan proof): pending | pending |  |
| **REQ-02** Output equals the Python model bit for bit for a step input. | - | simulation | test_fir32.test_step (tag): pass | pass | - |
|  |  | hardware | uart_tests:step (testplan proof): pending | pending |  |
| **REQ-03** Output equals the Python model bit for bit for 10,000 random samples sent in 10 chunks of 1,000 with no CLEAR between them. | - | simulation | test_fir32.test_random_chunks_10000 (tag): pass | pass | - |
|  |  | hardware | uart_tests:random_chunks (testplan proof): pending | pending |  |
| **REQ-04** Samples before the first one are 0 after reset and after CLEAR. | - | simulation | test_fir32.test_reset_history (tag): pass; test_fir32.test_clear (tag): pass | pass | - |
| **REQ-05** The datapath uses 16 multipliers (symmetric pairing) mapped to DSP48E2 slices, reported in the build report. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): fail | fail | - |
| **REQ-06** The datapath accepts one sample per clk_dp cycle. | - | simulation | test_fir32.test_throughput (tag): pass | pass | - |
| **REQ-07** Timing closes on clk_dp at 250 MHz or faster (WNS >= 0), with the report stating the clock met. | - | analysis | post_route:setup (testplan proof): fail | fail | - |
| **REQ-08** clk_dp is generated from the 25 MHz clock on pin C3. | - | analysis | post_route:setup (testplan proof): fail | fail | - |
| **REQ-09** IN_PUSH to a full input FIFO (1,024 samples) leaves the count at 1,024. | - | simulation | test_fir32.test_full_fifo (tag): pass | pass | - |
| **REQ-10** OUT_POP of a non-empty FIFO returns bit 31 = 1 with bits 15:0 = oldest output. | fir32_core | simulation | test_fir32.test_impulse (tag): pass; test_fir32.test_random_ops (tag): pass; test_fir32.test_pop_empty_nonempty (tag): pass | pass | C_led_out (pending) |
|  |  | hardware | uart_tests:pop (testplan proof): pending | pending |  |
| **REQ-11** OUT_POP of an empty FIFO returns 0x00000000. | - | simulation | test_fir32.test_impulse (tag): pass; test_fir32.test_random_ops (tag): pass; test_fir32.test_pop_empty_nonempty (tag): pass | pass | - |
| **REQ-12** RUN processes all samples in the input FIFO in order. | - | simulation | test_fir32.test_impulse (tag): pass; test_fir32.test_step (tag): pass; test_fir32.test_random_chunks_10000 (tag): pass; test_fir32.test_random_ops (tag): pass; test_fir32.test_full_fifo (tag): pass; test_fir32.test_busy_rules (tag): pass | pass | - |
|  |  | hardware | uart_tests:impulse (testplan proof): pending | pending |  |
| **REQ-13** Filter history persists across RUN commands until CLEAR. | - | simulation | test_fir32.test_random_chunks_10000 (tag): pass; test_fir32.test_random_ops (tag): pass; test_fir32.test_history_persist (tag): pass | pass | - |
| **REQ-14** CLEAR empties both FIFOs. | - | simulation | test_fir32.test_random_ops (tag): pass; test_fir32.test_clear (tag): pass; test_fir32.test_busy_rules (tag): pass | pass | - |
| **REQ-15** CTRL bits CLEAR and RUN read back as 0 after the write. | - | simulation | test_fir32.test_ctrl_readback (tag): pass | pass | - |
| **REQ-16** SAT_COUNT equals the number of outputs that were clamped to 0x7FFF or 0x8000 since CLEAR. | - | simulation | test_fir32.test_random_chunks_10000 (tag): pass; test_fir32.test_random_ops (tag): pass; test_fir32.test_clear (tag): pass; test_fir32.test_saturation (tag): pass | pass | - |
| **REQ-17** SAMPLES_DONE equals the number of samples processed since CLEAR. | - | simulation | test_fir32.test_random_chunks_10000 (tag): pass; test_fir32.test_random_ops (tag): pass; test_fir32.test_clear (tag): pass; test_fir32.test_saturation (tag): pass | pass | - |
| **REQ-18** STATUS bit 0 is 1 while a run is active. | fir32_core | simulation | test_fir32.test_busy_and_led (tag): pass; test_fir32.test_busy_rules (tag): pass | pass | C_led_busy (pending) |
| **REQ-19** ID at 0x000 reads 0x20940001. | - | simulation | test_fir32.test_reset_and_ids (tag): pass | pass | - |
|  |  | hardware | uart_tests:id (testplan proof): pending | pending |  |
| **REQ-20** BUILD at 0x004 reads the USR_ACCESSE2 word. | - | hardware | uart_tests:build (testplan proof): pending | pending | - |
| **REQ-21** SCRATCH at 0x008 resets to 0. | - | simulation | test_fir32.test_reset_and_ids (tag): pass; test_fir32.test_scratch_and_write_timing (tag): pass | pass | - |
|  |  | hardware | uart_tests:scratch (testplan proof): pending | pending |  |
| **REQ-22** h_rdata shows the addressed register within 2 clk cycles of h_re. | fir32_core | simulation | test_fir32.test_read_latency_hold (tag): pass | pass | A_unmapped_read0 (pass), C_read (pending) |
|  |  | formal | test_fir32.test_read_latency_hold (replan formal->simulation): pass | pass |  |
| **REQ-23** A write takes effect 1 clock after h_we. | fir32_core | simulation | test_fir32.test_scratch_and_write_timing (tag): pass | pass | C_write (pending) |
| **REQ-24** Reads of unmapped addresses return 0. | fir32_core | simulation | test_fir32.test_unmapped (tag): pass | pass | A_unmapped_read0 (pass), C_unmapped_read (pending) |
|  |  | formal | test_fir32.test_unmapped (replan formal->simulation): pass | pass |  |
| **REQ-25** sfp_tx_disable is 1 at all times. | fir32_core | simulation | test_fir32.test_reset_and_ids (tag): pass; test_fir32.test_sfp_always_on (tag): pass | pass | A_sfp_on (pass), A_sfp_on_rst (pass) |
|  |  | formal | test_fir32.test_sfp_always_on (replan formal->simulation): pass | pass |  |
|  |  | hardware | uart_tests:sfp (testplan proof): pending | pending |  |
| **REQ-26** No GT transceiver channel is instantiated. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): fail | fail | - |
| **REQ-27** data/jtag_bus.sv is instantiated unchanged. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): fail | fail | - |
| **REQ-28** SCRATCH at 0x008 reads back the last value written. | - | simulation | test_fir32.test_scratch_and_write_timing (tag): pass | pass | - |
|  |  | hardware | uart_tests:scratch (testplan proof): pending | pending |  |
| **REQ-29** h_rdata holds the read value until the next h_re. | fir32_core | simulation | test_fir32.test_read_latency_hold (tag): pass | pass | A_rdata_hold (pass) |
|  |  | formal | test_fir32.test_read_latency_hold (replan formal->simulation): pass | pass |  |
| **REQ-30** Writes to unmapped addresses change no register state. | fir32_core | simulation | test_fir32.test_unmapped (tag): pass | pass | C_unmapped_write (pending) |
|  |  | formal | test_fir32.test_unmapped (replan formal->simulation): pass | pass |  |
| **REQ-31** IN_PUSH to a full input FIFO stores no sample. | - | simulation | test_fir32.test_full_fifo (tag): pass | pass | - |
| **REQ-32** OUT_POP of a non-empty FIFO removes the oldest output. | - | simulation | test_fir32.test_impulse (tag): pass; test_fir32.test_pop_empty_nonempty (tag): pass | pass | - |
|  |  | hardware | uart_tests:pop (testplan proof): pending | pending |  |
| **REQ-33** RUN leaves the input FIFO count at 0 once BUSY returns to 0. | - | simulation | test_fir32.test_impulse (tag): pass; test_fir32.test_busy_and_led (tag): pass | pass | - |
|  |  | hardware | uart_tests:run_idle (testplan proof): pending | pending |  |
| **REQ-34** CLEAR zeroes the filter history. | - | simulation | test_fir32.test_reset_history (tag): pass; test_fir32.test_clear (tag): pass | pass | - |
| **REQ-35** CLEAR zeroes SAT_COUNT. | - | simulation | test_fir32.test_clear (tag): pass; test_fir32.test_saturation (tag): pass | pass | - |
| **REQ-36** CLEAR zeroes SAMPLES_DONE. | - | simulation | test_fir32.test_clear (tag): pass; test_fir32.test_saturation (tag): pass | pass | - |
| **REQ-37** STATUS bits 15:4 give the input FIFO count. | - | simulation | test_fir32.test_full_fifo (tag): pass | pass | - |
| **REQ-38** STATUS bits 31:20 give the output FIFO count. | - | simulation | test_fir32.test_full_fifo (tag): pass | pass | - |

Artefacts: 31 (31 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | FAIL | requirements without a passing verification of their stated method: REQ-05:analysis=fail, REQ-07:analysis=fail, REQ-08:analysis=fail, REQ-26:analysis=fail, REQ-27:analysis=fail (REQ-05:analysis: post_synth:post_synth_resources_in_range gate post_synth:post_synth_resources_in_range = None \| REQ-07:analysis: post_route:setup gate post_route:setup = None \| REQ-08:analysis: post_route:setup gate post_route:setup = None \| REQ-26:analysis: post_synth:post_synth_resources_in_range gate post_synth:post_synth_resources_in_range = None \| REQ-27:analysis: post_synth:post_synth_resources_in_range gate post_synth:post_synth_resources_in_range = None). For each, add or fix a test or property that cites it (simulation: a test tagged with the id that passes on every seed; formal: a .sby job tagged with it whose tasks PASS; analysis/hardware: a testplan proof entry naming the flow gate or bring-up step) |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-11T18:03:08Z: text changed none; evidence changed none; stale none; added none; removed none.
