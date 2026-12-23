# Traceability matrix: t1_gray_stepper_r1

Generated 2026-12-22T02:41:53Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `7ae9eb8be45d` (dirty tree); knowledge-bank pin `eaf6794`; 28 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** Each accepted BTNU press takes exactly one step of BIN by +1 modulo 1024 when SW[15]=0. | t1_gray_stepper_top | simulation | gray_stepper_bench.test_button_up (tag): pass; gray_stepper_bench.test_direction_sampling (tag): pass; gray_stepper_bench.test_bounce (tag): pass; gray_stepper_bench.test_button_latency (tag): pass; gray_stepper_bench.test_auto_with_button (tag): pass; gray_stepper_bench.test_gray_sweep_button_up (tag): pass; gray_stepper_bench.test_random_traffic (tag): pass | pass | C_btnu_high (pending) |
| **REQ-02** Each accepted BTNU press takes exactly one step of BIN by -1 modulo 1024 when SW[15]=1. | t1_gray_stepper_top | simulation | gray_stepper_bench.test_button_down (tag): pass; gray_stepper_bench.test_direction_sampling (tag): pass; gray_stepper_bench.test_auto_with_button (tag): pass; gray_stepper_bench.test_gray_sweep_button_down (tag): pass; gray_stepper_bench.test_random_traffic (tag): pass | pass | C_sw15_high (pending) |
| **REQ-03** A BTNU bounce shorter than DEBOUNCE_CYCLES clocks gives 1 step per press. | - | simulation | gray_stepper_bench.test_bounce (tag): pass; gray_stepper_bench.test_button_latency (tag): pass; gray_stepper_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-04** While AUTO is 1 with RATE=N non-zero, a step is taken every N*TICK_CYCLES clocks. | - | simulation | gray_stepper_bench.test_auto_period (tag): pass; gray_stepper_bench.test_auto_rate_change (tag): pass; gray_stepper_bench.test_auto_with_button (tag): pass; gray_stepper_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-05** With RATE=0 no automatic step is taken. | - | simulation | gray_stepper_bench.test_rate_zero (tag): pass; gray_stepper_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-06** A BTNU step in automatic mode adds exactly one step to the count. | - | simulation | gray_stepper_bench.test_auto_with_button (tag): pass | pass | - |
| **REQ-07** A BTNU step in automatic mode leaves the automatic steps exactly N*TICK_CYCLES clocks apart. | - | simulation | gray_stepper_bench.test_auto_with_button (tag): pass | pass | - |
| **REQ-08** On every step exactly one bit of LED[9:0] changes. | t1_gray_stepper_top | formal | gray_stepper_bench.test_gray_sweep_auto_up (replan formal->simulation): pass | pass | C_led_msb (pending) |
|  |  | simulation | gray_stepper_bench.test_gray_sweep_auto_up (tag): pass; gray_stepper_bench.test_gray_sweep_auto_down (tag): pass; gray_stepper_bench.test_gray_sweep_button_up (tag): pass; gray_stepper_bench.test_gray_sweep_button_down (tag): pass; gray_stepper_bench.test_wrap_points (tag): pass | pass |  |
| **REQ-09** Exactly one bit of LED[9:0] changes on the wrap 1023 to 0. | - | formal | gray_stepper_bench.test_wrap_points (replan formal->simulation): pass | pass | - |
|  |  | simulation | gray_stepper_bench.test_gray_sweep_auto_up (tag): pass; gray_stepper_bench.test_gray_sweep_button_up (tag): pass; gray_stepper_bench.test_wrap_points (tag): pass | pass |  |
| **REQ-10** Exactly one bit of LED[9:0] changes on the wrap 0 to 1023. | - | formal | gray_stepper_bench.test_wrap_points (replan formal->simulation): pass | pass | - |
|  |  | simulation | gray_stepper_bench.test_gray_sweep_auto_down (tag): pass; gray_stepper_bench.test_gray_sweep_button_down (tag): pass; gray_stepper_bench.test_wrap_points (tag): pass | pass |  |
| **REQ-11** All 1024 steps in the up direction are checked for a one-bit change of LED[9:0]. | - | simulation | gray_stepper_bench.test_gray_sweep_auto_up (tag): pass; gray_stepper_bench.test_gray_sweep_button_up (tag): pass | pass | - |
|  |  | formal | gray_stepper_bench.test_gray_sweep_button_up (replan formal->simulation): pass | pass |  |
| **REQ-12** All 1024 steps in the down direction are checked for a one-bit change of LED[9:0]. | - | simulation | gray_stepper_bench.test_gray_sweep_auto_down (tag): pass; gray_stepper_bench.test_gray_sweep_button_down (tag): pass | pass | - |
|  |  | formal | gray_stepper_bench.test_gray_sweep_button_down (replan formal->simulation): pass | pass |  |
| **REQ-13** LED[15] equals AUTO. | t1_gray_stepper_top | simulation | gray_stepper_bench.test_power_on_reset (tag): pass; gray_stepper_bench.test_reset_mid_operation (tag): pass; gray_stepper_bench.test_button_up (tag): pass; gray_stepper_bench.test_auto_period (tag): pass; gray_stepper_bench.test_rate_zero (tag): pass; gray_stepper_bench.test_led_outputs (tag): pass; gray_stepper_bench.test_random_traffic (tag): pass | pass | C_led_auto_on (pending), C_led_auto_off (pending) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-14** LED[14:10] are 0. | t1_gray_stepper_top | simulation | gray_stepper_bench.test_power_on_reset (tag): pass; gray_stepper_bench.test_reset_mid_operation (tag): pass; gray_stepper_bench.test_button_up (tag): pass; gray_stepper_bench.test_led_outputs (tag): pass; gray_stepper_bench.test_random_traffic (tag): pass | pass | A_led_gap_zero (pass) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-15** CPU_RESETN low sets BIN to 0. | - | simulation | gray_stepper_bench.test_power_on_reset (tag): pass; gray_stepper_bench.test_reset_mid_operation (tag): pass; gray_stepper_bench.test_async_reset (tag): pass; gray_stepper_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-16** CPU_RESETN low sets AUTO to 0. | - | simulation | gray_stepper_bench.test_power_on_reset (tag): pass; gray_stepper_bench.test_reset_mid_operation (tag): pass; gray_stepper_bench.test_reset_counters (tag): pass; gray_stepper_bench.test_async_reset (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-17** CPU_RESETN low sets RATE to 250. | - | simulation | gray_stepper_bench.test_power_on_reset (tag): pass; gray_stepper_bench.test_reset_mid_operation (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-18** CPU_RESETN low sets STEPS to 0. | - | simulation | gray_stepper_bench.test_power_on_reset (tag): pass; gray_stepper_bench.test_reset_mid_operation (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-19** CPU_RESETN low returns the tick counter to 0. | - | simulation | gray_stepper_bench.test_reset_counters (tag): pass | pass | - |
| **REQ-20** CPU_RESETN low returns the rate counter to 0. | - | simulation | gray_stepper_bench.test_reset_counters (tag): pass | pass | - |
| **REQ-21** CPU_RESETN is an input with active-low polarity that asserts asynchronously with no clock edge needed. | - | simulation | gray_stepper_bench.test_async_reset (tag): pass | pass | - |
|  |  | formal | gray_stepper_bench.test_async_reset (replan formal->simulation): pass | pass |  |
| **REQ-22** The release of CPU_RESETN is synchronised to CLK100MHZ through a 2-flop synchroniser. | - | simulation | gray_stepper_bench.test_async_reset (tag): pass | pass | - |
|  |  | analysis | post_route:setup (testplan proof): pass | pass |  |
| **REQ-23** The shell reads GRAY at offset 0x00 as the Gray code of BIN in bits [9:0] with bits [31:10] 0. | - | simulation | gray_stepper_bench.test_power_on_reset (tag): pass; gray_stepper_bench.test_registers_access (tag): pass; gray_stepper_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-24** The shell reads BIN at offset 0x01 in plain binary in bits [9:0] with bits [31:10] 0. | - | simulation | gray_stepper_bench.test_power_on_reset (tag): pass; gray_stepper_bench.test_registers_access (tag): pass; gray_stepper_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-25** A shell write to BIN sets it to wdata[9:0]. | - | simulation | gray_stepper_bench.test_registers_access (tag): pass; gray_stepper_bench.test_shell_write_latency (tag): pass; gray_stepper_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-26** A shell write to CTRL bit [0] sets AUTO. | - | simulation | gray_stepper_bench.test_auto_rate_change (tag): pass; gray_stepper_bench.test_led_outputs (tag): pass; gray_stepper_bench.test_registers_access (tag): pass; gray_stepper_bench.test_shell_write_latency (tag): pass; gray_stepper_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-27** CTRL bit [8] DIR reads SW[15] synchronised with write access ignored. | - | simulation | gray_stepper_bench.test_direction_sampling (tag): pass; gray_stepper_bench.test_registers_access (tag): pass; gray_stepper_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-28** A shell write to RATE at offset 0x03 sets the 16-bit RATE in bits [15:0] with bits [31:16] reading 0. | - | simulation | gray_stepper_bench.test_auto_rate_change (tag): pass; gray_stepper_bench.test_registers_access (tag): pass; gray_stepper_bench.test_shell_write_latency (tag): pass; gray_stepper_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-29** The shell reads STEPS at offset 0x04 as a 16-bit count in bits [15:0] with bits [31:16] 0. | - | simulation | gray_stepper_bench.test_power_on_reset (tag): pass; gray_stepper_bench.test_button_up (tag): pass; gray_stepper_bench.test_auto_period (tag): pass; gray_stepper_bench.test_registers_access (tag): pass; gray_stepper_bench.test_steps_wrap (tag): pass; gray_stepper_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-30** STEPS wraps from 65535 to 0 on the next step. | - | simulation | gray_stepper_bench.test_steps_wrap (tag): pass | pass | - |
|  |  | formal | gray_stepper_bench.test_steps_wrap (replan formal->simulation): pass | pass |  |
| **REQ-31** A shell write to BIN leaves STEPS unchanged. | - | simulation | gray_stepper_bench.test_registers_access (tag): pass; gray_stepper_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-32** Offsets 0x05-0x7F read 0 with writes to them ignored. | - | simulation | gray_stepper_bench.test_registers_access (tag): pass; gray_stepper_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-33** The shell ID register reads the ASCII string GRAY (0x47524159). | - | simulation | gray_stepper_bench.test_shell_protocol (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-34** The shell link runs at 115200 baud as described in shell/PROTOCOL.md version 1.0. | - | simulation | gray_stepper_bench.test_shell_protocol (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-35** The top module is named t1_gray_stepper_top. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-36** The top module has the parameters CLKS_PER_BIT, TIMEOUT_CYCLES, BUILD_STAMP, DEBOUNCE_CYCLES, TICK_CYCLES. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
|  |  | simulation | gray_stepper_bench.test_shell_protocol (tag): pass | pass |  |
| **REQ-37** DEBOUNCE_CYCLES is 1000000 clocks (10 ms) on the board. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-38** The register names BIN, RATE, CTRL are used in place of COUNT, RATE_MS. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-39** Writes to the RO registers GRAY, STEPS are ignored. | - | simulation | gray_stepper_bench.test_registers_access (tag): pass; gray_stepper_bench.test_random_traffic (tag): pass | pass | - |

Artefacts: 31 (31 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-22T02:24:42Z: text changed none; evidence changed none; stale none; added none; removed none.
