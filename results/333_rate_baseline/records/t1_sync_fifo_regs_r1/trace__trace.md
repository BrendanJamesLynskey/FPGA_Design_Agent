# Traceability matrix: t1_sync_fifo_regs_r1

Generated 2026-12-22T06:37:33Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `a4a4f08bd49a` (dirty tree); knowledge-bank pin `eaf6794`; 29 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** The FIFO stores 16 entries of 8 bits. | - | simulation | test_fifo_bench.test_fifo_order_fill_drain (tag): pass; test_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | test_fifo_bench.test_fifo_order_fill_drain (replan formal->simulation): pass | pass |  |
| **REQ-02** A write to PUSH on a non-full FIFO appends the byte at the tail. | - | simulation | test_fifo_bench.test_fifo_order_fill_drain (tag): pass; test_fifo_bench.test_overflow_and_clear (tag): pass; test_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | test_fifo_bench.test_fifo_order_fill_drain (replan formal->simulation): pass | pass |  |
| **REQ-03** A write to PUSH on a non-full FIFO raises LEVEL by 1. | - | simulation | test_fifo_bench.test_fifo_order_fill_drain (tag): pass; test_fifo_bench.test_window_unmapped_and_ro_writes (tag): pass; test_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | test_fifo_bench.test_fifo_order_fill_drain (replan formal->simulation): pass | pass |  |
| **REQ-04** A read of POP on a non-empty FIFO returns the head byte. | - | simulation | test_fifo_bench.test_fifo_order_fill_drain (tag): pass; test_fifo_bench.test_overflow_and_clear (tag): pass; test_fifo_bench.test_window_unmapped_and_ro_writes (tag): pass; test_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | test_fifo_bench.test_fifo_order_fill_drain (replan formal->simulation): pass | pass |  |
| **REQ-05** A read of POP on a non-empty FIFO lowers LEVEL by 1. | - | simulation | test_fifo_bench.test_fifo_order_fill_drain (tag): pass; test_fifo_bench.test_window_unmapped_and_ro_writes (tag): pass; test_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | test_fifo_bench.test_fifo_order_fill_drain (replan formal->simulation): pass | pass |  |
| **REQ-06** A read of HEAD returns the head byte at offset 0x02. | - | simulation | test_fifo_bench.test_smoke_reset_values (tag): pass; test_fifo_bench.test_fifo_order_fill_drain (tag): pass; test_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-07** A read of HEAD leaves LEVEL unchanged. | - | simulation | test_fifo_bench.test_fifo_order_fill_drain (tag): pass; test_fifo_bench.test_underflow_and_head_empty (tag): pass; test_fifo_bench.test_window_unmapped_and_ro_writes (tag): pass; test_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-08** A read of HEAD on an empty FIFO returns 0. | - | simulation | test_fifo_bench.test_underflow_and_head_empty (tag): pass; test_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-09** A read of HEAD on an empty FIFO leaves UNDERFLOW unchanged. | - | simulation | test_fifo_bench.test_underflow_and_head_empty (tag): pass; test_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | test_fifo_bench.test_underflow_and_head_empty (replan formal->simulation): pass | pass |  |
| **REQ-10** A read of LEVEL at offset 0x03 returns the number of stored bytes, 0 to 16. | - | simulation | test_fifo_bench.test_smoke_reset_values (tag): pass; test_fifo_bench.test_fifo_order_fill_drain (tag): pass; test_fifo_bench.test_window_unmapped_and_ro_writes (tag): pass; test_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | test_fifo_bench.test_fifo_order_fill_drain (replan formal->simulation): pass | pass |  |
| **REQ-11** EMPTY is 1 exactly when LEVEL is 0. | - | simulation | test_fifo_bench.test_smoke_reset_values (tag): pass; test_fifo_bench.test_fifo_order_fill_drain (tag): pass; test_fifo_bench.test_af_thresh_sweep (tag): pass; test_fifo_bench.test_reset_midstate (tag): pass; test_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | test_fifo_bench.test_smoke_reset_values (replan formal->simulation): pass | pass |  |
| **REQ-12** FULL is 1 exactly when LEVEL is 16. | - | simulation | test_fifo_bench.test_fifo_order_fill_drain (tag): pass; test_fifo_bench.test_af_thresh_sweep (tag): pass; test_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | test_fifo_bench.test_fifo_order_fill_drain (replan formal->simulation): pass | pass |  |
| **REQ-13** ALMOST_FULL is 1 exactly when LEVEL >= AF_THRESH. | - | simulation | test_fifo_bench.test_smoke_reset_values (tag): pass; test_fifo_bench.test_fifo_order_fill_drain (tag): pass; test_fifo_bench.test_af_thresh_sweep (tag): pass; test_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-14** AF_THRESH is written over the shell and read back with the written value in bits [4:0]. | - | simulation | test_fifo_bench.test_smoke_reset_values (tag): pass; test_fifo_bench.test_af_thresh_sweep (tag): pass; test_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-15** A write to PUSH while FULL discards the byte and leaves LEVEL at 16. | - | simulation | test_fifo_bench.test_overflow_and_clear (tag): pass; test_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | test_fifo_bench.test_overflow_and_clear (replan formal->simulation): pass | pass |  |
| **REQ-16** A read of POP while EMPTY returns 0. | - | simulation | test_fifo_bench.test_underflow_and_head_empty (tag): pass; test_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-17** A write to PUSH while FULL sets OVERFLOW, which stays 1 until cleared. | - | simulation | test_fifo_bench.test_overflow_and_clear (tag): pass; test_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | test_fifo_bench.test_overflow_and_clear (replan formal->simulation): pass | pass |  |
| **REQ-18** A read of POP while EMPTY sets UNDERFLOW, which stays 1 until cleared. | - | simulation | test_fifo_bench.test_underflow_and_head_empty (tag): pass; test_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | test_fifo_bench.test_underflow_and_head_empty (replan formal->simulation): pass | pass |  |
| **REQ-19** Writing 1 to FLAGS bit 8 clears only OVERFLOW. | - | simulation | test_fifo_bench.test_overflow_and_clear (tag): pass; test_fifo_bench.test_underflow_and_head_empty (tag): pass; test_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-20** Writing 1 to FLAGS bit 9 clears only UNDERFLOW. | - | simulation | test_fifo_bench.test_overflow_and_clear (tag): pass; test_fifo_bench.test_underflow_and_head_empty (tag): pass; test_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-21** LED[k] is 1 exactly when LEVEL is greater than k, for k 0 to 15. | - | simulation | test_fifo_bench.test_smoke_reset_values (tag): pass; test_fifo_bench.test_fifo_order_fill_drain (tag): pass; test_fifo_bench.test_reset_midstate (tag): pass; test_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-22** CPU_RESETN low sets LEVEL to 0. | - | simulation | test_fifo_bench.test_smoke_reset_values (tag): pass; test_fifo_bench.test_reset_midstate (tag): pass | pass | - |
|  |  | formal | test_fifo_bench.test_reset_midstate (replan formal->simulation): pass | pass |  |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-23** CPU_RESETN low clears OVERFLOW to 0. | - | simulation | test_fifo_bench.test_smoke_reset_values (tag): pass; test_fifo_bench.test_reset_midstate (tag): pass | pass | - |
|  |  | formal | test_fifo_bench.test_reset_midstate (replan formal->simulation): pass | pass |  |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-24** CPU_RESETN low clears UNDERFLOW to 0. | - | simulation | test_fifo_bench.test_smoke_reset_values (tag): pass; test_fifo_bench.test_reset_midstate (tag): pass | pass | - |
|  |  | formal | test_fifo_bench.test_reset_midstate (replan formal->simulation): pass | pass |  |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-25** CPU_RESETN low sets AF_THRESH to 12. | - | simulation | test_fifo_bench.test_smoke_reset_values (tag): pass; test_fifo_bench.test_af_thresh_sweep (tag): pass; test_fifo_bench.test_reset_midstate (tag): pass | pass | - |
|  |  | formal | test_fifo_bench.test_reset_midstate (replan formal->simulation): pass | pass |  |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-26** The shell UART runs at 115200 baud. | - | simulation | test_fifo_bench.test_uart_baud_timing (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-27** CLKS_PER_BIT is 868 on the 100 MHz clock. | - | simulation | test_fifo_bench.test_uart_baud_timing (tag): pass | pass | - |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |
| **REQ-28** The design ID is the string FIFO. | - | simulation | test_fifo_bench.test_smoke_reset_values (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-29** The top module is named t1_sync_fifo_regs_top. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-30** CLKS_PER_BIT is a top-level parameter. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-31** TIMEOUT_CYCLES is a top-level parameter with value 100000. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-32** BUILD_STAMP is a top-level parameter. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-33** Top-level port names match the board master XDC. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-34** The design meets timing at 100 MHz with worst slack at or above 0 ns. | - | analysis | post_route:setup (testplan proof): pass | pass | - |

Artefacts: 10 (10 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-22T06:25:13Z: text changed none; evidence changed none; stale none; added none; removed none.
