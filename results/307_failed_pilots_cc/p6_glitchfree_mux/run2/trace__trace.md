# Traceability matrix: p6_glitchfree_mux_r2

Generated 2026-12-10T09:43:54Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `0d0260002863` (dirty tree); knowledge-bank pin `eaf6794`; 26 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** ID register at 0x000 reads 0x20960001. | - | simulation | bench_p6_mux.test_reset_defaults (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-02** BUILD register at 0x004 reads the USR_ACCESSE2 word of the bitstream. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-03** SCRATCH at 0x008 reads back the 32-bit value written. | - | simulation | bench_p6_mux.test_scratch_gate_rw (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-04** SCRATCH resets to 0. | - | simulation | bench_p6_mux.test_reset_defaults (tag): pass; bench_p6_mux.test_scratch_gate_rw (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-05** Unmapped addresses read 0. | - | simulation | bench_p6_mux.test_unmapped_and_readonly (tag): pass | pass | - |
|  |  | formal | bench_p6_mux.test_unmapped_and_readonly (replan formal->simulation): pass | pass |  |
| **REQ-06** Writes to unmapped addresses change no register. | - | simulation | bench_p6_mux.test_unmapped_and_readonly (tag): pass | pass | - |
|  |  | formal | bench_p6_mux.test_unmapped_and_readonly (replan formal->simulation): pass | pass |  |
| **REQ-07** A register write takes effect 1 clock after h_we. | - | simulation | bench_p6_mux.test_scratch_gate_rw (tag): pass; bench_p6_mux.test_bus_timing (tag): pass | pass | - |
|  |  | formal | bench_p6_mux.test_bus_timing (replan formal->simulation): pass | pass |  |
| **REQ-08** h_rdata shows the addressed register within 2 clocks after h_re. | - | simulation | bench_p6_mux.test_bus_timing (tag): pass | pass | - |
|  |  | formal | bench_p6_mux.test_bus_timing (replan formal->simulation): pass | pass |  |
| **REQ-09** h_rdata holds the value read until the next h_re. | - | simulation | bench_p6_mux.test_scratch_gate_rw (tag): pass; bench_p6_mux.test_bus_timing (tag): pass | pass | - |
|  |  | formal | bench_p6_mux.test_bus_timing (replan formal->simulation): pass | pass |  |
| **REQ-10** data/jtag_bus.sv is used unmodified. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-11** SEL bit 0 selects clock A when 0. | - | simulation | bench_p6_mux.test_select_switching (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-12** SEL bit 0 selects clock B when 1. | - | simulation | bench_p6_mux.test_select_switching (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-13** SEL resets to 0. | - | simulation | bench_p6_mux.test_reset_defaults (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-14** STATUS.ACTIVE_SEL equals the clock actually driving the muxed domain. | - | simulation | bench_p6_mux.test_select_switching (tag): pass; bench_p6_mux.test_random_switches (tag): pass; bench_p6_mux.test_led_and_sfp (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-15** STATUS.SWITCHING is 1 from a SEL change until ACTIVE_SEL equals SEL. | - | simulation | bench_p6_mux.test_select_switching (tag): pass; bench_p6_mux.test_select_mid_switch_window (tag): pass; bench_p6_mux.test_random_switches (tag): pass | pass | - |
|  |  | formal | bench_p6_mux.test_select_mid_switch_window (replan formal->simulation): pass | pass |  |
| **REQ-16** B_DIV reads a value from 1 to 8 equal to the divide applied to the 156.25 MHz reference. | - | simulation | bench_p6_mux.test_reset_defaults (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-17** The mux is glitch-free: the muxed domain sees no clock pulse shorter than the shorter of the two source half periods. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-18** The muxed-domain counter is compared with its Gray-coded twin on every clock. | - | simulation | bench_p6_mux.test_snapshot (tag): pass; bench_p6_mux.test_random_switches (tag): pass | pass | - |
|  |  | formal | bench_p6_mux.test_snapshot (replan formal->simulation): pass | pass |  |
| **REQ-19** A count that is not exactly previous plus one adds 1 to MUX_ERRS. | - | simulation | bench_p6_mux.test_select_mid_switch_window (tag): pass; bench_p6_mux.test_snapshot (tag): pass; bench_p6_mux.test_random_switches (tag): pass | pass | - |
|  |  | formal | bench_p6_mux.test_random_switches (replan formal->simulation): pass | pass |  |
| **REQ-20** MUX_ERRS stays 0 after 1000 random switches. | - | hardware | uart_tests (testplan proof): pending | pending | - |
|  |  | simulation | bench_p6_mux.test_random_switches (tag): pass | pass |  |
| **REQ-21** SWITCH_COUNT equals the number of real changes of active clock since configuration. | - | simulation | bench_p6_mux.test_select_switching (tag): pass; bench_p6_mux.test_select_mid_switch_window (tag): pass; bench_p6_mux.test_random_switches (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-22** A SEL write of the current value does not increment SWITCH_COUNT. | - | simulation | bench_p6_mux.test_select_switching (tag): pass; bench_p6_mux.test_select_mid_switch_window (tag): pass; bench_p6_mux.test_random_switches (tag): pass | pass | - |
| **REQ-23** A SNAPSHOT write latches the low 32 bits of the muxed counter into MUX_COUNT. | - | simulation | bench_p6_mux.test_snapshot (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-24** GATE_LEN resets to 25000000. | - | simulation | bench_p6_mux.test_reset_defaults (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-25** GATE_LEN reads back the 32-bit value written. | - | simulation | bench_p6_mux.test_scratch_gate_rw (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-26** FREQ_CTRL.START=1 starts a gate of GATE_LEN clk_c3 cycles. | - | simulation | bench_p6_mux.test_freq_gate_clock_a (tag): pass; bench_p6_mux.test_freq_gate_clock_b_and_busy_start (tag): pass; bench_p6_mux.test_freq_gate_short_lengths (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-27** FREQ_CTRL.START clears itself the clock after the write. | - | simulation | bench_p6_mux.test_freq_gate_clock_a (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-28** FREQ_STATUS.BUSY is 1 during the gate. | - | simulation | bench_p6_mux.test_freq_gate_clock_a (tag): pass; bench_p6_mux.test_freq_gate_clock_b_and_busy_start (tag): pass | pass | - |
|  |  | formal | bench_p6_mux.test_freq_gate_clock_a (replan formal->simulation): pass | pass |  |
| **REQ-29** FREQ_STATUS.DONE is 1 after the gate ends until the next START. | - | simulation | bench_p6_mux.test_freq_gate_clock_a (tag): pass; bench_p6_mux.test_freq_gate_clock_b_and_busy_start (tag): pass; bench_p6_mux.test_freq_gate_short_lengths (tag): pass | pass | - |
|  |  | formal | bench_p6_mux.test_freq_gate_clock_a (replan formal->simulation): pass | pass |  |
| **REQ-30** FREQ_COUNT equals the muxed-clock rising edges in the gate, within 1 edge of the ideal value. | - | simulation | bench_p6_mux.test_freq_gate_clock_a (tag): pass; bench_p6_mux.test_freq_gate_clock_b_and_busy_start (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-31** sfp_tx_disable is 1 at all times. | - | simulation | bench_p6_mux.test_reset_defaults (tag): pass; bench_p6_mux.test_select_switching (tag): pass; bench_p6_mux.test_random_switches (tag): pass; bench_p6_mux.test_led_and_sfp (tag): pass | pass | - |
|  |  | formal | bench_p6_mux.test_led_and_sfp (replan formal->simulation): pass | pass |  |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-32** No GT transceiver channel is used. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-33** Every clock domain crossing goes through a recognised synchroniser. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-34** The build meets timing with no unconstrained path other than declared clock-group exceptions. | - | analysis | post_route:setup (testplan proof): pass | pass | - |

Artefacts: 13 (13 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Waiver | Item | Problem |
|---|---|---|
| runs/20261210-075631-6c16/p6_glitchfree_mux_r2/rtl/p6_clk_mux_core.sv:55 | STD-CLK-01 | no owner, no date (YYYY-MM-DD) |
| runs/20261210-075631-6c16/p6_glitchfree_mux_r2/rtl/p6_clk_mux_core.sv:56 | STD-CLK-01 | no owner, no date (YYYY-MM-DD) |
| runs/20261210-075631-6c16/p6_glitchfree_mux_r2/rtl/p6_clk_mux_core.sv:71 | STD-CLK-01 | no owner, no date (YYYY-MM-DD) |
| runs/20261210-075631-6c16/p6_glitchfree_mux_r2/rtl/p6_clk_mux_core.sv:72 | STD-CLK-01 | no owner, no date (YYYY-MM-DD) |

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | FAIL | waivers or justifications without owner, reason or date: runs/20261210-075631-6c16/p6_glitchfree_mux_r2/rtl/p6_clk_mux_core.sv:55 STD-CLK-01: no owner, no date (YYYY-MM-DD), runs/20261210-075631-6c16/p6_glitchfree_mux_r2/rtl/p6_clk_mux_core.sv:56 STD-CLK-01: no owner, no date (YYYY-MM-DD), runs/20261210-075631-6c16/p6_glitchfree_mux_r2/rtl/p6_clk_mux_core.sv:71 STD-CLK-01: no owner, no date (YYYY-MM-DD), runs/20261210-075631-6c16/p6_glitchfree_mux_r2/rtl/p6_clk_mux_core.sv:72 STD-CLK-01: no owner, no date (YYYY-MM-DD). Each needs `owner`, a `reason` of at least a sentence and a `date` (YYYY-MM-DD) |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-10T09:35:23Z: text changed none; evidence changed none; stale none; added none; removed none.
