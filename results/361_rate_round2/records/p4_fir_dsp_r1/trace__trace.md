# Traceability matrix: p4_fir_dsp_r1

Generated 2026-12-24T10:37:31Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `cb8275e74b51` (dirty tree); knowledge-bank pin `eaf6794`; 29 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** The filter has 32 taps with coefficients read from data/coeffs.hex, tap 0 first, 16-bit signed Q1.15. | - | simulation | bench_p4_fir_dsp.test_impulse_response (tag): pass | pass | - |
| **REQ-02** The filter uses 16 multipliers on DSP slices by adding symmetric sample pairs before multiplying. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-03** Each output equals sat16((exact sum of h[k]*x[n-k] + 0x4000) >>> 15) bit for bit, with x[m]=0 for m<0. | - | simulation | bench_p4_fir_dsp.test_impulse_response (tag): pass; bench_p4_fir_dsp.test_step_response (tag): pass; bench_p4_fir_dsp.test_saturation (tag): pass; bench_p4_fir_dsp.test_random_ops (tag): pass | pass | - |
|  |  | formal | bench_p4_fir_dsp.test_saturation (replan formal->simulation): pass | pass |  |
| **REQ-04** The datapath accepts 1 sample per clk_dp clock. | - | simulation | bench_p4_fir_dsp.test_chunked_random_10000 (tag): pass | pass | - |
| **REQ-05** The datapath meets timing at 250 MHz on a clock derived from the 25 MHz board clock. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-06** The input FIFO holds 1024 samples. | - | simulation | bench_p4_fir_dsp.test_fifo_full_and_partial_run (tag): pass | pass | - |
| **REQ-07** The output FIFO holds 1024 samples. | - | simulation | bench_p4_fir_dsp.test_fifo_full_and_partial_run (tag): pass | pass | - |
| **REQ-08** RUN processes the samples in the input FIFO in order, pushing the results to the output FIFO. | - | simulation | bench_p4_fir_dsp.test_impulse_response (tag): pass; bench_p4_fir_dsp.test_step_response (tag): pass; bench_p4_fir_dsp.test_chunked_random_10000 (tag): pass; bench_p4_fir_dsp.test_push_every_clock_during_run (tag): pass; bench_p4_fir_dsp.test_random_ops (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-09** Filter history persists across RUN commands until CLEAR, so chunked input gives the same outputs as one pass. | - | simulation | bench_p4_fir_dsp.test_chunked_random_10000 (tag): pass; bench_p4_fir_dsp.test_history_persists_small_chunks (tag): pass; bench_p4_fir_dsp.test_random_ops (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-10** SAT_COUNT counts the outputs clamped to 32767 or -32768 since CLEAR. | - | simulation | bench_p4_fir_dsp.test_saturation (tag): pass; bench_p4_fir_dsp.test_random_ops (tag): pass | pass | - |
| **REQ-11** CTRL is at 0x010. | - | simulation | bench_p4_fir_dsp.test_reset_state (tag): pass; bench_p4_fir_dsp.test_clear (testplan proof): pass | pass | - |
| **REQ-12** CTRL bit 0 CLEAR empties both FIFOs. | p4_fir_dsp_core | simulation | bench_p4_fir_dsp.test_clear (tag): pass; bench_p4_fir_dsp.test_random_ops (tag): pass | pass | C_clear (pending) |
| **REQ-13** CTRL bit 0 CLEAR zeroes the filter history. | - | simulation | bench_p4_fir_dsp.test_clear (tag): pass | pass | - |
| **REQ-14** CTRL bit 0 CLEAR zeroes SAT_COUNT and SAMPLES_DONE. | - | simulation | bench_p4_fir_dsp.test_clear (tag): pass; bench_p4_fir_dsp.test_random_ops (tag): pass | pass | - |
| **REQ-15** CTRL bit 1 RUN starts processing. | p4_fir_dsp_core | simulation | bench_p4_fir_dsp.test_run_while_busy_ignored (tag): pass | pass | C_run (pending) |
| **REQ-16** CTRL bits 0 and 1 self-clear, so CTRL reads 0 after a write. | - | simulation | bench_p4_fir_dsp.test_reset_state (tag): pass; bench_p4_fir_dsp.test_clear (tag): pass | pass | - |
| **REQ-17** A write to IN_PUSH at 0x014 pushes the low 16 bits as a sample. | p4_fir_dsp_core | simulation | bench_p4_fir_dsp.test_fifo_full_and_partial_run (tag): pass; bench_p4_fir_dsp.test_random_ops (tag): pass | pass | C_push (pending) |
| **REQ-18** A write to IN_PUSH is ignored when the input FIFO holds 1024 samples. | - | simulation | bench_p4_fir_dsp.test_fifo_full_and_partial_run (tag): pass | pass | - |
| **REQ-19** A read of OUT_POP at 0x018 returns bit 31 = 1 with bits 15:0 = the oldest output, and removes that output. | p4_fir_dsp_core | simulation | bench_p4_fir_dsp.test_impulse_response (tag): pass; bench_p4_fir_dsp.test_random_ops (tag): pass | pass | C_pop (pending) |
| **REQ-20** A read of OUT_POP when the output FIFO is empty returns 0. | - | simulation | bench_p4_fir_dsp.test_reset_state (tag): pass; bench_p4_fir_dsp.test_random_ops (tag): pass | pass | - |
| **REQ-21** STATUS at 0x01C returns BUSY in bit 0, the input FIFO count in bits 15:4, the output FIFO count in bits 31:20. | p4_fir_dsp_core | simulation | bench_p4_fir_dsp.test_fifo_full_and_partial_run (tag): pass; bench_p4_fir_dsp.test_leds_status (tag): pass | pass | C_status_read (pending) |
| **REQ-22** SAMPLES_DONE at 0x024 counts samples processed since CLEAR. | - | simulation | bench_p4_fir_dsp.test_chunked_random_10000 (tag): pass; bench_p4_fir_dsp.test_random_ops (tag): pass | pass | - |
| **REQ-23** Outputs for an impulse, a step, 10,000 random samples sent in chunks of 1,000 without CLEAR match the Python model bit for bit. | - | simulation | bench_p4_fir_dsp.test_step_response (tag): pass; bench_p4_fir_dsp.test_chunked_random_10000 (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-24** The design uses data/jtag_bus.sv unchanged to supply the register port. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-25** The register port uses clk, rst, h_we, h_re, h_addr[11:0], h_wdata[31:0], h_rdata[31:0]. | - | simulation | bench_p4_fir_dsp.test_scratch_ro_unmapped (tag): pass | pass | - |
| **REQ-26** All registers are 32 bits wide on 4-byte address steps. | - | simulation | bench_p4_fir_dsp.test_scratch_ro_unmapped (tag): pass | pass | - |
| **REQ-27** A write takes effect 1 clock after h_we. | - | simulation | bench_p4_fir_dsp.test_bus_timing (tag): pass | pass | - |
|  |  | formal | bench_p4_fir_dsp.test_bus_timing (replan formal->simulation): pass | pass |  |
| **REQ-28** h_rdata shows the addressed register within 2 clocks after h_re. | - | simulation | bench_p4_fir_dsp.test_bus_timing (tag): pass | pass | - |
|  |  | formal | bench_p4_fir_dsp.test_bus_timing (replan formal->simulation): pass | pass |  |
| **REQ-29** h_rdata holds the addressed value after it appears, until the next h_re. | p4_fir_dsp_core | simulation | bench_p4_fir_dsp.test_bus_timing (tag): pass | pass | A_rdata_hold (pass) |
|  |  | formal | bench_p4_fir_dsp.test_bus_timing (replan formal->simulation): pass | pass |  |
| **REQ-30** Unmapped addresses read 0. | p4_fir_dsp_core | simulation | bench_p4_fir_dsp.test_scratch_ro_unmapped (tag): pass; bench_p4_fir_dsp.test_random_ops (tag): pass | pass | C_unmapped_read (pending) |
|  |  | formal | bench_p4_fir_dsp.test_scratch_ro_unmapped (replan formal->simulation): pass | pass |  |
| **REQ-31** Writes to unmapped addresses are ignored. | p4_fir_dsp_core | simulation | bench_p4_fir_dsp.test_scratch_ro_unmapped (tag): pass; bench_p4_fir_dsp.test_random_ops (tag): pass | pass | C_unmapped_write (pending) |
|  |  | formal | bench_p4_fir_dsp.test_scratch_ro_unmapped (replan formal->simulation): pass | pass |  |
| **REQ-32** ID at 0x000 reads 0x20940001. | p4_fir_dsp_core | simulation | bench_p4_fir_dsp.test_reset_state (tag): pass; bench_p4_fir_dsp.test_scratch_ro_unmapped (tag): pass | pass | C_read_id (pending) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-33** BUILD at 0x004 reads the USR_ACCESSE2 word. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-34** SCRATCH at 0x008 reads back the 32 bits written. | p4_fir_dsp_core | simulation | bench_p4_fir_dsp.test_scratch_ro_unmapped (tag): pass; bench_p4_fir_dsp.test_random_ops (tag): pass | pass | C_write_scratch (pending) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-35** SCRATCH has initial value 0. | - | simulation | bench_p4_fir_dsp.test_reset_state (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-36** The two user LEDs are the ports led[1:0]. | p4_fir_dsp_core | analysis | post_route:setup (testplan proof): pass | pass | C_led_busy (pending), C_led_outne (pending) |
| **REQ-37** The 25 MHz clock input is on pin C3. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-38** sfp_tx_disable is driven to constant 1. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-39** No GT transceiver channel is used. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-40** Reset sets both FIFOs empty, filter history zero, SAT_COUNT 0, SAMPLES_DONE 0, STATUS 0, CTRL 0. | - | simulation | bench_p4_fir_dsp.test_reset_state (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-41** The design has no reset input pin, each register takes its initial value at FPGA configuration. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-42** The top-level module is p4_fir_dsp_top in rtl/p4_fir_dsp_top.sv. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-43** The register-port core is p4_fir_dsp_core in rtl/p4_fir_dsp_core.sv, in SystemVerilog. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-44** A RUN written while BUSY is 1 is ignored. | - | simulation | bench_p4_fir_dsp.test_run_while_busy_ignored (tag): pass | pass | - |
| **REQ-45** A RUN with more input samples than output FIFO room does not hold BUSY at 1 waiting for room. | - | simulation | bench_p4_fir_dsp.test_fifo_full_and_partial_run (tag): pass; bench_p4_fir_dsp.test_run_while_busy_ignored (tag): pass | pass | - |
| **REQ-46** A RUN with more input samples than output FIFO room processes only as many samples as the output FIFO has room for, leaving the rest in the input FIFO. | - | simulation | bench_p4_fir_dsp.test_fifo_full_and_partial_run (tag): pass | pass | - |
| **REQ-47** SAMPLES_DONE counts only the samples processed. | - | simulation | bench_p4_fir_dsp.test_chunked_random_10000 (tag): pass; bench_p4_fir_dsp.test_fifo_full_and_partial_run (tag): pass; bench_p4_fir_dsp.test_random_ops (tag): pass | pass | - |
| **REQ-48** A RUN drops no sample and overwrites no output. | - | simulation | bench_p4_fir_dsp.test_fifo_full_and_partial_run (tag): pass; bench_p4_fir_dsp.test_random_ops (tag): pass | pass | - |
|  |  | formal | bench_p4_fir_dsp.test_fifo_full_and_partial_run (replan formal->simulation): pass | pass |  |
| **REQ-49** An IN_PUSH while BUSY is accepted if the input FIFO has room. | - | simulation | bench_p4_fir_dsp.test_push_while_busy_same_run (tag): pass; bench_p4_fir_dsp.test_push_every_clock_during_run (tag): pass | pass | - |
| **REQ-50** A sample pushed while BUSY is processed in the same run if it arrives before the input FIFO has been drained. | - | simulation | bench_p4_fir_dsp.test_push_while_busy_same_run (tag): pass; bench_p4_fir_dsp.test_push_every_clock_during_run (tag): pass | pass | - |
| **REQ-51** A sample pushed while BUSY that arrives after the input FIFO has been drained is processed in the next run. | - | simulation | bench_p4_fir_dsp.test_push_every_clock_during_run (tag): pass | pass | - |
| **REQ-52** The datapath clock is 250 MHz, derived from the 25 MHz board clock. | - | analysis | post_route:setup (testplan proof): pass | pass | - |

Artefacts: 27 (27 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-24T10:36:48Z: text changed none; evidence changed none; stale none; added none; removed none.
