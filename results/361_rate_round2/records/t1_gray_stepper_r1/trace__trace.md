# Traceability matrix: t1_gray_stepper_r1

Generated 2026-12-23T19:32:05Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `c0b15ae46e98` (dirty tree); knowledge-bank pin `eaf6794`; 31 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** LED[9:0] shows the Gray code BIN ^ (BIN >> 1) of a 10-bit count. | - | simulation | gray_bench.test_gray_walk_up (tag): pass; gray_bench.test_gray_walk_down (tag): pass; gray_bench.test_bin_write (tag): pass; gray_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | gray_bench.test_gray_walk_down (replan formal->simulation): pass | pass |  |
| **REQ-02** One accepted BTNU press steps the count exactly once. | - | simulation | gray_bench.test_button_press (tag): pass; gray_bench.test_debounce_short (tag): pass; gray_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-03** With SW[15] = 1 a step subtracts 1 from the count modulo 1024. | - | simulation | gray_bench.test_gray_walk_down (tag): pass; gray_bench.test_button_press (tag): pass | pass | - |
| **REQ-04** With SW[15] = 0 a step adds 1 to the count modulo 1024. | - | simulation | gray_bench.test_gray_walk_up (tag): pass; gray_bench.test_button_press (tag): pass | pass | - |
| **REQ-05** A BTNU level shorter than DEBOUNCE_CYCLES clocks gives no step. | - | simulation | gray_bench.test_debounce_short (tag): pass | pass | - |
| **REQ-06** AUTO = 1 with RATE = N (N above 0) gives one step every N * TICK_CYCLES clocks. | - | simulation | gray_bench.test_auto_intervals (tag): pass; gray_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-07** RATE = 0 gives no automatic step. | - | simulation | gray_bench.test_auto_rate_zero (tag): pass | pass | - |
| **REQ-08** A button step leaves the interval between automatic steps at N * TICK_CYCLES clocks. | - | simulation | gray_bench.test_button_during_auto (tag): pass | pass | - |
| **REQ-09** A button step during automatic mode adds one step of its own. | - | simulation | gray_bench.test_button_during_auto (tag): pass; gray_bench.test_coincident_press_and_tick (tag): pass; gray_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-10** Exactly one bit of LED[9:0] changes on every step in the up direction, over all 1024 counts including the wrap from 1023 to 0. | - | simulation | gray_bench.test_gray_walk_up (tag): pass | pass | - |
|  |  | formal | gray_bench.test_gray_walk_up (replan formal->simulation): pass | pass |  |
| **REQ-11** Exactly one bit of LED[9:0] changes on every step in the down direction, over all 1024 counts including the wrap from 0 to 1023. | - | simulation | gray_bench.test_gray_walk_down (tag): pass | pass | - |
|  |  | formal | gray_bench.test_gray_walk_down (replan formal->simulation): pass | pass |  |
| **REQ-12** LED[15] is 1 while AUTO is 1 and 0 otherwise. | - | simulation | gray_bench.test_reset_async_and_level (tag): pass; gray_bench.test_gray_walk_up (tag): pass; gray_bench.test_gray_walk_down (tag): pass; gray_bench.test_auto_intervals (tag): pass; gray_bench.test_auto_rate_zero (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-13** LED[14:10] are 0 at all times. | - | simulation | gray_bench.test_gray_walk_up (tag): pass; gray_bench.test_gray_walk_down (tag): pass | pass | - |
|  |  | formal | gray_bench.test_gray_walk_down (replan formal->simulation): pass | pass |  |
| **REQ-14** CPU_RESETN low clears BIN to 0. | - | simulation | gray_bench.test_reset_defaults (tag): pass; gray_bench.test_reset_async_and_level (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-15** CPU_RESETN low clears AUTO to 0. | - | simulation | gray_bench.test_reset_defaults (tag): pass; gray_bench.test_reset_async_and_level (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-16** CPU_RESETN low sets RATE to 250. | - | simulation | gray_bench.test_reset_defaults (tag): pass; gray_bench.test_reset_async_and_level (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-17** CPU_RESETN low clears STEPS to 0. | - | simulation | gray_bench.test_reset_defaults (tag): pass; gray_bench.test_reset_async_and_level (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-18** After reset GRAY reads 0. | - | simulation | gray_bench.test_reset_defaults (tag): pass; gray_bench.test_reset_async_and_level (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-19** CPU_RESETN is an active-low asynchronous input that restarts the running design. | - | simulation | gray_bench.test_reset_async_and_level (tag): pass | pass | - |
|  |  | analysis | post_route:setup (testplan proof): pass | pass |  |
| **REQ-20** GRAY at offset 0x00 reads the 10-bit Gray code of BIN. | - | simulation | gray_bench.test_reset_defaults (tag): pass; gray_bench.test_gray_walk_up (tag): pass; gray_bench.test_bin_write (tag): pass; gray_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-21** BIN at offset 0x01 reads the 10-bit binary count. | - | simulation | gray_bench.test_reset_defaults (tag): pass; gray_bench.test_button_press (tag): pass; gray_bench.test_bin_write (tag): pass; gray_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-22** CTRL at offset 0x02 bit 0 is AUTO, written to turn automatic mode on and off. | - | simulation | gray_bench.test_reset_defaults (tag): pass; gray_bench.test_registers (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-23** CTRL bit 8 is DIR, read-only, and reads SW[15] synchronised. | - | simulation | gray_bench.test_reset_defaults (tag): pass; gray_bench.test_registers (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-24** RATE at offset 0x03 is a 16-bit read-write field with greatest value 65535 ticks. | - | simulation | gray_bench.test_reset_defaults (tag): pass; gray_bench.test_auto_intervals (tag): pass; gray_bench.test_registers (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-25** STEPS at offset 0x04 is a read-only 16-bit count that wraps from 65535 to 0. | - | simulation | gray_bench.test_reset_defaults (tag): pass; gray_bench.test_steps_wrap (tag): pass; gray_bench.test_registers (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-26** Offsets 0x05 to 0x7F read 0. | - | simulation | gray_bench.test_registers (tag): pass | pass | - |
| **REQ-27** Writes to unmapped offsets are ignored. | - | simulation | gray_bench.test_registers (tag): pass | pass | - |
| **REQ-28** A write to BIN does not change STEPS. | - | simulation | gray_bench.test_bin_write (tag): pass | pass | - |
| **REQ-29** Each button step and each automatic step increases STEPS by 1. | - | simulation | gray_bench.test_gray_walk_up (tag): pass; gray_bench.test_button_press (tag): pass; gray_bench.test_auto_intervals (tag): pass; gray_bench.test_button_during_auto (tag): pass; gray_bench.test_steps_wrap (tag): pass; gray_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-30** A button step and an automatic step in the same clock move the count one step. | - | simulation | gray_bench.test_coincident_press_and_tick (tag): pass; gray_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-31** A button step and an automatic step in the same clock increase STEPS by 1. | - | simulation | gray_bench.test_coincident_press_and_tick (tag): pass; gray_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-32** Automatic steps apply SW[15] as direction, up when 0 and down when 1. | - | simulation | gray_bench.test_gray_walk_up (tag): pass; gray_bench.test_gray_walk_down (tag): pass; gray_bench.test_auto_intervals (tag): pass | pass | - |
| **REQ-33** DEBOUNCE_CYCLES is 1000000. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-34** The design ID read over the test shell is the string GRAY. | - | simulation | gray_bench.test_reset_defaults (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-35** The top module is named t1_gray_stepper_top. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-36** The top module has the parameters CLKS_PER_BIT, TIMEOUT_CYCLES, BUILD_STAMP, DEBOUNCE_CYCLES, TICK_CYCLES. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-37** The top-level ports carry the names of the board master XDC. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-38** After reset LED is 0. | - | simulation | gray_bench.test_reset_defaults (tag): pass; gray_bench.test_reset_async_and_level (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-39** GRAY at offset 0x00 is read-only. | - | simulation | gray_bench.test_bin_write (tag): pass; gray_bench.test_registers (tag): pass | pass | - |
| **REQ-40** A write to BIN at offset 0x01 sets the count to wdata[9:0]. | - | simulation | gray_bench.test_bin_write (tag): pass; gray_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-41** Writes to read-only registers or bits are ignored. | - | simulation | gray_bench.test_bin_write (tag): pass; gray_bench.test_registers (tag): pass | pass | - |

Artefacts: 14 (14 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-23T19:16:48Z: text changed none; evidence changed none; stale none; added none; removed none.
