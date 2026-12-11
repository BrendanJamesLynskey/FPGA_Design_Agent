# Traceability matrix: p4_fir_dsp_r1

Generated 2026-12-11T09:25:19Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `6a20cea4fcb2` (dirty tree); knowledge-bank pin `eaf6794`; 28 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** Register ID at 0x000 reads 0x20940001 | - | simulation | fir_bench.test_reset_and_id (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-02** Register BUILD at 0x004 reads the USR_ACCESSE2 word | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-03** Register SCRATCH at 0x008 resets to 0 | - | simulation | fir_bench.test_reset_and_id (tag): pass; fir_bench.test_scratch (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-04** Register SCRATCH at 0x008 reads back the last value written | fir32_core | simulation | fir_bench.test_scratch (tag): pass; fir_bench.test_read_timing_hold (tag): pass | pass | C_write (pending) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-05** Unmapped addresses read 0 | - | simulation | fir_bench.test_unmapped (tag): pass | pass | - |
| **REQ-06** Writes to unmapped addresses change no register | - | simulation | fir_bench.test_unmapped (tag): pass | pass | - |
| **REQ-07** h_rdata shows the addressed register within 2 clk cycles after h_re | fir32_core | simulation | fir_bench.test_read_timing_hold (tag): pass | pass | C_read (pending) |
| **REQ-08** h_rdata holds its value after it is shown until the next h_re | - | simulation | fir_bench.test_read_timing_hold (tag): pass | pass | - |
| **REQ-09** Every output equals the bit-exact model (sum + 0x4000) >> 15 saturated to 16-bit signed for an impulse input | - | simulation | fir_bench.test_coefficients (tag): pass; fir_bench.test_impulse (tag): pass; fir_bench.test_saturation (tag): pass | pass | - |
| **REQ-10** Every output equals the bit-exact model for a step input | - | simulation | fir_bench.test_step (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-11** Every output equals the bit-exact model for 10,000 random samples sent in 10 chunks of 1,000 with no CLEAR between them | - | simulation | fir_bench.test_random_chunks (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-12** The filter uses 16 multipliers by pre-adding symmetric tap pairs | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-13** The 16 multipliers map to 16 DSP48E2 slices | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-14** The datapath accepts one sample per clk_dp cycle | - | simulation | fir_bench.test_throughput (tag): pass | pass | - |
| **REQ-15** Timing closes at a datapath clock of 250 MHz or faster with worst slack of 0 ns or more | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-16** The build report lists the DSP slices used | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-17** The build report lists the datapath clock achieved | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-18** The input FIFO holds 1,024 samples | - | simulation | fir_bench.test_fifo_capacity (tag): pass | pass | - |
| **REQ-19** A push to a full input FIFO is ignored | - | simulation | fir_bench.test_fifo_capacity (tag): pass; fir_bench.test_status_busy (tag): pass | pass | - |
| **REQ-20** The output FIFO holds 1,024 samples | - | simulation | fir_bench.test_fifo_capacity (tag): pass | pass | - |
| **REQ-21** RUN processes all input FIFO samples in order | - | simulation | fir_bench.test_coefficients (tag): pass; fir_bench.test_impulse (tag): pass; fir_bench.test_ctrl_run_clear (tag): pass; fir_bench.test_random_chunks (tag): pass | pass | - |
| **REQ-22** RUN pushes the results to the output FIFO | - | simulation | fir_bench.test_impulse (tag): pass; fir_bench.test_step (tag): pass; fir_bench.test_random_chunks (tag): pass; fir_bench.test_out_pop (testplan proof): pass | pass | - |
| **REQ-23** Filter history is kept across runs until CLEAR | - | simulation | fir_bench.test_ctrl_run_clear (tag): pass; fir_bench.test_random_chunks (tag): pass | pass | - |
| **REQ-24** CLEAR empties both FIFOs | - | simulation | fir_bench.test_ctrl_run_clear (tag): pass | pass | - |
| **REQ-25** CLEAR zeroes the filter history | - | simulation | fir_bench.test_ctrl_run_clear (tag): pass | pass | - |
| **REQ-26** CLEAR zeroes SAT_COUNT | - | simulation | fir_bench.test_ctrl_run_clear (tag): pass; fir_bench.test_saturation (testplan proof): pass | pass | - |
| **REQ-27** CLEAR zeroes SAMPLES_DONE | - | simulation | fir_bench.test_ctrl_run_clear (tag): pass; fir_bench.test_saturation (testplan proof): pass | pass | - |
| **REQ-28** CTRL bits 0 and 1 clear themselves one clk cycle after the write | - | simulation | fir_bench.test_ctrl_run_clear (tag): pass | pass | - |
| **REQ-29** CTRL reads 0 | - | simulation | fir_bench.test_reset_and_id (tag): pass; fir_bench.test_ctrl_run_clear (tag): pass | pass | - |
| **REQ-30** OUT_POP returns bit 31 = 1 with the oldest output in bits 15:0 | - | simulation | fir_bench.test_out_pop (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-31** A read of OUT_POP removes the oldest output from the output FIFO | - | simulation | fir_bench.test_out_pop (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-32** OUT_POP returns 0 when the output FIFO is empty | - | simulation | fir_bench.test_reset_and_id (tag): pass; fir_bench.test_out_pop (tag): pass | pass | - |
| **REQ-33** STATUS bit 0 is 1 while a run is in progress | fir32_core | simulation | fir_bench.test_out_pop (tag): pass; fir_bench.test_status_busy (tag): pass; fir_bench.test_throughput (tag): pass | pass | C_busy (pending), C_read_busy (pending) |
| **REQ-34** STATUS bit 0 is 0 when no run is in progress | fir32_core | simulation | fir_bench.test_reset_and_id (tag): pass; fir_bench.test_out_pop (tag): pass; fir_bench.test_status_busy (tag): pass; fir_bench.test_throughput (tag): pass | pass | A_rst_idle (pass) |
| **REQ-35** STATUS bits 15:4 give the input FIFO count, 0 to 1,024 | - | simulation | fir_bench.test_fifo_capacity (tag): pass; fir_bench.test_status_busy (tag): pass; fir_bench.test_random_chunks (tag): pass | pass | - |
| **REQ-36** STATUS bits 31:20 give the output FIFO count, 0 to 1,024 | fir32_core | simulation | fir_bench.test_fifo_capacity (tag): pass; fir_bench.test_out_pop (tag): pass; fir_bench.test_status_busy (tag): pass; fir_bench.test_random_chunks (tag): pass | pass | C_outne (pending) |
| **REQ-37** SAT_COUNT counts each output that saturated since CLEAR | - | simulation | fir_bench.test_saturation (tag): pass; fir_bench.test_random_chunks (tag): pass | pass | - |
| **REQ-38** SAMPLES_DONE counts the samples processed since CLEAR | - | simulation | fir_bench.test_saturation (tag): pass; fir_bench.test_random_chunks (tag): pass | pass | - |
| **REQ-39** sfp_tx_disable is 1 at all times | - | simulation | fir_bench.test_reset_and_id (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-40** No GT transceiver channel is used | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-41** jtag_bus.sv is used unchanged | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-42** The coefficients equal the 32 values of data/coeffs.hex | - | simulation | fir_bench.test_coefficients (tag): pass | pass | - |
| **REQ-43** The coefficients are symmetric, h[k] = h[31-k] | - | simulation | fir_bench.test_coefficients (tag): pass | pass | - |

Artefacts: 23 (23 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-11T09:24:58Z: text changed none; evidence changed none; stale none; added none; removed none.
