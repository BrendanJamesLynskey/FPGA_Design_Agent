# Traceability matrix: t1_gray_stepper_r1

Generated 2026-12-21T18:11:17Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `1be09dfe2db1` (dirty tree); knowledge-bank pin `eaf6794`; 28 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** LED[9:0] shows BIN ^ (BIN >> 1) as a 10-bit Gray code. | t1_gray_stepper_top | simulation | gray_bench.test_button_steps (tag): pass; gray_bench.test_random_traffic (tag): pass | pass | C_gray_nonzero (pending) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-02** One accepted BTNU press steps BIN by exactly 1. | t1_gray_stepper_top | simulation | gray_bench.test_button_steps (tag): pass; gray_bench.test_bounce (tag): pass; gray_bench.test_random_traffic (tag): pass | pass | C_btn_high (pending) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-03** With SW[15]=1 a step subtracts 1 from BIN modulo 1024. | - | simulation | gray_bench.test_button_steps (tag): pass; gray_bench.test_dir_and_sw (tag): pass; gray_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-04** With SW[15]=0 a step adds 1 to BIN modulo 1024. | - | simulation | gray_bench.test_button_steps (tag): pass; gray_bench.test_dir_and_sw (tag): pass; gray_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-05** A BTNU level stable for fewer than DEBOUNCE_CYCLES clocks gives no step. | - | simulation | gray_bench.test_debounce_short (tag): pass; gray_bench.test_bounce (tag): pass; gray_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | gray_bench.test_debounce_short (replan formal->simulation): pass | pass |  |
| **REQ-06** A BTNU press with bounce gives exactly one step. | - | simulation | gray_bench.test_bounce (tag): pass; gray_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-07** With AUTO=1 and RATE=N>0 a step occurs every N*TICK_CYCLES clocks. | - | simulation | gray_bench.test_auto_period (tag): pass; gray_bench.test_auto_button_interplay (tag): pass; gray_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-08** With RATE=0 no automatic step occurs. | - | simulation | gray_bench.test_rate_zero (tag): pass; gray_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | gray_bench.test_rate_zero (replan formal->simulation): pass | pass |  |
| **REQ-09** A BTNU step in auto mode leaves the interval between automatic steps at N*TICK_CYCLES clocks. | - | simulation | gray_bench.test_auto_button_interplay (tag): pass; gray_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-10** Each BTNU press in auto mode adds one step besides the automatic steps. | - | simulation | gray_bench.test_auto_period (tag): pass; gray_bench.test_auto_button_interplay (tag): pass; gray_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-11** Every step changes exactly one bit of LED[9:0]. | - | formal | gray_bench.test_steps_wrap_sweep (replan formal->simulation): pass | pass | - |
|  |  | simulation | gray_bench.test_button_steps (tag): pass; gray_bench.test_steps_wrap_sweep (tag): pass | pass |  |
| **REQ-12** The one-bit-change property holds at wrap 1023 to 0 and 0 to 1023. | - | formal | gray_bench.test_steps_wrap_sweep (replan formal->simulation): pass | pass | - |
|  |  | simulation | gray_bench.test_button_steps (tag): pass; gray_bench.test_steps_wrap_sweep (tag): pass | pass |  |
| **REQ-13** The one-bit-change property is checked on all 1024 steps in each direction. | - | simulation | gray_bench.test_steps_wrap_sweep (tag): pass | pass | - |
|  |  | formal | gray_bench.test_steps_wrap_sweep (replan formal->simulation): pass | pass |  |
| **REQ-14** LED[15] is 1 while AUTO is 1 and 0 otherwise. | t1_gray_stepper_top | simulation | gray_bench.test_auto_period (tag): pass; gray_bench.test_rate_zero (tag): pass | pass | C_auto_led (pending) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-15** LED[14:10] are 0 at all times. | t1_gray_stepper_top | simulation | gray_bench.test_steps_wrap_sweep (tag): pass | pass | A_led_mid_zero (pass) |
|  |  | formal | gray_bench.test_steps_wrap_sweep (replan formal->simulation): pass | pass |  |
| **REQ-16** CPU_RESETN low clears BIN to 0. | t1_gray_stepper_top | simulation | gray_bench.test_reset_and_defaults (tag): pass; gray_bench.test_reset_behaviour (tag): pass | pass | A_rst_led_zero (pass) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-17** CPU_RESETN low clears AUTO to 0. | t1_gray_stepper_top | simulation | gray_bench.test_reset_and_defaults (tag): pass; gray_bench.test_reset_behaviour (tag): pass | pass | A_rst_led_zero (pass) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-18** CPU_RESETN low sets RATE to 250. | - | simulation | gray_bench.test_reset_and_defaults (tag): pass; gray_bench.test_reset_behaviour (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-19** CPU_RESETN low clears STEPS to 0. | - | simulation | gray_bench.test_reset_and_defaults (tag): pass; gray_bench.test_reset_behaviour (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-20** CPU_RESETN low clears the tick counter to 0. | - | simulation | gray_bench.test_reset_behaviour (tag): pass | pass | - |
|  |  | formal | gray_bench.test_reset_behaviour (replan formal->simulation): pass | pass |  |
| **REQ-21** CPU_RESETN is active low with asynchronous assertion. | - | simulation | gray_bench.test_reset_behaviour (tag): pass | pass | - |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |
| **REQ-22** The shell reads GRAY at offset 0x00 as the Gray code of BIN with bits [31:10] 0. | - | simulation | gray_bench.test_reset_and_defaults (tag): pass; gray_bench.test_shell_registers (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-23** The shell reads BIN at offset 0x01 with reset value 0 and bits [31:10] 0. | - | simulation | gray_bench.test_reset_and_defaults (tag): pass; gray_bench.test_shell_registers (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-24** A shell write to BIN at offset 0x01 sets BIN to wdata[9:0]. | - | simulation | gray_bench.test_shell_registers (tag): pass; gray_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-25** A shell write to CTRL at offset 0x02 sets AUTO from wdata[0]. | - | simulation | gray_bench.test_auto_period (tag): pass; gray_bench.test_rate_zero (tag): pass; gray_bench.test_shell_registers (tag): pass; gray_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-26** CTRL bit 8 (DIR) reads the synchronised SW[15]. | - | simulation | gray_bench.test_reset_and_defaults (tag): pass; gray_bench.test_button_steps (tag): pass; gray_bench.test_shell_registers (tag): pass; gray_bench.test_dir_and_sw (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-27** CTRL bits other than 0 and 8 read 0. | - | simulation | gray_bench.test_shell_registers (tag): pass | pass | - |
| **REQ-28** The shell writes RATE at offset 0x03 as 16 bits in ms per step with reset value 250. | - | simulation | gray_bench.test_auto_period (tag): pass; gray_bench.test_rate_zero (tag): pass; gray_bench.test_shell_registers (tag): pass; gray_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-29** The shell reads STEPS at offset 0x04 as a 16-bit wrapping count with bits [31:16] 0. | - | simulation | gray_bench.test_reset_and_defaults (tag): pass; gray_bench.test_steps_wrap_sweep (tag): pass; gray_bench.test_shell_registers (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-30** Shell offsets 0x05 to 0x7F read 0. | - | simulation | gray_bench.test_shell_registers (tag): pass; gray_bench.test_shell_protocol (tag): pass | pass | - |
| **REQ-31** Shell writes to offsets 0x05 to 0x7F are ignored. | - | simulation | gray_bench.test_shell_registers (tag): pass; gray_bench.test_shell_protocol (tag): pass | pass | - |
| **REQ-32** Shell writes to GRAY are ignored. | - | simulation | gray_bench.test_shell_registers (tag): pass | pass | - |
| **REQ-33** The shell ID reads the ASCII design ID GRAY. | - | simulation | gray_bench.test_reset_and_defaults (tag): pass; gray_bench.test_shell_protocol (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-34** The shell UART runs at 115200 baud with CLKS_PER_BIT=868 on a 100 MHz clock. | - | simulation | gray_bench.test_shell_protocol (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-35** The shell follows shell/PROTOCOL.md version 1.0. | - | simulation | gray_bench.test_reset_and_defaults (tag): pass; gray_bench.test_shell_protocol (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-36** Each automatic step uses the live synchronised SW[15] read at that step. | - | simulation | gray_bench.test_auto_period (tag): pass; gray_bench.test_dir_and_sw (tag): pass; gray_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-37** When a press and an automatic step fall on the same clock, BIN moves one step. | - | simulation | gray_bench.test_auto_button_interplay (tag): pass; gray_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | gray_bench.test_auto_button_interplay (replan formal->simulation): pass | pass |  |
| **REQ-38** When a press and an automatic step fall on the same clock, STEPS adds 1. | - | simulation | gray_bench.test_auto_button_interplay (tag): pass; gray_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | gray_bench.test_auto_button_interplay (replan formal->simulation): pass | pass |  |
| **REQ-39** A shell write to BIN leaves STEPS unchanged. | - | simulation | gray_bench.test_shell_registers (tag): pass; gray_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | gray_bench.test_shell_registers (replan formal->simulation): pass | pass |  |
| **REQ-40** DEBOUNCE_CYCLES is 1000000 (10 ms at 100 MHz). | - | simulation | gray_bench.test_debounce_short (tag): pass | pass | - |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |
| **REQ-41** TICK_CYCLES is 100000 (1 ms at 100 MHz). | - | simulation | gray_bench.test_auto_period (tag): pass | pass | - |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |
| **REQ-42** TIMEOUT_CYCLES is 100000 and not 100000000. | - | simulation | gray_bench.test_shell_protocol (tag): pass | pass | - |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |
| **REQ-43** The top module is named t1_gray_stepper_top. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-44** Top-level parameters CLKS_PER_BIT, TIMEOUT_CYCLES, BUILD_STAMP, DEBOUNCE_CYCLES, TICK_CYCLES exist. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-45** Top-level port names match the Nexys A7-100T master XDC. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-46** The design meets timing at 100 MHz with non-negative worst slack. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-47** Shell writes to CTRL bit 8 (DIR) are ignored. | - | simulation | gray_bench.test_shell_registers (tag): pass | pass | - |
| **REQ-48** Shell writes to STEPS are ignored. | - | simulation | gray_bench.test_shell_registers (tag): pass | pass | - |
| **REQ-49** CPU_RESETN low clears the rate counter to 0. | - | simulation | gray_bench.test_reset_behaviour (tag): pass | pass | - |
|  |  | formal | gray_bench.test_reset_behaviour (replan formal->simulation): pass | pass |  |
| **REQ-50** CPU_RESETN release is synchronised to CLK100MHZ. | - | simulation | gray_bench.test_reset_behaviour (tag): pass | pass | - |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |

Artefacts: 18 (18 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-21T18:11:16Z: text changed none; evidence changed none; stale none; added none; removed none.
