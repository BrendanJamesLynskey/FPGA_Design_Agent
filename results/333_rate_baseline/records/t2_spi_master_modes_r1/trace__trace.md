# Traceability matrix: t2_spi_master_modes_r1

Generated 2026-12-22T15:51:19Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `259144f99b33` (dirty tree); knowledge-bank pin `eaf6794`; 30 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** The top module is named t2_spi_master_modes_top. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-02** The top module exposes the ports CLK100MHZ, CPU_RESETN, UART_TXD_IN, UART_RXD_OUT, JB1, JB2, JB3, JB4. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-03** The top module has the parameters CLKS_PER_BIT, TIMEOUT_CYCLES, BUILD_STAMP. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-04** CLKS_PER_BIT is 868. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-05** TIMEOUT_CYCLES is 100000. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-06** JB1 drives chip select, active low. | - | simulation | spi_bench.test_reset_values_and_map (tag): pass; spi_bench.test_modes_w8 (tag): pass; spi_bench.test_modes_w16 (tag): pass; spi_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-07** JB2 drives MOSI. | - | simulation | spi_bench.test_modes_w8 (tag): pass; spi_bench.test_modes_w16 (tag): pass; spi_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-08** JB3 is the MISO input. | - | simulation | spi_bench.test_modes_w8 (tag): pass; spi_bench.test_modes_w16 (tag): pass; spi_bench.test_miso_and_loopback (tag): pass; spi_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-09** JB4 drives SCLK. | - | simulation | spi_bench.test_modes_w8 (tag): pass; spi_bench.test_modes_w16 (tag): pass; spi_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-10** CPOL is selectable in CTRL bit [0]. | - | simulation | spi_bench.test_modes_w8 (tag): pass; spi_bench.test_modes_w16 (tag): pass; spi_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-52** CPHA is selectable in CTRL bit [1]. | - | simulation | spi_bench.test_modes_w8 (tag): pass; spi_bench.test_modes_w16 (tag): pass; spi_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-11** In each of the four SPI modes JB4 idles at the CPOL level. | - | simulation | spi_bench.test_modes_w8 (tag): pass; spi_bench.test_modes_w16 (tag): pass | pass | - |
| **REQ-12** In each of the four SPI modes MISO is sampled on the edge defined by CPHA. | - | simulation | spi_bench.test_modes_w8 (tag): pass; spi_bench.test_modes_w16 (tag): pass; spi_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-53** In each of the four SPI modes MOSI is changed on the edge defined by CPHA. | - | simulation | spi_bench.test_modes_w8 (tag): pass; spi_bench.test_modes_w16 (tag): pass; spi_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-13** Frames are sent MSB first when CTRL.LSB is 0. | - | simulation | spi_bench.test_modes_w8 (tag): pass; spi_bench.test_modes_w16 (tag): pass; spi_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-14** Frames are sent LSB first when CTRL.LSB is 1. | - | simulation | spi_bench.test_modes_w8 (tag): pass; spi_bench.test_modes_w16 (tag): pass; spi_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-15** A frame is 8 clocked bits when CTRL.W16 is 0. | - | simulation | spi_bench.test_modes_w8 (tag): pass; spi_bench.test_config_latched_at_start (tag): pass; spi_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-16** A frame is 16 clocked bits when CTRL.W16 is 1. | - | simulation | spi_bench.test_modes_w16 (tag): pass; spi_bench.test_config_latched_at_start (tag): pass; spi_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-17** For 8-bit frames TXDATA bits [7:0] are sent. | - | simulation | spi_bench.test_modes_w8 (tag): pass | pass | - |
| **REQ-18** For 8-bit frames RXDATA holds the received frame right-aligned with bits [15:8] equal to 0. | - | simulation | spi_bench.test_modes_w8 (tag): pass | pass | - |
| **REQ-19** The SCLK half period equals the DIV value in CLK100MHZ cycles. | - | simulation | spi_bench.test_sclk_div_timing (tag): pass; spi_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | spi_bench.test_sclk_div_timing (replan formal->simulation): pass | pass |  |
| **REQ-20** A write of 0 to DIV is ignored entirely, so DIV keeps its old value. | - | simulation | spi_bench.test_div_register (tag): pass | pass | - |
|  |  | formal | spi_bench.test_div_register (replan formal->simulation): pass | pass |  |
| **REQ-54** A write of 1 to DIV is ignored entirely, so DIV keeps its old value. | - | simulation | spi_bench.test_div_register (tag): pass | pass | - |
|  |  | formal | spi_bench.test_div_register (replan formal->simulation): pass | pass |  |
| **REQ-21** A write of 2 to DIV is accepted. | - | simulation | spi_bench.test_div_register (tag): pass | pass | - |
| **REQ-22** With DIV at 2 the SCLK half period is 2 CLK100MHZ cycles. | - | simulation | spi_bench.test_sclk_div_timing (tag): pass | pass | - |
| **REQ-23** After reset DIV reads 50. | - | simulation | spi_bench.test_reset_values_and_map (tag): pass; spi_bench.test_div_register (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-24** With DIV at 50 the SCLK period is 100 CLK100MHZ cycles (1 MHz). | - | simulation | spi_bench.test_sclk_div_timing (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-25** With CS_HOLD at 0 JB1 is low for exactly one frame and high after it. | - | simulation | spi_bench.test_sclk_div_timing (tag): pass; spi_bench.test_cs_hold_chain (tag): pass; spi_bench.test_cs_hold_not_latched (tag): pass; spi_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-26** With CS_HOLD at 1 JB1 stays low between consecutive frames. | - | simulation | spi_bench.test_cs_hold_chain (tag): pass; spi_bench.test_cs_hold_not_latched (tag): pass; spi_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-27** Clearing CS_HOLD to 0 while no frame is in progress sets JB1 high within 2 clocks of the CTRL write. | - | simulation | spi_bench.test_cs_hold_chain (tag): pass; spi_bench.test_cs_hold_clear_idle (tag): pass | pass | - |
|  |  | formal | spi_bench.test_cs_hold_clear_idle (replan formal->simulation): pass | pass |  |
| **REQ-28** CS setup is DIV clocks from JB1 falling to the first SCLK edge. | - | simulation | spi_bench.test_sclk_div_timing (tag): pass; spi_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-29** CS hold is DIV clocks from the last SCLK edge to JB1 rising. | - | simulation | spi_bench.test_sclk_div_timing (tag): pass; spi_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-30** CS_HOLD is not latched at frame start. | - | simulation | spi_bench.test_cs_hold_chain (tag): pass; spi_bench.test_cs_hold_not_latched (tag): pass | pass | - |
| **REQ-31** CTRL (except CS_HOLD) is taken when a frame starts. | - | simulation | spi_bench.test_config_latched_at_start (tag): pass; spi_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-55** DIV is taken when a frame starts. | - | simulation | spi_bench.test_config_latched_at_start (tag): pass | pass | - |
| **REQ-32** Changing CTRL or DIV during a frame does not affect that frame. | - | simulation | spi_bench.test_config_latched_at_start (tag): pass | pass | - |
|  |  | formal | spi_bench.test_config_latched_at_start (replan formal->simulation): pass | pass |  |
| **REQ-33** A write to TXDATA while BUSY is 0 starts a frame. | - | simulation | spi_bench.test_modes_w8 (tag): pass; spi_bench.test_modes_w16 (tag): pass; spi_bench.test_status_flags (tag): pass | pass | - |
| **REQ-34** RXDATA holds the received frame after the frame ends. | - | simulation | spi_bench.test_modes_w8 (tag): pass; spi_bench.test_modes_w16 (tag): pass; spi_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-35** STATUS bit 0 (BUSY) is 1 during a frame and 0 otherwise. | - | simulation | spi_bench.test_status_flags (tag): pass | pass | - |
|  |  | formal | spi_bench.test_status_flags (replan formal->simulation): pass | pass |  |
| **REQ-36** STATUS bit 1 (DONE) is set at the end of a frame. | - | simulation | spi_bench.test_modes_w8 (tag): pass; spi_bench.test_modes_w16 (tag): pass; spi_bench.test_status_flags (tag): pass; spi_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-37** Writing 1 to STATUS bit 1 clears DONE. | - | simulation | spi_bench.test_status_flags (tag): pass | pass | - |
| **REQ-38** STATUS bit 2 (CS_ACTIVE) is 1 while JB1 is low. | - | simulation | spi_bench.test_modes_w8 (tag): pass; spi_bench.test_cs_hold_chain (tag): pass; spi_bench.test_status_flags (tag): pass | pass | - |
| **REQ-39** With CTRL.LOOP at 1 the received frame equals the transmitted frame. | - | simulation | spi_bench.test_sclk_div_timing (tag): pass; spi_bench.test_miso_and_loopback (tag): pass; spi_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-40** With CTRL.LOOP at 0 the received bits come from the JB3 pin. | - | simulation | spi_bench.test_modes_w8 (tag): pass; spi_bench.test_modes_w16 (tag): pass; spi_bench.test_miso_and_loopback (tag): pass; spi_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-41** All registers are accessible only through the test shell over the USB-UART. | - | simulation | spi_bench.test_reset_values_and_map (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-42** The design ID reads as the ASCII string SPIM. | - | simulation | spi_bench.test_reset_values_and_map (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-43** The register map has CTRL at 0x00, DIV at 0x01, TXDATA at 0x02, RXDATA at 0x03, STATUS at 0x04 with the reset values and bit fields given in the answered register map. | - | simulation | spi_bench.test_reset_values_and_map (tag): pass; spi_bench.test_div_register (tag): pass | pass | - |
| **REQ-44** Offsets 0x05 to 0x7F read 0. | - | simulation | spi_bench.test_reset_values_and_map (tag): pass | pass | - |
| **REQ-56** Writes to offsets 0x05 to 0x7F change no register. | - | simulation | spi_bench.test_reset_values_and_map (tag): pass | pass | - |
| **REQ-45** CPU_RESETN is active low on pin C12. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-46** Asserting CPU_RESETN takes effect immediately without waiting for a CLK100MHZ edge. | - | simulation | spi_bench.test_reset_async (tag): pass | pass | - |
|  |  | formal | spi_bench.test_reset_async (replan formal->simulation): pass | pass |  |
| **REQ-47** CPU_RESETN release is synchronised to CLK100MHZ. | - | simulation | spi_bench.test_reset_async (tag): pass | pass | - |
|  |  | analysis | post_route:setup (testplan proof): pass | pass |  |
| **REQ-48** On reset every register returns to its reset value. | - | simulation | spi_bench.test_reset_values_and_map (tag): pass; spi_bench.test_reset_async (tag): pass | pass | - |
|  |  | formal | spi_bench.test_reset_async (replan formal->simulation): pass | pass |  |
| **REQ-49** On reset no frame is in progress. | - | simulation | spi_bench.test_reset_values_and_map (tag): pass; spi_bench.test_reset_async (tag): pass | pass | - |
|  |  | formal | spi_bench.test_reset_async (replan formal->simulation): pass | pass |  |
| **REQ-50** On reset JB1 is high, JB4 is low, and JB2 is low. | - | simulation | spi_bench.test_reset_async (tag): pass | pass | - |
|  |  | formal | spi_bench.test_reset_async (replan formal->simulation): pass | pass |  |
| **REQ-51** The design meets timing at 100 MHz with no negative slack. | - | analysis | post_route:setup (testplan proof): pass | pass | - |

Artefacts: 14 (14 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-22T15:33:48Z: text changed none; evidence changed none; stale none; added none; removed none.
