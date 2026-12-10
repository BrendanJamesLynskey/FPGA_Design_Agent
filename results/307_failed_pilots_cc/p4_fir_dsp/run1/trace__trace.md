# Traceability matrix: p4_fir_dsp_r1

Generated 2026-12-10T01:02:41Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `fa6ac00d66a8` (dirty tree); knowledge-bank pin `eaf6794`; 28 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** Output equals saturate16((sum h[k]*x[n-k] + 0x4000) >>> 15) bit for bit with exact sum | - | simulation | fir32_bench.test_impulse_response (tag): pass; fir32_bench.test_step_response (tag): pass; fir32_bench.test_zero_history_first_sample (tag): pass; fir32_bench.test_history_persists_until_clear (tag): pass; fir32_bench.test_saturation_counts (tag): pass; fir32_bench.test_random_chunks_10k (tag): pass; fir32_bench.test_random_ops (tag): pass | pass | - |
| **REQ-02** Samples before the first one are 0 | - | simulation | fir32_bench.test_impulse_response (tag): pass; fir32_bench.test_zero_history_first_sample (tag): pass | pass | - |
| **REQ-03** Impulse input gives the coefficients of data/coeffs.hex scaled by the formula | - | simulation | fir32_bench.test_impulse_response (tag): pass | pass | - |
| **REQ-04** Step input matches the Python model | - | simulation | fir32_bench.test_step_response (tag): pass | pass | - |
| **REQ-05** 10,000 random samples sent in 10 chunks of 1,000 without CLEAR match the model bit for bit | - | simulation | fir32_bench.test_random_chunks_10k (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-06** Filter history persists across RUNs until CLEAR | - | simulation | fir32_bench.test_history_persists_until_clear (tag): pass; fir32_bench.test_clear (tag): pass; fir32_bench.test_random_chunks_10k (tag): pass; fir32_bench.test_random_ops (tag): pass | pass | - |
| **REQ-07** The datapath uses at most 16 multiplier DSP slices | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-08** The datapath accepts one sample per clk_dsp cycle | - | simulation | fir32_bench.test_throughput_one_sample_per_dsp_clock (tag): pass | pass | - |
| **REQ-09** The datapath clock meets timing at 250 MHz or faster with WNS >= 0 | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-10** The build report shows the DSP slice count and the achieved datapath clock | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-11** The input FIFO holds 1,024 samples and a push when full is ignored | - | simulation | fir32_bench.test_input_fifo_full (tag): pass; fir32_bench.test_output_overflow (tag): pass; fir32_bench.test_random_ops (tag): pass | pass | - |
|  |  | formal | fir32_bench.test_input_fifo_full (replan formal->simulation): pass | pass |  |
| **REQ-12** The output FIFO holds 1,024 samples and OUT_POP returns the oldest result | - | simulation | fir32_bench.test_input_fifo_full (tag): pass; fir32_bench.test_output_fifo_and_pop (tag): pass; fir32_bench.test_output_overflow (tag): pass; fir32_bench.test_random_chunks_10k (tag): pass; fir32_bench.test_random_ops (tag): pass | pass | - |
| **REQ-13** OUT_POP read returns bit 31 = 1 and the sample in bits 15:0 and removes it | - | simulation | fir32_bench.test_input_fifo_full (tag): pass; fir32_bench.test_output_fifo_and_pop (tag): pass; fir32_bench.test_random_ops (tag): pass | pass | - |
| **REQ-14** OUT_POP read on an empty output FIFO returns 0x00000000 | - | simulation | fir32_bench.test_output_fifo_and_pop (tag): pass; fir32_bench.test_random_ops (tag): pass | pass | - |
| **REQ-15** CLEAR empties both FIFOs, zeroes history and zeroes SAT_COUNT and SAMPLES_DONE | - | simulation | fir32_bench.test_history_persists_until_clear (tag): pass; fir32_bench.test_ctrl_self_clear (tag): pass; fir32_bench.test_clear (tag): pass; fir32_bench.test_random_ops (tag): pass | pass | - |
| **REQ-16** CTRL bits 0 and 1 read back 0 after being written | - | simulation | fir32_bench.test_ctrl_self_clear (tag): pass; fir32_bench.test_random_ops (tag): pass | pass | - |
| **REQ-17** SAT_COUNT equals the number of outputs that saturated since CLEAR | - | simulation | fir32_bench.test_reset_and_id (tag): pass; fir32_bench.test_saturation_counts (tag): pass; fir32_bench.test_clear (tag): pass; fir32_bench.test_random_chunks_10k (tag): pass; fir32_bench.test_random_ops (tag): pass | pass | - |
| **REQ-18** SAMPLES_DONE equals the number of samples processed since CLEAR | - | simulation | fir32_bench.test_reset_and_id (tag): pass; fir32_bench.test_saturation_counts (tag): pass; fir32_bench.test_input_fifo_full (tag): pass; fir32_bench.test_clear (tag): pass; fir32_bench.test_random_chunks_10k (tag): pass; fir32_bench.test_random_ops (tag): pass | pass | - |
| **REQ-19** STATUS bit 0 is 1 while a RUN is in progress and 0 otherwise | - | simulation | fir32_bench.test_reset_and_id (tag): pass; fir32_bench.test_busy_status (tag): pass; fir32_bench.test_random_ops (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-20** STATUS bits 15:4 give the input FIFO count | - | simulation | fir32_bench.test_reset_and_id (tag): pass; fir32_bench.test_input_fifo_full (tag): pass; fir32_bench.test_busy_status (tag): pass; fir32_bench.test_random_ops (tag): pass | pass | - |
| **REQ-21** Register 0x000 reads 0x20940001 | - | simulation | fir32_bench.test_reset_and_id (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-22** Register 0x004 reads the USR_ACCESS word of the bitstream | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-23** Register 0x008 reads back the last value written | - | simulation | fir32_bench.test_reset_and_id (tag): pass; fir32_bench.test_scratch_and_write_timing (tag): pass; fir32_bench.test_random_ops (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-24** h_rdata shows the addressed register within 2 clk of h_re | - | simulation | fir32_bench.test_read_latency_and_hold (tag): pass | pass | - |
|  |  | formal | fir32_bench.test_read_latency_and_hold (replan formal->simulation): pass | pass |  |
| **REQ-25** A write takes effect 1 clk after h_we | - | simulation | fir32_bench.test_scratch_and_write_timing (tag): pass | pass | - |
| **REQ-26** Unmapped addresses read 0 | - | simulation | fir32_bench.test_unmapped_addresses (tag): pass; fir32_bench.test_random_ops (tag): pass | pass | - |
| **REQ-27** sfp_tx_disable is 1 at all times | - | simulation | fir32_bench.test_sfp_tx_disable_constant (tag): pass | pass | - |
|  |  | formal | fir32_bench.test_sfp_tx_disable_constant (replan formal->simulation): pass | pass |  |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-28** The design uses 0 GT transceiver channels | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-29** data/jtag_bus.sv is used unchanged | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-30** The datapath clock is generated from the 25 MHz board clock on pin C3 | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-31** STATUS bits 31:20 give the output FIFO count | - | simulation | fir32_bench.test_reset_and_id (tag): pass; fir32_bench.test_input_fifo_full (tag): pass; fir32_bench.test_output_fifo_and_pop (tag): pass; fir32_bench.test_busy_status (tag): pass; fir32_bench.test_random_ops (tag): pass | pass | - |
| **REQ-32** Register 0x008 resets to 0 | - | simulation | fir32_bench.test_reset_and_id (tag): pass; fir32_bench.test_scratch_and_write_timing (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-33** h_rdata holds the addressed register value until the next h_re | - | simulation | fir32_bench.test_read_latency_and_hold (tag): pass | pass | - |
|  |  | formal | fir32_bench.test_read_latency_and_hold (replan formal->simulation): pass | pass |  |
| **REQ-34** Writes to unmapped addresses change no register | - | simulation | fir32_bench.test_unmapped_addresses (tag): pass; fir32_bench.test_random_ops (tag): pass | pass | - |

Artefacts: 19 (19 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-10T00:53:21Z: text changed none; evidence changed none; stale none; added none; removed none.
