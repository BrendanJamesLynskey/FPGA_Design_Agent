# Traceability matrix: p4_fir_dsp_r1

Generated 2026-12-19T12:13:37Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `72c1f4b12097` (dirty tree); knowledge-bank pin `eaf6794`; 30 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** The filter has 32 taps with the coefficients of data/coeffs.hex, tap 0 first, 16-bit signed Q1.15. | - | simulation | p4_fir_dsp_r1_bench.test_impulse_and_step (tag): fail | fail | - |
| **REQ-02** Input samples are 16-bit signed two's complement. | - | simulation | p4_fir_dsp_r1_bench.test_impulse_and_step (tag): fail | fail | - |
| **REQ-51** The input sample 0x8000 is read as -32768. | - | simulation | none | missing | - |
| **REQ-03** The datapath uses the symmetry h[k]=h[31-k] so that 16 multipliers are implemented, on DSP48E2 slices. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): fail | fail | - |
| **REQ-04** Each output equals saturate16((sum of h[k]*x[n-k] + 0x4000) >>> 15) with the sum held exactly in 36 bits, bit for bit against the Python model. | - | simulation | p4_fir_dsp_r1_bench.test_impulse_and_step (tag): fail; p4_fir_dsp_r1_bench.test_saturation_count (tag): fail; p4_fir_dsp_r1_bench.test_throughput_one_sample_per_dsp_clock (tag): fail; p4_fir_dsp_r1_bench.test_chunked_10000 (tag): fail; p4_fir_dsp_r1_bench.test_random_traffic (tag): fail | fail | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-05** Samples before the first one read as 0. | - | simulation | p4_fir_dsp_r1_bench.test_impulse_and_step (tag): fail; p4_fir_dsp_r1_bench.test_chunked_10000 (tag): fail; p4_fir_dsp_r1_bench.test_clear_and_leds (tag): fail; p4_fir_dsp_r1_bench.test_random_traffic (tag): fail | fail | - |
| **REQ-06** The datapath accepts one sample per clk_dsp cycle. | - | simulation | p4_fir_dsp_r1_bench.test_throughput_one_sample_per_dsp_clock (tag): fail | fail | - |
| **REQ-07** The datapath meets timing at a clk_dsp of 250 MHz or faster with WNS >= 0. | - | analysis | post_route:setup (testplan proof): fail | fail | - |
| **REQ-08** clk_dsp is generated from the 25 MHz clock on pin C3. | - | analysis | post_route:setup (testplan proof): fail | fail | - |
| **REQ-09** The input FIFO holds 1024 samples. | - | simulation | p4_fir_dsp_r1_bench.test_fifo_capacity_and_full (tag): fail; p4_fir_dsp_r1_bench.test_random_traffic (tag): fail | fail | - |
| **REQ-10** The output FIFO holds 1024 samples. | - | simulation | p4_fir_dsp_r1_bench.test_fifo_capacity_and_full (tag): fail; p4_fir_dsp_r1_bench.test_random_traffic (tag): fail | fail | - |
| **REQ-11** RUN processes every sample in the input FIFO in order. | - | simulation | p4_fir_dsp_r1_bench.test_impulse_and_step (tag): fail; p4_fir_dsp_r1_bench.test_throughput_one_sample_per_dsp_clock (tag): fail; p4_fir_dsp_r1_bench.test_chunked_10000 (tag): fail; p4_fir_dsp_r1_bench.test_random_traffic (tag): fail | fail | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-12** Filter history persists across RUNs until CLEAR, so 10 chunks of 1000 samples give the same outputs as one run of 10000 samples. | - | simulation | p4_fir_dsp_r1_bench.test_chunked_10000 (tag): fail; p4_fir_dsp_r1_bench.test_random_traffic (tag): fail | fail | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-13** SAT_COUNT counts the outputs that saturated since CLEAR. | - | simulation | p4_fir_dsp_r1_bench.test_saturation_count (tag): fail; p4_fir_dsp_r1_bench.test_chunked_10000 (tag): fail; p4_fir_dsp_r1_bench.test_clear_and_leds (tag): fail; p4_fir_dsp_r1_bench.test_random_traffic (tag): fail | fail | - |
| **REQ-14** Registers sit at the offsets 0x010 to 0x024 of the register map. | - | simulation | p4_fir_dsp_r1_bench.test_smoke_reset_values (tag): pass; p4_fir_dsp_r1_bench.test_unmapped_and_ro_writes (tag): pass | pass | - |
| **REQ-15** CTRL bit 0 CLEAR self-clears and empties both FIFOs, zeroes the filter history, SAT_COUNT and SAMPLES_DONE. | - | simulation | p4_fir_dsp_r1_bench.test_busy_behaviour (tag): fail; p4_fir_dsp_r1_bench.test_clear_and_leds (tag): fail; p4_fir_dsp_r1_bench.test_random_traffic (tag): fail | fail | - |
| **REQ-16** CTRL bit 1 RUN self-clears. | - | simulation | p4_fir_dsp_r1_bench.test_busy_behaviour (tag): fail; p4_fir_dsp_r1_bench.test_clear_and_leds (tag): fail; p4_fir_dsp_r1_bench.test_random_traffic (tag): fail | fail | - |
| **REQ-17** A write to IN_PUSH pushes the low 16 bits into the input FIFO. | - | simulation | p4_fir_dsp_r1_bench.test_impulse_and_step (tag): fail; p4_fir_dsp_r1_bench.test_chunked_10000 (tag): fail; p4_fir_dsp_r1_bench.test_fifo_capacity_and_full (tag): fail; p4_fir_dsp_r1_bench.test_random_traffic (tag): fail | fail | - |
| **REQ-18** A read of OUT_POP returns bit 31 = 1 and bits 15:0 = the oldest output and removes it. | - | simulation | p4_fir_dsp_r1_bench.test_impulse_and_step (tag): fail; p4_fir_dsp_r1_bench.test_chunked_10000 (tag): fail; p4_fir_dsp_r1_bench.test_fifo_capacity_and_full (tag): fail; p4_fir_dsp_r1_bench.test_random_traffic (tag): fail | fail | - |
| **REQ-19** A read of OUT_POP on an empty output FIFO returns 0x00000000. | - | simulation | p4_fir_dsp_r1_bench.test_smoke_reset_values (tag): pass; p4_fir_dsp_r1_bench.test_random_traffic (tag): fail | fail | - |
| **REQ-20** STATUS bit 0 is BUSY, bits 15:4 are the input FIFO count 0 to 1024, bits 31:20 are the output FIFO count. | - | simulation | p4_fir_dsp_r1_bench.test_throughput_one_sample_per_dsp_clock (tag): fail; p4_fir_dsp_r1_bench.test_fifo_capacity_and_full (tag): fail; p4_fir_dsp_r1_bench.test_busy_behaviour (tag): fail; p4_fir_dsp_r1_bench.test_clear_and_leds (tag): fail; p4_fir_dsp_r1_bench.test_random_traffic (tag): fail | fail | - |
| **REQ-21** SAMPLES_DONE counts the samples processed since CLEAR. | - | simulation | p4_fir_dsp_r1_bench.test_impulse_and_step (tag): fail; p4_fir_dsp_r1_bench.test_saturation_count (tag): fail; p4_fir_dsp_r1_bench.test_chunked_10000 (tag): fail; p4_fir_dsp_r1_bench.test_clear_and_leds (tag): fail; p4_fir_dsp_r1_bench.test_random_traffic (tag): fail | fail | - |
| **REQ-22** The impulse, step and 10000 random samples in chunks of 1000 with no CLEAR match the Python model bit for bit. | - | simulation | p4_fir_dsp_r1_bench.test_impulse_and_step (tag): fail; p4_fir_dsp_r1_bench.test_chunked_10000 (tag): fail | fail | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-23** data/jtag_bus.sv is instantiated unchanged and the host reaches the registers through it. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): fail | fail | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-24** The register port has h_we, h_re, h_addr[11:0], h_wdata[31:0] and h_rdata[31:0] in the clk domain. | - | simulation | p4_fir_dsp_r1_bench.test_smoke_reset_values (tag): pass; p4_fir_dsp_r1_bench.test_bus_timing_and_scratch (tag): pass | pass | - |
| **REQ-25** All registers are 32 bits wide on 4-byte address steps. | - | simulation | p4_fir_dsp_r1_bench.test_smoke_reset_values (tag): pass; p4_fir_dsp_r1_bench.test_bus_timing_and_scratch (tag): pass; p4_fir_dsp_r1_bench.test_unmapped_and_ro_writes (tag): pass | pass | - |
| **REQ-26** A write takes effect 1 clk after h_we. | - | simulation | p4_fir_dsp_r1_bench.test_bus_timing_and_scratch (tag): pass | pass | - |
|  |  | formal | p4_fir_dsp_r1_bench.test_bus_timing_and_scratch (replan formal->simulation): pass | pass |  |
| **REQ-27** h_rdata shows the addressed register at most 2 clk after h_re. | - | simulation | p4_fir_dsp_r1_bench.test_bus_timing_and_scratch (tag): pass | pass | - |
|  |  | formal | p4_fir_dsp_r1_bench.test_bus_timing_and_scratch (replan formal->simulation): pass | pass |  |
| **REQ-28** Unmapped addresses read 0. | - | simulation | p4_fir_dsp_r1_bench.test_unmapped_and_ro_writes (tag): pass; p4_fir_dsp_r1_bench.test_random_traffic (tag): fail | fail | - |
| **REQ-29** Writes to unmapped addresses change no state. | - | simulation | p4_fir_dsp_r1_bench.test_unmapped_and_ro_writes (tag): pass; p4_fir_dsp_r1_bench.test_random_traffic (tag): fail | fail | - |
| **REQ-30** ID at 0x000 reads 0x20940001. | - | simulation | p4_fir_dsp_r1_bench.test_smoke_reset_values (tag): pass; p4_fir_dsp_r1_bench.test_unmapped_and_ro_writes (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-31** BUILD at 0x004 reads the USR_ACCESSE2 word. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-32** SCRATCH at 0x008 reads back the 32 bits written. | - | simulation | p4_fir_dsp_r1_bench.test_bus_timing_and_scratch (tag): pass; p4_fir_dsp_r1_bench.test_random_traffic (tag): fail | fail | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-33** The two user LEDs are the output port led[1:0]. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): fail | fail | - |
| **REQ-34** The 25 MHz clock input is on pin C3. | - | analysis | post_route:setup (testplan proof): fail | fail | - |
| **REQ-35** sfp_tx_disable, if driven, is 1 at all times. | - | simulation | p4_fir_dsp_r1_bench.test_smoke_reset_values (tag): pass; p4_fir_dsp_r1_bench.test_clear_and_leds (tag): fail | fail | - |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): fail | fail |  |
| **REQ-36** No GT transceiver channel is used. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): fail | fail | - |
| **REQ-37** The build report lists the DSP slices used and the clk_dsp frequency met. | - | analysis | post_route:setup (testplan proof): fail | fail | - |
| **REQ-38** RUN writes the results of the processed samples to the output FIFO. | - | simulation | p4_fir_dsp_r1_bench.test_impulse_and_step (tag): fail; p4_fir_dsp_r1_bench.test_throughput_one_sample_per_dsp_clock (tag): fail; p4_fir_dsp_r1_bench.test_chunked_10000 (tag): fail; p4_fir_dsp_r1_bench.test_fifo_capacity_and_full (tag): fail; p4_fir_dsp_r1_bench.test_busy_behaviour (tag): fail | fail | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-39** RUN starts processing of the input FIFO. | - | simulation | p4_fir_dsp_r1_bench.test_impulse_and_step (tag): fail; p4_fir_dsp_r1_bench.test_busy_behaviour (tag): fail | fail | - |
| **REQ-40** A write to IN_PUSH is ignored when the input FIFO holds 1024 samples. | - | simulation | p4_fir_dsp_r1_bench.test_fifo_capacity_and_full (tag): fail; p4_fir_dsp_r1_bench.test_random_traffic (tag): fail | fail | - |
| **REQ-41** h_rdata holds the value read until the next h_re. | - | simulation | p4_fir_dsp_r1_bench.test_bus_timing_and_scratch (tag): pass | pass | - |
|  |  | formal | p4_fir_dsp_r1_bench.test_bus_timing_and_scratch (replan formal->simulation): pass | pass |  |
| **REQ-42** SCRATCH resets to 0. | - | simulation | p4_fir_dsp_r1_bench.test_smoke_reset_values (tag): pass; p4_fir_dsp_r1_bench.test_bus_timing_and_scratch (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-43** The top-level module is named p4_fir_dsp_top. | - | analysis | none | missing | - |
| **REQ-52** The top-level module is in the file rtl/p4_fir_dsp_top.sv. | - | analysis | none | missing | - |
| **REQ-44** The register-port core is named p4_fir_dsp_core. | - | analysis | none | missing | - |
| **REQ-53** The register-port core is in the file rtl/p4_fir_dsp_core.sv. | - | analysis | none | missing | - |
| **REQ-45** The proposed default names fir32_top, fir_core and regs are not used. | - | analysis | none | missing | - |
| **REQ-46** A run processes at most as many samples as the output FIFO has free entries. | - | simulation | none | missing | - |
| **REQ-54** The samples a run does not process stay in the input FIFO. | - | simulation | none | missing | - |
| **REQ-47** No output is dropped or overwritten when the output FIFO is full. | - | simulation | none | missing | - |
| **REQ-48** The reset is an active-high input rst on the register-port core, not a device reprogram. | - | simulation | none | missing | - |
|  |  | analysis | none | missing |  |
| **REQ-49** After rst both FIFOs are empty, the history is 0, SAT_COUNT is 0, SAMPLES_DONE is 0, STATUS is 0 and CTRL is 0. | - | simulation | none | missing | - |
| **REQ-50** The impulse 0x8000 as the first sample gives the output 0x8000FFE1 at OUT_POP. | - | simulation | none | missing | - |

Artefacts: 11 (11 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | FAIL | requirements without a passing verification of their stated method: REQ-01:simulation=fail, REQ-02:simulation=fail, REQ-51:simulation=missing, REQ-03:analysis=fail, REQ-04:simulation=fail, REQ-05:simulation=fail, REQ-06:simulation=fail, REQ-07:analysis=fail, REQ-08:analysis=fail, REQ-09:simulation=fail, REQ-10:simulation=fail, REQ-11:simulation=fail (+35 more) (REQ-01:simulation: p4_fir_dsp_r1_bench.test_impulse_and_step failed or missing on seed1 \| REQ-02:simulation: p4_fir_dsp_r1_bench.test_impulse_and_step failed or missing on seed1 \| REQ-51:simulation: nothing cites it \| REQ-03:analysis: post_synth:post_synth_resources_in_range gate post_synth:post_synth_resources_in_range = None \| REQ-04:simulation: p4_fir_dsp_r1_bench.test_impulse_and_step failed or missing on seed1; p4_fir_dsp_r1_bench.test_saturation_count failed or missing on seed1; p4_fir_dsp_r1_bench.test_throughput_one_sample_per_dsp_clock failed or missing on seed1; p4_fir_dsp_r1_bench.test_chunked_10000 failed or missing on seed1; p4_fir_dsp_r1_bench.test_random_traffic failed or missing on seed1 \| REQ-05:simulation: p4_fir_dsp_r1_bench.test_impulse_and_step failed or missing on seed1; p4_fir_dsp_r1_bench.test_chunked_10000 failed or missing on seed1; p4_fir_dsp_r1_bench.test_clear_and_leds failed or missing on seed1; p4_fir_dsp_r1_bench.test_random_traffic failed or missing on seed1). For each, add or fix a test or property that cites it (simulation: a test tagged with the id that passes on every seed; formal: a .sby job tagged with it whose tasks PASS; analysis/hardware: a testplan proof entry naming the flow gate or bring-up step) |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | FAIL | requirement text changed since the baseline but its evidence did not: REQ-02. The old evidence was made for the old text: change or re-run the evidence, or re-confirm it in verif/justifications.yaml (reconfirmed: [{requirement, req_hash, owner, reason, date}]) |

Change since baseline 2026-12-19T12:10:47Z: text changed ['REQ-02']; evidence changed none; stale ['REQ-02']; added ['REQ-43', 'REQ-44', 'REQ-45', 'REQ-46', 'REQ-47', 'REQ-48', 'REQ-49', 'REQ-50', 'REQ-51', 'REQ-52', 'REQ-53', 'REQ-54']; removed none.
