# Traceability matrix: p4_fir_dsp_r2

Generated 2026-12-24T19:10:27Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `cb8275e74b51` (dirty tree); knowledge-bank pin `eaf6794`; 29 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** The filter output equals saturate16((sum of h[k]*x[n-k] for k=0..31 + 0x4000) >>> 15) bit for bit, with an exact sum. | - | simulation | test_p4_fir_dsp_r2_bench.test_impulse_step_response (tag): pass; test_p4_fir_dsp_r2_bench.test_saturation_counts (tag): pass; test_p4_fir_dsp_r2_bench.test_random_stream_chunks (tag): pass; test_p4_fir_dsp_r2_bench.test_random_ops (tag): pass | pass | - |
|  |  | formal | test_p4_fir_dsp_r2_bench.test_impulse_step_response (replan formal->simulation): pass | pass |  |
| **REQ-02** Samples before the first sample are 0. | - | simulation | test_p4_fir_dsp_r2_bench.test_impulse_step_response (tag): pass | pass | - |
| **REQ-03** The coefficients are the 32 signed 16-bit values of data/coeffs.hex, tap 0 first. | - | simulation | test_p4_fir_dsp_r2_bench.test_impulse_step_response (tag): pass | pass | - |
| **REQ-04** The datapath uses 16 multipliers on symmetric tap pairs, in DSP slices. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-05** The datapath accepts one sample per clk_dp cycle. | - | simulation | test_p4_fir_dsp_r2_bench.test_throughput (tag): pass | pass | - |
| **REQ-06** The datapath closes timing at 250 MHz or faster on clk_dp, generated from the 25 MHz clock. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-07** The input FIFO holds 1024 samples. | - | simulation | test_p4_fir_dsp_r2_bench.test_fifo_full_partial_runs (tag): pass | pass | - |
| **REQ-31** IN_PUSH is ignored when the input FIFO is full. | - | simulation | test_p4_fir_dsp_r2_bench.test_fifo_full_partial_runs (tag): pass; test_p4_fir_dsp_r2_bench.test_random_ops (tag): pass | pass | - |
| **REQ-08** The output FIFO holds 1024 samples. | - | simulation | test_p4_fir_dsp_r2_bench.test_fifo_full_partial_runs (tag): pass | pass | - |
| **REQ-09** RUN processes every sample in the input FIFO in order, results go to the output FIFO. | - | simulation | test_p4_fir_dsp_r2_bench.test_impulse_step_response (tag): pass; test_p4_fir_dsp_r2_bench.test_random_stream_chunks (tag): pass; test_p4_fir_dsp_r2_bench.test_random_ops (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-10** Filter history persists across runs, so 10 chunks of 1000 samples give the same output as one run of 10000 samples. | - | simulation | test_p4_fir_dsp_r2_bench.test_random_stream_chunks (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-11** CLEAR empties both FIFOs. | - | simulation | test_p4_fir_dsp_r2_bench.test_clear_idle (tag): pass; test_p4_fir_dsp_r2_bench.test_clear_while_busy (tag): pass; test_p4_fir_dsp_r2_bench.test_reset_input (tag): pass | pass | - |
| **REQ-54** CLEAR zeroes the filter history. | - | simulation | test_p4_fir_dsp_r2_bench.test_clear_idle (tag): pass; test_p4_fir_dsp_r2_bench.test_clear_while_busy (tag): pass; test_p4_fir_dsp_r2_bench.test_reset_input (tag): pass | pass | - |
| **REQ-55** CLEAR zeroes SAT_COUNT. | - | simulation | test_p4_fir_dsp_r2_bench.test_clear_idle (tag): pass; test_p4_fir_dsp_r2_bench.test_clear_while_busy (tag): pass; test_p4_fir_dsp_r2_bench.test_reset_input (tag): pass | pass | - |
| **REQ-56** CLEAR zeroes SAMPLES_DONE. | - | simulation | test_p4_fir_dsp_r2_bench.test_clear_idle (tag): pass; test_p4_fir_dsp_r2_bench.test_clear_while_busy (tag): pass; test_p4_fir_dsp_r2_bench.test_reset_input (tag): pass | pass | - |
| **REQ-12** Both CTRL bits (CLEAR, RUN) read 0 the clock after the write. | - | simulation | test_p4_fir_dsp_r2_bench.test_ctrl_selfclear (tag): pass | pass | - |
| **REQ-13** SAT_COUNT counts outputs that saturated since CLEAR. | - | simulation | test_p4_fir_dsp_r2_bench.test_saturation_counts (tag): pass; test_p4_fir_dsp_r2_bench.test_random_stream_chunks (tag): pass; test_p4_fir_dsp_r2_bench.test_random_ops (tag): pass | pass | - |
| **REQ-14** SAMPLES_DONE counts samples processed since CLEAR. | - | simulation | test_p4_fir_dsp_r2_bench.test_saturation_counts (tag): pass; test_p4_fir_dsp_r2_bench.test_random_stream_chunks (tag): pass; test_p4_fir_dsp_r2_bench.test_fifo_full_partial_runs (tag): pass; test_p4_fir_dsp_r2_bench.test_random_ops (tag): pass | pass | - |
| **REQ-15** OUT_POP returns bit 31 = 1 with bits 15:0 = the oldest output, or 0 when the output FIFO is empty. | - | simulation | test_p4_fir_dsp_r2_bench.test_random_stream_chunks (tag): pass; test_p4_fir_dsp_r2_bench.test_status_fields (tag): pass; test_p4_fir_dsp_r2_bench.test_random_ops (tag): pass | pass | - |
| **REQ-57** A read of OUT_POP removes the oldest output from the output FIFO. | - | simulation | test_p4_fir_dsp_r2_bench.test_random_stream_chunks (tag): pass; test_p4_fir_dsp_r2_bench.test_status_fields (tag): pass; test_p4_fir_dsp_r2_bench.test_random_ops (tag): pass | pass | - |
| **REQ-16** STATUS bit 0 is BUSY. | - | simulation | test_p4_fir_dsp_r2_bench.test_status_fields (tag): pass | pass | - |
| **REQ-32** STATUS bits 15:4 are the input FIFO count (0 to 1024). | - | simulation | test_p4_fir_dsp_r2_bench.test_fifo_full_partial_runs (tag): pass; test_p4_fir_dsp_r2_bench.test_status_fields (tag): pass | pass | - |
| **REQ-33** STATUS bits 31:20 are the output FIFO count (0 to 1024). | - | simulation | test_p4_fir_dsp_r2_bench.test_fifo_full_partial_runs (tag): pass; test_p4_fir_dsp_r2_bench.test_status_fields (tag): pass | pass | - |
| **REQ-17** The design impulse, step, 10000-random-sample tests match the Python model bit for bit. | - | simulation | test_p4_fir_dsp_r2_bench.test_impulse_step_response (tag): pass; test_p4_fir_dsp_r2_bench.test_random_stream_chunks (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-18** The build report lists the DSP slices used. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-58** The build report lists the clk_dp frequency met. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-19** data/jtag_bus.sv is instantiated unchanged. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-34** The jtag_bus register port runs on clk_25. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-20** All registers are 32 bits at 4-byte address steps. | - | simulation | test_p4_fir_dsp_r2_bench.test_reset_values_and_ids (tag): pass; test_p4_fir_dsp_r2_bench.test_scratch_rw (tag): pass; test_p4_fir_dsp_r2_bench.test_unmapped_and_ro (tag): pass | pass | - |
| **REQ-21** A write takes effect 1 clock after h_we. | - | simulation | test_p4_fir_dsp_r2_bench.test_scratch_rw (tag): pass | pass | - |
|  |  | formal | test_p4_fir_dsp_r2_bench.test_scratch_rw (replan formal->simulation): pass | pass |  |
| **REQ-22** h_rdata shows the addressed register within 2 clocks after h_re. | - | simulation | test_p4_fir_dsp_r2_bench.test_rdata_hold_latency (tag): pass | pass | - |
|  |  | formal | test_p4_fir_dsp_r2_bench.test_rdata_hold_latency (replan formal->simulation): pass | pass |  |
| **REQ-35** h_rdata holds the value read until the next h_re. | - | simulation | test_p4_fir_dsp_r2_bench.test_rdata_hold_latency (tag): pass | pass | - |
|  |  | formal | test_p4_fir_dsp_r2_bench.test_rdata_hold_latency (replan formal->simulation): pass | pass |  |
| **REQ-23** Unmapped addresses read 0. | - | simulation | test_p4_fir_dsp_r2_bench.test_unmapped_and_ro (tag): pass; test_p4_fir_dsp_r2_bench.test_random_ops (tag): pass | pass | - |
|  |  | formal | test_p4_fir_dsp_r2_bench.test_unmapped_and_ro (replan formal->simulation): pass | pass |  |
| **REQ-36** Writes to unmapped addresses are ignored. | - | simulation | test_p4_fir_dsp_r2_bench.test_unmapped_and_ro (tag): pass | pass | - |
|  |  | formal | test_p4_fir_dsp_r2_bench.test_unmapped_and_ro (replan formal->simulation): pass | pass |  |
| **REQ-24** ID at 0x000 reads 0x20940001. | - | simulation | test_p4_fir_dsp_r2_bench.test_reset_values_and_ids (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-25** BUILD at 0x004 reads the USR_ACCESS word of the bitstream. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-26** SCRATCH at 0x008 reads back the 32 bits written. | - | simulation | test_p4_fir_dsp_r2_bench.test_scratch_rw (tag): pass; test_p4_fir_dsp_r2_bench.test_random_ops (tag): pass | pass | - |
|  |  | formal | test_p4_fir_dsp_r2_bench.test_scratch_rw (replan formal->simulation): pass | pass |  |
| **REQ-37** SCRATCH resets to 0. | - | simulation | test_p4_fir_dsp_r2_bench.test_reset_values_and_ids (tag): pass; test_p4_fir_dsp_r2_bench.test_scratch_rw (tag): pass; test_p4_fir_dsp_r2_bench.test_reset_input (tag): pass | pass | - |
|  |  | formal | test_p4_fir_dsp_r2_bench.test_reset_values_and_ids (replan formal->simulation): pass | pass |  |
| **REQ-27** The two user LEDs are the ports led[1:0]. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-28** The 25 MHz clock input is on pin C3. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-29** sfp_tx_disable is driven to 1 at all times. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-38** No GT transceiver channel is used. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-30** The registers CTRL, IN_PUSH, OUT_POP, STATUS, SAT_COUNT, SAMPLES_DONE are at offsets 0x010, 0x014, 0x018, 0x01C, 0x020, 0x024. | - | simulation | test_p4_fir_dsp_r2_bench.test_reset_values_and_ids (tag): pass; test_p4_fir_dsp_r2_bench.test_status_fields (tag): pass | pass | - |
| **REQ-39** RUN written while BUSY is 1 is ignored. | - | simulation | test_p4_fir_dsp_r2_bench.test_run_empty_and_busy_ignored (tag): pass; test_p4_fir_dsp_r2_bench.test_random_ops (tag): pass | pass | - |
|  |  | formal | test_p4_fir_dsp_r2_bench.test_run_empty_and_busy_ignored (replan formal->simulation): pass | pass |  |
| **REQ-40** RUN with an empty input FIFO leaves the filter state and both FIFOs unchanged. | - | simulation | test_p4_fir_dsp_r2_bench.test_run_empty_and_busy_ignored (tag): pass | pass | - |
|  |  | formal | test_p4_fir_dsp_r2_bench.test_run_empty_and_busy_ignored (replan formal->simulation): pass | pass |  |
| **REQ-59** BUSY stays 0 after a RUN with an empty input FIFO. | - | simulation | test_p4_fir_dsp_r2_bench.test_run_empty_and_busy_ignored (tag): pass | pass | - |
|  |  | formal | test_p4_fir_dsp_r2_bench.test_run_empty_and_busy_ignored (replan formal->simulation): pass | pass |  |
| **REQ-41** A run processes at most as many samples as there is free room in the output FIFO. | - | simulation | test_p4_fir_dsp_r2_bench.test_fifo_full_partial_runs (tag): pass; test_p4_fir_dsp_r2_bench.test_random_ops (tag): pass | pass | - |
|  |  | formal | test_p4_fir_dsp_r2_bench.test_fifo_full_partial_runs (replan formal->simulation): pass | pass |  |
| **REQ-42** Samples not processed for lack of output room stay in the input FIFO. | - | simulation | test_p4_fir_dsp_r2_bench.test_fifo_full_partial_runs (tag): pass | pass | - |
| **REQ-43** SAMPLES_DONE counts only the samples processed. | - | simulation | test_p4_fir_dsp_r2_bench.test_fifo_full_partial_runs (tag): pass | pass | - |
| **REQ-44** No sample is dropped or overwritten in either FIFO. | - | simulation | test_p4_fir_dsp_r2_bench.test_fifo_full_partial_runs (tag): pass; test_p4_fir_dsp_r2_bench.test_random_ops (tag): pass | pass | - |
|  |  | formal | test_p4_fir_dsp_r2_bench.test_fifo_full_partial_runs (replan formal->simulation): pass | pass |  |
| **REQ-45** IN_PUSH while BUSY is accepted if the input FIFO has room. | - | simulation | test_p4_fir_dsp_r2_bench.test_push_while_busy (tag): pass | pass | - |
| **REQ-46** IN_PUSH while BUSY is not accepted if the input FIFO is full. | - | simulation | test_p4_fir_dsp_r2_bench.test_push_while_busy (tag): pass | pass | - |
| **REQ-47** A sample pushed while BUSY before the input FIFO is drained is processed in the same run. | - | simulation | test_p4_fir_dsp_r2_bench.test_push_while_busy (tag): pass | pass | - |
| **REQ-48** A sample pushed while BUSY after the input FIFO is drained is processed in the next run. | - | simulation | test_p4_fir_dsp_r2_bench.test_push_while_busy (tag): pass | pass | - |
| **REQ-49** CLEAR while BUSY stops the run at once. | - | simulation | test_p4_fir_dsp_r2_bench.test_clear_while_busy (tag): pass | pass | - |
|  |  | formal | test_p4_fir_dsp_r2_bench.test_clear_while_busy (replan formal->simulation): pass | pass |  |
| **REQ-60** CLEAR while BUSY clears the FIFOs, the filter history, SAT_COUNT and SAMPLES_DONE. | - | simulation | test_p4_fir_dsp_r2_bench.test_clear_while_busy (tag): pass; test_p4_fir_dsp_r2_bench.test_random_ops (tag): pass | pass | - |
|  |  | formal | test_p4_fir_dsp_r2_bench.test_clear_while_busy (replan formal->simulation): pass | pass |  |
| **REQ-50** CLEAR wins over a RUN written in the same clock. | - | simulation | test_p4_fir_dsp_r2_bench.test_clear_wins_over_run (tag): pass; test_p4_fir_dsp_r2_bench.test_random_ops (tag): pass | pass | - |
|  |  | formal | test_p4_fir_dsp_r2_bench.test_clear_wins_over_run (replan formal->simulation): pass | pass |  |
| **REQ-51** The design has an active-high rst input. | - | simulation | test_p4_fir_dsp_r2_bench.test_reset_values_and_ids (tag): pass; test_p4_fir_dsp_r2_bench.test_reset_input (tag): pass | pass | - |
|  |  | analysis | post_route:setup (testplan proof): pass | pass |  |
| **REQ-52** The reset model is reset, not reprogram. | - | analysis | post_route:setup (testplan proof): pass | pass | - |

Artefacts: 18 (18 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-24T19:09:29Z: text changed none; evidence changed none; stale none; added none; removed none.
