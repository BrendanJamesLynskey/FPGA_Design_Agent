# Traceability matrix: t1_elevator_fsm_r1

Generated 2026-12-21T16:48:57Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `aca72fa7450f` (dirty tree); knowledge-bank pin `eaf6794`; 28 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** A rising edge on SW[n+1] latches a call for floor n (n = 0 to 3). | - | simulation | bench_elevator.test_switch_calls (tag): pass; bench_elevator.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bench_elevator.test_switch_calls (replan formal->simulation): pass | pass |  |
| **REQ-02** A switch held up places exactly one call until it goes down and up again. | - | simulation | bench_elevator.test_held_switch (tag): pass; bench_elevator.test_random_traffic (tag): pass | pass | - |
| **REQ-03** The lift moves one floor per FLOOR_CYCLES clocks. | - | simulation | bench_elevator.test_timing (tag): pass | pass | - |
| **REQ-04** The door stays open DOOR_CYCLES clocks at a called floor. | - | simulation | bench_elevator.test_timing (tag): pass | pass | - |
| **REQ-05** The lift continues in its direction while calls exist beyond the current floor in that direction. | - | simulation | bench_elevator.test_switch_calls (tag): pass; bench_elevator.test_direction (tag): pass; bench_elevator.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bench_elevator.test_direction (replan formal->simulation): pass | pass |  |
| **REQ-06** The lift turns round only when no calls exist ahead and a call exists behind. | - | simulation | bench_elevator.test_switch_calls (tag): pass; bench_elevator.test_direction (tag): pass; bench_elevator.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bench_elevator.test_direction (replan formal->simulation): pass | pass |  |
| **REQ-07** After reset the lift is at floor 0 with the door shut. | - | simulation | bench_elevator.test_reset_smoke (tag): pass; bench_elevator.test_reset_midrun (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-08** LED[3:0] shows the current floor with exactly one LED lit. | - | simulation | bench_elevator.test_reset_smoke (tag): pass; bench_elevator.test_switch_calls (tag): pass; bench_elevator.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bench_elevator.test_random_traffic (replan formal->simulation): pass | pass |  |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-09** LED[15] is 1 exactly while the door is open. | - | simulation | bench_elevator.test_switch_calls (tag): pass; bench_elevator.test_timing (tag): pass; bench_elevator.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-10** LED[7:4] shows the outstanding calls. | - | simulation | bench_elevator.test_switch_calls (tag): pass; bench_elevator.test_shell_call_write (tag): pass; bench_elevator.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-11** LED[14] is 1 exactly while the lift moves between floors. | - | simulation | bench_elevator.test_switch_calls (tag): pass; bench_elevator.test_timing (tag): pass; bench_elevator.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-12** CPU_RESETN low clears every register and state to its reset value. | - | simulation | bench_elevator.test_reset_smoke (tag): pass; bench_elevator.test_reset_midrun (tag): pass | pass | - |
|  |  | formal | bench_elevator.test_reset_midrun (replan formal->simulation): pass | pass |  |
| **REQ-13** The test shell at 115200 baud reads floor, direction, outstanding calls, state and floors travelled. | - | simulation | bench_elevator.test_shell_registers (tag): pass; bench_elevator.test_shell_call_write (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-14** A call written over the test shell is latched like a switch call. | - | simulation | bench_elevator.test_shell_call_write (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-15** The design ID reads as ELEV. | - | simulation | bench_elevator.test_reset_smoke (tag): pass; bench_elevator.test_shell_registers (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-16** The top module is t1_elevator_fsm_top with parameters CLKS_PER_BIT, TIMEOUT_CYCLES, BUILD_STAMP, FLOOR_CYCLES and DOOR_CYCLES. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-17** Port names match the board master XDC. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-18** The design meets timing at 100 MHz. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-19** The register map is FLOOR 0x00 RO, DIR 0x01 RO, PENDING 0x02 RW, STATE 0x03 RO, MOVES 0x04 RO, all reset 0, with field widths FLOOR [1:0], DIR [0], PENDING [3:0], STATE [1:0], MOVES [15:0]. | - | simulation | bench_elevator.test_reset_smoke (tag): pass; bench_elevator.test_shell_registers (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-20** Offsets 0x05 to 0x7F read 0. | - | simulation | bench_elevator.test_shell_registers (tag): pass | pass | - |
| **REQ-27** Writes to offsets 0x05 to 0x7F are ignored. | - | simulation | bench_elevator.test_shell_registers (tag): pass | pass | - |
| **REQ-28** Writes to the RO registers FLOOR, DIR, STATE and MOVES are ignored. | - | simulation | bench_elevator.test_shell_registers (tag): pass | pass | - |
| **REQ-21** The FLOOR_CYCLES default is 150000000 clocks. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
|  |  | simulation | bench_elevator.test_timing (tag): pass | pass |  |
| **REQ-22** The DOOR_CYCLES default is 200000000 clocks. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
|  |  | simulation | bench_elevator.test_timing (tag): pass | pass |  |
| **REQ-23** A call for the floor where the door is open is not latched into PENDING. | - | simulation | bench_elevator.test_door_window_calls (tag): pass; bench_elevator.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bench_elevator.test_door_window_calls (replan formal->simulation): pass | pass |  |
| **REQ-24** A call for the floor where the door is open does not restart or reopen the door timer. | - | simulation | bench_elevator.test_door_window_calls (tag): pass; bench_elevator.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bench_elevator.test_door_window_calls (replan formal->simulation): pass | pass |  |
| **REQ-25** A call for the floor where the lift is idle opens the door there without moving. | - | simulation | bench_elevator.test_door_window_calls (tag): pass; bench_elevator.test_idle_same_floor_call (tag): pass; bench_elevator.test_random_traffic (tag): pass | pass | - |
| **REQ-26** LED[13:8] are driven 0 at all times. | - | simulation | bench_elevator.test_reset_smoke (tag): pass; bench_elevator.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |

Artefacts: 11 (11 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-21T16:48:57Z: text changed none; evidence changed none; stale none; added none; removed none.
