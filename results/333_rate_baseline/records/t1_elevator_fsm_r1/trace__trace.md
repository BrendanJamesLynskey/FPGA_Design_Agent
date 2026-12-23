# Traceability matrix: t1_elevator_fsm_r1

Generated 2026-12-22T01:08:54Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `7ae9eb8be45d` (dirty tree); knowledge-bank pin `eaf6794`; 28 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** SW[1] to SW[4] latch a call for floors 0 to 3 on a 0 to 1 edge of the switch. | - | simulation | elevator_bench.test_reset_clears_edge_detector (tag): pass; elevator_bench.test_switch_edge_latency_and_hold (tag): pass; elevator_bench.test_call_window_sweep (tag): pass; elevator_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-02** A switch held at 1 places no second call after the call is cleared. | - | simulation | elevator_bench.test_switch_edge_latency_and_hold (tag): pass; elevator_bench.test_call_window_sweep (tag): pass; elevator_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | elevator_bench.test_call_window_sweep (replan formal->simulation): pass | pass |  |
| **REQ-03** The lift moves one floor in FLOOR_CYCLES clocks. | t1_elevator_fsm_top | simulation | elevator_bench.test_travel_and_door_timing (tag): pass; elevator_bench.test_call_window_sweep (tag): pass; elevator_bench.test_random_traffic (tag): pass | pass | A_floor_change_after_move (pass) |
| **REQ-04** The door stays open DOOR_CYCLES clocks at a called floor. | t1_elevator_fsm_top | simulation | elevator_bench.test_travel_and_door_timing (tag): pass; elevator_bench.test_direction_rules (tag): pass; elevator_bench.test_call_window_sweep (tag): pass; elevator_bench.test_random_traffic (tag): pass | pass | A_door_no_call_at_floor (pass) |
| **REQ-05** The lift keeps its direction while a call lies further in that direction. | t1_elevator_fsm_top | simulation | elevator_bench.test_direction_rules (tag): pass; elevator_bench.test_random_traffic (tag): pass | pass | C_floor_up (pending) |
|  |  | formal | elevator_bench.test_random_traffic (replan formal->simulation): pass | pass |  |
| **REQ-06** The lift reverses only when no call lies further in the current direction. | t1_elevator_fsm_top | simulation | elevator_bench.test_direction_rules (tag): pass; elevator_bench.test_random_traffic (tag): pass | pass | C_floor_down (pending) |
|  |  | formal | elevator_bench.test_random_traffic (replan formal->simulation): pass | pass |  |
| **REQ-07** After reset the lift is at floor 0 with the door shut. | t1_elevator_fsm_top | simulation | elevator_bench.test_reset_async_values (tag): pass | pass | A_reset_led (pass) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-08** LED[3:0] show the current floor with exactly one LED lit. | t1_elevator_fsm_top | simulation | elevator_bench.test_travel_and_door_timing (tag): pass; elevator_bench.test_random_traffic (tag): pass | pass | A_floor_onehot (pass), C_floor3 (pending) |
|  |  | formal | elevator_bench.test_random_traffic (replan formal->simulation): pass | pass |  |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-09** LED[15] is 1 exactly while the door is open. | t1_elevator_fsm_top | simulation | elevator_bench.test_travel_and_door_timing (tag): pass; elevator_bench.test_random_traffic (tag): pass | pass | A_not_moving_and_door (pass), C_door (pending) |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-10** LED[7:4] show the outstanding calls, LED[4] for floor 0 to LED[7] for floor 3. | t1_elevator_fsm_top | simulation | elevator_bench.test_travel_and_door_timing (tag): pass; elevator_bench.test_call_window_sweep (tag): pass; elevator_bench.test_random_traffic (tag): pass | pass | A_led_unused_zero (pass), C_call0 (pending), C_call1 (pending), C_call2 (pending), C_call3 (pending) |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-11** LED[14] is 1 exactly while the lift moves between floors. | t1_elevator_fsm_top | simulation | elevator_bench.test_travel_and_door_timing (tag): pass; elevator_bench.test_random_traffic (tag): pass | pass | A_not_moving_and_door (pass), A_floor_change_after_move (pass), C_moving (pending) |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-12** CPU_RESETN low returns every register to its reset value. | t1_elevator_fsm_top | simulation | elevator_bench.test_reset_async_values (tag): pass; elevator_bench.test_reset_clears_edge_detector (tag): pass; elevator_bench.test_random_traffic (tag): pass | pass | A_reset_led (pass) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-13** The test shell reads return floor, direction, outstanding calls and state. | - | simulation | elevator_bench.test_direction_rules (tag): pass; elevator_bench.test_shell_register_reads (tag): pass; elevator_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-14** The test shell reads return the count of floors travelled. | - | simulation | elevator_bench.test_shell_register_reads (tag): pass; elevator_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-15** A test shell write places a call for the selected floor. | - | simulation | elevator_bench.test_shell_writes (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-16** The test shell runs at 115200 baud with CLKS_PER_BIT 868 on CLK100MHZ. | - | simulation | elevator_bench.test_shell_design_id_and_baud (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-17** The design ID read from the test shell is ELEV. | - | simulation | elevator_bench.test_shell_design_id_and_baud (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-18** The top module is named t1_elevator_fsm_top. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-19** The top module has parameters CLKS_PER_BIT, TIMEOUT_CYCLES, BUILD_STAMP, FLOOR_CYCLES and DOOR_CYCLES. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-20** Top-level port names match the Nexys A7-100T master XDC. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-21** The shell registers are FLOOR at 0x00 (RO, [1:0]), DIR at 0x01 (RO, [0]), PENDING at 0x02 (RW, [3:0]), STATE at 0x03 (RO, [1:0]) and MOVES at 0x04 (RO, [15:0], wrapping), each with reset 0. | - | simulation | elevator_bench.test_reset_async_values (tag): pass; elevator_bench.test_shell_design_id_and_baud (tag): pass; elevator_bench.test_shell_register_reads (tag): pass; elevator_bench.test_shell_writes (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-22** A shell write of 1 to PENDING bit k calls floor k. | - | simulation | elevator_bench.test_shell_writes (tag): pass | pass | - |
| **REQ-23** STATE reads 0 for IDLE, 1 for MOVING and 2 for DOOR. | - | simulation | elevator_bench.test_direction_rules (tag): pass; elevator_bench.test_shell_register_reads (tag): pass | pass | - |
|  |  | formal | elevator_bench.test_direction_rules (replan formal->simulation): pass | pass |  |
| **REQ-24** Shell reads of offsets 0x05 to 0x7F return 0. | - | simulation | elevator_bench.test_shell_register_reads (tag): pass | pass | - |
| **REQ-25** Shell writes to offsets 0x05 to 0x7F and to RO registers leave every register unchanged. | - | simulation | elevator_bench.test_shell_writes (tag): pass | pass | - |
| **REQ-26** CPU_RESETN is active low, asserts asynchronously and releases synchronously to CLK100MHZ. | - | simulation | elevator_bench.test_reset_async_values (tag): pass; elevator_bench.test_random_traffic (tag): pass | pass | - |
|  |  | analysis | post_route:setup (testplan proof): pass | pass |  |
| **REQ-27** The FLOOR_CYCLES default is 150000000 clocks. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-28** The DOOR_CYCLES default is 200000000 clocks. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-29** While the lift is idle, DIR keeps its last value. | - | simulation | elevator_bench.test_direction_rules (tag): pass; elevator_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | elevator_bench.test_random_traffic (replan formal->simulation): pass | pass |  |
| **REQ-30** DIR reads 0 (up) after reset. | - | simulation | elevator_bench.test_reset_async_values (tag): pass; elevator_bench.test_shell_register_reads (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-31** On each arrival while moving the car opens the door if PENDING[FLOOR] is 1. | t1_elevator_fsm_top | simulation | elevator_bench.test_travel_and_door_timing (tag): pass; elevator_bench.test_direction_rules (tag): pass; elevator_bench.test_call_window_sweep (tag): pass; elevator_bench.test_random_traffic (tag): pass | pass | A_door_no_call_at_floor (pass) |
|  |  | formal | elevator_bench.test_call_window_sweep (replan formal->simulation): pass | pass |  |
| **REQ-32** Reset sets FLOOR to 0, DIR to 0, PENDING to 0, STATE to IDLE and MOVES to 0. | t1_elevator_fsm_top | simulation | elevator_bench.test_reset_async_values (tag): pass | pass | A_reset_led (pass) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-33** Reset sets the previous value of the switch edge detector to 0. | - | simulation | elevator_bench.test_reset_clears_edge_detector (tag): pass | pass | - |

Artefacts: 25 (25 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-22T00:54:29Z: text changed none; evidence changed none; stale none; added none; removed none.
