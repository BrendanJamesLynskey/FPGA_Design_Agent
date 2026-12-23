# Traceability matrix: p6_glitchfree_mux_r3

Generated 2026-12-23T04:18:11Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `94cd0645f30e` (dirty tree); knowledge-bank pin `eaf6794`; 27 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** Clock A is the 25 MHz C3 clock. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-02** The register bus runs on clk_c3. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-03** Clock B is the 156.25 MHz GT reference clock MGTREFCLK0 divided by B_DIV. | - | hardware | ila_captures (testplan proof): pending | pending | - |
|  |  | analysis | post_route:setup (testplan proof): pass | pass |  |
| **REQ-04** B_DIV is the build-time integer 1 within the interface range 1 to 8. | - | simulation | test_p6_glitchfree_mux_r3_bench.test_reset_values (tag): pass | pass | - |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |
| **REQ-05** Register B_DIV at 0x018 reads 1. | - | simulation | test_p6_glitchfree_mux_r3_bench.test_reset_values (tag): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-06** A glitch-free BUFGCTRL-style multiplexer selects clock A or clock B to drive the muxed domain. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-07** SEL bit 0 at 0x010 is RW, 0 selects clock A, 1 selects clock B, reset value 0. | - | simulation | test_p6_glitchfree_mux_r3_bench.test_reset_values (tag): pass; test_p6_glitchfree_mux_r3_bench.test_switch_basic (tag): pass; test_p6_glitchfree_mux_r3_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-08** STATUS bit 0 SWITCHING is 1 from a SEL change until ACTIVE_SEL equals SEL. | - | simulation | test_p6_glitchfree_mux_r3_bench.test_switch_basic (tag): pass; test_p6_glitchfree_mux_r3_bench.test_sel_during_gate (tag): pass; test_p6_glitchfree_mux_r3_bench.test_sel_follow_latest (tag): pass; test_p6_glitchfree_mux_r3_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-09** STATUS bit 1 ACTIVE_SEL reports the clock actually driving the muxed domain. | - | simulation | test_p6_glitchfree_mux_r3_bench.test_switch_basic (tag): pass; test_p6_glitchfree_mux_r3_bench.test_gate_measure_clock_b (tag): pass; test_p6_glitchfree_mux_r3_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-10** The muxed domain holds a free-running counter incremented by 1 on each muxed clock rising edge. | - | simulation | test_p6_glitchfree_mux_r3_bench.test_switch_basic (tag): pass; test_p6_glitchfree_mux_r3_bench.test_snapshot_and_counter (tag): pass; test_p6_glitchfree_mux_r3_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-11** An independently Gray-coded twin counter is compared with the counter on every muxed clock. | - | simulation | test_p6_glitchfree_mux_r3_bench.test_snapshot_and_counter (testplan proof): pass | pass | - |
|  |  | formal | test_p6_glitchfree_mux_r3_bench.test_snapshot_and_counter (replan formal->simulation): pass | pass |  |
| **REQ-12** Each disagreement between counter twin adds 1 to the error count. | - | simulation | test_p6_glitchfree_mux_r3_bench.test_sel_follow_latest (tag): pass; test_p6_glitchfree_mux_r3_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | test_p6_glitchfree_mux_r3_bench.test_sel_follow_latest (replan formal->simulation): pass | pass |  |
| **REQ-13** Each count that is not exactly the previous count plus 1 adds 1 to the error count. | - | simulation | test_p6_glitchfree_mux_r3_bench.test_sel_follow_latest (tag): pass; test_p6_glitchfree_mux_r3_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | test_p6_glitchfree_mux_r3_bench.test_sel_follow_latest (replan formal->simulation): pass | pass |  |
| **REQ-14** MUX_ERRS reads 0 after 1000 switches. | - | hardware | ila_captures (testplan proof): pending | pending | - |
| **REQ-15** MUX_ERRS at 0x02C is RO. | - | simulation | test_p6_glitchfree_mux_r3_bench.test_scratch_and_unmapped (tag): pass; test_p6_glitchfree_mux_r3_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-16** MUX_ERRS at 0x02C reads the error count of the muxed domain. | - | simulation | test_p6_glitchfree_mux_r3_bench.test_reset_values (tag): pass; test_p6_glitchfree_mux_r3_bench.test_switch_basic (tag): pass; test_p6_glitchfree_mux_r3_bench.test_snapshot_and_counter (tag): pass; test_p6_glitchfree_mux_r3_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-17** Frequency measurement counts muxed clock rising edges over a gate of GATE_LEN C3 cycles. | - | simulation | test_p6_glitchfree_mux_r3_bench.test_gate_measure_clock_a (tag): pass; test_p6_glitchfree_mux_r3_bench.test_gate_measure_clock_b (tag): pass; test_p6_glitchfree_mux_r3_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-18** GATE_LEN at 0x01C is RW with reset value 25000000. | - | simulation | test_p6_glitchfree_mux_r3_bench.test_reset_values (tag): pass; test_p6_glitchfree_mux_r3_bench.test_gate_len_clamp (tag): pass; test_p6_glitchfree_mux_r3_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-19** A GATE_LEN value written below 1000 is stored as 1000. | - | simulation | test_p6_glitchfree_mux_r3_bench.test_gate_len_clamp (tag): pass; test_p6_glitchfree_mux_r3_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-20** Writing 1 to FREQ_CTRL bit 0 START starts a gate. | - | simulation | test_p6_glitchfree_mux_r3_bench.test_gate_measure_clock_a (tag): pass; test_p6_glitchfree_mux_r3_bench.test_sel_during_gate (tag): pass; test_p6_glitchfree_mux_r3_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-21** FREQ_CTRL bit 0 START reads 0 after the write. | - | simulation | test_p6_glitchfree_mux_r3_bench.test_gate_measure_clock_a (tag): pass | pass | - |
| **REQ-22** FREQ_STATUS bit 0 BUSY is 1 during the gate. | - | simulation | test_p6_glitchfree_mux_r3_bench.test_gate_measure_clock_a (tag): pass | pass | - |
| **REQ-23** FREQ_STATUS bit 1 DONE is 1 after the gate ends. | - | simulation | test_p6_glitchfree_mux_r3_bench.test_gate_measure_clock_a (tag): pass | pass | - |
| **REQ-24** DONE stays 1 until the next START, which clears it. | - | simulation | test_p6_glitchfree_mux_r3_bench.test_gate_measure_clock_a (tag): pass | pass | - |
| **REQ-25** A START written while BUSY is 1 is ignored. | - | simulation | test_p6_glitchfree_mux_r3_bench.test_gate_measure_clock_a (tag): pass; test_p6_glitchfree_mux_r3_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-26** FREQ_COUNT at 0x028 holds the edges counted in the last gate. | - | simulation | test_p6_glitchfree_mux_r3_bench.test_gate_measure_clock_a (tag): pass; test_p6_glitchfree_mux_r3_bench.test_gate_measure_clock_b (tag): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-27** A SEL change during a gate is held off until the gate ends. | - | simulation | test_p6_glitchfree_mux_r3_bench.test_sel_during_gate (tag): pass | pass | - |
| **REQ-28** SWITCHING stays 0 until the gate ends when SEL changes during a gate. | - | simulation | test_p6_glitchfree_mux_r3_bench.test_sel_during_gate (tag): pass | pass | - |
| **REQ-29** No switch occurs inside a gate, so FREQ_COUNT is not corrupted by a switch. | - | simulation | test_p6_glitchfree_mux_r3_bench.test_sel_during_gate (tag): pass | pass | - |
|  |  | formal | test_p6_glitchfree_mux_r3_bench.test_sel_during_gate (replan formal->simulation): pass | pass |  |
| **REQ-30** During a switch the muxed clock is stopped for at most 8 clk_c3 cycles. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-55** SWITCHING returns to 0 once ACTIVE_SEL equals SEL. | - | simulation | test_p6_glitchfree_mux_r3_bench.test_switch_basic (tag): pass; test_p6_glitchfree_mux_r3_bench.test_sel_follow_latest (tag): pass; test_p6_glitchfree_mux_r3_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-31** No count is made while the muxed clock is stopped. | - | simulation | test_p6_glitchfree_mux_r3_bench.test_snapshot_and_counter (tag): pass | pass | - |
| **REQ-32** The muxed-domain counter is not reset by a switch. | - | simulation | test_p6_glitchfree_mux_r3_bench.test_switch_basic (tag): pass; test_p6_glitchfree_mux_r3_bench.test_snapshot_and_counter (tag): pass | pass | - |
|  |  | formal | test_p6_glitchfree_mux_r3_bench.test_snapshot_and_counter (replan formal->simulation): pass | pass |  |
| **REQ-33** MUX_COUNT at 0x030 holds the low 32 bits of the muxed counter at the last SNAPSHOT write. | - | simulation | test_p6_glitchfree_mux_r3_bench.test_snapshot_and_counter (tag): pass; test_p6_glitchfree_mux_r3_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-34** A write to SNAPSHOT at 0x038 of any value latches MUX_COUNT. | - | simulation | test_p6_glitchfree_mux_r3_bench.test_snapshot_and_counter (tag): pass | pass | - |
| **REQ-35** SWITCH_COUNT at 0x034 increments by 1 for each completed change of ACTIVE_SEL. | - | simulation | test_p6_glitchfree_mux_r3_bench.test_switch_basic (tag): pass; test_p6_glitchfree_mux_r3_bench.test_sel_follow_latest (tag): pass; test_p6_glitchfree_mux_r3_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-36** SWITCH_COUNT equals the number of real changes after 1000 random switches. | - | hardware | ila_captures (testplan proof): pending | pending | - |
| **REQ-37** The frequency measurement after every 100th of 1000 random switches completes. | - | hardware | ila_captures (testplan proof): pending | pending | - |
| **REQ-38** data/jtag_bus.sv is used unchanged. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-39** The register port is h_we, h_re, h_addr[11:0], h_wdata[31:0], h_rdata[31:0] in the clk domain. | - | simulation | test_p6_glitchfree_mux_r3_bench.test_reset_values (tag): pass; test_p6_glitchfree_mux_r3_bench.test_scratch_and_unmapped (tag): pass | pass | - |
| **REQ-40** All registers are 32 bits wide at 4-byte steps. | - | simulation | test_p6_glitchfree_mux_r3_bench.test_reset_values (tag): pass; test_p6_glitchfree_mux_r3_bench.test_scratch_and_unmapped (tag): pass; test_p6_glitchfree_mux_r3_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-41** A write takes effect 1 clock after h_we. | - | simulation | test_p6_glitchfree_mux_r3_bench.test_scratch_and_unmapped (tag): pass; test_p6_glitchfree_mux_r3_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-42** h_rdata shows the addressed register within 2 clocks after h_re. | - | simulation | test_p6_glitchfree_mux_r3_bench.test_scratch_and_unmapped (tag): pass; test_p6_glitchfree_mux_r3_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | test_p6_glitchfree_mux_r3_bench.test_random_traffic (replan formal->simulation): pass | pass |  |
| **REQ-43** h_rdata holds the value until the next read. | - | simulation | test_p6_glitchfree_mux_r3_bench.test_scratch_and_unmapped (tag): pass; test_p6_glitchfree_mux_r3_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-44** Unmapped addresses read 0. | - | simulation | test_p6_glitchfree_mux_r3_bench.test_scratch_and_unmapped (tag): pass; test_p6_glitchfree_mux_r3_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-45** Writes to unmapped addresses are ignored. | - | simulation | test_p6_glitchfree_mux_r3_bench.test_scratch_and_unmapped (tag): pass; test_p6_glitchfree_mux_r3_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-46** ID at 0x000 reads 0x20960001. | - | simulation | test_p6_glitchfree_mux_r3_bench.test_reset_values (tag): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-47** BUILD at 0x004 reads the USR_ACCESSE2 word. | - | hardware | ila_captures (testplan proof): pending | pending | - |
| **REQ-48** SCRATCH at 0x008 reads back the 32 bits written. | - | simulation | test_p6_glitchfree_mux_r3_bench.test_scratch_and_unmapped (tag): pass; test_p6_glitchfree_mux_r3_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-49** SCRATCH resets to 0. | - | simulation | test_p6_glitchfree_mux_r3_bench.test_reset_values (tag): pass | pass | - |
| **REQ-50** The two user LEDs are the output port led[1:0]. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-51** sfp_tx_disable is 1 at all times. | - | simulation | test_p6_glitchfree_mux_r3_bench.test_reset_values (tag): pass; test_p6_glitchfree_mux_r3_bench.test_random_traffic (testplan proof): pass | pass | - |
|  |  | formal | test_p6_glitchfree_mux_r3_bench.test_random_traffic (replan formal->simulation): pass | pass |  |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-52** The design uses 0 GT transceiver channels. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-53** The registers from 0x010 follow the offsets, access, reset values of the request table. | - | simulation | test_p6_glitchfree_mux_r3_bench.test_reset_values (tag): pass | pass | - |
| **REQ-54** The top-level module is named p6_glitchfree_mux_top in rtl/p6_glitchfree_mux_top.sv. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |

Artefacts: 10 (10 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-23T04:13:04Z: text changed none; evidence changed none; stale none; added none; removed none.
