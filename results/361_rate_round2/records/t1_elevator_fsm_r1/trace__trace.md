# Traceability matrix: t1_elevator_fsm_r1

Generated 2026-12-23T18:28:28Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `c0b15ae46e98` (dirty tree); knowledge-bank pin `eaf6794`; 29 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** A rising edge on SW[1], SW[2], SW[3] or SW[4] sets PENDING[0], PENDING[1], PENDING[2] or PENDING[3] respectively. | - | simulation | bench_elevator.test_switch_edge_calls (tag): pass; bench_elevator.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-02** A switch held up places exactly one call until it goes down and up again. | - | simulation | bench_elevator.test_held_switch_one_call (tag): pass | pass | - |
|  |  | formal | bench_elevator.test_held_switch_one_call (replan formal->simulation): pass | pass |  |
| **REQ-03** The lift keeps its direction while an outstanding call exists at a floor further in that direction. | - | simulation | bench_elevator.test_direction_rules (tag): pass; bench_elevator.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bench_elevator.test_direction_rules (replan formal->simulation): pass | pass |  |
| **REQ-04** The lift reverses direction only when no outstanding call exists ahead and one exists behind. | - | simulation | bench_elevator.test_direction_rules (tag): pass; bench_elevator.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bench_elevator.test_direction_rules (replan formal->simulation): pass | pass |  |
| **REQ-05** Travel between adjacent floors takes exactly FLOOR_CYCLES clocks. | - | simulation | bench_elevator.test_travel_and_door_timing (tag): pass | pass | - |
| **REQ-06** The door stays open exactly DOOR_CYCLES clocks at a floor that was called. | - | simulation | bench_elevator.test_travel_and_door_timing (tag): pass | pass | - |
| **REQ-07** After reset the lift is at floor 0 with the door shut. | t1_elevator_fsm_top | simulation | bench_elevator.test_reset_values_and_registers (tag): pass; bench_elevator.test_reset_async_and_release (tag): pass | pass | A_rst_led (pass) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-08** LED[3:0] show the current floor with exactly one LED lit. | t1_elevator_fsm_top | simulation | bench_elevator.test_travel_and_door_timing (tag): pass | pass | A_led_floor_onehot (pass), A_led_unused_zero (pass), C_floor1 (pending), C_floor2 (pending), C_floor3 (pending) |
|  |  | formal | bench_elevator.test_travel_and_door_timing (replan formal->simulation): pass | pass |  |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-09** LED[15] is lit exactly while the door is open. | t1_elevator_fsm_top | simulation | bench_elevator.test_travel_and_door_timing (tag): pass | pass | A_door_moving_exclusive (pass), C_door (pending) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-10** LED[7:4] show the outstanding calls, LED[4] for floor 0 to LED[7] for floor 3. | t1_elevator_fsm_top | simulation | bench_elevator.test_switch_edge_calls (tag): pass; bench_elevator.test_travel_and_door_timing (tag): pass; bench_elevator.test_random_traffic (tag): pass | pass | C_pending_any (pending) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-11** LED[14] is lit exactly while the lift is moving between floors. | t1_elevator_fsm_top | simulation | bench_elevator.test_travel_and_door_timing (tag): pass | pass | A_door_moving_exclusive (pass), C_moving (pending) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-12** CPU_RESETN low returns FLOOR, DIR, PENDING, STATE and MOVES to their reset values. | t1_elevator_fsm_top | simulation | bench_elevator.test_reset_async_and_release (tag): pass; bench_elevator.test_random_traffic (tag): pass | pass | A_rst_led (pass) |
|  |  | formal | bench_elevator.test_reset_async_and_release (replan formal->simulation): pass | pass |  |
| **REQ-13** The test shell reads FLOOR, DIR, PENDING, STATE and MOVES at offsets 0x00, 0x01, 0x02, 0x03 and 0x04 with the access and reset values of the register map. | - | simulation | bench_elevator.test_reset_values_and_registers (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-14** A write of 1 to bit k of PENDING over the test shell places a call for floor k. | - | simulation | bench_elevator.test_shell_writes_place_calls (tag): pass; bench_elevator.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-15** The design ID reads as ELEV. | - | simulation | bench_elevator.test_reset_values_and_registers (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-16** The top module is t1_elevator_fsm_top with parameters FLOOR_CYCLES, DOOR_CYCLES, CLKS_PER_BIT, TIMEOUT_CYCLES and BUILD_STAMP. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-17** The floors travelled count increases by 1 for each completed move between adjacent floors. | - | simulation | bench_elevator.test_moves_count (tag): pass | pass | - |
| **REQ-18** CPU_RESETN is an active-low asynchronous input whose assertion takes effect at once. | t1_elevator_fsm_top | simulation | bench_elevator.test_reset_async_and_release (tag): pass | pass | A_rst_led (pass) |
|  |  | formal | bench_elevator.test_reset_async_and_release (replan formal->simulation): pass | pass |  |
| **REQ-19** The release of CPU_RESETN is synchronised to CLK100MHZ. | - | simulation | bench_elevator.test_reset_async_and_release (tag): pass | pass | - |
|  |  | analysis | post_route:setup (testplan proof): pass | pass |  |
| **REQ-20** Reset sets MOVES to 0. | - | simulation | bench_elevator.test_reset_values_and_registers (tag): pass; bench_elevator.test_reset_async_and_release (tag): pass | pass | - |
| **REQ-21** Reset clears the previous value of the switch edge detector. | - | simulation | bench_elevator.test_reset_async_and_release (tag): pass | pass | - |
| **REQ-22** The default FLOOR_CYCLES is 150000000. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-23** The default DOOR_CYCLES is 200000000. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-24** A call for the current floor while the lift is idle with door shut opens the door at that floor without moving. | - | simulation | bench_elevator.test_idle_call_current_floor (tag): pass | pass | - |
| **REQ-25** In that case the door stays open for DOOR_CYCLES clocks in STATE DOOR. | - | simulation | bench_elevator.test_idle_call_current_floor (tag): pass | pass | - |
| **REQ-26** A call for the floor where the door is open is ignored and PENDING does not change. | - | simulation | bench_elevator.test_call_ignored_door_open (tag): pass; bench_elevator.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bench_elevator.test_call_ignored_door_open (replan formal->simulation): pass | pass |  |
| **REQ-27** MOVES is 16 bits wide. | - | simulation | bench_elevator.test_reset_values_and_registers (tag): pass; bench_elevator.test_moves_wrap (tag): pass | pass | - |
| **REQ-28** MOVES wraps from 65535 to 0 on the next completed floor move. | - | simulation | bench_elevator.test_moves_wrap (tag): pass | pass | - |
|  |  | formal | bench_elevator.test_moves_wrap (replan formal->simulation): pass | pass |  |
| **REQ-29** A switch-edge call for floor k sets PENDING[k]. | - | simulation | bench_elevator.test_switch_edge_calls (tag): pass | pass | - |
| **REQ-30** A shell write of 1 to bit k of PENDING sets PENDING[k]. | - | simulation | bench_elevator.test_shell_writes_place_calls (tag): pass; bench_elevator.test_random_traffic (tag): pass | pass | - |

Artefacts: 22 (22 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-23T18:16:34Z: text changed none; evidence changed none; stale none; added none; removed none.
