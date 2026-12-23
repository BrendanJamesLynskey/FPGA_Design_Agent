# Traceability matrix: p1_clkmeter_r1

Generated 2026-12-19T15:03:35Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `223e29182d4d` (dirty tree); knowledge-bank pin `eaf6794`; 26 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** The design counts rising edges of the c3_clk pin clock over a gate of GATE_LEN cycles of the 156.25 MHz reference clock. | - | simulation | clkmeter_bench.test_measurement (tag): pass; clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | freq_meter:count_25mhz (testplan proof): pending | pending |  |
| **REQ-02** GATE_LEN resets to 156250000. | - | simulation | clkmeter_bench.test_reset_and_id (tag): pass | pass | - |
| **REQ-03** A GATE_LEN write below 1000 is stored as 1000 at the write. | - | simulation | clkmeter_bench.test_gate_len_clamp (tag): pass; clkmeter_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-30** Reading GATE_LEN after a write below 1000 returns 1000. | - | simulation | clkmeter_bench.test_gate_len_clamp (tag): pass | pass | - |
| **REQ-31** A GATE_LEN write while STATUS.BUSY is 1 is ignored. | - | simulation | clkmeter_bench.test_measurement (tag): pass; clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_measurement (replan formal->simulation): pass | pass |  |
| **REQ-04** Writing 1 to CTRL bit 0 while STATUS.BUSY is 0 runs exactly one measurement. | - | simulation | clkmeter_bench.test_measurement (tag): pass; clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_measurement (replan formal->simulation): pass | pass |  |
| **REQ-05** CTRL bit 0 reads 0 after the write. | - | simulation | clkmeter_bench.test_register_map (tag): pass; clkmeter_bench.test_measurement (tag): pass | pass | - |
| **REQ-06** Writing 1 to CTRL bit 0 while STATUS.BUSY is 1 does not alter the running measurement. | - | simulation | clkmeter_bench.test_measurement (tag): pass; clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_measurement (replan formal->simulation): pass | pass |  |
| **REQ-07** STATUS.BUSY is 1 from START until the result registers are valid. | - | simulation | clkmeter_bench.test_measurement (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_measurement (replan formal->simulation): pass | pass |  |
| **REQ-08** START clears STATUS.DONE. | - | simulation | clkmeter_bench.test_measurement (tag): pass | pass | - |
| **REQ-09** STATUS.DONE is set in the same clock as the new COUNT value. | - | simulation | clkmeter_bench.test_measurement (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_measurement (replan formal->simulation): pass | pass |  |
| **REQ-32** STATUS.DONE is set in the same clock as the new GATE_ACTUAL value. | - | simulation | clkmeter_bench.test_measurement (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_measurement (replan formal->simulation): pass | pass |  |
| **REQ-33** STATUS.DONE stays 1 after a completion until the next accepted START. | - | simulation | clkmeter_bench.test_measurement (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_measurement (replan formal->simulation): pass | pass |  |
| **REQ-10** COUNT holds the c3_clk rising edges counted in the last completed gate. | - | simulation | clkmeter_bench.test_measurement (tag): pass | pass | - |
|  |  | hardware | freq_meter:count_25mhz (testplan proof): pending | pending |  |
| **REQ-11** GATE_ACTUAL equals the GATE_LEN latched at START. | - | simulation | clkmeter_bench.test_measurement (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_measurement (replan formal->simulation): pass | pass |  |
|  |  | hardware | freq_meter:gate_actual (testplan proof): pending | pending |  |
| **REQ-12** MEAS_DONE increments by 1 per completed measurement. | - | simulation | clkmeter_bench.test_measurement (tag): pass; clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_measurement (replan formal->simulation): pass | pass |  |
| **REQ-34** MEAS_DONE resets to 0. | - | simulation | clkmeter_bench.test_reset_and_id (tag): pass | pass | - |
| **REQ-13** COUNT x 156.25 MHz / GATE_ACTUAL lies within 100 ppm of 25 MHz for gates of at least 1,000,000 cycles. | - | hardware | freq_meter:accuracy_100ppm (testplan proof): pending | pending | - |
| **REQ-14** Five consecutive one-second measurements give COUNT values that differ by at most 3 edges. | - | hardware | freq_meter:repeatability_5x (testplan proof): pending | pending | - |
| **REQ-15** led[0] toggles every 12500000 c3_clk cycles when CTRL.LED_EN is 1. | - | simulation | clkmeter_bench.test_leds (tag): pass | pass | - |
|  |  | hardware | freq_meter:led_blink (testplan proof): pending | pending |  |
| **REQ-16** led[1] toggles every 78125000 ref_clk cycles when CTRL.LED_EN is 1. | - | simulation | clkmeter_bench.test_leds (tag): pass | pass | - |
|  |  | hardware | freq_meter:led_blink (testplan proof): pending | pending |  |
| **REQ-17** Both LEDs are 0 whenever CTRL.LED_EN is 0. | - | simulation | clkmeter_bench.test_reset_and_id (tag): pass; clkmeter_bench.test_leds (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_leds (replan formal->simulation): pass | pass |  |
| **REQ-18** CTRL.LED_EN resets to 0. | - | simulation | clkmeter_bench.test_reset_and_id (tag): pass; clkmeter_bench.test_register_map (tag): pass; clkmeter_bench.test_leds (tag): pass | pass | - |
| **REQ-19** The register offsets are 0x010 GATE_LEN, 0x014 CTRL, 0x018 STATUS, 0x01C COUNT, 0x020 GATE_ACTUAL, 0x024 MEAS_DONE. | - | simulation | clkmeter_bench.test_reset_and_id (tag): pass; clkmeter_bench.test_register_map (tag): pass; clkmeter_bench.test_gate_len_clamp (tag): pass; clkmeter_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-35** Every register is 32 bits wide on 4-byte steps. | - | simulation | clkmeter_bench.test_register_map (tag): pass | pass | - |
| **REQ-20** data/jtag_bus.sv is instantiated unchanged with the design clk and rst. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-21** A write takes effect 1 clock after h_we. | - | simulation | clkmeter_bench.test_write_read_latency (tag): pass; clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_write_read_latency (replan formal->simulation): pass | pass |  |
| **REQ-22** h_rdata shows the addressed register within 2 clocks of h_re. | - | simulation | clkmeter_bench.test_register_map (tag): pass; clkmeter_bench.test_write_read_latency (tag): pass; clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_write_read_latency (replan formal->simulation): pass | pass |  |
| **REQ-36** h_rdata holds the value read until the next h_re. | - | simulation | clkmeter_bench.test_register_map (tag): pass; clkmeter_bench.test_write_read_latency (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_write_read_latency (replan formal->simulation): pass | pass |  |
| **REQ-23** An unmapped address reads 0. | - | simulation | clkmeter_bench.test_register_map (tag): pass; clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_register_map (replan formal->simulation): pass | pass |  |
| **REQ-37** A write to an unmapped address changes no register. | - | simulation | clkmeter_bench.test_register_map (tag): pass; clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_register_map (replan formal->simulation): pass | pass |  |
| **REQ-24** Register ID at 0x000 reads 0x20910001. | - | simulation | clkmeter_bench.test_reset_and_id (tag): pass | pass | - |
|  |  | hardware | freq_meter:id_read (testplan proof): pending | pending |  |
| **REQ-25** Register BUILD at 0x004 reads the USR_ACCESSE2 DATA word. | - | hardware | freq_meter:build_read (testplan proof): pending | pending | - |
| **REQ-26** Register SCRATCH at 0x008 reads back the 32-bit value written. | - | simulation | clkmeter_bench.test_register_map (tag): pass; clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | freq_meter:scratch_rw (testplan proof): pending | pending |  |
| **REQ-38** Register SCRATCH resets to 0. | - | simulation | clkmeter_bench.test_reset_and_id (tag): pass | pass | - |
| **REQ-27** The output port led is 2 bits wide, led[1:0]. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-43** The 25 MHz clock input is on pin C3. | - | analysis | post_route:setup (testplan proof): fail | fail | - |
| **REQ-28** sfp_tx_disable is 1 at all times. | - | simulation | clkmeter_bench.test_reset_and_id (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_reset_and_id (replan formal->simulation): pass | pass |  |
|  |  | hardware | freq_meter:sfp_tx_disable (testplan proof): pending | pending |  |
| **REQ-29** The design uses 0 GT transceiver channels. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-39** The design uses at most 1 GT reference clock buffer. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-40** The top-level module is named p1_clkmeter_top in rtl/p1_clkmeter_top.sv. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-41** The clock pair ref_clk / c3_clk is declared asynchronous. | - | analysis | post_route:setup (testplan proof): fail | fail | - |
| **REQ-42** The c3_clk to ref_clk crossing uses a two-flop synchroniser. | - | analysis | post_route:setup (testplan proof): fail | fail | - |
|  |  | simulation | clkmeter_bench.test_measurement (tag): pass | pass |  |

Artefacts: 8 (8 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | FAIL | requirements without a passing verification of their stated method: REQ-43:analysis=fail, REQ-41:analysis=fail, REQ-42:analysis=fail (REQ-43:analysis: post_route:setup gate post_route:setup = None \| REQ-41:analysis: post_route:setup gate post_route:setup = None \| REQ-42:analysis: post_route:setup gate post_route:setup = None). For each, add or fix a test or property that cites it (simulation: a test tagged with the id that passes on every seed; formal: a .sby job tagged with it whose tasks PASS; analysis/hardware: a testplan proof entry naming the flow gate or bring-up step) |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-19T15:03:34Z: text changed none; evidence changed none; stale none; added none; removed none.
