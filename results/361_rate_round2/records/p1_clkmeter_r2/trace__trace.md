# Traceability matrix: p1_clkmeter_r2

Generated 2026-12-24T13:00:32Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `cb8275e74b51` (dirty tree); knowledge-bank pin `eaf6794`; 24 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** COUNT holds the number of clk_25mhz rising edges seen in the last completed gate. | - | simulation | clkmeter_bench.test_measure_basic (tag): pass; clkmeter_bench.test_busy_ignores_writes (tag): pass; clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-02** The gate is counted in cycles of the 156.25 MHz MGTREFCLK0 clock, used as the ruler. | - | simulation | clkmeter_bench.test_measure_basic (tag): pass | pass | - |
|  |  | analysis | post_route:setup (testplan proof): pass | pass |  |
| **REQ-03** GATE_LEN resets to 156250000. | - | simulation | clkmeter_bench.test_reset_defaults (tag): pass; clkmeter_bench.test_reset_midflight (tag): pass | pass | - |
| **REQ-04** GATE_LEN is readable and writable. | - | simulation | clkmeter_bench.test_scratch_gatelen_rw (tag): pass | pass | - |
| **REQ-31** A write of GATE_LEN below 1000 is stored as 1000 (clamped). | - | simulation | clkmeter_bench.test_scratch_gatelen_rw (tag): pass; clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_scratch_gatelen_rw (replan formal->simulation): pass | pass |  |
| **REQ-32** Reading GATE_LEN after a write below 1000 returns 1000. | - | simulation | clkmeter_bench.test_scratch_gatelen_rw (tag): pass | pass | - |
| **REQ-33** A GATE_LEN write while BUSY is 1 is ignored. | - | simulation | clkmeter_bench.test_busy_ignores_writes (tag): pass; clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_busy_ignores_writes (replan formal->simulation): pass | pass |  |
| **REQ-34** GATE_LEN keeps its existing value after a write while BUSY is 1. | - | simulation | clkmeter_bench.test_busy_ignores_writes (tag): pass; clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_busy_ignores_writes (replan formal->simulation): pass | pass |  |
| **REQ-05** A write of 1 to CTRL bit 0 while BUSY is 0 starts exactly one measurement. | p1_clkmeter_core | simulation | clkmeter_bench.test_measure_basic (tag): pass; clkmeter_bench.test_busy_ignores_writes (tag): pass; clkmeter_bench.test_random_traffic (tag): pass | pass | C_ctrl_start (pending) |
|  |  | formal | clkmeter_bench.test_busy_ignores_writes (replan formal->simulation): pass | pass |  |
| **REQ-06** A write of 1 to CTRL bit 0 while BUSY is 1 does not change the running gate. | - | simulation | clkmeter_bench.test_busy_ignores_writes (tag): pass; clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_busy_ignores_writes (replan formal->simulation): pass | pass |  |
| **REQ-07** CTRL bit 0 reads 0 on the clock after a START write. | - | simulation | clkmeter_bench.test_measure_basic (tag): pass | pass | - |
| **REQ-08** GATE_ACTUAL equals the GATE_LEN value latched at START after every completed measurement. | - | simulation | clkmeter_bench.test_measure_basic (tag): pass; clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_measure_basic (replan formal->simulation): pass | pass |  |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-09** STATUS bit 0 is 1 from START until the gate ends, otherwise 0. | - | simulation | clkmeter_bench.test_measure_basic (tag): pass; clkmeter_bench.test_busy_ignores_writes (tag): pass; clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_measure_basic (replan formal->simulation): pass | pass |  |
| **REQ-10** STATUS bit 1 clears when START is accepted. | - | simulation | clkmeter_bench.test_measure_basic (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_measure_basic (replan formal->simulation): pass | pass |  |
| **REQ-35** STATUS bit 1 sets in the same clock that COUNT and GATE_ACTUAL become valid. | - | simulation | clkmeter_bench.test_measure_basic (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_measure_basic (replan formal->simulation): pass | pass |  |
| **REQ-11** MEAS_DONE increments by 1 per completed measurement. | - | simulation | clkmeter_bench.test_measure_basic (tag): pass; clkmeter_bench.test_meas_done_wrap (tag): pass; clkmeter_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-36** MEAS_DONE resets to 0. | - | simulation | clkmeter_bench.test_reset_defaults (tag): pass; clkmeter_bench.test_reset_midflight (tag): pass | pass | - |
| **REQ-37** MEAS_DONE wraps from 0xFFFFFFFF to 0 at 32 bits. | - | simulation | clkmeter_bench.test_meas_done_wrap (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_meas_done_wrap (replan formal->simulation): pass | pass |  |
| **REQ-38** MEAS_DONE is cleared by reset, no other event clears it. | - | simulation | clkmeter_bench.test_reset_defaults (tag): pass; clkmeter_bench.test_reset_midflight (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_reset_midflight (replan formal->simulation): pass | pass |  |
| **REQ-12** COUNT x 156.25 MHz / GATE_ACTUAL is within 100 ppm of 25 MHz on the board for five 1 s measurements. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-39** COUNT x 156.25 MHz / GATE_ACTUAL is within 100 ppm of 25 MHz on the board for gates shorter than 1 s. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-13** Five consecutive 1 s COUNT readings differ by at most 100 counts from each other. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-14** led[0] toggles every 12500000 clk_25mhz cycles while LED_EN is 1. | p1_clkmeter_core | simulation | clkmeter_bench.test_leds (tag): pass | pass | C_led0_hi (pending) |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-15** led[1] toggles every 78125000 refclk cycles while LED_EN is 1. | p1_clkmeter_core | simulation | clkmeter_bench.test_leds (tag): pass | pass | C_led1_hi (pending) |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-16** Both LEDs are 0 while CTRL bit 1 LED_EN is 0. | p1_clkmeter_core | simulation | clkmeter_bench.test_leds (tag): pass; clkmeter_bench.test_reset_midflight (tag): pass | pass | A_led_off (pass), C_led_off_long (pending) |
|  |  | formal | clkmeter_bench.test_leds (replan formal->simulation): pass | pass |  |
| **REQ-17** CTRL bit 1 LED_EN resets to 0, so both LEDs are off after reset. | p1_clkmeter_core | simulation | clkmeter_bench.test_reset_defaults (tag): pass; clkmeter_bench.test_leds (tag): pass; clkmeter_bench.test_reset_midflight (tag): pass | pass | A_led1_rst (pass) |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-18** The register address map is the one in the request, starting at 0x010 for the measurement registers. | - | simulation | clkmeter_bench.test_reset_defaults (tag): pass; clkmeter_bench.test_scratch_gatelen_rw (tag): pass; clkmeter_bench.test_ro_and_unmapped_writes (tag): pass | pass | - |
| **REQ-19** A write to STATUS leaves STATUS unchanged. | - | simulation | clkmeter_bench.test_ro_and_unmapped_writes (tag): pass; clkmeter_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-40** A write to COUNT leaves COUNT unchanged. | - | simulation | clkmeter_bench.test_ro_and_unmapped_writes (tag): pass | pass | - |
| **REQ-41** A write to GATE_ACTUAL leaves GATE_ACTUAL unchanged. | - | simulation | clkmeter_bench.test_ro_and_unmapped_writes (tag): pass | pass | - |
| **REQ-42** A write to MEAS_DONE leaves MEAS_DONE unchanged. | - | simulation | clkmeter_bench.test_ro_and_unmapped_writes (tag): pass | pass | - |
| **REQ-20** data/jtag_bus.sv is instantiated unchanged. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-43** The register port of data/jtag_bus.sv drives the design register port. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-21** The register port is h_we, h_re, h_addr[11:0], h_wdata[31:0], h_rdata[31:0] in the clk domain. | - | simulation | clkmeter_bench.test_reset_defaults (tag): pass; clkmeter_bench.test_scratch_gatelen_rw (tag): pass | pass | - |
| **REQ-22** A write takes effect 1 clock after h_we. | p1_clkmeter_core | simulation | clkmeter_bench.test_scratch_gatelen_rw (tag): pass; clkmeter_bench.test_busy_ignores_writes (tag): pass; clkmeter_bench.test_ro_and_unmapped_writes (tag): pass; clkmeter_bench.test_random_traffic (tag): pass | pass | C_write (pending) |
|  |  | formal | clkmeter_bench.test_scratch_gatelen_rw (replan formal->simulation): pass | pass |  |
| **REQ-23** h_rdata shows the addressed register within 2 clocks after h_re. | p1_clkmeter_core | simulation | clkmeter_bench.test_scratch_gatelen_rw (tag): pass; clkmeter_bench.test_random_traffic (tag): pass | pass | C_read (pending) |
|  |  | formal | clkmeter_bench.test_scratch_gatelen_rw (replan formal->simulation): pass | pass |  |
| **REQ-44** h_rdata holds the addressed register value until the next h_re. | p1_clkmeter_core | simulation | clkmeter_bench.test_scratch_gatelen_rw (tag): pass; clkmeter_bench.test_random_traffic (tag): pass | pass | A_rdata_hold (pass) |
|  |  | formal | clkmeter_bench.test_scratch_gatelen_rw (replan formal->simulation): pass | pass |  |
| **REQ-24** Unmapped addresses read 0. | p1_clkmeter_core | simulation | clkmeter_bench.test_reset_defaults (tag): pass; clkmeter_bench.test_ro_and_unmapped_writes (tag): pass; clkmeter_bench.test_random_traffic (tag): pass | pass | C_unmapped_read (pending) |
|  |  | formal | clkmeter_bench.test_ro_and_unmapped_writes (replan formal->simulation): pass | pass |  |
| **REQ-45** Writes to unmapped addresses are ignored. | - | simulation | clkmeter_bench.test_ro_and_unmapped_writes (tag): pass; clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_ro_and_unmapped_writes (replan formal->simulation): pass | pass |  |
| **REQ-25** ID at 0x000 reads 0x20910001. | - | simulation | clkmeter_bench.test_reset_defaults (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-26** BUILD at 0x004 reads the USR_ACCESS word from the USR_ACCESSE2 primitive. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-27** SCRATCH at 0x008 reads back the 32-bit value written. | - | simulation | clkmeter_bench.test_scratch_gatelen_rw (tag): pass; clkmeter_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-46** SCRATCH resets to 0. | - | simulation | clkmeter_bench.test_reset_defaults (tag): pass; clkmeter_bench.test_reset_midflight (tag): pass | pass | - |
| **REQ-28** The two user LEDs are the board outputs led[1:0]. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-29** sfp_tx_disable is constant 1. | p1_clkmeter_core | simulation | clkmeter_bench.test_reset_defaults (tag): pass; clkmeter_bench.test_structural_sources (tag): pass | pass | A_sfp_const (pass) |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |
| **REQ-30** The design uses 0 GT transceiver channels. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-47** The top-level module is named p1_clkmeter_top in rtl/p1_clkmeter_top.sv. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-48** The clock pair refclk to clk_25mhz is declared asynchronous in the timing constraints. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-50** The crossing from clk_25mhz into refclk goes through a 2-flop synchroniser. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-49** The design has no MMCM, no PLL, no clock mux. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |

Artefacts: 21 (21 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-24T12:59:34Z: text changed none; evidence changed none; stale none; added none; removed none.
