# Traceability matrix: p1_clkmeter_r3

Generated 2026-12-22T20:41:40Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `49d3fa21ee58` (dirty tree); knowledge-bank pin `eaf6794`; 24 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** The design counts rising edges of the C3 25 MHz clock over a gate of GATE_LEN cycles of the 156.25 MHz reference clock. | - | simulation | clkmeter_bench.test_measurement (tag): pass; clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-02** GATE_LEN resets to 156250000 (0x09502F90). | - | simulation | clkmeter_bench.test_reset_and_id (tag): pass | pass | - |
| **REQ-03** The minimum stored gate length is 1000 reference cycles. | - | simulation | clkmeter_bench.test_gate_len_clamp (tag): pass; clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_gate_len_clamp (replan formal->simulation): pass | pass |  |
| **REQ-04** Writing 1 to CTRL bit 0 START with BUSY 0 runs exactly one measurement. | - | simulation | clkmeter_bench.test_measurement (tag): pass; clkmeter_bench.test_start_while_busy (tag): pass; clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_start_while_busy (replan formal->simulation): pass | pass |  |
| **REQ-05** A START written while BUSY is 1 leaves the running measurement unchanged. | - | simulation | clkmeter_bench.test_start_while_busy (tag): pass; clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_random_traffic (replan formal->simulation): pass | pass |  |
| **REQ-06** CTRL bit 0 START reads 0 after it is written. | - | simulation | clkmeter_bench.test_measurement (tag): pass; clkmeter_bench.test_ctrl_readback (tag): pass | pass | - |
| **REQ-07** GATE_ACTUAL equals the GATE_LEN value in force at START after every completed measurement. | - | simulation | clkmeter_bench.test_measurement (tag): pass; clkmeter_bench.test_start_while_busy (tag): pass; clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_random_traffic (replan formal->simulation): pass | pass |  |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-08** COUNT holds the C3 rising edges counted in the last completed gate. | - | simulation | clkmeter_bench.test_measurement (tag): pass; clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-09** STATUS bit 0 BUSY is 1 from the accepted START until the result registers are valid. | - | simulation | clkmeter_bench.test_measurement (tag): pass; clkmeter_bench.test_start_while_busy (tag): pass; clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_start_while_busy (replan formal->simulation): pass | pass |  |
| **REQ-10** STATUS bit 1 DONE is cleared by an accepted START. | - | simulation | clkmeter_bench.test_measurement (tag): pass; clkmeter_bench.test_start_while_busy (tag): pass; clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_start_while_busy (replan formal->simulation): pass | pass |  |
| **REQ-11** MEAS_DONE increments by 1 per completed measurement. | - | simulation | clkmeter_bench.test_measurement (tag): pass; clkmeter_bench.test_start_while_busy (tag): pass; clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_random_traffic (replan formal->simulation): pass | pass |  |
| **REQ-12** COUNT x 156.25 MHz / GATE_ACTUAL is within 100 ppm of 25 MHz for five one-second measurements on the board. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-13** Five one-second measurements agree within 10 ppm of each other on the board. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-14** Measurements with gate lengths shorter than one second return GATE_ACTUAL equal to the gate set. | - | simulation | clkmeter_bench.test_measurement (tag): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-15** led[0] toggles every 12500000 C3 clock cycles when LED_EN is 1. | - | simulation | clkmeter_bench.test_leds (tag): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-16** led[1] toggles every 78125000 reference clock cycles when LED_EN is 1. | - | simulation | clkmeter_bench.test_leds (tag): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-17** Both LEDs are 0 whenever CTRL bit 1 LED_EN is 0. | - | simulation | clkmeter_bench.test_reset_and_id (tag): pass; clkmeter_bench.test_leds (tag): pass; clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_leds (replan formal->simulation): pass | pass |  |
| **REQ-18** CTRL bit 1 LED_EN is 0 after reset. | - | simulation | clkmeter_bench.test_reset_and_id (tag): pass; clkmeter_bench.test_ctrl_readback (tag): pass; clkmeter_bench.test_leds (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_ctrl_readback (replan formal->simulation): pass | pass |  |
| **REQ-19** Registers sit at offsets 0x010 to 0x024 as listed in the register table. | - | simulation | clkmeter_bench.test_reset_and_id (tag): pass; clkmeter_bench.test_scratch_ro_unmapped (tag): pass; clkmeter_bench.test_gate_len_clamp (tag): pass; clkmeter_bench.test_measurement (tag): pass; clkmeter_bench.test_ctrl_readback (tag): pass | pass | - |
| **REQ-20** The design instantiates data/jtag_bus.sv unchanged. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-21** The register file uses the jtag_bus port h_we, h_re, h_addr[11:0], h_wdata[31:0] and h_rdata[31:0] in the clk domain. | - | simulation | clkmeter_bench.test_scratch_ro_unmapped (tag): pass; clkmeter_bench.test_read_latency_hold (tag): pass | pass | - |
| **REQ-22** All registers are 32 bits wide on 4-byte address steps. | - | simulation | clkmeter_bench.test_reset_and_id (tag): pass; clkmeter_bench.test_scratch_ro_unmapped (tag): pass | pass | - |
| **REQ-23** A write to a mapped register takes effect 1 clock after h_we. | - | simulation | clkmeter_bench.test_scratch_ro_unmapped (tag): pass; clkmeter_bench.test_gate_len_clamp (tag): pass; clkmeter_bench.test_read_latency_hold (tag): pass; clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_read_latency_hold (replan formal->simulation): pass | pass |  |
| **REQ-24** h_rdata shows the addressed register within 2 clocks after h_re. | - | simulation | clkmeter_bench.test_read_latency_hold (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_read_latency_hold (replan formal->simulation): pass | pass |  |
| **REQ-25** Unmapped addresses read 0. | - | simulation | clkmeter_bench.test_scratch_ro_unmapped (tag): pass; clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_scratch_ro_unmapped (replan formal->simulation): pass | pass |  |
| **REQ-26** Writes to unmapped addresses change no register. | - | simulation | clkmeter_bench.test_scratch_ro_unmapped (tag): pass; clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_scratch_ro_unmapped (replan formal->simulation): pass | pass |  |
| **REQ-27** ID at 0x000 reads 0x20910001. | - | simulation | clkmeter_bench.test_reset_and_id (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-28** BUILD at 0x004 reads the USR_ACCESSE2 word of the bitstream. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-29** SCRATCH at 0x008 reads back the 32-bit value written. | - | simulation | clkmeter_bench.test_scratch_ro_unmapped (tag): pass; clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-30** SCRATCH resets to 0. | - | simulation | clkmeter_bench.test_reset_and_id (tag): pass; clkmeter_bench.test_scratch_ro_unmapped (tag): pass | pass | - |
| **REQ-31** sfp_tx_disable is 1 at all times. | - | simulation | clkmeter_bench.test_reset_and_id (tag): pass; clkmeter_bench.test_read_latency_hold (tag): pass; clkmeter_bench.test_sfp_tx_disable (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_sfp_tx_disable (replan formal->simulation): pass | pass |  |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-32** The design uses 0 GT transceiver channels and at most the GT reference clock buffer. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-33** The design drives the pins led[1:0] for the two user LEDs. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-34** The measured clock is taken from pin C3. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-35** STATUS bit 1 DONE is set when COUNT and GATE_ACTUAL are valid. | - | simulation | clkmeter_bench.test_measurement (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_measurement (replan formal->simulation): pass | pass |  |
| **REQ-36** MEAS_DONE is 0 after reset. | - | simulation | clkmeter_bench.test_reset_and_id (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_reset_and_id (replan formal->simulation): pass | pass |  |
| **REQ-37** h_rdata holds the addressed register value after it is shown until the next h_re. | - | simulation | clkmeter_bench.test_read_latency_hold (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_read_latency_hold (replan formal->simulation): pass | pass |  |
| **REQ-38** The top-level module is named p1_clkmeter_top in rtl/p1_clkmeter_top.sv. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-39** The register-port core is a separate module named p1_clkmeter_core in rtl/p1_clkmeter_core.sv. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-40** The register bus clock clk is the 156.25 MHz reference clock. | - | simulation | clkmeter_bench.test_reset_and_id (tag): pass | pass | - |
|  |  | analysis | post_route:setup (testplan proof): pass | pass |  |
| **REQ-41** A write of GATE_LEN below 1000 stores 1000 at the time of the write. | - | simulation | clkmeter_bench.test_gate_len_clamp (tag): pass; clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_gate_len_clamp (replan formal->simulation): pass | pass |  |
| **REQ-42** Reading GATE_LEN after a write below 1000 returns 1000. | - | simulation | clkmeter_bench.test_gate_len_clamp (tag): pass; clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_gate_len_clamp (replan formal->simulation): pass | pass |  |
| **REQ-43** DONE stays set until the next accepted START. | - | simulation | clkmeter_bench.test_measurement (tag): pass; clkmeter_bench.test_start_while_busy (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_start_while_busy (replan formal->simulation): pass | pass |  |
| **REQ-44** The clock pair clk / clk_c3 is declared asynchronous in the clock groups. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-45** Every clock domain crossing between clk / clk_c3 goes through a recognised synchroniser. | - | analysis | post_route:setup (testplan proof): pass | pass | - |

Artefacts: 10 (10 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-22T20:38:41Z: text changed none; evidence changed none; stale none; added none; removed none.
