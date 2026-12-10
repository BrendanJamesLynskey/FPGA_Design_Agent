# Traceability matrix: p4_fir_dsp_r3

Generated 2026-12-10T12:05:33Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `d7475af31f88` (dirty tree); knowledge-bank pin `eaf6794`; 30 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** Register ID at 0x000 reads 0x20940001. | - | simulation | fir_bench.test_reset_values (tag): pass; fir_bench.test_unmapped (tag): pass; fir_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-02** Register BUILD at 0x004 reads the USR_ACCESSE2 word of the bitstream. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-03** Register SCRATCH at 0x008 reads back the 32-bit value written. | - | simulation | fir_bench.test_scratch_rw (tag): pass; fir_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-04** Register SCRATCH resets to 0. | - | simulation | fir_bench.test_reset_values (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-05** Unmapped addresses read 0. | - | simulation | fir_bench.test_unmapped (tag): pass; fir_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-06** Writes to unmapped addresses change no register. | - | simulation | fir_bench.test_unmapped (tag): pass | pass | - |
| **REQ-07** h_rdata shows the addressed register within 2 clocks after h_re. | - | simulation | fir_bench.test_read_window_hold (tag): pass | pass | - |
|  |  | formal | fir_bench.test_read_window_hold (replan formal->simulation): pass | pass |  |
| **REQ-08** h_rdata holds its value after it shows the addressed register until the next h_re. | - | simulation | fir_bench.test_read_window_hold (tag): pass | pass | - |
|  |  | formal | fir_bench.test_read_window_hold (replan formal->simulation): pass | pass |  |
| **REQ-09** Every output equals the bit-exact result of the formula (sum of h[k]*x[n-k] + 0x4000) >>> 15 saturated to 16-bit signed, for an impulse input. | - | simulation | fir_bench.test_impulse (tag): pass; fir_bench.test_saturation (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-10** Every output equals the bit-exact formula result for a step input. | - | simulation | fir_bench.test_step (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-11** Every output equals the bit-exact formula result for 10,000 random samples sent in chunks of 1,000 with no CLEAR between chunks. | - | simulation | fir_bench.test_random_chunks (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-12** The filter uses 16 multipliers by pre-adding the symmetric tap pairs. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-13** The multipliers are mapped to DSP48E2 slices. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-14** The build report shows the DSP slice count. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-15** The datapath accepts one sample per clock. | - | simulation | fir_bench.test_throughput_busy (tag): pass | pass | - |
| **REQ-16** The datapath clock closes timing at 250 MHz or faster (worst setup slack at least 0 ns). | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-17** The build report shows the clock the datapath met. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-18** Samples before the first one are 0 after reset. | - | simulation | fir_bench.test_reset_values (tag): pass; fir_bench.test_impulse (tag): pass; fir_bench.test_history_across_runs (tag): pass | pass | - |
| **REQ-19** Samples before the first one are 0 after CLEAR. | - | simulation | fir_bench.test_clear (tag): pass | pass | - |
| **REQ-20** The filter history is kept between RUN commands, so chunked input gives the same output as one pass. | - | simulation | fir_bench.test_random_chunks (tag): pass; fir_bench.test_history_across_runs (tag): pass; fir_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-21** The input FIFO holds 1,024 samples. | - | simulation | fir_bench.test_fifo_in_full (tag): pass | pass | - |
| **REQ-22** IN_PUSH is ignored when the input FIFO is full. | - | simulation | fir_bench.test_fifo_in_full (tag): pass | pass | - |
|  |  | formal | fir_bench.test_fifo_in_full (replan formal->simulation): pass | pass |  |
| **REQ-23** The output FIFO holds 1,024 samples. | - | simulation | fir_bench.test_fifo_in_full (tag): pass; fir_bench.test_fifo_out_full (tag): pass | pass | - |
| **REQ-24** OUT_POP read returns bit 31 = 1 and bits 15:0 = the oldest output. | - | simulation | fir_bench.test_impulse (tag): pass; fir_bench.test_random_chunks (tag): pass; fir_bench.test_fifo_out_full (tag): pass; fir_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-25** OUT_POP read removes the oldest output from the output FIFO. | - | simulation | fir_bench.test_impulse (tag): pass; fir_bench.test_random_chunks (tag): pass; fir_bench.test_fifo_out_full (tag): pass; fir_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-26** OUT_POP read of an empty output FIFO returns 0. | - | simulation | fir_bench.test_fifo_out_full (tag): pass; fir_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-27** STATUS bit 0 is BUSY. | - | simulation | fir_bench.test_run_semantics (tag): pass; fir_bench.test_throughput_busy (tag): pass; fir_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-28** STATUS bits 15:4 are the input FIFO count. | - | simulation | fir_bench.test_run_semantics (tag): pass; fir_bench.test_fifo_in_full (tag): pass; fir_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-29** STATUS bits 31:20 are the output FIFO count. | - | simulation | fir_bench.test_fifo_in_full (tag): pass; fir_bench.test_fifo_out_full (tag): pass; fir_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-30** SAT_COUNT counts the outputs that saturated since CLEAR. | - | simulation | fir_bench.test_saturation (tag): pass; fir_bench.test_random_chunks (tag): pass; fir_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-31** SAMPLES_DONE counts the samples processed since CLEAR. | - | simulation | fir_bench.test_saturation (tag): pass; fir_bench.test_random_chunks (tag): pass; fir_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-32** CTRL CLEAR empties both FIFOs. | - | simulation | fir_bench.test_clear (tag): pass; fir_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-33** CTRL CLEAR zeroes the filter history. | - | simulation | fir_bench.test_clear (tag): pass | pass | - |
| **REQ-34** CTRL CLEAR zeroes SAT_COUNT and SAMPLES_DONE. | - | simulation | fir_bench.test_clear (tag): pass | pass | - |
| **REQ-35** CTRL CLEAR reads back 0 the next clock. | - | simulation | fir_bench.test_clear (tag): pass | pass | - |
| **REQ-36** CTRL RUN processes all samples in the input FIFO in order. | - | simulation | fir_bench.test_impulse (tag): pass; fir_bench.test_random_chunks (tag): pass; fir_bench.test_run_semantics (tag): pass; fir_bench.test_throughput_busy (tag): pass; fir_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-37** CTRL RUN reads back 0 the next clock. | - | simulation | fir_bench.test_run_semantics (tag): pass | pass | - |
| **REQ-38** BUSY returns to 0 when the last result is in the output FIFO. | - | simulation | fir_bench.test_throughput_busy (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-39** A write takes effect one clock after h_we. | - | simulation | fir_bench.test_scratch_rw (tag): pass | pass | - |
| **REQ-40** sfp_tx_disable is 1 at all times. | - | simulation | fir_bench.test_reset_values (tag): pass; fir_bench.test_sfp_constant (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-41** The design uses 0 GT transceiver channels. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-42** jtag_bus.sv is used unchanged. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-43** The 250 MHz datapath clock is generated from the 25 MHz board clock on pin C3. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |

Artefacts: 17 (17 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-10T12:03:17Z: text changed none; evidence changed none; stale none; added none; removed none.
