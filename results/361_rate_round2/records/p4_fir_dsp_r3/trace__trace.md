# Traceability matrix: p4_fir_dsp_r3

Generated 2026-12-25T06:11:29Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `dd32368c173e` (dirty tree); knowledge-bank pin `eaf6794`; 29 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** The filter has 32 taps with the coefficients of data/coeffs.hex, tap 0 first, as 16-bit signed Q1.15 values. | - | simulation | fir_bench.test_filter_signals (tag): pass; fir_bench.test_random_chunked_stream (tag): pass | pass | - |
| **REQ-02** Input samples are 16-bit signed values. | - | simulation | fir_bench.test_filter_signals (tag): pass | pass | - |
| **REQ-03** The datapath multiplies 16 pre-added sample pairs (symmetric halving) on DSP slices. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-04** Each output equals (sum of h[k]*x[n-k] + 0x4000) arithmetic-shifted right by 15, saturated to -32768..32767, with an exact sum. | - | simulation | fir_bench.test_filter_signals (tag): pass; fir_bench.test_saturation (tag): pass; fir_bench.test_random_chunked_stream (tag): pass | pass | - |
|  |  | formal | fir_bench.test_random_chunked_stream (replan formal->simulation): pass | pass |  |
| **REQ-05** Samples before the first sample after CLEAR are 0. | - | simulation | fir_bench.test_reset_midrun (tag): pass; fir_bench.test_filter_signals (tag): pass | pass | - |
| **REQ-06** The datapath accepts one sample per clk_dsp clock. | - | simulation | fir_bench.test_run_busy_semantics (tag): pass; fir_bench.test_random_chunked_stream (tag): pass | pass | - |
| **REQ-07** The clk_dsp datapath meets timing at 250 MHz or faster, derived from the 25 MHz clock by an MMCM. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-08** The input FIFO holds 1024 samples. | - | simulation | fir_bench.test_fifo_capacity_overflow (tag): pass | pass | - |
| **REQ-43** The output FIFO holds 1024 samples. | - | simulation | fir_bench.test_fifo_capacity_overflow (tag): pass | pass | - |
| **REQ-09** RUN processes the samples in the input FIFO in order, putting the results in the output FIFO. | - | simulation | fir_bench.test_filter_signals (tag): pass; fir_bench.test_run_busy_semantics (tag): pass; fir_bench.test_random_chunked_stream (tag): pass; fir_bench.test_random_register_ops (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-10** Filter history is unchanged between runs, so 10 chunks of 1000 samples give the same outputs as one run of 10000 samples. | - | simulation | fir_bench.test_random_chunked_stream (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-11** Outputs match the Python model bit for bit for an impulse, a step, 10000 random samples. | - | simulation | fir_bench.test_filter_signals (tag): pass; fir_bench.test_random_chunked_stream (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-12** SAT_COUNT counts the outputs that saturated since CLEAR. | - | simulation | fir_bench.test_filter_signals (tag): pass; fir_bench.test_saturation (tag): pass; fir_bench.test_random_chunked_stream (tag): pass; fir_bench.test_counter_wrap (tag): pass | pass | - |
| **REQ-13** The registers are at the offsets of the table: CTRL 0x010, IN_PUSH 0x014, OUT_POP 0x018, STATUS 0x01C, SAT_COUNT 0x020, SAMPLES_DONE 0x024. | - | simulation | fir_bench.test_reset_values (tag): pass; fir_bench.test_scratch_unmapped (tag): pass; fir_bench.test_filter_signals (tag): pass; fir_bench.test_random_register_ops (tag): pass | pass | - |
| **REQ-14** CTRL bit 0 CLEAR self-clears after one clock. | - | simulation | fir_bench.test_clear_semantics (tag): pass; fir_bench.test_clear_wins_over_run (tag): pass | pass | - |
| **REQ-44** CLEAR empties both FIFOs. | - | simulation | fir_bench.test_clear_semantics (tag): pass; fir_bench.test_clear_wins_over_run (tag): pass; fir_bench.test_random_register_ops (tag): pass | pass | - |
| **REQ-45** CLEAR zeroes the filter history. | - | simulation | fir_bench.test_clear_semantics (tag): pass | pass | - |
| **REQ-46** CLEAR zeroes SAT_COUNT. | - | simulation | fir_bench.test_clear_semantics (tag): pass; fir_bench.test_clear_wins_over_run (tag): pass | pass | - |
| **REQ-47** CLEAR zeroes SAMPLES_DONE. | - | simulation | fir_bench.test_clear_semantics (tag): pass; fir_bench.test_clear_wins_over_run (tag): pass | pass | - |
| **REQ-15** CTRL bit 1 RUN self-clears after one clock. | - | simulation | fir_bench.test_clear_semantics (tag): pass; fir_bench.test_run_busy_semantics (tag): pass | pass | - |
| **REQ-48** CTRL bit 1 RUN starts processing of the input FIFO. | - | simulation | fir_bench.test_clear_semantics (tag): pass; fir_bench.test_run_busy_semantics (tag): pass | pass | - |
| **REQ-16** IN_PUSH stores the low 16 bits of h_wdata as a sample. | - | simulation | fir_bench.test_filter_signals (tag): pass | pass | - |
| **REQ-49** IN_PUSH ignores the write when the input FIFO holds 1024 samples. | - | simulation | fir_bench.test_fifo_capacity_overflow (tag): pass; fir_bench.test_random_register_ops (tag): pass | pass | - |
| **REQ-17** OUT_POP read with a non-empty output FIFO returns bit 31 = 1 with bits 15:0 = the oldest output. | - | simulation | fir_bench.test_filter_signals (tag): pass; fir_bench.test_random_register_ops (tag): pass; fir_bench.test_read_latency_hold (tag): pass | pass | - |
| **REQ-50** OUT_POP read with a non-empty output FIFO removes the oldest output. | - | simulation | fir_bench.test_filter_signals (tag): pass; fir_bench.test_random_register_ops (tag): pass | pass | - |
| **REQ-18** OUT_POP read returns 0 when the output FIFO is empty. | - | simulation | fir_bench.test_reset_values (tag): pass; fir_bench.test_fifo_capacity_overflow (tag): pass; fir_bench.test_random_register_ops (tag): pass | pass | - |
| **REQ-19** STATUS bit 0 is BUSY. | - | simulation | fir_bench.test_filter_signals (tag): pass; fir_bench.test_run_busy_semantics (tag): pass; fir_bench.test_random_register_ops (tag): pass | pass | - |
| **REQ-51** STATUS bits 15:4 are the input FIFO count 0..1024. | - | simulation | fir_bench.test_filter_signals (tag): pass; fir_bench.test_fifo_capacity_overflow (tag): pass; fir_bench.test_random_register_ops (tag): pass | pass | - |
| **REQ-52** STATUS bits 31:20 are the output FIFO count 0..1024. | - | simulation | fir_bench.test_filter_signals (tag): pass; fir_bench.test_fifo_capacity_overflow (tag): pass; fir_bench.test_random_register_ops (tag): pass | pass | - |
| **REQ-20** SAMPLES_DONE counts the samples processed since CLEAR. | - | simulation | fir_bench.test_filter_signals (tag): pass; fir_bench.test_saturation (tag): pass; fir_bench.test_run_busy_semantics (tag): pass; fir_bench.test_random_chunked_stream (tag): pass; fir_bench.test_random_register_ops (tag): pass; fir_bench.test_counter_wrap (tag): pass | pass | - |
| **REQ-21** The design uses data/jtag_bus.sv unchanged, with its register port in the clk domain. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-22** The register port has h_we, h_re, h_addr[11:0], h_wdata[31:0], h_rdata[31:0], driven directly by the bench. | - | simulation | fir_bench.test_reset_values (tag): pass; fir_bench.test_scratch_unmapped (tag): pass; fir_bench.test_read_latency_hold (tag): pass | pass | - |
| **REQ-23** All registers are 32 bits on 4-byte steps. | - | simulation | fir_bench.test_scratch_unmapped (tag): pass | pass | - |
| **REQ-24** A write takes effect 1 clk clock after h_we. | - | simulation | fir_bench.test_scratch_unmapped (tag): pass; fir_bench.test_read_latency_hold (tag): pass | pass | - |
| **REQ-25** h_rdata shows the addressed register within 2 clk clocks after h_re. | p4_fir_dsp_core | simulation | fir_bench.test_read_latency_hold (tag): pass | pass | A_rdata_hold (pass), C_read_issued (pending) |
|  |  | formal | fir_bench.test_read_latency_hold (replan formal->simulation): pass | pass |  |
| **REQ-53** h_rdata holds the value until the next h_re. | p4_fir_dsp_core | simulation | fir_bench.test_read_latency_hold (tag): pass | pass | A_rdata_hold (pass), C_rdata_hold_window (pending) |
|  |  | formal | fir_bench.test_read_latency_hold (replan formal->simulation): pass | pass |  |
| **REQ-26** Unmapped addresses read 0. | - | simulation | fir_bench.test_scratch_unmapped (tag): pass; fir_bench.test_random_register_ops (tag): pass | pass | - |
| **REQ-54** Writes to unmapped addresses are ignored. | - | simulation | fir_bench.test_scratch_unmapped (tag): pass | pass | - |
| **REQ-27** Register 0x000 ID reads 0x20940001. | - | simulation | fir_bench.test_reset_values (tag): pass; fir_bench.test_read_latency_hold (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-28** Register 0x004 BUILD reads the USR_ACCESS word of the bitstream. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-29** Register 0x008 SCRATCH reads back the value written. | p4_fir_dsp_core | simulation | fir_bench.test_scratch_unmapped (tag): pass; fir_bench.test_random_register_ops (tag): pass | pass | C_scratch_write (pending) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-55** Register 0x008 SCRATCH reads 0 after reset. | - | simulation | fir_bench.test_reset_values (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-30** The two user LEDs are the output port led[1:0]. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-31** The 25 MHz clock input is on pin C3. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-32** sfp_tx_disable is driven to 1 at all times. | - | simulation | fir_bench.test_reset_values (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-33** The design uses no GT transceiver channel. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-34** The top-level module is named p4_fir_dsp_top in rtl/p4_fir_dsp_top.sv. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-35** The register-port core is the module p4_fir_dsp_core in rtl/p4_fir_dsp_core.sv, written in SystemVerilog. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-36** A run that would produce more outputs than the output FIFO has room for processes only as many samples as there is room for, then stops. | - | simulation | fir_bench.test_fifo_capacity_overflow (tag): pass; fir_bench.test_random_register_ops (tag): pass | pass | - |
| **REQ-37** The samples a run did not process stay in the input FIFO. | - | simulation | fir_bench.test_push_while_busy_window (tag): pass; fir_bench.test_fifo_capacity_overflow (tag): pass; fir_bench.test_random_register_ops (tag): pass | pass | - |
| **REQ-38** SAMPLES_DONE counts only the samples processed. | - | simulation | fir_bench.test_push_while_busy_window (tag): pass; fir_bench.test_fifo_capacity_overflow (tag): pass | pass | - |
| **REQ-39** A push while BUSY is accepted if the input FIFO has room. | - | simulation | fir_bench.test_run_busy_semantics (tag): pass; fir_bench.test_push_while_busy_window (tag): pass; fir_bench.test_random_register_ops (tag): pass | pass | - |
| **REQ-61** A sample pushed while BUSY before the input FIFO has been drained is processed in the same run. | - | simulation | fir_bench.test_run_busy_semantics (tag): pass; fir_bench.test_push_while_busy_window (tag): pass | pass | - |
| **REQ-62** A sample pushed while BUSY after the input FIFO has been drained is processed in the next run. | - | simulation | fir_bench.test_run_busy_semantics (tag): pass; fir_bench.test_push_while_busy_window (tag): pass | pass | - |
| **REQ-40** No output is dropped or overwritten in the output FIFO. | - | simulation | fir_bench.test_fifo_capacity_overflow (tag): pass; fir_bench.test_random_register_ops (tag): pass | pass | - |
|  |  | formal | fir_bench.test_fifo_capacity_overflow (replan formal->simulation): pass | pass |  |
| **REQ-41** RUN while BUSY is ignored. | - | simulation | fir_bench.test_run_busy_semantics (tag): pass; fir_bench.test_random_register_ops (tag): pass | pass | - |
| **REQ-42** RUN with an empty input FIFO does nothing and leaves BUSY at 0. | - | simulation | fir_bench.test_run_busy_semantics (tag): pass; fir_bench.test_random_register_ops (tag): pass | pass | - |
| **REQ-56** CLEAR wins over RUN when both are written in the same clock. | - | simulation | fir_bench.test_clear_wins_over_run (tag): pass; fir_bench.test_random_register_ops (tag): pass | pass | - |
| **REQ-57** SAT_COUNT is 32 bits wide. | - | simulation | fir_bench.test_counter_wrap (tag): pass | pass | - |
| **REQ-63** SAT_COUNT wraps to 0 after 0xFFFFFFFF. | - | simulation | fir_bench.test_counter_wrap (tag): pass | pass | - |
| **REQ-58** SAMPLES_DONE is 32 bits wide. | - | simulation | fir_bench.test_counter_wrap (tag): pass | pass | - |
| **REQ-64** SAMPLES_DONE wraps to 0 after 0xFFFFFFFF. | - | simulation | fir_bench.test_counter_wrap (tag): pass | pass | - |
| **REQ-59** After reset both FIFOs are empty, the filter history is zero, SAT_COUNT 0, SAMPLES_DONE 0, STATUS 0, CTRL 0. | - | simulation | fir_bench.test_reset_values (tag): pass; fir_bench.test_reset_midrun (tag): pass | pass | - |
| **REQ-60** The core p4_fir_dsp_core has an active-high rst input port. | - | simulation | fir_bench.test_reset_values (tag): pass; fir_bench.test_reset_midrun (tag): pass | pass | - |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |

Artefacts: 18 (18 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-25T06:04:24Z: text changed none; evidence changed none; stale none; added none; removed none.
