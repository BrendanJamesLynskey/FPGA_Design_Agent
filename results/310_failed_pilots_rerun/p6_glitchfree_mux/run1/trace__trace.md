# Traceability matrix: p6_glitchfree_mux_r1

Generated 2026-12-11T11:45:54Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `0a95b68304f0` (dirty tree); knowledge-bank pin `eaf6794`; 26 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** ID register at 0x000 reads 0x20960001. | - | simulation | p6_clkmux_bench.test_reset_values (tag): pass; p6_clkmux_bench.test_ro_writes_ignored (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-02** BUILD register at 0x004 reads the USR_ACCESSE2 word. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-03** SCRATCH at 0x008 resets to 0. | - | simulation | p6_clkmux_bench.test_reset_values (tag): pass; p6_clkmux_bench.test_scratch (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-04** SCRATCH at 0x008 reads back the last written 32-bit value. | - | simulation | p6_clkmux_bench.test_scratch (tag): pass; p6_clkmux_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-05** Unmapped addresses read 0. | - | simulation | p6_clkmux_bench.test_unmapped (tag): pass; p6_clkmux_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-06** Writes to unmapped addresses change no register. | - | simulation | p6_clkmux_bench.test_unmapped (tag): pass; p6_clkmux_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-07** h_rdata shows the addressed register within 2 clk after h_re. | - | simulation | p6_clkmux_bench.test_read_latency_hold (tag): pass | pass | - |
|  |  | formal | p6_clkmux_bench.test_read_latency_hold (replan formal->simulation): pass | pass |  |
| **REQ-08** h_rdata holds its value until the next h_re. | - | simulation | p6_clkmux_bench.test_read_latency_hold (tag): pass | pass | - |
|  |  | formal | p6_clkmux_bench.test_read_latency_hold (replan formal->simulation): pass | pass |  |
| **REQ-09** SEL resets to 0. | - | simulation | p6_clkmux_bench.test_reset_values (tag): pass; p6_clkmux_bench.test_switching (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-10** SEL bit 0 equal to 0 selects clock A. | - | simulation | p6_clkmux_bench.test_switching (tag): pass; p6_clkmux_bench.test_mux_counter (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-32** SEL bit 0 equal to 1 selects clock B. | - | simulation | p6_clkmux_bench.test_switching (tag): pass; p6_clkmux_bench.test_mux_counter (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-11** STATUS bit 1 ACTIVE_SEL equals the clock actually driving the muxed domain. | - | simulation | p6_clkmux_bench.test_switching (tag): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-12** STATUS bit 0 SWITCHING is 1 from a SEL change until ACTIVE_SEL equals SEL. | - | simulation | p6_clkmux_bench.test_switching (tag): pass | pass | - |
| **REQ-13** B_DIV reads an integer from 1 to 8 equal to the divide applied to the GT reference clock. | - | simulation | p6_clkmux_bench.test_reset_values (tag): pass; p6_clkmux_bench.test_ro_writes_ignored (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-14** The muxed clock is selected by a BUFGCTRL with no glitch or runt pulse. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-15** The decoded Gray-coded twin equals the muxed-domain binary counter on every clk_mux cycle. | - | simulation | p6_clkmux_bench.test_mux_counter (tag): pass; p6_clkmux_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p6_clkmux_bench.test_mux_counter (replan formal->simulation): pass | pass |  |
| **REQ-16** Each muxed-domain count equals the previous count plus 1. | - | simulation | p6_clkmux_bench.test_mux_counter (tag): pass; p6_clkmux_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p6_clkmux_bench.test_mux_counter (replan formal->simulation): pass | pass |  |
| **REQ-17** Any disagreement or non-increment adds 1 to MUX_ERRS. | - | simulation | p6_clkmux_bench.test_ro_writes_ignored (tag): pass; p6_clkmux_bench.test_mux_counter (tag): pass; p6_clkmux_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p6_clkmux_bench.test_mux_counter (replan formal->simulation): pass | pass |  |
| **REQ-18** MUX_ERRS is 0 after 1,000 random switches. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-19** SWITCH_COUNT equals the number of real changes of ACTIVE_SEL after 1,000 random switches. | - | simulation | p6_clkmux_bench.test_switching (tag): pass; p6_clkmux_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-20** A SEL write with an unchanged value does not change SWITCH_COUNT. | - | simulation | p6_clkmux_bench.test_switching (tag): pass; p6_clkmux_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-21** GATE_LEN resets to 25,000,000. | - | simulation | p6_clkmux_bench.test_reset_values (tag): pass; p6_clkmux_bench.test_freq_measure (tag): pass | pass | - |
| **REQ-22** A FREQ_CTRL START gives BUSY = 1 for GATE_LEN clk cycles. | - | simulation | p6_clkmux_bench.test_freq_measure (tag): pass; p6_clkmux_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-23** At the end of the gate DONE = 1 and BUSY = 0. | - | simulation | p6_clkmux_bench.test_freq_measure (tag): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-24** FREQ_CTRL bit 0 reads 0 the clock after START. | - | simulation | p6_clkmux_bench.test_freq_measure (tag): pass | pass | - |
| **REQ-25** FREQ_COUNT equals the clk_mux rising edges within the gate, within 1 count. | - | simulation | p6_clkmux_bench.test_freq_measure (tag): pass; p6_clkmux_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-26** A SNAPSHOT write latches the low 32 bits of the muxed counter into MUX_COUNT. | - | simulation | p6_clkmux_bench.test_mux_counter (tag): pass; p6_clkmux_bench.test_snapshot_semantics (tag): pass; p6_clkmux_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-27** sfp_tx_disable is 1 at all times. | - | simulation | p6_clkmux_bench.test_reset_values (tag): pass; p6_clkmux_bench.test_switching (tag): pass; p6_clkmux_bench.test_sfp_always_one (tag): pass | pass | - |
|  |  | formal | p6_clkmux_bench.test_sfp_always_one (replan formal->simulation): pass | pass |  |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-28** The design uses no GT transceiver channel. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-29** jtag_bus.sv is used unchanged. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-30** Timing closes with no failing path in any clock domain of the design. | - | analysis | post_route:setup (testplan proof): fail | fail | - |
| **REQ-31** Every crossing between clk, clk_b_ref and clk_mux is constrained as a clock-domain crossing. | - | analysis | post_route:cdc (testplan proof): fail | fail | - |

Artefacts: 15 (15 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Waiver | Item | Problem |
|---|---|---|
| runs/20261211-102343-8a49/p6_glitchfree_mux_r1/rtl/p6_clkmux_core.sv:49 | STD-CLK-01 | no owner, no date (YYYY-MM-DD) |
| runs/20261211-102343-8a49/p6_glitchfree_mux_r1/rtl/p6_clkmux_core.sv:53 | STD-CLK-01 | no owner, no date (YYYY-MM-DD) |

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | FAIL | requirements without a passing verification of their stated method: REQ-30:analysis=fail, REQ-31:analysis=fail (REQ-30:analysis: post_route:setup gate post_route:setup = None \| REQ-31:analysis: post_route:cdc gate post_route:cdc = None). For each, add or fix a test or property that cites it (simulation: a test tagged with the id that passes on every seed; formal: a .sby job tagged with it whose tasks PASS; analysis/hardware: a testplan proof entry naming the flow gate or bring-up step) |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | FAIL | waivers or justifications without owner, reason or date: runs/20261211-102343-8a49/p6_glitchfree_mux_r1/rtl/p6_clkmux_core.sv:49 STD-CLK-01: no owner, no date (YYYY-MM-DD), runs/20261211-102343-8a49/p6_glitchfree_mux_r1/rtl/p6_clkmux_core.sv:53 STD-CLK-01: no owner, no date (YYYY-MM-DD). Each needs `owner`, a `reason` of at least a sentence and a `date` (YYYY-MM-DD) |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-11T11:45:54Z: text changed none; evidence changed none; stale none; added none; removed none.
