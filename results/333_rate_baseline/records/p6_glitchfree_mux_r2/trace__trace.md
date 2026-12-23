# Traceability matrix: p6_glitchfree_mux_r2

Generated 2026-12-21T12:59:34Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `517003419040` (dirty tree); knowledge-bank pin `eaf6794`; 26 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** Clock A is the 25 MHz C3 clock. | - | analysis | post_route:setup (testplan proof): pending | pending | - |
| **REQ-02** Clock B is the 156.25 MHz MGTREFCLK0 undivided. | - | simulation | p6_mux_bench.test_freq_clock_a (tag): pass; p6_mux_bench.test_freq_clock_b (tag): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-03** Register B_DIV at 0x018 reads 1. | - | simulation | p6_mux_bench.test_reset_defaults (tag): pass; p6_mux_bench.test_read_only_registers (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-04** A glitch-free BUFGCTRL-style mux drives the muxed domain from the clock chosen by SEL. | - | hardware | ila_captures (testplan proof): pending | pending | - |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |
| **REQ-05** SEL at 0x010 is RW. | - | simulation | p6_mux_bench.test_sel_switch (tag): pass; p6_mux_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-05A** SEL bit 0 selects clock A when 0 and clock B when 1. | - | simulation | p6_mux_bench.test_sel_switch (tag): pass; p6_mux_bench.test_freq_clock_b (tag): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-05B** SEL resets to 0. | - | simulation | p6_mux_bench.test_reset_defaults (tag): pass; p6_mux_bench.test_reset_after_activity (tag): pass | pass | - |
| **REQ-06** STATUS at 0x014 bit 0 is SWITCHING. | - | simulation | p6_mux_bench.test_sel_switch (tag): pass; p6_mux_bench.test_sel_write_window (tag): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-06A** STATUS at 0x014 bit 1 is ACTIVE_SEL of the clock actually driving the muxed domain. | - | simulation | p6_mux_bench.test_sel_switch (tag): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-07** The muxed domain holds a free-running counter with an independently coded Gray twin compared on every muxed clock edge. | - | simulation | p6_mux_bench.test_mux_errs_stay_zero (tag): pass | pass | - |
|  |  | formal | p6_mux_bench.test_mux_errs_stay_zero (replan formal->simulation): pass | pass |  |
| **REQ-08** A twin disagreement or a count not equal to previous plus 1 adds 1 to MUX_ERRS. | - | simulation | p6_mux_bench.test_mux_errs_stay_zero (tag): pass | pass | - |
|  |  | formal | p6_mux_bench.test_mux_errs_stay_zero (replan formal->simulation): pass | pass |  |
| **REQ-09** MUX_ERRS stays 0 through 1,000 switches. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-10** Frequency measurement counts muxed-clock rising edges over GATE_LEN C3 cycles. | - | simulation | p6_mux_bench.test_freq_clock_a (tag): pass; p6_mux_bench.test_freq_clock_b (tag): pass; p6_mux_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-11** GATE_LEN at 0x01C is RW. | - | simulation | p6_mux_bench.test_gate_len_rw (tag): pass; p6_mux_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-11A** GATE_LEN resets to 25,000,000. | - | simulation | p6_mux_bench.test_reset_defaults (tag): pass; p6_mux_bench.test_reset_after_activity (tag): pass | pass | - |
| **REQ-12** FREQ_CTRL at 0x020 bit 0 START starts a gate. | - | simulation | p6_mux_bench.test_freq_clock_a (tag): pass | pass | - |
| **REQ-12A** FREQ_CTRL bit 0 START clears itself 1 clock after it is written. | - | simulation | p6_mux_bench.test_freq_clock_a (tag): pass | pass | - |
| **REQ-13** FREQ_STATUS at 0x024 bit 0 is BUSY during the gate. | - | simulation | p6_mux_bench.test_freq_clock_a (tag): pass | pass | - |
| **REQ-13A** FREQ_STATUS bit 1 is DONE after the gate ends. | - | simulation | p6_mux_bench.test_freq_clock_a (tag): pass | pass | - |
| **REQ-14** FREQ_COUNT at 0x028 holds the edges counted in the last gate. | - | simulation | p6_mux_bench.test_freq_clock_a (tag): pass; p6_mux_bench.test_freq_clock_b (tag): pass; p6_mux_bench.test_freq_count_not_cleared (tag): pass; p6_mux_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-15** MUX_ERRS at 0x02C is RO. | - | simulation | p6_mux_bench.test_read_only_registers (tag): pass | pass | - |
| **REQ-15A** MUX_ERRS holds the muxed domain error count. | - | simulation | p6_mux_bench.test_mux_errs_stay_zero (tag): pass | pass | - |
| **REQ-15B** MUX_ERRS saturates at 0xFFFFFFFF. | - | simulation | p6_mux_bench.test_mux_errs_stay_zero (tag): pass | pass | - |
|  |  | formal | p6_mux_bench.test_mux_errs_stay_zero (replan formal->simulation): pass | pass |  |
| **REQ-16** A write to SNAPSHOT at 0x038 latches the low 32 bits of the muxed counter into MUX_COUNT at 0x030. | - | simulation | p6_mux_bench.test_snapshot (tag): pass; p6_mux_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-17** SWITCH_COUNT at 0x034 increments once per real change of ACTIVE_SEL. | - | simulation | p6_mux_bench.test_sel_switch (tag): pass; p6_mux_bench.test_sel_write_window (tag): pass; p6_mux_bench.test_sel_random_switch_count (tag): pass; p6_mux_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-17A** A write of the current SEL value does not start a switch. | - | simulation | p6_mux_bench.test_sel_switch (tag): pass; p6_mux_bench.test_sel_write_window (tag): pass | pass | - |
| **REQ-17B** A write of the current SEL value leaves SWITCH_COUNT unchanged. | - | simulation | p6_mux_bench.test_sel_switch (tag): pass; p6_mux_bench.test_sel_write_window (tag): pass | pass | - |
| **REQ-18** After 1,000 random switches SWITCH_COUNT equals the number of real changes. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-19** jtag_bus from data/jtag_bus.sv is used unchanged. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-20** The register port uses h_we, h_re, h_addr[11:0], h_wdata[31:0], h_rdata[31:0] in the clk domain. | - | simulation | p6_mux_bench.test_scratch_rw (tag): pass; p6_mux_bench.test_bus_read_timing_and_hold (tag): pass | pass | - |
| **REQ-21** All registers are 32 bits at 4-byte steps. | - | simulation | p6_mux_bench.test_reset_defaults (tag): pass; p6_mux_bench.test_scratch_rw (tag): pass; p6_mux_bench.test_read_only_registers (tag): pass | pass | - |
| **REQ-22** A write takes effect 1 clock after h_we. | - | simulation | p6_mux_bench.test_scratch_rw (tag): pass; p6_mux_bench.test_bus_read_timing_and_hold (tag): pass | pass | - |
|  |  | formal | p6_mux_bench.test_scratch_rw (replan formal->simulation): pass | pass |  |
| **REQ-23** h_rdata shows the addressed register within 2 clocks of h_re. | - | simulation | p6_mux_bench.test_bus_read_timing_and_hold (tag): pass | pass | - |
|  |  | formal | p6_mux_bench.test_bus_read_timing_and_hold (replan formal->simulation): pass | pass |  |
| **REQ-23A** h_rdata holds its value until the next h_re. | - | simulation | p6_mux_bench.test_bus_read_timing_and_hold (tag): pass | pass | - |
|  |  | formal | p6_mux_bench.test_bus_read_timing_and_hold (replan formal->simulation): pass | pass |  |
| **REQ-24** Unmapped addresses read 0. | - | simulation | p6_mux_bench.test_unmapped_addresses (tag): pass; p6_mux_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-24A** Writes to unmapped addresses change no register. | - | simulation | p6_mux_bench.test_unmapped_addresses (tag): pass; p6_mux_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-25** ID at 0x000 reads 0x20960001. | - | simulation | p6_mux_bench.test_reset_defaults (tag): pass; p6_mux_bench.test_read_only_registers (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-26** BUILD at 0x004 reads the USR_ACCESSE2 word. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-27** SCRATCH at 0x008 is 32 bits RW. | - | simulation | p6_mux_bench.test_scratch_rw (tag): pass; p6_mux_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-27A** SCRATCH resets to 0. | - | simulation | p6_mux_bench.test_reset_defaults (tag): pass; p6_mux_bench.test_reset_after_activity (tag): pass | pass | - |
| **REQ-28** The two user LEDs are led[1:0]. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-29** sfp_tx_disable is 1 at all times. | - | simulation | p6_mux_bench.test_reset_defaults (tag): pass | pass | - |
|  |  | formal | p6_mux_bench.test_reset_defaults (replan formal->simulation): pass | pass |  |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-30** The design uses 0 GT transceiver channels. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-31** The registers from 0x010 follow the request table of offsets, names and access. | - | simulation | p6_mux_bench.test_reset_defaults (tag): pass; p6_mux_bench.test_read_only_registers (tag): pass; p6_mux_bench.test_gate_len_rw (tag): pass; p6_mux_bench.test_sel_switch (tag): pass | pass | - |
| **REQ-32** The top-level module is p6_glitchfree_mux_top in rtl/p6_glitchfree_mux_top.sv. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-33** FREQ_COUNT is 0 after reset. | - | simulation | p6_mux_bench.test_reset_defaults (tag): pass; p6_mux_bench.test_freq_count_not_cleared (tag): pass; p6_mux_bench.test_reset_after_activity (tag): pass | pass | - |
| **REQ-34** MUX_ERRS is 0 after reset. | - | simulation | p6_mux_bench.test_reset_defaults (tag): pass; p6_mux_bench.test_mux_errs_stay_zero (tag): pass; p6_mux_bench.test_reset_after_activity (tag): pass | pass | - |
| **REQ-35** No event other than reset clears FREQ_COUNT or MUX_ERRS. | - | simulation | p6_mux_bench.test_freq_count_not_cleared (tag): pass; p6_mux_bench.test_random_traffic (tag): pass | pass | - |

Artefacts: 19 (19 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-21T12:48:31Z: text changed none; evidence changed none; stale none; added none; removed none.
