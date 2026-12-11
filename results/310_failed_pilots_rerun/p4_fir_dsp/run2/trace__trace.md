# Traceability matrix: p4_fir_dsp_r2

Generated 2026-12-11T12:40:46Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `cc5e27991337` (dirty tree); knowledge-bank pin `eaf6794`; 27 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** ID register at 0x000 reads 0x20940001. | - | simulation | fir_bench.test_reset_and_ids (tag): pass; fir_bench.test_random_ops (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-02** BUILD register at 0x004 reads the USR_ACCESSE2 value of the bitstream. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-03** SCRATCH at 0x008 resets to 0. | - | simulation | fir_bench.test_reset_and_ids (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-04** SCRATCH at 0x008 reads back the 32-bit value written. | - | simulation | fir_bench.test_scratch (tag): pass; fir_bench.test_random_ops (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-05** An unmapped address reads 0. | - | simulation | fir_bench.test_unmapped (tag): pass | pass | - |
| **REQ-06** A write to an unmapped address changes no register. | - | simulation | fir_bench.test_unmapped (tag): pass | pass | - |
| **REQ-07** h_rdata shows the addressed register within 2 clocks of h_re. | - | simulation | fir_bench.test_read_window_hold (tag): pass | pass | - |
|  |  | formal | fir_bench.test_read_window_hold (replan formal->simulation): pass | pass |  |
| **REQ-08** h_rdata holds the value read until the next h_re. | - | simulation | fir_bench.test_read_window_hold (tag): pass | pass | - |
|  |  | formal | fir_bench.test_read_window_hold (replan formal->simulation): pass | pass |  |
| **REQ-09** Every output equals saturate16((sum h[k]*x[n-k] + 0x4000) >>> 15) bit for bit for an impulse input. | - | simulation | fir_bench.test_impulse (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-10** Every output equals the model bit for bit for a step input. | - | simulation | fir_bench.test_step (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-11** Every output equals the model bit for bit for 10,000 random samples sent in chunks of 1,000 with no CLEAR between chunks. | - | simulation | fir_bench.test_random_chunks (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-12** Samples before the first one are 0, so the first output uses zero history. | - | simulation | fir_bench.test_impulse (tag): pass | pass | - |
| **REQ-13** The datapath uses 16 multipliers for the 32 taps by using coefficient symmetry. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-14** Multipliers are mapped to DSP48E2 slices. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-15** The build report lists the DSP count. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-16** The datapath clock is 250 MHz or faster with worst setup slack of 0 ns or more. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-17** The build report shows the achieved datapath clock. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-18** The datapath clock is derived from the 25 MHz board clock by an MMCM. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-19** The datapath accepts one sample per datapath clock during a RUN. | - | simulation | fir_bench.test_impulse (tag): pass; fir_bench.test_throughput (tag): pass | pass | - |
| **REQ-20** The input FIFO stores 1,024 samples. | - | simulation | fir_bench.test_fifo_capacity (tag): pass | pass | - |
| **REQ-21** An IN_PUSH on a full input FIFO is ignored. | - | simulation | fir_bench.test_fifo_capacity (tag): pass | pass | - |
| **REQ-22** The output FIFO stores 1,024 samples. | - | simulation | fir_bench.test_fifo_capacity (tag): pass; fir_bench.test_out_backpressure (tag): pass | pass | - |
| **REQ-23** OUT_POP read returns bit 31 = 1 and the oldest output in bits 15:0. | - | simulation | fir_bench.test_fifo_capacity (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-24** OUT_POP read removes the oldest output from the output FIFO. | - | simulation | fir_bench.test_fifo_capacity (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-25** OUT_POP read on an empty output FIFO returns 0. | - | simulation | fir_bench.test_fifo_capacity (tag): pass | pass | - |
| **REQ-26** RUN processes all samples in the input FIFO in order into the output FIFO. | - | simulation | fir_bench.test_impulse (tag): pass; fir_bench.test_random_chunks (tag): pass; fir_bench.test_out_backpressure (tag): pass; fir_bench.test_run_semantics (tag): pass; fir_bench.test_random_ops (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-27** Filter history is kept between runs. | - | simulation | fir_bench.test_random_chunks (tag): pass; fir_bench.test_run_semantics (tag): pass | pass | - |
| **REQ-28** CLEAR empties both FIFOs. | - | simulation | fir_bench.test_clear (tag): pass; fir_bench.test_random_ops (tag): pass | pass | - |
| **REQ-29** CLEAR zeroes the filter history. | - | simulation | fir_bench.test_clear (tag): pass | pass | - |
| **REQ-30** CLEAR zeroes SAT_COUNT. | - | simulation | fir_bench.test_clear (tag): pass | pass | - |
| **REQ-31** CLEAR zeroes SAMPLES_DONE. | - | simulation | fir_bench.test_clear (tag): pass | pass | - |
| **REQ-32** CTRL bit 0 and bit 1 self-clear and read 0 after the write. | - | simulation | fir_bench.test_clear (tag): pass | pass | - |
| **REQ-33** STATUS bit 0 is 1 while a RUN is in progress and 0 otherwise. | - | simulation | fir_bench.test_run_semantics (tag): pass; fir_bench.test_random_ops (tag): pass | pass | - |
| **REQ-34** STATUS bits 15:4 give the input FIFO count from 0 to 1,024. | - | simulation | fir_bench.test_fifo_capacity (tag): pass; fir_bench.test_out_backpressure (tag): pass | pass | - |
| **REQ-35** STATUS bits 31:20 give the output FIFO count from 0 to 1,024. | - | simulation | fir_bench.test_fifo_capacity (tag): pass; fir_bench.test_out_backpressure (tag): pass | pass | - |
| **REQ-36** SAT_COUNT counts the outputs whose clamp changed the value since CLEAR. | - | simulation | fir_bench.test_saturation (tag): pass; fir_bench.test_random_chunks (tag): pass; fir_bench.test_random_ops (tag): pass | pass | - |
| **REQ-37** SAMPLES_DONE counts the samples processed since CLEAR. | - | simulation | fir_bench.test_random_chunks (tag): pass; fir_bench.test_random_ops (tag): pass | pass | - |
| **REQ-38** The sum is exact with a 48-bit accumulator. | - | simulation | fir_bench.test_step (tag): pass; fir_bench.test_saturation (tag): pass; fir_bench.test_random_chunks (tag): pass | pass | - |
|  |  | formal | fir_bench.test_saturation (replan formal->simulation): pass | pass |  |
| **REQ-39** The 0x4000 rounding constant is added once per output. | - | simulation | fir_bench.test_step (tag): pass; fir_bench.test_random_chunks (tag): pass | pass | - |
|  |  | formal | fir_bench.test_step (replan formal->simulation): pass | pass |  |
| **REQ-40** sfp_tx_disable is 1 at all times. | - | simulation | fir_bench.test_reset_and_ids (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-41** The design uses 0 GT transceiver channels. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-42** data/jtag_bus.sv is used unchanged. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-43** A register write takes effect 1 clock after h_we. | - | simulation | fir_bench.test_scratch (tag): pass | pass | - |

Artefacts: 14 (14 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-11T12:39:19Z: text changed none; evidence changed none; stale none; added none; removed none.
