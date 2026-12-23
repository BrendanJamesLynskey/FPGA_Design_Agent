# Traceability matrix: p6_glitchfree_mux_r1

Generated 2026-12-19T19:34:55Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `bd7679db1cf5` (dirty tree); knowledge-bank pin `eaf6794`; 26 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** Clock A is the 25 MHz C3 clock. | - | analysis | post_route:setup (testplan proof): fail | fail | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-31** Clock B is the 156.25 MHz MGTREFCLK0 divided by B_DIV. | - | analysis | post_route:setup (testplan proof): fail | fail | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-02** B_DIV register reads an integer from 1 to 8 equal to the applied divide. | - | simulation | p6_bench.test_reset_values (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-32** B_DIV is built as 1 so clock B is the undivided 156.25 MHz clock. | - | simulation | p6_bench.test_reset_values (tag): pass | pass | - |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |
| **REQ-33** The B_DIV register reads 1. | - | simulation | p6_bench.test_reset_values (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-03** A BUFGCTRL-style glitch-free mux selects the clock of the muxed domain from SEL. | - | simulation | p6_bench.test_sel_switching (tag): pass; p6_bench.test_many_switches (tag): pass | pass | - |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |
| **REQ-04** ACTIVE_SEL equals the clock driving the muxed domain. | - | simulation | p6_bench.test_sel_switching (tag): pass; p6_bench.test_freq_gate (tag): pass; p6_bench.test_snapshot_mux_count (tag): pass; p6_bench.test_many_switches (tag): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-34** ACTIVE_SEL equals SEL once SWITCHING is 0. | - | simulation | p6_bench.test_sel_switching (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-05** The muxed domain compares a binary counter with a Gray-coded twin on every clock. | - | simulation | p6_bench.test_snapshot_mux_count (tag): pass; p6_bench.test_many_switches (tag): pass; p6_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p6_bench.test_many_switches (replan formal->simulation): pass | pass |  |
| **REQ-06** MUX_ERRS increments when the twin disagrees or the count differs from the previous count plus 1. | - | simulation | p6_bench.test_many_switches (tag): pass; p6_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p6_bench.test_many_switches (replan formal->simulation): pass | pass |  |
| **REQ-07** MUX_ERRS stays 0 through 1,000 switches. | - | simulation | p6_bench.test_many_switches (tag): pass; p6_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-08** FREQ_COUNT holds the number of clk_mux rising edges in GATE_LEN clk_c3 cycles after START. | - | simulation | p6_bench.test_freq_gate (tag): pass; p6_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-09** GATE_LEN resets to 25,000,000. | - | simulation | p6_bench.test_reset_values (tag): pass; p6_bench.test_gate_len (tag): pass; p6_bench.test_freq_gate (tag): pass | pass | - |
| **REQ-10** GATE_LEN is readable and writable as 32 bits. | - | simulation | p6_bench.test_gate_len (tag): pass; p6_bench.test_freq_gate (tag): pass | pass | - |
| **REQ-35** A GATE_LEN written below 1000 reads back as 1000. | - | simulation | p6_bench.test_gate_len (tag): pass; p6_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-36** A START with GATE_LEN 0 runs a gate of 1000 clk_c3 cycles. | - | simulation | p6_bench.test_freq_gate (tag): pass | pass | - |
| **REQ-37** A START with GATE_LEN 0 keeps BUSY at 1 until the gate ends, so DONE is not set immediately. | - | simulation | p6_bench.test_freq_gate (tag): pass | pass | - |
| **REQ-11** FREQ_CTRL START self-clears after it starts a gate. | - | simulation | p6_bench.test_freq_gate (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-38** FREQ_STATUS BUSY is 1 during the gate. | - | simulation | p6_bench.test_freq_gate (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-39** FREQ_STATUS DONE is 1 after the gate ends. | - | simulation | p6_bench.test_freq_gate (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-12** SWITCH_COUNT increments by 1 per completed real change of ACTIVE_SEL. | - | simulation | p6_bench.test_sel_switching (tag): pass; p6_bench.test_many_switches (tag): pass; p6_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-13** SEL is RW on bit 0. | - | simulation | p6_bench.test_sel_switching (tag): pass; p6_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-40** SEL resets to 0. | - | simulation | p6_bench.test_reset_values (tag): pass; p6_bench.test_sel_switching (tag): pass | pass | - |
| **REQ-41** The latest SEL value written during a switch is acted on when the current switch ends. | - | simulation | p6_bench.test_sel_switching (tag): pass; p6_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-42** A switch in progress is never aborted by a write to SEL. | - | simulation | p6_bench.test_sel_switching (tag): pass | pass | - |
|  |  | formal | p6_bench.test_sel_switching (replan formal->simulation): pass | pass |  |
| **REQ-14** STATUS bit 0 is SWITCHING. | - | simulation | p6_bench.test_sel_switching (tag): pass | pass | - |
| **REQ-43** STATUS bit 1 is ACTIVE_SEL. | - | simulation | p6_bench.test_sel_switching (tag): pass | pass | - |
| **REQ-15** A write to SNAPSHOT latches the low 32 bits of the muxed counter into MUX_COUNT. | - | simulation | p6_bench.test_snapshot_mux_count (tag): pass; p6_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-16** Register offsets match the request table from 0x010 to 0x038. | - | simulation | p6_bench.test_reset_values (tag): pass; p6_bench.test_register_map (tag): pass; p6_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-17** The 1,000 random switches script ends with SWITCH_COUNT equal to the number of real changes. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-18** Frequency is measured after every 100th switch and matches the selected clock within 1 count per 25,000,000 C3 cycles of jitter. | - | hardware | ila_captures (testplan proof): pending | pending | - |
| **REQ-19** The design uses data/jtag_bus.sv unchanged as the host bus. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-20** The register port is h_we, h_re, h_addr[11:0], h_wdata[31:0], h_rdata[31:0] in the clk domain. | - | simulation | p6_bench.test_register_map (tag): pass; p6_bench.test_bus_timing (tag): pass | pass | - |
| **REQ-21** All registers are 32 bits at 4-byte steps. | - | simulation | p6_bench.test_register_map (tag): pass; p6_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-22** A write takes effect 1 clock after h_we. | - | simulation | p6_bench.test_bus_timing (tag): pass | pass | - |
|  |  | formal | p6_bench.test_bus_timing (replan formal->simulation): pass | pass |  |
| **REQ-23** h_rdata shows the addressed register within 2 clocks after h_re. | - | simulation | p6_bench.test_bus_timing (tag): pass | pass | - |
|  |  | formal | p6_bench.test_bus_timing (replan formal->simulation): pass | pass |  |
| **REQ-44** h_rdata holds the read value until the next h_re. | - | simulation | p6_bench.test_bus_timing (tag): pass | pass | - |
|  |  | formal | p6_bench.test_bus_timing (replan formal->simulation): pass | pass |  |
| **REQ-24** Unmapped addresses read 0. | - | simulation | p6_bench.test_register_map (tag): pass; p6_bench.test_bus_timing (tag): pass; p6_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p6_bench.test_register_map (replan formal->simulation): pass | pass |  |
| **REQ-45** Writes to unmapped addresses change no register. | - | simulation | p6_bench.test_register_map (tag): pass; p6_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p6_bench.test_register_map (replan formal->simulation): pass | pass |  |
| **REQ-25** ID at 0x000 reads 0x20960001. | - | simulation | p6_bench.test_reset_values (tag): pass; p6_bench.test_register_map (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-26** BUILD at 0x004 reads the USR_ACCESSE2 word. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-27** SCRATCH at 0x008 reads back the written 32 bits. | - | simulation | p6_bench.test_register_map (tag): pass; p6_bench.test_bus_timing (tag): pass; p6_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-46** SCRATCH resets to 0. | - | simulation | p6_bench.test_reset_values (tag): pass; p6_bench.test_register_map (tag): pass | pass | - |
| **REQ-28** The two user LEDs are the output port led[1:0]. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-29** sfp_tx_disable is 1 at all times. | - | simulation | p6_bench.test_reset_values (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-30** The design uses 0 GT transceiver channels. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-47** The top-level module is p6_glitchfree_mux_top in rtl/p6_glitchfree_mux_top.sv. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |

Artefacts: 9 (9 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | FAIL | requirements without a passing verification of their stated method: REQ-01:analysis=fail, REQ-31:analysis=fail (REQ-01:analysis: post_route:setup gate post_route:setup = None \| REQ-31:analysis: post_route:setup gate post_route:setup = None). For each, add or fix a test or property that cites it (simulation: a test tagged with the id that passes on every seed; formal: a .sby job tagged with it whose tasks PASS; analysis/hardware: a testplan proof entry naming the flow gate or bring-up step) |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-19T19:34:54Z: text changed none; evidence changed none; stale none; added none; removed none.
