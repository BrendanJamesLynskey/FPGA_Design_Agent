# Traceability matrix: p4_fir_dsp_r2

Generated 2026-12-21T08:49:08Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `7f4b45fe46e7` (dirty tree); knowledge-bank pin `eaf6794`; 29 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** The filter output equals saturate16((sum of h[k]*x[n-k] + 0x4000) >>> 15) bit for bit against the Python model, with an exact sum. | - | simulation | p4_fir_dsp_bench.test_filter_impulse_step (tag): pass; p4_fir_dsp_bench.test_in_push_bits (tag): pass; p4_fir_dsp_bench.test_history_and_clear (tag): pass; p4_fir_dsp_bench.test_chunks_10000 (tag): pass; p4_fir_dsp_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-02** Samples before the first sample are 0 for the first output after CLEAR. | - | simulation | p4_fir_dsp_bench.test_reset_midstate (tag): pass; p4_fir_dsp_bench.test_filter_impulse_step (tag): pass; p4_fir_dsp_bench.test_history_and_clear (tag): pass | pass | - |
| **REQ-03** Input samples are 16-bit signed. | - | simulation | p4_fir_dsp_bench.test_filter_impulse_step (tag): pass; p4_fir_dsp_bench.test_in_push_bits (tag): pass | pass | - |
| **REQ-38** The coefficients are the 32 16-bit signed Q1.15 values of data/coeffs.hex, tap 0 first. | - | simulation | p4_fir_dsp_bench.test_filter_impulse_step (tag): pass | pass | - |
| **REQ-04** The datapath uses 16 multipliers for the 32 taps by exploiting h[k] == h[31-k]. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-05** The datapath is built on DSP48E2 slices and the build report lists the DSP slice count. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-06** The datapath accepts one input sample per clk_dp cycle. | - | simulation | p4_fir_dsp_bench.test_chunks_10000 (tag): pass; p4_fir_dsp_bench.test_status_busy (tag): pass | pass | - |
| **REQ-07** The datapath clock closes timing at 250 MHz or faster with WNS >= 0. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-39** The datapath clock is generated from the 25 MHz clock. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-08** The input FIFO holds 1024 samples. | - | simulation | p4_fir_dsp_bench.test_fifo_capacity (tag): pass | pass | - |
| **REQ-40** The output FIFO holds 1024 samples. | - | simulation | p4_fir_dsp_bench.test_fifo_capacity (tag): pass | pass | - |
| **REQ-09** RUN processes every sample in the input FIFO in order and pushes one result each to the output FIFO. | - | simulation | p4_fir_dsp_bench.test_filter_impulse_step (tag): pass; p4_fir_dsp_bench.test_history_and_clear (tag): pass; p4_fir_dsp_bench.test_chunks_10000 (tag): pass; p4_fir_dsp_bench.test_fifo_capacity (tag): pass; p4_fir_dsp_bench.test_status_busy (tag): pass; p4_fir_dsp_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-10** The filter history persists across RUN commands until CLEAR. | - | simulation | p4_fir_dsp_bench.test_history_and_clear (tag): pass; p4_fir_dsp_bench.test_chunks_10000 (tag): pass; p4_fir_dsp_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-11** 10,000 random samples sent in chunks of 1,000 without CLEAR give the same outputs as one continuous run. | - | simulation | p4_fir_dsp_bench.test_chunks_10000 (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-12** The impulse input gives outputs identical to the Python model. | - | simulation | p4_fir_dsp_bench.test_filter_impulse_step (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-41** The step input gives outputs identical to the Python model. | - | simulation | p4_fir_dsp_bench.test_filter_impulse_step (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-13** SAT_COUNT equals the number of outputs clipped to 0x7FFF or 0x8000 since CLEAR. | - | simulation | p4_fir_dsp_bench.test_chunks_10000 (tag): pass; p4_fir_dsp_bench.test_sat_count (tag): pass; p4_fir_dsp_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-14** CTRL bit 0 CLEAR empties both FIFOs, zeroes the filter history, SAT_COUNT and SAMPLES_DONE. | p4_fir_dsp_core | simulation | p4_fir_dsp_bench.test_reset_midstate (tag): pass; p4_fir_dsp_bench.test_history_and_clear (tag): pass; p4_fir_dsp_bench.test_sat_count (tag): pass; p4_fir_dsp_bench.test_ctrl_bits (tag): pass; p4_fir_dsp_bench.test_random_traffic (tag): pass | pass | C_clear_write (pending) |
| **REQ-15** CTRL bits 0 and 1 read back 0 the clock after the write (self-clearing). | - | simulation | p4_fir_dsp_bench.test_ctrl_bits (tag): pass | pass | - |
| **REQ-16** CTRL bit 1 RUN starts processing of the input FIFO. | p4_fir_dsp_core | simulation | p4_fir_dsp_bench.test_filter_impulse_step (tag): pass; p4_fir_dsp_bench.test_status_busy (tag): pass; p4_fir_dsp_bench.test_ctrl_bits (tag): pass | pass | C_run_write (pending) |
| **REQ-17** A write to IN_PUSH pushes bits 15:0 as a sample. | p4_fir_dsp_core | simulation | p4_fir_dsp_bench.test_in_push_bits (tag): pass; p4_fir_dsp_bench.test_random_traffic (tag): pass | pass | C_write_push (pending) |
| **REQ-18** A write to IN_PUSH with the input FIFO full is ignored. | - | simulation | p4_fir_dsp_bench.test_fifo_capacity (tag): pass; p4_fir_dsp_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p4_fir_dsp_bench.test_fifo_capacity (replan formal->simulation): pass | pass |  |
| **REQ-19** A read of OUT_POP returns bit 31 = 1 and bits 15:0 = the oldest output and removes it. | p4_fir_dsp_core | simulation | p4_fir_dsp_bench.test_bus_timing (tag): pass; p4_fir_dsp_bench.test_out_pop (tag): pass; p4_fir_dsp_bench.test_random_traffic (tag): pass | pass | C_read_pop (pending), C_pop_valid (pending) |
| **REQ-20** A read of OUT_POP with the output FIFO empty returns 0. | - | simulation | p4_fir_dsp_bench.test_out_pop (tag): pass; p4_fir_dsp_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p4_fir_dsp_bench.test_out_pop (replan formal->simulation): pass | pass |  |
| **REQ-42** A read of OUT_POP with the output FIFO empty returns bit 31 clear and removes nothing. | - | simulation | p4_fir_dsp_bench.test_out_pop (tag): pass; p4_fir_dsp_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p4_fir_dsp_bench.test_out_pop (replan formal->simulation): pass | pass |  |
| **REQ-21** STATUS bit 0 is BUSY. | - | simulation | p4_fir_dsp_bench.test_status_busy (tag): pass; p4_fir_dsp_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-43** STATUS bits 15:4 are the input FIFO count 0 to 1024. | - | simulation | p4_fir_dsp_bench.test_fifo_capacity (tag): pass; p4_fir_dsp_bench.test_status_busy (tag): pass; p4_fir_dsp_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-44** STATUS bits 31:20 are the output FIFO count. | - | simulation | p4_fir_dsp_bench.test_fifo_capacity (tag): pass; p4_fir_dsp_bench.test_status_busy (tag): pass; p4_fir_dsp_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-22** SAMPLES_DONE equals the number of samples processed since CLEAR. | - | simulation | p4_fir_dsp_bench.test_history_and_clear (tag): pass; p4_fir_dsp_bench.test_chunks_10000 (tag): pass; p4_fir_dsp_bench.test_sat_count (tag): pass; p4_fir_dsp_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-23** The registers 0x010 to 0x024 are CTRL, IN_PUSH, OUT_POP, STATUS, SAT_COUNT and SAMPLES_DONE at those offsets. | - | simulation | p4_fir_dsp_bench.test_register_map (tag): pass | pass | - |
| **REQ-24** data/jtag_bus.sv is instantiated unchanged. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-25** The register port is h_we, h_re, h_addr[11:0], h_wdata[31:0] and h_rdata[31:0] in the clk domain. | - | simulation | p4_fir_dsp_bench.test_reset_values (tag): pass; p4_fir_dsp_bench.test_register_map (tag): pass; p4_fir_dsp_bench.test_bus_timing (tag): pass | pass | - |
| **REQ-26** All registers are 32 bits wide on 4-byte address steps. | - | simulation | p4_fir_dsp_bench.test_register_map (tag): pass; p4_fir_dsp_bench.test_unmapped (tag): pass | pass | - |
| **REQ-27** A write takes effect 1 clock after h_we. | - | simulation | p4_fir_dsp_bench.test_bus_timing (tag): pass | pass | - |
|  |  | formal | p4_fir_dsp_bench.test_bus_timing (replan formal->simulation): pass | pass |  |
| **REQ-28** h_rdata shows the addressed register within 2 clocks after h_re. | p4_fir_dsp_core | simulation | p4_fir_dsp_bench.test_bus_timing (tag): pass | pass | A_rdata_hold (pass), A_id_read (pass) |
|  |  | formal | p4_fir_dsp_bench.test_bus_timing (replan formal->simulation): pass | pass |  |
| **REQ-45** h_rdata holds the addressed register value until the next h_re. | p4_fir_dsp_core | simulation | p4_fir_dsp_bench.test_bus_timing (tag): pass | pass | A_rdata_hold (pass) |
|  |  | formal | p4_fir_dsp_bench.test_bus_timing (replan formal->simulation): pass | pass |  |
| **REQ-29** Unmapped addresses read 0. | p4_fir_dsp_core | simulation | p4_fir_dsp_bench.test_register_map (tag): pass; p4_fir_dsp_bench.test_unmapped (tag): pass; p4_fir_dsp_bench.test_random_traffic (tag): pass | pass | A_unmapped_read0 (pass), C_unmapped_read (pending) |
| **REQ-30** Writes to unmapped addresses change no state. | p4_fir_dsp_core | simulation | p4_fir_dsp_bench.test_register_map (tag): pass; p4_fir_dsp_bench.test_unmapped (tag): pass; p4_fir_dsp_bench.test_random_traffic (tag): pass | pass | C_unmapped_write (pending) |
| **REQ-31** ID at 0x000 reads 0x20940001. | p4_fir_dsp_core | simulation | p4_fir_dsp_bench.test_reset_values (tag): pass; p4_fir_dsp_bench.test_register_map (tag): pass | pass | A_id_read (pass), C_id_read (pending) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-32** BUILD at 0x004 reads the USR_ACCESSE2 word. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-33** SCRATCH at 0x008 reads back the last 32-bit value written. | - | simulation | p4_fir_dsp_bench.test_register_map (tag): pass; p4_fir_dsp_bench.test_scratch (tag): pass; p4_fir_dsp_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-46** SCRATCH at 0x008 resets to 0. | - | simulation | p4_fir_dsp_bench.test_reset_values (tag): pass; p4_fir_dsp_bench.test_reset_midstate (tag): pass; p4_fir_dsp_bench.test_register_map (tag): pass; p4_fir_dsp_bench.test_scratch (tag): pass | pass | - |
| **REQ-34** The two user LEDs are the output port led[1:0]. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-35** The 25 MHz clock input is on pin C3. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-36** sfp_tx_disable, if driven, is 1 at all times. | - | simulation | p4_fir_dsp_bench.test_reset_values (tag): pass | pass | - |
|  |  | formal | p4_fir_dsp_bench.test_reset_values (replan formal->simulation): pass | pass |  |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-37** The design uses 0 GT transceiver channels. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-47** The top module is named p4_fir_dsp_top. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-55** The top module source file is rtl/p4_fir_dsp_top.sv. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-48** The core module is named p4_fir_dsp_core. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-56** The core module source file is rtl/p4_fir_dsp_core.sv. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-49** An IN_PUSH while BUSY is accepted if the input FIFO has room. | - | simulation | p4_fir_dsp_bench.test_status_busy (tag): pass; p4_fir_dsp_bench.test_push_while_busy (tag): pass | pass | - |
| **REQ-50** A sample pushed while BUSY before the input FIFO has been drained is processed in the same run. | - | simulation | p4_fir_dsp_bench.test_push_while_busy (tag): pass | pass | - |
| **REQ-51** A sample pushed while BUSY after the input FIFO has been drained is processed in the next run. | - | simulation | p4_fir_dsp_bench.test_push_while_busy (tag): pass | pass | - |
| **REQ-52** The first output of a run corresponds to the first input of that run. | - | simulation | p4_fir_dsp_bench.test_filter_impulse_step (tag): pass; p4_fir_dsp_bench.test_push_while_busy (tag): pass | pass | - |
| **REQ-57** Outputs appear in input order. | - | simulation | p4_fir_dsp_bench.test_filter_impulse_step (tag): pass; p4_fir_dsp_bench.test_chunks_10000 (tag): pass; p4_fir_dsp_bench.test_fifo_capacity (tag): pass; p4_fir_dsp_bench.test_out_pop (tag): pass; p4_fir_dsp_bench.test_push_while_busy (tag): pass; p4_fir_dsp_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-58** Each input sample of a run produces exactly one output. | - | simulation | p4_fir_dsp_bench.test_filter_impulse_step (tag): pass; p4_fir_dsp_bench.test_chunks_10000 (tag): pass; p4_fir_dsp_bench.test_fifo_capacity (tag): pass; p4_fir_dsp_bench.test_out_pop (tag): pass; p4_fir_dsp_bench.test_push_while_busy (tag): pass; p4_fir_dsp_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-53** The register-port core has an active-high reset input rst. | - | simulation | p4_fir_dsp_bench.test_reset_values (tag): pass; p4_fir_dsp_bench.test_reset_midstate (tag): pass | pass | - |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |
| **REQ-54** After rst both FIFOs are empty, the filter history is 0, SAT_COUNT is 0, SAMPLES_DONE is 0, STATUS is 0 and CTRL is 0. | - | simulation | p4_fir_dsp_bench.test_reset_values (tag): pass; p4_fir_dsp_bench.test_reset_midstate (tag): pass | pass | - |

Artefacts: 29 (29 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-21T08:38:51Z: text changed none; evidence changed none; stale none; added none; removed none.
