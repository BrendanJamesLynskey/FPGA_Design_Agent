# Traceability matrix: p4_fir_dsp_r2

Generated 2026-12-10T06:02:37Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `2d6bbf93c55b` (dirty tree); knowledge-bank pin `eaf6794`; 31 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** ID register at 0x000 reads 0x20940001. | - | simulation | fir_bench.test_id_scratch_reset (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-02** BUILD register at 0x004 reads the USR_ACCESSE2 word of the bitstream. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-03** SCRATCH at 0x008 reads back the 32-bit value written. | - | simulation | fir_bench.test_id_scratch_reset (tag): pass; fir_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-04** SCRATCH at 0x008 reads 0 after reset. | - | simulation | fir_bench.test_id_scratch_reset (tag): pass | pass | - |
| **REQ-05** Reads of unmapped addresses return 0. | - | simulation | fir_bench.test_unmapped (tag): pass; fir_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-06** Writes to unmapped addresses change no state. | - | simulation | fir_bench.test_unmapped (tag): pass; fir_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-07** h_rdata shows the addressed register within 2 clk25 cycles after h_re. | - | simulation | fir_bench.test_read_timing_hold (tag): pass | pass | - |
|  |  | formal | fir_bench.test_read_timing_hold (replan formal->simulation): pass | pass |  |
| **REQ-08** h_rdata holds its value after it shows the addressed register until the next h_re. | - | simulation | fir_bench.test_read_timing_hold (tag): pass | pass | - |
|  |  | formal | fir_bench.test_read_timing_hold (replan formal->simulation): pass | pass |  |
| **REQ-09** Each output equals saturate16((sum h[k]*x[n-k] + 0x4000) >>> 15) bit for bit against the Python model for an impulse input. | - | simulation | fir_bench.test_impulse (tag): pass; fir_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-10** Each output matches the Python model bit for bit for a step input. | - | simulation | fir_bench.test_step (tag): pass; fir_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-11** Each output matches the Python model bit for bit for 10,000 random samples sent in chunks of 1,000 with no CLEAR between chunks. | - | simulation | fir_bench.test_random_chunks_10000 (tag): pass; fir_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-12** Filter history is kept between RUN commands. | - | simulation | fir_bench.test_random_chunks_10000 (tag): pass; fir_bench.test_history (tag): pass; fir_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-13** Filter history is zeroed only by CLEAR. | - | simulation | fir_bench.test_history (tag): pass; fir_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-14** The datapath uses 16 multipliers mapped to DSP48E2 slices through the coefficient symmetry. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): fail | fail | - |
| **REQ-15** The datapath accepts one sample per clk_dp cycle. | - | simulation | fir_bench.test_status_busy_throughput (tag): pass | pass | - |
| **REQ-16** clk_dp is at least 250 MHz. | - | analysis | post_route:setup (testplan proof): fail | fail | - |
| **REQ-17** Post-route setup slack on clk_dp is at least 0 ns. | - | analysis | post_route:setup (testplan proof): fail | fail | - |
| **REQ-18** The build report lists the DSP48E2 count. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): fail | fail | - |
| **REQ-19** The build report lists the achieved clk_dp frequency. | - | analysis | post_route:setup (testplan proof): fail | fail | - |
| **REQ-20** IN_PUSH to a full input FIFO (1,024 samples) is ignored. | - | simulation | fir_bench.test_fifo_full (tag): pass; fir_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-21** The input FIFO count stays at 1,024 after IN_PUSH to a full input FIFO. | - | simulation | fir_bench.test_fifo_full (tag): pass | pass | - |
| **REQ-22** OUT_POP read returns bit 31 = 1 and the oldest output in bits 15:0. | - | simulation | fir_bench.test_out_pop (tag): pass; fir_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-23** OUT_POP read removes the oldest output from the output FIFO. | - | simulation | fir_bench.test_out_pop (tag): pass; fir_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-24** OUT_POP read on an empty output FIFO returns 0x00000000. | - | simulation | fir_bench.test_out_pop (tag): pass; fir_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-25** OUT_POP read on an empty output FIFO pops nothing. | - | simulation | fir_bench.test_out_pop (tag): pass; fir_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-26** STATUS bit 0 is 1 from RUN until the last result is in the output FIFO, else 0. | - | simulation | fir_bench.test_status_busy_throughput (tag): pass; fir_bench.test_run_semantics (tag): pass; fir_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-27** STATUS bits 15:4 equal the input FIFO count, 0 to 1,024. | - | simulation | fir_bench.test_fifo_full (tag): pass; fir_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-28** STATUS bits 31:20 equal the output FIFO count, 0 to 1,024. | - | simulation | fir_bench.test_out_pop (tag): pass; fir_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-29** SAT_COUNT equals the number of outputs clipped to 32767 or -32768 since CLEAR. | - | simulation | fir_bench.test_random_chunks_10000 (tag): pass; fir_bench.test_saturation_counts (tag): pass; fir_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-30** SAMPLES_DONE equals the number of samples processed since CLEAR. | - | simulation | fir_bench.test_random_chunks_10000 (tag): pass; fir_bench.test_saturation_counts (tag): pass; fir_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-31** CTRL CLEAR bit 0 reads 0 after the write that set it. | - | simulation | fir_bench.test_clear (tag): pass | pass | - |
| **REQ-32** CTRL CLEAR empties both FIFOs. | - | simulation | fir_bench.test_clear (tag): pass | pass | - |
| **REQ-33** CTRL CLEAR zeroes filter history. | - | simulation | fir_bench.test_history (tag): pass; fir_bench.test_clear (tag): pass | pass | - |
| **REQ-34** CTRL CLEAR zeroes SAT_COUNT. | - | simulation | fir_bench.test_clear (tag): pass | pass | - |
| **REQ-35** CTRL CLEAR zeroes SAMPLES_DONE. | - | simulation | fir_bench.test_clear (tag): pass | pass | - |
| **REQ-36** CTRL RUN bit 1 reads 0 after the write that set it. | - | simulation | fir_bench.test_run_semantics (tag): pass | pass | - |
| **REQ-37** CTRL RUN processes all samples in the input FIFO in order. | - | simulation | fir_bench.test_impulse (tag): pass; fir_bench.test_step (tag): pass; fir_bench.test_random_chunks_10000 (tag): pass; fir_bench.test_status_busy_throughput (tag): pass; fir_bench.test_fifo_full (tag): pass; fir_bench.test_run_semantics (tag): pass; fir_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-38** sfp_tx_disable is 1 at all times. | - | simulation | fir_bench.test_id_scratch_reset (tag): pass; fir_bench.test_sfp_disable (tag): pass | pass | - |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): fail | fail |  |
| **REQ-39** The design uses 0 GT transceiver channels. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): fail | fail | - |
| **REQ-40** data/jtag_bus.sv is instantiated unmodified. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): fail | fail | - |
| **REQ-41** The accumulator holds the exact 40-bit sum with no intermediate rounding. | - | simulation | fir_bench.test_impulse (tag): pass; fir_bench.test_step (tag): pass; fir_bench.test_random_chunks_10000 (tag): pass; fir_bench.test_saturation_counts (tag): pass | pass | - |
|  |  | formal | fir_bench.test_random_chunks_10000 (replan formal->simulation): pass | pass |  |

Artefacts: 16 (16 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | FAIL | requirements without a passing verification of their stated method: REQ-14:analysis=fail, REQ-16:analysis=fail, REQ-17:analysis=fail, REQ-18:analysis=fail, REQ-19:analysis=fail, REQ-38:analysis=fail, REQ-39:analysis=fail, REQ-40:analysis=fail (REQ-14:analysis: post_synth:post_synth_resources_in_range gate post_synth:post_synth_resources_in_range = False \| REQ-16:analysis: post_route:setup gate post_route:setup = None \| REQ-17:analysis: post_route:setup gate post_route:setup = None \| REQ-18:analysis: post_synth:post_synth_resources_in_range gate post_synth:post_synth_resources_in_range = False \| REQ-19:analysis: post_route:setup gate post_route:setup = None \| REQ-38:analysis: post_synth:post_synth_resources_in_range gate post_synth:post_synth_resources_in_range = False). For each, add or fix a test or property that cites it (simulation: a test tagged with the id that passes on every seed; formal: a .sby job tagged with it whose tasks PASS; analysis/hardware: a testplan proof entry naming the flow gate or bring-up step) |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-10T06:02:37Z: text changed none; evidence changed none; stale none; added none; removed none.
