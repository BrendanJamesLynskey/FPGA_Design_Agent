Failure kind of each run that has one, from `results/333_rate_baseline/records` (34 runs; a run that passed and had no failure is not listed).

| Run | Own gates | Kind | Also | Rule | Flow faults seen | False gates not named |
|---|---|---|---|---|---|---|
| p2_bram_rom r3 | failed | unknown | - | no_rule | 0 | - |
| p3_crc_engine r2 | failed | unknown | - | no_rule | 0 | - |
| p5_async_fifo r3 | failed | missing_evidence | - | inconclusive | 0 | - |
| p6_glitchfree_mux r1 | passed | none | - | - | 1 | - |
| p6_glitchfree_mux r2 | failed | our_flow | - | flow_xdc_command | 2 | - |
| p6_glitchfree_mux r3 | failed | our_flow | - | flow_xdc_command | 2 | - |
| t1_bcd_updown r1 | failed | unknown | - | no_rule | 0 | - |
| t1_debounce_bank r1 | failed | unknown | design | no_rule | 0 | - |
| t1_elevator_fsm r1 | passed | unknown | - | hidden_tests_failed | 0 | - |
| t1_press_classifier r1 | failed | unknown | - | no_rule | 0 | - |
| t2_adt7420_alarm r1 | passed | unknown | - | hidden_tests_failed | 0 | - |
| t2_i2c_cmd_master r1 | passed | unknown | - | hidden_tests_failed | 0 | - |
| t2_i2c_scanner r1 | passed | unknown | - | hidden_tests_failed | 0 | - |
| t2_pdm_vu r1 | failed | our_flow | - | recheck_refuted | 2 | - |
| t2_qspi_sfdp r1 | passed | unknown | - | hidden_tests_failed | 0 | - |
| t2_sevenseg_marquee r1 | passed | unknown | - | hidden_tests_failed | 0 | - |
| t2_spi_master_modes r1 | passed | none | - | - | 1 | - |
| t2_vga_sprite r1 | failed | unknown | - | no_rule | 1 | - |

Counts: our_flow 3, missing_evidence 1, unknown 12.
