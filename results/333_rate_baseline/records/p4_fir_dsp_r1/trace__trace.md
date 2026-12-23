# Traceability matrix: p4_fir_dsp_r1

Generated 2026-12-21T00:22:29Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `8895f8d61701` (dirty tree); knowledge-bank pin `eaf6794`; 26 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** The filter has 32 taps with coefficients read from data/coeffs.hex, tap 0 first, 16-bit signed Q1.15. | - | simulation | fir_bench.test_impulse_step (tag): pass | pass | - |
| **REQ-02** The datapath uses DSP48E2 slices and no more than 16 multipliers by pre-adding symmetric tap pairs. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-03** Each output equals saturate16((sum h[k]*x[n-k] + 0x4000) >>> 15) with an exact sum and x[m]=0 for m<0. | - | simulation | fir_bench.test_impulse_step (tag): pass; fir_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | fir_bench.test_random_traffic (replan formal->simulation): pass | pass |  |
| **REQ-04** The datapath accepts one sample on every dp_clk cycle. | - | simulation | fir_bench.test_impulse_step (tag): pass; fir_bench.test_throughput_one_per_dp_clk (tag): pass | pass | - |
| **REQ-05** The datapath closes timing at 250 MHz or faster on a dp_clk generated from the 25 MHz clock. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-06** The build report lists the DSP slice count and the achieved datapath clock. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-07** The input FIFO holds 1024 samples. | - | simulation | fir_bench.test_fifo_capacity (tag): pass | pass | - |
| **REQ-08** The output FIFO holds 1024 samples. | - | simulation | fir_bench.test_fifo_capacity (tag): pass | pass | - |
| **REQ-09** RUN processes the samples in the input FIFO in order, up to the free room in the output FIFO, and pushes the results to the output FIFO. | - | simulation | fir_bench.test_impulse_step (tag): pass; fir_bench.test_random_traffic (tag): pass; fir_bench.test_busy_rules (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-10** Filter history is kept between RUN commands, so 10 chunks of 1000 samples give the same output as one run. | - | simulation | fir_bench.test_chunks_history (tag): pass; fir_bench.test_random_traffic (tag): pass; fir_bench.test_history_persists_then_clear (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-11** SAT_COUNT counts outputs that saturated since CLEAR. | - | simulation | fir_bench.test_random_traffic (tag): pass; fir_bench.test_saturation_count (tag): pass | pass | - |
| **REQ-12** CTRL bit 0 CLEAR reads back 0 after the clock that applies it. | - | simulation | fir_bench.test_clear (tag): pass | pass | - |
| **REQ-13** CLEAR empties both FIFOs. | - | simulation | fir_bench.test_clear (tag): pass; fir_bench.test_clear_aborts_run (tag): pass | pass | - |
| **REQ-14** CLEAR zeroes the filter history. | - | simulation | fir_bench.test_chunks_history (tag): pass; fir_bench.test_clear (tag): pass; fir_bench.test_history_persists_then_clear (tag): pass | pass | - |
| **REQ-15** CLEAR zeroes SAT_COUNT and SAMPLES_DONE. | - | simulation | fir_bench.test_clear (tag): pass; fir_bench.test_saturation_count (tag): pass; fir_bench.test_clear_aborts_run (tag): pass | pass | - |
| **REQ-16** CTRL bit 1 RUN self-clears after starting processing of the input FIFO. | - | simulation | fir_bench.test_clear (tag): pass; fir_bench.test_busy_rules (tag): pass; fir_bench.test_clear_aborts_run (tag): pass | pass | - |
| **REQ-17** A write to IN_PUSH at 0x014 pushes bits 15:0 as a sample. | - | simulation | fir_bench.test_fifo_capacity (tag): pass | pass | - |
|  |  | formal | fir_bench.test_fifo_capacity (replan formal->simulation): pass | pass |  |
| **REQ-18** A write to IN_PUSH is ignored when the input FIFO holds 1024 samples. | - | simulation | fir_bench.test_fifo_capacity (tag): pass | pass | - |
|  |  | formal | fir_bench.test_fifo_capacity (replan formal->simulation): pass | pass |  |
| **REQ-19** A read of OUT_POP at 0x018 returns bit 31 = 1 and bits 15:0 = the oldest output. | - | simulation | fir_bench.test_impulse_step (tag): pass; fir_bench.test_out_pop (tag): pass | pass | - |
| **REQ-20** A read of OUT_POP at 0x018 with a non-empty output FIFO removes the oldest output. | - | simulation | fir_bench.test_impulse_step (tag): pass; fir_bench.test_out_pop (tag): pass | pass | - |
| **REQ-21** A read of OUT_POP on an empty output FIFO returns 0x00000000. | - | simulation | fir_bench.test_out_pop (tag): pass | pass | - |
| **REQ-22** A read of OUT_POP on an empty output FIFO removes nothing. | - | simulation | fir_bench.test_out_pop (tag): pass | pass | - |
| **REQ-23** STATUS at 0x01C returns BUSY in bit 0. | - | simulation | fir_bench.test_impulse_step (tag): pass; fir_bench.test_busy_rules (tag): pass | pass | - |
| **REQ-24** STATUS bits 15:4 hold the input FIFO count (0 to 1024). | - | simulation | fir_bench.test_impulse_step (tag): pass; fir_bench.test_fifo_capacity (tag): pass | pass | - |
| **REQ-48** STATUS bits 31:20 hold the output FIFO count (0 to 1024). | - | simulation | fir_bench.test_impulse_step (tag): pass; fir_bench.test_fifo_capacity (tag): pass | pass | - |
| **REQ-25** SAMPLES_DONE at 0x024 counts samples processed since CLEAR. | - | simulation | fir_bench.test_impulse_step (tag): pass | pass | - |
| **REQ-26** A RUN processes at most as many samples as there is free room in the output FIFO. | - | simulation | fir_bench.test_fifo_capacity (tag): pass; fir_bench.test_busy_rules (tag): pass | pass | - |
| **REQ-27** Samples a RUN did not process stay in the input FIFO. | - | simulation | fir_bench.test_fifo_capacity (tag): pass; fir_bench.test_busy_rules (tag): pass | pass | - |
| **REQ-28** SAMPLES_DONE counts only the samples processed. | - | simulation | fir_bench.test_fifo_capacity (tag): pass | pass | - |
| **REQ-29** No output is dropped or overwritten in the output FIFO. | - | simulation | fir_bench.test_fifo_capacity (tag): pass | pass | - |
|  |  | formal | fir_bench.test_fifo_capacity (replan formal->simulation): pass | pass |  |
| **REQ-30** Impulse, step and 10000 random samples sent in chunks of 1000 without CLEAR match the Python model bit for bit. | - | simulation | fir_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-31** data/jtag_bus.sv is instantiated unchanged. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-32** jtag_bus drives the register port h_we, h_re, h_addr, h_wdata and h_rdata in the clk domain. | - | simulation | fir_bench.test_reset_and_common_regs (tag): pass | pass | - |
| **REQ-33** All registers are 32 bits wide on 4-byte address steps. | - | simulation | fir_bench.test_reset_and_common_regs (tag): pass | pass | - |
| **REQ-34** A write takes effect 1 clk cycle after h_we. | - | simulation | fir_bench.test_bus_timing_and_hold (tag): pass | pass | - |
|  |  | formal | fir_bench.test_bus_timing_and_hold (replan formal->simulation): pass | pass |  |
| **REQ-35** h_rdata shows the addressed register within 2 clk cycles after h_re. | - | simulation | fir_bench.test_bus_timing_and_hold (tag): pass | pass | - |
|  |  | formal | fir_bench.test_bus_timing_and_hold (replan formal->simulation): pass | pass |  |
| **REQ-36** h_rdata holds the addressed value until the next h_re. | - | simulation | fir_bench.test_bus_timing_and_hold (tag): pass | pass | - |
|  |  | formal | fir_bench.test_bus_timing_and_hold (replan formal->simulation): pass | pass |  |
| **REQ-37** Unmapped addresses read 0. | - | simulation | fir_bench.test_unmapped (tag): pass | pass | - |
|  |  | formal | fir_bench.test_unmapped (replan formal->simulation): pass | pass |  |
| **REQ-38** Writes to unmapped addresses change no register. | - | simulation | fir_bench.test_unmapped (tag): pass | pass | - |
|  |  | formal | fir_bench.test_unmapped (replan formal->simulation): pass | pass |  |
| **REQ-39** ID at 0x000 reads 0x20940001. | - | simulation | fir_bench.test_reset_and_common_regs (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-40** BUILD at 0x004 reads the USR_ACCESS word from the USR_ACCESSE2 primitive. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-41** SCRATCH at 0x008 reads back the 32-bit value written. | - | simulation | fir_bench.test_reset_and_common_regs (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-42** SCRATCH resets to 0. | - | simulation | fir_bench.test_reset_and_common_regs (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-43** The two user LEDs are the output port led[1:0]. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-44** The 25 MHz clock input is on pin C3. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-45** sfp_tx_disable is driven to 1 at all times. | - | simulation | fir_bench.test_reset_and_common_regs (tag): pass | pass | - |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |
| **REQ-46** The design uses 0 GT transceiver channels. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-47** The top-level module is p4_fir_dsp_top in rtl/p4_fir_dsp_top.sv. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |

Artefacts: 14 (14 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-21T00:21:37Z: text changed none; evidence changed none; stale none; added none; removed none.
