# Traceability matrix: t1_sync_fifo_regs_r1

Generated 2026-12-23T23:30:24Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `a3ac9fe65126` (dirty tree); knowledge-bank pin `eaf6794`; 28 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** The FIFO stores 16 entries of 8 bits. | - | simulation | t1_fifo_bench.test_fifo_order_full_empty (tag): pass; t1_fifo_bench.test_wraparound (tag): pass; t1_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | t1_fifo_bench.test_wraparound (replan formal->simulation): pass | pass |  |
| **REQ-02** A write to PUSH on a non-full FIFO appends wdata[7:0] at the tail. | - | simulation | t1_fifo_bench.test_fifo_order_full_empty (tag): pass; t1_fifo_bench.test_wraparound (tag): pass; t1_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | t1_fifo_bench.test_wraparound (replan formal->simulation): pass | pass |  |
| **REQ-03** A read of POP on a non-empty FIFO returns the head byte and removes it. | - | simulation | t1_fifo_bench.test_fifo_order_full_empty (tag): pass; t1_fifo_bench.test_wraparound (tag): pass; t1_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | t1_fifo_bench.test_wraparound (replan formal->simulation): pass | pass |  |
| **REQ-04** A read of HEAD returns the head byte and leaves LEVEL unchanged. | - | simulation | t1_fifo_bench.test_fifo_order_full_empty (tag): pass; t1_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-05** A read of LEVEL returns the number of stored bytes, 0 to 16, in bits [4:0]. | - | simulation | t1_fifo_bench.test_smoke_reset_values (tag): pass; t1_fifo_bench.test_fifo_order_full_empty (tag): pass; t1_fifo_bench.test_wraparound (tag): pass; t1_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | t1_fifo_bench.test_random_traffic (replan formal->simulation): pass | pass |  |
| **REQ-06** FLAGS bit 0 EMPTY is 1 exactly when LEVEL is 0. | - | simulation | t1_fifo_bench.test_smoke_reset_values (tag): pass; t1_fifo_bench.test_fifo_order_full_empty (tag): pass; t1_fifo_bench.test_wraparound (tag): pass; t1_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | t1_fifo_bench.test_random_traffic (replan formal->simulation): pass | pass |  |
| **REQ-07** FLAGS bit 1 FULL is 1 exactly when LEVEL is 16. | - | simulation | t1_fifo_bench.test_fifo_order_full_empty (tag): pass; t1_fifo_bench.test_wraparound (tag): pass; t1_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | t1_fifo_bench.test_random_traffic (replan formal->simulation): pass | pass |  |
| **REQ-08** FLAGS bit 2 ALMOST_FULL equals (LEVEL >= AF_THRESH). | - | simulation | t1_fifo_bench.test_af_thresh_low_group (tag): pass; t1_fifo_bench.test_af_thresh_high_group (tag): pass; t1_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | t1_fifo_bench.test_af_thresh_high_group (replan formal->simulation): pass | pass |  |
| **REQ-09** AF_THRESH bits [4:0] can be written and read back over the shell. | - | simulation | t1_fifo_bench.test_af_readback (tag): pass; t1_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-10** AF_THRESH bits [31:5] read 0. | - | simulation | t1_fifo_bench.test_af_readback (tag): pass; t1_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-11** With AF_THRESH from 17 to 31, ALMOST_FULL is never set. | - | simulation | t1_fifo_bench.test_af_thresh_low_group (tag): pass; t1_fifo_bench.test_af_thresh_high_group (tag): pass; t1_fifo_bench.test_af_readback (tag): pass; t1_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | t1_fifo_bench.test_af_thresh_high_group (replan formal->simulation): pass | pass |  |
| **REQ-12** A PUSH write on a full FIFO discards the byte and leaves LEVEL at 16. | - | simulation | t1_fifo_bench.test_fifo_order_full_empty (tag): pass; t1_fifo_bench.test_sticky_flags (tag): pass; t1_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | t1_fifo_bench.test_sticky_flags (replan formal->simulation): pass | pass |  |
| **REQ-13** A POP read on an empty FIFO returns 0. | - | simulation | t1_fifo_bench.test_smoke_reset_values (tag): pass; t1_fifo_bench.test_fifo_order_full_empty (tag): pass; t1_fifo_bench.test_sticky_flags (tag): pass; t1_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | t1_fifo_bench.test_sticky_flags (replan formal->simulation): pass | pass |  |
| **REQ-14** A PUSH write on a full FIFO sets OVERFLOW (FLAGS bit 8), which stays set until cleared. | - | simulation | t1_fifo_bench.test_fifo_order_full_empty (tag): pass; t1_fifo_bench.test_sticky_flags (tag): pass; t1_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | t1_fifo_bench.test_sticky_flags (replan formal->simulation): pass | pass |  |
| **REQ-15** A POP read on an empty FIFO sets UNDERFLOW (FLAGS bit 9), which stays set until cleared. | - | simulation | t1_fifo_bench.test_fifo_order_full_empty (tag): pass; t1_fifo_bench.test_sticky_flags (tag): pass; t1_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | t1_fifo_bench.test_sticky_flags (replan formal->simulation): pass | pass |  |
| **REQ-16** Writing 1 to a sticky bit of FLAGS clears only that flag, and a 0 bit leaves the flag alone. | - | simulation | t1_fifo_bench.test_sticky_flags (tag): pass; t1_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | t1_fifo_bench.test_sticky_flags (replan formal->simulation): pass | pass |  |
| **REQ-17** A read of any register does not clear OVERFLOW or UNDERFLOW, except that a POP read on an empty FIFO sets UNDERFLOW. | - | simulation | t1_fifo_bench.test_sticky_flags (tag): pass; t1_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-18** LED[i] is on when LEVEL is greater than i, so the bar grows from LED[0]. | - | simulation | t1_fifo_bench.test_fifo_order_full_empty (tag): pass; t1_fifo_bench.test_reset_behaviour (tag): pass; t1_fifo_bench.test_led_bar (tag): pass; t1_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-19** CPU_RESETN low sets LEVEL to 0. | - | simulation | t1_fifo_bench.test_smoke_reset_values (tag): pass; t1_fifo_bench.test_reset_behaviour (tag): pass; t1_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | t1_fifo_bench.test_reset_behaviour (replan formal->simulation): pass | pass |  |
| **REQ-20** CPU_RESETN low clears OVERFLOW and UNDERFLOW to 0. | - | simulation | t1_fifo_bench.test_smoke_reset_values (tag): pass; t1_fifo_bench.test_reset_behaviour (tag): pass; t1_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | t1_fifo_bench.test_reset_behaviour (replan formal->simulation): pass | pass |  |
| **REQ-21** CPU_RESETN low sets AF_THRESH to 12. | - | simulation | t1_fifo_bench.test_smoke_reset_values (tag): pass; t1_fifo_bench.test_reset_behaviour (tag): pass; t1_fifo_bench.test_af_thresh_low_group (tag): pass; t1_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | t1_fifo_bench.test_reset_behaviour (replan formal->simulation): pass | pass |  |
| **REQ-22** The register is named AF_THRESH at offset 0x05. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-23** The registers sit at PUSH 0x00, POP 0x01, HEAD 0x02, LEVEL 0x03, FLAGS 0x04 and AF_THRESH 0x05, and offsets 0x06 to 0x7F read 0. | - | simulation | t1_fifo_bench.test_smoke_reset_values (tag): pass; t1_fifo_bench.test_unmapped_and_ro_writes (tag): pass; t1_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-24** The test shell serial link runs at 115200 baud. | - | simulation | t1_fifo_bench.test_baud_and_design_id (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-25** The design ID read by the shell is FIFO. | - | simulation | t1_fifo_bench.test_smoke_reset_values (tag): pass; t1_fifo_bench.test_baud_and_design_id (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-26** The top module is named t1_sync_fifo_regs_top. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-27** CLKS_PER_BIT, TIMEOUT_CYCLES and BUILD_STAMP are top-level parameters of t1_sync_fifo_regs_top. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-28** Top-level port names match the board master XDC. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |

Artefacts: 12 (12 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-23T23:07:03Z: text changed none; evidence changed none; stale none; added none; removed none.
