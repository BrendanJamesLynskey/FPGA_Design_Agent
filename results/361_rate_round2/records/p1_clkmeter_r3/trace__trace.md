# Traceability matrix: p1_clkmeter_r3

Generated 2026-12-25T01:21:35Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `dd32368c173e` (dirty tree); knowledge-bank pin `eaf6794`; 25 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** COUNT counts the rising edges of the 25 MHz clock on pin C3 over a gate of GATE_LEN cycles of the 156.25 MHz reference clock. | - | simulation | p1_clkmeter_bench.test_measure_counts (tag): pass; p1_clkmeter_bench.test_frequency_formula (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass; p1_clkmeter_struct.test_repeatability (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-02** The 156.25 MHz reference clock is taken from MGTREFCLK0 of the SFP quad through the GT reference clock buffer. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-03** GATE_LEN resets to 156250000 reference cycles. | - | simulation | p1_clkmeter_bench.test_reset_values (tag): pass; p1_clkmeter_bench.test_reset_midway (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-04** A gate length below 1000 reference cycles is never used. | - | simulation | p1_clkmeter_bench.test_gate_len_clamp (tag): pass; p1_clkmeter_bench.test_measure_counts (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p1_clkmeter_bench.test_gate_len_clamp (replan formal->simulation): pass | pass |  |
| **REQ-04b** The minimum gate is 1000 reference cycles. | - | simulation | p1_clkmeter_bench.test_gate_len_clamp (tag): pass; p1_clkmeter_bench.test_measure_counts (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p1_clkmeter_bench.test_gate_len_clamp (replan formal->simulation): pass | pass |  |
| **REQ-05** Writing 1 to CTRL bit 0 START while BUSY is 0 runs exactly one measurement. | - | simulation | p1_clkmeter_bench.test_measure_counts (tag): pass; p1_clkmeter_bench.test_start_while_busy (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p1_clkmeter_bench.test_measure_counts (replan formal->simulation): pass | pass |  |
| **REQ-06** CTRL bit 0 START reads 0 after it is written. | - | simulation | p1_clkmeter_bench.test_unmapped_and_readonly (tag): pass; p1_clkmeter_bench.test_measure_counts (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-07** A write of START while BUSY is 1 has no effect on the running measurement. | - | simulation | p1_clkmeter_bench.test_start_while_busy (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p1_clkmeter_bench.test_start_while_busy (replan formal->simulation): pass | pass |  |
| **REQ-08** STATUS bit 0 BUSY is 1 from the clock after START until the result registers are valid. | - | simulation | p1_clkmeter_bench.test_measure_counts (tag): pass; p1_clkmeter_bench.test_start_while_busy (tag): pass; p1_clkmeter_bench.test_reset_midway (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p1_clkmeter_bench.test_measure_counts (replan formal->simulation): pass | pass |  |
| **REQ-09** STATUS bit 1 DONE is cleared by an accepted START. | - | simulation | p1_clkmeter_bench.test_measure_counts (tag): pass; p1_clkmeter_bench.test_start_while_busy (tag): pass; p1_clkmeter_bench.test_reset_midway (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p1_clkmeter_bench.test_measure_counts (replan formal->simulation): pass | pass |  |
| **REQ-09b** STATUS bit 1 DONE is set in the same clock that BUSY clears. | - | simulation | p1_clkmeter_bench.test_measure_counts (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p1_clkmeter_bench.test_measure_counts (replan formal->simulation): pass | pass |  |
| **REQ-09c** DONE stays set until the next accepted START. | - | simulation | p1_clkmeter_bench.test_unmapped_and_readonly (tag): pass; p1_clkmeter_bench.test_measure_counts (tag): pass; p1_clkmeter_bench.test_start_while_busy (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p1_clkmeter_bench.test_measure_counts (replan formal->simulation): pass | pass |  |
| **REQ-10** COUNT reads the C3 rising edges counted in the last completed gate. | - | simulation | p1_clkmeter_bench.test_measure_counts (tag): pass; p1_clkmeter_bench.test_frequency_formula (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass; p1_clkmeter_struct.test_repeatability (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-11** GATE_ACTUAL equals the GATE_LEN value used for the measurement. | - | simulation | p1_clkmeter_bench.test_gate_len_clamp (tag): pass; p1_clkmeter_bench.test_measure_counts (tag): pass; p1_clkmeter_bench.test_start_while_busy (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass; p1_clkmeter_struct.test_repeatability (tag): pass | pass | - |
|  |  | formal | p1_clkmeter_bench.test_measure_counts (replan formal->simulation): pass | pass |  |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-12** MEAS_DONE increments by 1 on each completed measurement. | - | simulation | p1_clkmeter_bench.test_reset_values (tag): pass; p1_clkmeter_bench.test_measure_counts (tag): pass; p1_clkmeter_bench.test_start_while_busy (tag): pass; p1_clkmeter_bench.test_reset_midway (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p1_clkmeter_bench.test_measure_counts (replan formal->simulation): pass | pass |  |
| **REQ-13** The host-computed frequency COUNT x 156.25 MHz / GATE_ACTUAL is within 100 ppm of 25 MHz for five one-second measurements. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-14** Measurements with gate lengths shorter than one second return COUNT and GATE_ACTUAL that the same formula converts. | - | simulation | p1_clkmeter_bench.test_measure_counts (tag): pass; p1_clkmeter_bench.test_frequency_formula (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-15** Five consecutive one-second readings of the frequency differ from each other by less than 10 ppm. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-16** led[0] toggles every 12500000 cycles of the C3 clock while LED_EN is 1. | - | simulation | p1_clkmeter_bench.test_led_blink (tag): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-17** led[1] toggles every 78125000 cycles of the reference clock while LED_EN is 1. | - | simulation | p1_clkmeter_bench.test_led_blink (tag): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-18** CTRL bit 1 LED_EN = 0 holds both LEDs at 0. | - | simulation | p1_clkmeter_bench.test_reset_values (tag): pass; p1_clkmeter_bench.test_led_blink (tag): pass; p1_clkmeter_bench.test_reset_midway (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p1_clkmeter_bench.test_led_blink (replan formal->simulation): pass | pass |  |
| **REQ-19** LED_EN resets to 0. | - | simulation | p1_clkmeter_bench.test_reset_values (tag): pass; p1_clkmeter_bench.test_led_blink (tag): pass; p1_clkmeter_bench.test_reset_midway (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p1_clkmeter_bench.test_reset_values (replan formal->simulation): pass | pass |  |
| **REQ-19b** Both LEDs are 0 after reset. | - | simulation | p1_clkmeter_bench.test_reset_values (tag): pass; p1_clkmeter_bench.test_led_blink (tag): pass; p1_clkmeter_bench.test_reset_midway (tag): pass | pass | - |
|  |  | formal | p1_clkmeter_bench.test_reset_values (replan formal->simulation): pass | pass |  |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-20** The registers sit at 0x010 GATE_LEN, 0x014 CTRL, 0x018 STATUS, 0x01C COUNT, 0x020 GATE_ACTUAL and 0x024 MEAS_DONE with the access given in the request. | - | simulation | p1_clkmeter_bench.test_reset_values (tag): pass; p1_clkmeter_bench.test_unmapped_and_readonly (tag): pass; p1_clkmeter_bench.test_gate_len_clamp (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-21** data/jtag_bus.sv is used unchanged as the host link. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-22** The register block uses the ports h_we, h_re, h_addr[11:0], h_wdata[31:0] and h_rdata[31:0] in the clk domain. | - | simulation | p1_clkmeter_bench.test_reset_values (tag): pass; p1_clkmeter_bench.test_scratch_rw (tag): pass; p1_clkmeter_bench.test_bus_timing (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-23** A write takes effect 1 clock after h_we. | - | simulation | p1_clkmeter_bench.test_scratch_rw (tag): pass; p1_clkmeter_bench.test_bus_timing (tag): pass; p1_clkmeter_bench.test_start_while_busy (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p1_clkmeter_bench.test_bus_timing (replan formal->simulation): pass | pass |  |
| **REQ-24** h_rdata shows the addressed register within 2 clocks of h_re. | - | simulation | p1_clkmeter_bench.test_bus_timing (tag): pass; p1_clkmeter_bench.test_measure_counts (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p1_clkmeter_bench.test_bus_timing (replan formal->simulation): pass | pass |  |
| **REQ-24b** h_rdata holds the addressed register value after it appears. | - | simulation | p1_clkmeter_bench.test_bus_timing (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p1_clkmeter_bench.test_bus_timing (replan formal->simulation): pass | pass |  |
| **REQ-25** An unmapped address reads 0. | - | simulation | p1_clkmeter_bench.test_reset_values (tag): pass; p1_clkmeter_bench.test_unmapped_and_readonly (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p1_clkmeter_bench.test_unmapped_and_readonly (replan formal->simulation): pass | pass |  |
| **REQ-25b** A write to an unmapped address changes no register. | - | simulation | p1_clkmeter_bench.test_unmapped_and_readonly (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p1_clkmeter_bench.test_unmapped_and_readonly (replan formal->simulation): pass | pass |  |
| **REQ-26** ID at 0x000 reads 0x20910001. | - | simulation | p1_clkmeter_bench.test_reset_values (tag): pass; p1_clkmeter_bench.test_scratch_rw (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-27** BUILD at 0x004 reads the USR_ACCESSE2 word of the bitstream. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-28** SCRATCH at 0x008 reads back the 32-bit value written. | - | simulation | p1_clkmeter_bench.test_scratch_rw (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p1_clkmeter_bench.test_scratch_rw (replan formal->simulation): pass | pass |  |
| **REQ-28b** SCRATCH resets to 0. | - | simulation | p1_clkmeter_bench.test_reset_values (tag): pass; p1_clkmeter_bench.test_scratch_rw (tag): pass; p1_clkmeter_bench.test_reset_midway (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p1_clkmeter_bench.test_reset_values (replan formal->simulation): pass | pass |  |
| **REQ-29** The design drives led[1:0] as the two user LEDs. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-30** sfp_tx_disable is constant 1 at all times. | - | simulation | p1_clkmeter_bench.test_reset_values (tag): pass; p1_clkmeter_bench.test_sfp_constant (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p1_clkmeter_bench.test_sfp_constant (replan formal->simulation): pass | pass |  |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-31** The design instantiates no GT transceiver channel. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-32** The top-level module is named p1_clkmeter_top and sits in rtl/p1_clkmeter_top.sv. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-33** A write of GATE_LEN below 1000 is stored as 1000 at the time of the write. | - | simulation | p1_clkmeter_bench.test_gate_len_clamp (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p1_clkmeter_bench.test_gate_len_clamp (replan formal->simulation): pass | pass |  |
| **REQ-34** A read of GATE_LEN returns the clamped value 1000 after a write below 1000. | - | simulation | p1_clkmeter_bench.test_gate_len_clamp (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p1_clkmeter_bench.test_gate_len_clamp (replan formal->simulation): pass | pass |  |
| **REQ-35** A write of GATE_LEN with value 0 is stored as 1000. | - | simulation | p1_clkmeter_bench.test_gate_len_clamp (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p1_clkmeter_bench.test_gate_len_clamp (replan formal->simulation): pass | pass |  |
| **REQ-36** A write of GATE_LEN while BUSY is 1 is ignored. | - | simulation | p1_clkmeter_bench.test_gate_len_clamp (tag): pass; p1_clkmeter_bench.test_start_while_busy (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p1_clkmeter_bench.test_start_while_busy (replan formal->simulation): pass | pass |  |
| **REQ-37** A write to a read-only register is ignored. | - | simulation | p1_clkmeter_bench.test_scratch_rw (tag): pass; p1_clkmeter_bench.test_unmapped_and_readonly (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p1_clkmeter_bench.test_unmapped_and_readonly (replan formal->simulation): pass | pass |  |
| **REQ-38** The clk_ref domain is declared asynchronous to the clk_25m domain in the timing constraints. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-39** Every signal that crosses from one of the two clock domains into the other passes through a recognised synchroniser. | - | analysis | post_route:setup (testplan proof): pass | pass | - |

Artefacts: 15 (15 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-25T01:20:38Z: text changed none; evidence changed none; stale none; added none; removed none.
