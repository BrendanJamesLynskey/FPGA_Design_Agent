# Traceability matrix: p4_fir_dsp_r3

Generated 2026-12-23T00:23:09Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `e8caec8b505f` (dirty tree); knowledge-bank pin `eaf6794`; 29 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** The filter has 32 taps with 16-bit signed samples, the 16-bit signed Q1.15 coefficients are read from data/coeffs.hex, tap 0 first. | - | simulation | fir_bench.test_impulse (tag): pass | pass | - |
| **REQ-02** The filter uses coefficient symmetry so that 16 multipliers are implemented in DSP slices. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-03** Each output equals sat16((sum h[k]*x[n-k] + 0x4000) >>> 15) with an exact sum, matching the Python model bit for bit. | - | simulation | fir_bench.test_impulse (tag): pass; fir_bench.test_step (tag): pass; fir_bench.test_saturation (tag): pass; fir_bench.test_chunked_random_history (tag): pass; fir_bench.test_busy_led_and_status_bits (tag): pass; fir_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-04** Samples before the first sample after CLEAR are 0. | - | simulation | fir_bench.test_impulse (tag): pass; fir_bench.test_step (tag): pass; fir_bench.test_chunked_random_history (tag): pass; fir_bench.test_clear_history_and_fifos (tag): pass; fir_bench.test_clear_while_busy (tag): pass | pass | - |
| **REQ-05** The datapath accepts one sample per clk_dp clock. | - | simulation | fir_bench.test_run_while_busy (tag): pass | pass | - |
| **REQ-06** The datapath closes timing at a clk_dp of 250 MHz or faster, derived from the 25 MHz clock. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-07** The input FIFO holds 1024 samples. | - | simulation | fir_bench.test_input_fifo_capacity (tag): pass | pass | - |
| **REQ-07b** The output FIFO holds 1024 samples. | - | simulation | fir_bench.test_output_fifo_full_room (tag): pass | pass | - |
| **REQ-08** CTRL.RUN processes input FIFO samples in order, pushing the results to the output FIFO. | - | simulation | fir_bench.test_ctrl_selfclear (tag): pass; fir_bench.test_impulse (tag): pass; fir_bench.test_chunked_random_history (tag): pass; fir_bench.test_input_fifo_capacity (tag): pass; fir_bench.test_output_fifo_full_room (tag): pass; fir_bench.test_run_while_busy (tag): pass; fir_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-09** The filter history persists across runs so that 10 runs of 1000 samples equal one run of 10000 samples. | - | simulation | fir_bench.test_chunked_random_history (tag): pass; fir_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-10** SAT_COUNT counts outputs that saturated since CLEAR. | - | simulation | fir_bench.test_step (tag): pass; fir_bench.test_saturation (tag): pass; fir_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-11** Registers are at the offsets 0x010 CTRL, 0x014 IN_PUSH, 0x018 OUT_POP, 0x01C STATUS, 0x020 SAT_COUNT, 0x024 SAMPLES_DONE. | - | simulation | fir_bench.test_smoke_reset_values (tag): pass; fir_bench.test_unmapped (tag): pass | pass | - |
| **REQ-12** CTRL.CLEAR (bit 0) empties both FIFOs, zeroes the filter history, SAT_COUNT, SAMPLES_DONE. | - | simulation | fir_bench.test_clear_history_and_fifos (tag): pass; fir_bench.test_clear_while_busy (tag): pass; fir_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-12b** CTRL.CLEAR reads back 0. | - | simulation | fir_bench.test_smoke_reset_values (tag): pass; fir_bench.test_ctrl_selfclear (tag): pass | pass | - |
| **REQ-13** CTRL.RUN (bit 1) reads back 0 after the write. | - | simulation | fir_bench.test_smoke_reset_values (tag): pass; fir_bench.test_ctrl_selfclear (tag): pass | pass | - |
| **REQ-14** A write to IN_PUSH pushes h_wdata[15:0] into the input FIFO. | - | simulation | fir_bench.test_input_fifo_capacity (tag): pass; fir_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-14b** A write to IN_PUSH is ignored when the input FIFO holds 1024 samples. | - | simulation | fir_bench.test_input_fifo_capacity (tag): pass; fir_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-15** A read of OUT_POP returns bit 31 = 1 with bits 15:0 = the oldest output, which the read removes. | - | simulation | fir_bench.test_impulse (tag): pass; fir_bench.test_pop_empty_and_order (tag): pass; fir_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-16** A read of OUT_POP on an empty output FIFO returns 0x00000000. | - | simulation | fir_bench.test_smoke_reset_values (tag): pass; fir_bench.test_pop_empty_and_order (tag): pass | pass | - |
| **REQ-17** STATUS bit 0 is BUSY. | - | simulation | fir_bench.test_smoke_reset_values (tag): pass; fir_bench.test_run_while_busy (tag): pass; fir_bench.test_busy_led_and_status_bits (tag): pass | pass | - |
| **REQ-17b** STATUS bits 15:4 are the input FIFO count (0 to 1024). | - | simulation | fir_bench.test_smoke_reset_values (tag): pass; fir_bench.test_input_fifo_capacity (tag): pass; fir_bench.test_busy_led_and_status_bits (tag): pass | pass | - |
| **REQ-17c** STATUS bits 31:20 are the output FIFO count. | - | simulation | fir_bench.test_smoke_reset_values (tag): pass; fir_bench.test_output_fifo_full_room (tag): pass; fir_bench.test_busy_led_and_status_bits (tag): pass | pass | - |
| **REQ-18** SAMPLES_DONE counts samples processed since CLEAR. | - | simulation | fir_bench.test_impulse (tag): pass; fir_bench.test_chunked_random_history (tag): pass; fir_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-19** The test passes for an impulse, a step, then 10000 random samples sent in chunks of 1000 without CLEAR. | - | simulation | fir_bench.test_impulse (tag): pass; fir_bench.test_step (tag): pass; fir_bench.test_chunked_random_history (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-20** jtag_bus.sv is instantiated unchanged. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-20b** jtag_bus.sv drives the register port in the clk domain. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-21** The register port has h_we, h_re, h_addr[11:0], h_wdata[31:0] as inputs plus h_rdata[31:0] as output in the clk domain. | - | simulation | fir_bench.test_smoke_reset_values (tag): pass; fir_bench.test_scratch_id (tag): pass | pass | - |
| **REQ-22** A write takes effect 1 clock after h_we. | - | simulation | fir_bench.test_write_latency (tag): pass | pass | - |
|  |  | formal | fir_bench.test_write_latency (replan formal->simulation): pass | pass |  |
| **REQ-23** h_rdata shows the addressed register within 2 clocks after h_re. | - | simulation | fir_bench.test_read_latency_hold (tag): pass | pass | - |
|  |  | formal | fir_bench.test_read_latency_hold (replan formal->simulation): pass | pass |  |
| **REQ-23b** h_rdata holds its value until the next h_re. | - | simulation | fir_bench.test_read_latency_hold (tag): pass | pass | - |
|  |  | formal | fir_bench.test_read_latency_hold (replan formal->simulation): pass | pass |  |
| **REQ-24** Unmapped addresses read 0. | - | simulation | fir_bench.test_unmapped (tag): pass; fir_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | fir_bench.test_unmapped (replan formal->simulation): pass | pass |  |
| **REQ-24b** Writes to unmapped addresses are ignored. | - | simulation | fir_bench.test_unmapped (tag): pass | pass | - |
|  |  | formal | fir_bench.test_unmapped (replan formal->simulation): pass | pass |  |
| **REQ-25** ID at 0x000 reads 0x20940001. | - | simulation | fir_bench.test_smoke_reset_values (tag): pass; fir_bench.test_scratch_id (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-26** BUILD at 0x004 reads the USR_ACCESSE2 word. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-27** SCRATCH at 0x008 is 32 bits wide, reads back the written value. | - | simulation | fir_bench.test_scratch_id (tag): pass; fir_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-27b** SCRATCH resets to 0. | - | simulation | fir_bench.test_smoke_reset_values (tag): pass; fir_bench.test_scratch_id (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-28** The two user LEDs are led[1:0]. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-29** The 25 MHz clock input is on pin C3. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-30** sfp_tx_disable is constant 1. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-30b** No GT transceiver channel is used. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-31** The top-level module is p4_fir_dsp_top in rtl/p4_fir_dsp_top.sv. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-32** Reset empties both FIFOs, zeroes the filter history, sets SAT_COUNT, SAMPLES_DONE, STATUS, CTRL to 0. | - | simulation | fir_bench.test_smoke_reset_values (tag): pass; fir_bench.test_clear_history_and_fifos (tag): pass | pass | - |
| **REQ-33** RUN processes only as many samples as the output FIFO has room for, the rest stay in the input FIFO. | - | simulation | fir_bench.test_output_fifo_full_room (tag): pass; fir_bench.test_run_while_busy (tag): pass; fir_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-34** SAMPLES_DONE counts only the samples processed, no sample is dropped or overwritten. | - | simulation | fir_bench.test_impulse (tag): pass; fir_bench.test_chunked_random_history (tag): pass; fir_bench.test_output_fifo_full_room (tag): pass; fir_bench.test_run_while_busy (tag): pass; fir_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-35** A RUN while BUSY is ignored. | - | simulation | fir_bench.test_run_while_busy (tag): pass; fir_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-35b** A CLEAR while BUSY stops the run at once, then clears everything. | - | simulation | fir_bench.test_clear_while_busy (tag): pass | pass | - |

Artefacts: 18 (18 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-23T00:22:16Z: text changed none; evidence changed none; stale none; added none; removed none.
