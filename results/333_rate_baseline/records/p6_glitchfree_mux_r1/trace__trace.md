# Traceability matrix: p6_glitchfree_mux_r1

Generated 2026-12-21T04:25:06Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `1b73e95f6818` (dirty tree); knowledge-bank pin `eaf6794`; 25 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** Clock A is the 25 MHz C3 clock. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-02** Clock B is the 156.25 MHz GT reference clock divided by B_DIV, an integer from 1 to 8. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-03** A BUFGCTRL-style glitch-free mux selects between clock A and clock B as the muxed clock. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-04** SEL bit 0 selects clock A when 0 and clock B when 1. | - | simulation | p6_mux_bench.test_switch_basic (tag): pass; p6_mux_bench.test_random_switches (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-05** STATUS bit 1 ACTIVE_SEL shows the clock actually driving the muxed domain. | - | simulation | p6_mux_bench.test_switch_basic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-06** STATUS bit 0 SWITCHING is 1 while a change is in progress and 0 otherwise. | - | simulation | p6_mux_bench.test_switch_basic (tag): pass | pass | - |
| **REQ-07** B_DIV reads the divide applied to the GT reference clock, a value from 1 to 8. | - | simulation | p6_mux_bench.test_a_reset_values (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-08** The muxed domain holds a free-running counter and an independently coded Gray twin, compared on every mux_clk edge. | - | simulation | p6_mux_bench.test_mux_counter_snapshot (tag): pass | pass | - |
| **REQ-09** MUX_ERRS increments on a twin disagreement or when the count differs from the previous count plus one. | - | simulation | p6_mux_bench.test_mux_counter_snapshot (tag): pass; p6_mux_bench.test_random_switches (tag): pass | pass | - |
| **REQ-10** MUX_ERRS is 0 after 1000 random switches. | - | simulation | p6_mux_bench.test_random_switches (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-11** FREQ_CTRL START=1 counts mux_clk rising edges over GATE_LEN clk cycles. | - | simulation | p6_mux_bench.test_freq_measure (tag): pass | pass | - |
| **REQ-12** GATE_LEN is RW. | - | simulation | p6_mux_bench.test_scratch_and_ro (tag): pass; p6_mux_bench.test_freq_measure (tag): pass | pass | - |
| **REQ-13** FREQ_STATUS BUSY is 1 during the gate. | - | simulation | p6_mux_bench.test_freq_measure (tag): pass; p6_mux_bench.test_freq_start_busy (tag): pass | pass | - |
| **REQ-14** FREQ_COUNT holds the edge count of the last gate. | - | simulation | p6_mux_bench.test_freq_measure (tag): pass; p6_mux_bench.test_random_switches (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-15** SWITCH_COUNT increments by 1 per completed change of ACTIVE_SEL. | - | simulation | p6_mux_bench.test_switch_basic (tag): pass; p6_mux_bench.test_switch_queue (tag): pass; p6_mux_bench.test_random_switches (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-16** A write to SNAPSHOT latches the low 32 bits of the muxed counter into MUX_COUNT. | - | simulation | p6_mux_bench.test_mux_counter_snapshot (tag): pass | pass | - |
| **REQ-17** The registers sit at offsets 0x010 to 0x038 with the names, access and meanings of the request. | - | simulation | p6_mux_bench.test_a_reset_values (tag): pass; p6_mux_bench.test_scratch_and_ro (tag): pass | pass | - |
| **REQ-18** jtag_bus from data/jtag_bus.sv is used unchanged as the host register bus. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-19** The design uses the h_we, h_re, h_addr[11:0], h_wdata[31:0] and h_rdata[31:0] port in the clk domain. | - | simulation | p6_mux_bench.test_a_reset_values (tag): pass; p6_mux_bench.test_bus_timing (tag): pass | pass | - |
| **REQ-20** A write takes effect 1 clk cycle after h_we. | - | simulation | p6_mux_bench.test_scratch_and_ro (tag): pass; p6_mux_bench.test_bus_timing (tag): pass | pass | - |
|  |  | formal | p6_mux_bench.test_bus_timing (replan formal->simulation): pass | pass |  |
| **REQ-21** h_rdata shows the addressed register within 2 clk cycles after h_re. | - | simulation | p6_mux_bench.test_bus_timing (tag): pass | pass | - |
|  |  | formal | p6_mux_bench.test_bus_timing (replan formal->simulation): pass | pass |  |
| **REQ-22** Unmapped addresses read 0. | - | simulation | p6_mux_bench.test_unmapped (tag): pass | pass | - |
|  |  | formal | p6_mux_bench.test_unmapped (replan formal->simulation): pass | pass |  |
| **REQ-23** ID at 0x000 reads 0x20960001. | - | simulation | p6_mux_bench.test_a_reset_values (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-24** BUILD at 0x004 reads the USR_ACCESSE2 word. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-25** SCRATCH at 0x008 reads back the 32-bit value written. | - | simulation | p6_mux_bench.test_scratch_and_ro (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-26** The two user LEDs are the output led[1:0]. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-27** sfp_tx_disable is 1 at all times. | - | simulation | p6_mux_bench.test_a_reset_values (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-28** The design uses 0 GT transceiver channels. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-29** The script drives 1000 random switches and measures frequency after every 100th switch. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-30** The top-level module is p6_glitchfree_mux_top in rtl/p6_glitchfree_mux_top.sv. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-31** The register-port core is the module p6_glitchfree_mux_core in rtl/p6_glitchfree_mux_core.sv. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-32** B_DIV is fixed at build time to 1. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
|  |  | simulation | p6_mux_bench.test_a_reset_values (tag): pass | pass |  |
| **REQ-33** Clock B is the GT reference clock undivided. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-34** The B_DIV register reads 1. | - | simulation | p6_mux_bench.test_a_reset_values (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-35** A write to SEL during SWITCHING is queued and not applied immediately. | - | simulation | p6_mux_bench.test_switch_queue (tag): pass | pass | - |
|  |  | formal | p6_mux_bench.test_switch_queue (replan formal->simulation): pass | pass |  |
| **REQ-36** When several SEL writes occur during one switch, the last value written is acted on when that switch ends. | - | simulation | p6_mux_bench.test_switch_queue (tag): pass | pass | - |
|  |  | formal | p6_mux_bench.test_switch_queue (replan formal->simulation): pass | pass |  |
| **REQ-37** The mux does not follow a queued SEL value until the current switch completes. | - | simulation | p6_mux_bench.test_switch_basic (tag): pass; p6_mux_bench.test_switch_queue (tag): pass | pass | - |
| **REQ-38** A switch in progress is never aborted. | - | simulation | p6_mux_bench.test_switch_queue (tag): pass | pass | - |
|  |  | formal | p6_mux_bench.test_switch_queue (replan formal->simulation): pass | pass |  |
| **REQ-39** A SEL write equal to the current selection leaves SWITCH_COUNT unchanged. | - | simulation | p6_mux_bench.test_switch_basic (tag): pass | pass | - |
| **REQ-40** SWITCH_COUNT is 0 at reset. | - | simulation | p6_mux_bench.test_a_reset_values (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-41** GATE_LEN resets to 25000000. | - | simulation | p6_mux_bench.test_a_reset_values (tag): pass | pass | - |
| **REQ-42** SEL resets to 0. | - | simulation | p6_mux_bench.test_a_reset_values (tag): pass | pass | - |
| **REQ-43** SCRATCH resets to 0. | - | simulation | p6_mux_bench.test_a_reset_values (tag): pass | pass | - |
| **REQ-44** A START write while BUSY is 1 is ignored. | - | simulation | p6_mux_bench.test_freq_start_busy (tag): pass | pass | - |
|  |  | formal | p6_mux_bench.test_freq_start_busy (replan formal->simulation): pass | pass |  |
| **REQ-45** A START write while BUSY is 1 does not restart the measurement. | - | simulation | p6_mux_bench.test_freq_start_busy (tag): pass | pass | - |
| **REQ-46** The muxed-domain counter makes no count while the muxed clock is stopped during a switch. | - | simulation | p6_mux_bench.test_mux_counter_snapshot (tag): pass | pass | - |
| **REQ-47** The muxed-domain counter is not reset while the muxed clock is stopped during a switch. | - | simulation | p6_mux_bench.test_mux_counter_snapshot (tag): pass | pass | - |
| **REQ-48** MUX_ERRS does not count while the muxed clock is stopped during a switch. | - | simulation | p6_mux_bench.test_mux_counter_snapshot (tag): pass; p6_mux_bench.test_random_switches (tag): pass | pass | - |
| **REQ-49** FREQ_STATUS DONE is 1 after the gate until the next START. | - | simulation | p6_mux_bench.test_freq_measure (tag): pass | pass | - |
| **REQ-50** FREQ_CTRL bit 0 START reads 0 on the clk cycle after a write of 1 (self-clearing). | - | simulation | p6_mux_bench.test_freq_measure (tag): pass | pass | - |
| **REQ-51** SWITCH_COUNT equals the number of real changes after 1000 switches. | - | simulation | p6_mux_bench.test_random_switches (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-52** Unmapped addresses ignore writes. | - | simulation | p6_mux_bench.test_scratch_and_ro (tag): pass; p6_mux_bench.test_unmapped (tag): pass | pass | - |
|  |  | formal | p6_mux_bench.test_unmapped (replan formal->simulation): pass | pass |  |
| **REQ-53** h_rdata holds the addressed register value after it is shown. | - | simulation | p6_mux_bench.test_bus_timing (tag): pass | pass | - |
|  |  | formal | p6_mux_bench.test_bus_timing (replan formal->simulation): pass | pass |  |

Artefacts: 10 (10 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-21T04:24:14Z: text changed none; evidence changed none; stale none; added none; removed none.
