# Traceability matrix: p4_fir_dsp_r1

Generated 2026-12-19T16:32:52Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `3611d96402f8` (dirty tree); knowledge-bank pin `eaf6794`; 26 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** The filter has 32 taps with the symmetric coefficients of data/coeffs.hex (16-bit signed Q1.15, tap 0 first). | - | simulation | p4_fir_dsp_bench.test_impulse_step (tag): pass | pass | - |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |
| **REQ-02** The design uses 16 multipliers for the 32 taps by adding the symmetric sample pairs before multiplying. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-03** The multipliers are mapped to DSP slices. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-03b** The build report states the DSP count. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-04** Each output equals sat16((sum h[k]*x[n-k] + 0x4000) >>> 15) with an exact sum, bit for bit against the Python model. | - | simulation | p4_fir_dsp_bench.test_impulse_step (tag): pass; p4_fir_dsp_bench.test_saturation (tag): pass; p4_fir_dsp_bench.test_random_chunks (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-05** Samples before the first sample are 0. | - | simulation | p4_fir_dsp_bench.test_impulse_step (tag): pass | pass | - |
| **REQ-06** The datapath accepts one sample per clk_dp clock. | - | simulation | p4_fir_dsp_bench.test_throughput_busy (tag): pass | pass | - |
| **REQ-07** The datapath clock clk_dp is 250 MHz or faster, generated from the 25 MHz clk. | - | analysis | post_route:setup (testplan proof): fail | fail | - |
| **REQ-07b** Timing closes with WNS of 0 ns or more on clk_dp. | - | analysis | post_route:setup (testplan proof): fail | fail | - |
| **REQ-08** The input FIFO holds 1024 samples. | - | simulation | p4_fir_dsp_bench.test_fifo_full_overflow (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-08b** The output FIFO holds 1024 samples. | - | simulation | p4_fir_dsp_bench.test_fifo_full_overflow (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-09** RUN processes the samples in the input FIFO in order, pushing each result to the output FIFO. | - | simulation | p4_fir_dsp_bench.test_impulse_step (tag): pass; p4_fir_dsp_bench.test_fifo_full_overflow (tag): pass; p4_fir_dsp_bench.test_run_while_busy (tag): pass; p4_fir_dsp_bench.test_random_chunks (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-10** Filter history persists across RUN commands until CLEAR, so 10 chunks of 1000 samples give the same outputs as one run of 10000. | - | simulation | p4_fir_dsp_bench.test_random_chunks (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-11** SAT_COUNT counts the outputs that saturated since CLEAR. | - | simulation | p4_fir_dsp_bench.test_saturation (tag): pass; p4_fir_dsp_bench.test_random_chunks (tag): pass | pass | - |
| **REQ-12** Registers sit from offset 0x010 as in the registers.map table. | - | simulation | p4_fir_dsp_bench.test_reset_and_id (tag): pass; p4_fir_dsp_bench.test_scratch_and_unmapped (tag): pass | pass | - |
| **REQ-13** CTRL bit 0 CLEAR empties both FIFOs. | - | simulation | p4_fir_dsp_bench.test_clear (tag): pass; p4_fir_dsp_bench.test_reset_midrun (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-13b** CTRL bit 0 CLEAR zeroes the filter history. | - | simulation | p4_fir_dsp_bench.test_clear (tag): pass; p4_fir_dsp_bench.test_reset_midrun (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-13c** CTRL bit 0 CLEAR zeroes SAT_COUNT. | - | simulation | p4_fir_dsp_bench.test_clear (tag): pass | pass | - |
| **REQ-13d** CTRL bit 0 CLEAR zeroes SAMPLES_DONE. | - | simulation | p4_fir_dsp_bench.test_clear (tag): pass | pass | - |
| **REQ-13e** CTRL bit 0 reads back 0 after CLEAR. | - | simulation | p4_fir_dsp_bench.test_reset_and_id (tag): pass; p4_fir_dsp_bench.test_clear (tag): pass | pass | - |
| **REQ-14** CTRL bit 1 RUN starts processing. | - | simulation | p4_fir_dsp_bench.test_impulse_step (tag): pass; p4_fir_dsp_bench.test_run_while_busy (tag): pass; p4_fir_dsp_bench.test_throughput_busy (tag): pass | pass | - |
| **REQ-14b** CTRL bit 1 reads back 0 after RUN. | - | simulation | p4_fir_dsp_bench.test_reset_and_id (tag): pass | pass | - |
| **REQ-15** A write to IN_PUSH pushes bits 15:0 as a sample. | - | simulation | p4_fir_dsp_bench.test_status_counts (tag): pass | pass | - |
| **REQ-15b** A write to IN_PUSH is ignored when the input FIFO holds 1024 samples. | - | simulation | p4_fir_dsp_bench.test_fifo_full_overflow (tag): pass | pass | - |
| **REQ-16** A read of OUT_POP returns bit 31 = 1 with bits 15:0 = the oldest output. | - | simulation | p4_fir_dsp_bench.test_impulse_step (tag): pass | pass | - |
| **REQ-16b** A read of OUT_POP removes the oldest output from the output FIFO. | - | simulation | p4_fir_dsp_bench.test_impulse_step (tag): pass; p4_fir_dsp_bench.test_clear (tag): pass | pass | - |
| **REQ-17** A read of OUT_POP on an empty output FIFO returns 0. | - | simulation | p4_fir_dsp_bench.test_reset_and_id (tag): pass | pass | - |
| **REQ-18** STATUS bit 0 is BUSY. | - | simulation | p4_fir_dsp_bench.test_status_counts (tag): pass; p4_fir_dsp_bench.test_run_while_busy (tag): pass; p4_fir_dsp_bench.test_throughput_busy (tag): pass | pass | - |
| **REQ-18b** STATUS bits 15:4 are the input FIFO count (0 to 1024). | - | simulation | p4_fir_dsp_bench.test_impulse_step (tag): pass; p4_fir_dsp_bench.test_status_counts (tag): pass; p4_fir_dsp_bench.test_fifo_full_overflow (tag): pass | pass | - |
| **REQ-18c** STATUS bits 31:20 are the output FIFO count. | - | simulation | p4_fir_dsp_bench.test_impulse_step (tag): pass; p4_fir_dsp_bench.test_status_counts (tag): pass; p4_fir_dsp_bench.test_fifo_full_overflow (tag): pass | pass | - |
| **REQ-19** SAMPLES_DONE counts samples processed since CLEAR. | - | simulation | p4_fir_dsp_bench.test_impulse_step (tag): pass; p4_fir_dsp_bench.test_status_counts (tag): pass; p4_fir_dsp_bench.test_random_chunks (tag): pass | pass | - |
| **REQ-20** The filter output for an impulse, a step, or 10000 random samples sent in chunks of 1000 without CLEAR matches the Python model bit for bit. | - | simulation | p4_fir_dsp_bench.test_impulse_step (tag): pass; p4_fir_dsp_bench.test_saturation (tag): pass; p4_fir_dsp_bench.test_random_chunks (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-21** The host reaches the design through data/jtag_bus.sv instantiated unchanged. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-22** The design uses the register port h_we, h_re, h_addr[11:0], h_wdata[31:0], h_rdata[31:0] in the clk domain of the clk given to jtag_bus. | - | simulation | p4_fir_dsp_bench.test_scratch_and_unmapped (tag): pass; p4_fir_dsp_bench.test_bus_timing (tag): pass | pass | - |
| **REQ-23** All registers are 32 bits on 4-byte address steps. | - | simulation | p4_fir_dsp_bench.test_reset_and_id (tag): pass; p4_fir_dsp_bench.test_scratch_and_unmapped (tag): pass | pass | - |
| **REQ-24** A write takes effect 1 clock after h_we. | - | simulation | p4_fir_dsp_bench.test_bus_timing (tag): pass | pass | - |
|  |  | formal | p4_fir_dsp_bench.test_bus_timing (replan formal->simulation): pass | pass |  |
| **REQ-25** h_rdata shows the addressed register within 2 clocks after h_re. | - | simulation | p4_fir_dsp_bench.test_bus_timing (tag): pass | pass | - |
|  |  | formal | p4_fir_dsp_bench.test_bus_timing (replan formal->simulation): pass | pass |  |
| **REQ-25b** h_rdata holds its value after it shows the addressed register. | - | simulation | p4_fir_dsp_bench.test_bus_timing (tag): pass | pass | - |
|  |  | formal | p4_fir_dsp_bench.test_bus_timing (replan formal->simulation): pass | pass |  |
| **REQ-26** Unmapped addresses read 0. | - | simulation | p4_fir_dsp_bench.test_scratch_and_unmapped (tag): pass | pass | - |
|  |  | formal | p4_fir_dsp_bench.test_scratch_and_unmapped (replan formal->simulation): pass | pass |  |
| **REQ-26b** Writes to unmapped addresses are ignored. | - | simulation | p4_fir_dsp_bench.test_scratch_and_unmapped (tag): pass | pass | - |
|  |  | formal | p4_fir_dsp_bench.test_scratch_and_unmapped (replan formal->simulation): pass | pass |  |
| **REQ-27** ID at 0x000 reads 0x20940001. | - | simulation | p4_fir_dsp_bench.test_reset_and_id (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-28** BUILD at 0x004 reads the USR_ACCESSE2 word. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-29** SCRATCH at 0x008 is 32 bits wide, reads back the written value. | - | simulation | p4_fir_dsp_bench.test_scratch_and_unmapped (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-29b** SCRATCH resets to 0. | - | simulation | p4_fir_dsp_bench.test_reset_and_id (tag): pass; p4_fir_dsp_bench.test_scratch_and_unmapped (tag): pass; p4_fir_dsp_bench.test_reset_midrun (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-30** led[1:0] are the two user LED outputs. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-31** The 25 MHz clock input is on pin C3. | - | analysis | post_route:setup (testplan proof): fail | fail | - |
| **REQ-32** sfp_tx_disable is driven to 1 at all times. | - | simulation | p4_fir_dsp_bench.test_reset_and_id (tag): pass; p4_fir_dsp_bench.test_sfp_led (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-33** The design uses 0 GT transceiver channels. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-34** The top module is p4_fir_dsp_top in rtl/p4_fir_dsp_top.sv, with the register-port core p4_fir_dsp_core in rtl/p4_fir_dsp_core.sv. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-35** If a run would produce more outputs than the output FIFO has room for, the run processes only as many samples as fit, leaving the rest in the input FIFO. | - | simulation | p4_fir_dsp_bench.test_fifo_full_overflow (tag): pass | pass | - |
|  |  | formal | p4_fir_dsp_bench.test_fifo_full_overflow (replan formal->simulation): pass | pass |  |
| **REQ-36** SAMPLES_DONE counts only the samples processed, not the ones left behind in the input FIFO. | - | simulation | p4_fir_dsp_bench.test_fifo_full_overflow (tag): pass | pass | - |
| **REQ-37** No sample or output is dropped or overwritten by a run. | - | simulation | p4_fir_dsp_bench.test_fifo_full_overflow (tag): pass; p4_fir_dsp_bench.test_run_while_busy (tag): pass | pass | - |
|  |  | formal | p4_fir_dsp_bench.test_fifo_full_overflow (replan formal->simulation): pass | pass |  |
| **REQ-38** The register-port core has an active-high rst input, so the design has a reset input. | - | simulation | p4_fir_dsp_bench.test_reset_and_id (tag): pass; p4_fir_dsp_bench.test_reset_midrun (tag): pass | pass | - |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |

Artefacts: 13 (13 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | FAIL | requirements without a passing verification of their stated method: REQ-07:analysis=fail, REQ-07b:analysis=fail, REQ-31:analysis=fail (REQ-07:analysis: post_route:setup gate post_route:setup = None \| REQ-07b:analysis: post_route:setup gate post_route:setup = None \| REQ-31:analysis: post_route:setup gate post_route:setup = None). For each, add or fix a test or property that cites it (simulation: a test tagged with the id that passes on every seed; formal: a .sby job tagged with it whose tasks PASS; analysis/hardware: a testplan proof entry naming the flow gate or bring-up step) |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-19T16:32:51Z: text changed none; evidence changed none; stale none; added none; removed none.
