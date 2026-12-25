# Traceability matrix: p6_glitchfree_mux_r3

Generated 2026-12-25T10:12:07Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `dd32368c173e` (dirty tree); knowledge-bank pin `eaf6794`; 28 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** Clock A is the 25 MHz C3 clock. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-02** Clock B is the 156.25 MHz GT reference clock MGTREFCLK0 divided by a whole number from 1 to 8. | - | hardware | uart_tests (testplan proof): pending | pending | - |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |
| **REQ-03** Register B_DIV reads the applied divide, a value from 1 to 8. | - | simulation | bench_p6_glitchfree_mux.test_reset_values (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-04** A BUFGCTRL-style glitch-free multiplexer selects the clock driving the muxed domain. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-05** SEL bit 0 selects clock A when 0 and clock B when 1. | - | simulation | bench_p6_glitchfree_mux.test_switch_basic (tag): pass; bench_p6_glitchfree_mux.test_reset_midrun (tag): pass; bench_p6_glitchfree_mux.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-32** SEL resets to 0. | - | simulation | bench_p6_glitchfree_mux.test_reset_values (tag): pass; bench_p6_glitchfree_mux.test_reset_midrun (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-06** STATUS bit 0 SWITCHING is 1 while a clock change is in progress. | - | simulation | bench_p6_glitchfree_mux.test_switch_basic (tag): pass; bench_p6_glitchfree_mux.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-07** STATUS bit 1 ACTIVE_SEL shows the clock actually driving the muxed domain. | - | simulation | bench_p6_glitchfree_mux.test_switch_basic (tag): pass; bench_p6_glitchfree_mux.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-08** The muxed domain holds a free-running counter and an independently coded Gray twin compared on every muxed clock. | - | simulation | bench_p6_glitchfree_mux.test_reset_values (tag): pass; bench_p6_glitchfree_mux.test_switch_basic (tag): pass | pass | - |
|  |  | formal | bench_p6_glitchfree_mux.test_switch_basic (replan formal->simulation): pass | pass |  |
| **REQ-09** Each disagreement between counter and twin adds 1 to MUX_ERRS. | - | simulation | bench_p6_glitchfree_mux.test_switch_basic (tag): pass; bench_p6_glitchfree_mux.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bench_p6_glitchfree_mux.test_random_traffic (replan formal->simulation): pass | pass |  |
| **REQ-33** Each count not equal to the previous count plus 1 adds 1 to MUX_ERRS. | - | simulation | bench_p6_glitchfree_mux.test_switch_basic (tag): pass; bench_p6_glitchfree_mux.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bench_p6_glitchfree_mux.test_random_traffic (replan formal->simulation): pass | pass |  |
| **REQ-10** MUX_ERRS stays 0 after 1000 random switches. | - | hardware | uart_tests (testplan proof): pending | pending | - |
|  |  | simulation | bench_p6_glitchfree_mux.test_random_traffic (tag): pass | pass |  |
| **REQ-11** A write of 1 to FREQ_CTRL bit 0 starts a gate of GATE_LEN clk_c3 cycles. | - | simulation | bench_p6_glitchfree_mux.test_freq_measure (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-12** FREQ_CTRL bit 0 START reads 0 the clock after it starts a gate. | - | simulation | bench_p6_glitchfree_mux.test_reset_values (tag): pass; bench_p6_glitchfree_mux.test_freq_measure (tag): pass | pass | - |
| **REQ-13** GATE_LEN resets to 25000000. | - | simulation | bench_p6_glitchfree_mux.test_reset_values (tag): pass; bench_p6_glitchfree_mux.test_freq_measure (tag): pass; bench_p6_glitchfree_mux.test_reset_midrun (tag): pass | pass | - |
| **REQ-14** FREQ_STATUS bit 0 BUSY is 1 during the gate. | - | simulation | bench_p6_glitchfree_mux.test_reset_values (tag): pass; bench_p6_glitchfree_mux.test_freq_measure (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-15** FREQ_STATUS bit 1 DONE is 1 after the gate ends and until the next START. | - | simulation | bench_p6_glitchfree_mux.test_reset_values (tag): pass; bench_p6_glitchfree_mux.test_freq_measure (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-16** FREQ_COUNT holds the number of muxed-clock rising edges counted in the last gate. | - | simulation | bench_p6_glitchfree_mux.test_freq_measure (tag): pass; bench_p6_glitchfree_mux.test_snapshot (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-17** SWITCH_COUNT counts the completed changes of the selected clock since configuration. | - | simulation | bench_p6_glitchfree_mux.test_switch_basic (tag): pass; bench_p6_glitchfree_mux.test_queued_sel_writes (tag): pass; bench_p6_glitchfree_mux.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-18** After 1000 random SEL writes SWITCH_COUNT equals the number of real changes of the selection. | - | hardware | uart_tests (testplan proof): pending | pending | - |
|  |  | simulation | bench_p6_glitchfree_mux.test_random_traffic (tag): pass | pass |  |
| **REQ-19** Any write to SNAPSHOT latches the low 32 bits of the muxed counter into MUX_COUNT. | - | simulation | bench_p6_glitchfree_mux.test_snapshot (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-20** The frequency is measured after every 100th switch of the 1000-switch run. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-21** data/jtag_bus.sv is used unchanged as the register bus. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-22** Registers are 32 bits wide at 4-byte address steps. | - | simulation | bench_p6_glitchfree_mux.test_reset_values (tag): pass; bench_p6_glitchfree_mux.test_scratch_id_unmapped (tag): pass | pass | - |
| **REQ-23** A write takes effect 1 clock after h_we. | - | simulation | bench_p6_glitchfree_mux.test_bus_timing (tag): pass | pass | - |
|  |  | formal | bench_p6_glitchfree_mux.test_bus_timing (replan formal->simulation): pass | pass |  |
| **REQ-24** h_rdata shows the addressed register within 2 clocks of h_re. | - | simulation | bench_p6_glitchfree_mux.test_bus_timing (tag): pass | pass | - |
|  |  | formal | bench_p6_glitchfree_mux.test_bus_timing (replan formal->simulation): pass | pass |  |
| **REQ-34** h_rdata keeps the addressed value after it is shown until the next h_re. | - | simulation | bench_p6_glitchfree_mux.test_bus_timing (tag): pass | pass | - |
|  |  | formal | bench_p6_glitchfree_mux.test_bus_timing (replan formal->simulation): pass | pass |  |
| **REQ-25** Unmapped addresses read 0. | - | simulation | bench_p6_glitchfree_mux.test_scratch_id_unmapped (tag): pass; bench_p6_glitchfree_mux.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bench_p6_glitchfree_mux.test_scratch_id_unmapped (replan formal->simulation): pass | pass |  |
| **REQ-35** Writes to unmapped addresses change no register. | - | simulation | bench_p6_glitchfree_mux.test_scratch_id_unmapped (tag): pass; bench_p6_glitchfree_mux.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bench_p6_glitchfree_mux.test_scratch_id_unmapped (replan formal->simulation): pass | pass |  |
| **REQ-26** Register ID at 0x000 reads 0x20960001. | - | simulation | bench_p6_glitchfree_mux.test_reset_values (tag): pass; bench_p6_glitchfree_mux.test_scratch_id_unmapped (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-27** Register BUILD at 0x004 reads the USR_ACCESSE2 word. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-28** Register SCRATCH at 0x008 reads back the value written. | - | simulation | bench_p6_glitchfree_mux.test_scratch_id_unmapped (tag): pass; bench_p6_glitchfree_mux.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-36** Register SCRATCH resets to 0. | - | simulation | bench_p6_glitchfree_mux.test_reset_values (tag): pass; bench_p6_glitchfree_mux.test_scratch_id_unmapped (tag): pass; bench_p6_glitchfree_mux.test_reset_midrun (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-29** The two user LEDs are the output led[1:0]. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-30** sfp_tx_disable is 1 at all times. | - | simulation | bench_p6_glitchfree_mux.test_reset_values (tag): pass; bench_p6_glitchfree_mux.test_switch_basic (tag): pass | pass | - |
|  |  | formal | bench_p6_glitchfree_mux.test_reset_values (replan formal->simulation): pass | pass |  |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-31** The design uses 0 GT transceiver channels. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-37** The top-level module is p6_glitchfree_mux_top in rtl/p6_glitchfree_mux_top.sv. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-38** A SEL write while SWITCHING is 1 is queued. | - | simulation | bench_p6_glitchfree_mux.test_queued_sel_writes (tag): pass | pass | - |
|  |  | formal | bench_p6_glitchfree_mux.test_queued_sel_writes (replan formal->simulation): pass | pass |  |
| **REQ-41** When several SEL writes arrive while SWITCHING is 1, the last value written wins. | - | simulation | bench_p6_glitchfree_mux.test_queued_sel_writes (tag): pass | pass | - |
|  |  | formal | bench_p6_glitchfree_mux.test_queued_sel_writes (replan formal->simulation): pass | pass |  |
| **REQ-42** The queued SEL value is acted on when the current switch ends. | - | simulation | bench_p6_glitchfree_mux.test_queued_sel_writes (tag): pass | pass | - |
|  |  | formal | bench_p6_glitchfree_mux.test_queued_sel_writes (replan formal->simulation): pass | pass |  |
| **REQ-39** A switch in progress is never aborted. | - | simulation | bench_p6_glitchfree_mux.test_switch_basic (tag): pass; bench_p6_glitchfree_mux.test_queued_sel_writes (tag): pass | pass | - |
|  |  | formal | bench_p6_glitchfree_mux.test_queued_sel_writes (replan formal->simulation): pass | pass |  |
| **REQ-40** A GATE_LEN value below 1000 is stored as 1000, so a GATE_LEN request of 0 gives a gate of 1000 clk_c3 cycles. | - | simulation | bench_p6_glitchfree_mux.test_freq_measure (tag): pass; bench_p6_glitchfree_mux.test_random_traffic (tag): pass | pass | - |

Artefacts: 9 (9 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-25T10:11:49Z: text changed none; evidence changed none; stale none; added none; removed none.
