Failure kind of each run that has one, from `results/361_rate_round2/records` (34 runs; a run that passed and had no failure is not listed).

| Run | Own gates | Kind | Also | Rule | Flow faults seen | False gates not named |
|---|---|---|---|---|---|---|
| p1_clkmeter r1 | failed | unknown | - | no_rule | 0 | - |
| p3_crc_engine r1 | failed | our_flow | - | flow_xdc_no_path | 3 | - |
| p3_crc_engine r2 | failed | our_flow | - | flow_xdc_no_path | 3 | post_synth_cdc_no_critical |
| p6_glitchfree_mux r1 | passed | none | - | - | 1 | - |
| p6_glitchfree_mux r2 | passed | none | - | - | 1 | - |
| p6_glitchfree_mux r3 | failed | our_flow | - | flow_xdc_command | 3 | bitstream_present |
| t1_elevator_fsm r1 | passed | unknown | - | hidden_tests_failed | 0 | - |
| t1_pattern_sequencer r1 | passed | unknown | - | hidden_tests_failed | 0 | - |
| t2_adt7420_alarm r1 | passed | unknown | - | hidden_tests_failed | 0 | - |
| t2_i2c_cmd_master r1 | failed | unknown | - | no_rule | 0 | - |
| t2_i2c_scanner r1 | failed | unknown | - | no_rule | 0 | - |
| t2_pdm_vu r1 | failed | our_flow | - | recheck_refuted | 2 | - |
| t2_qspi_sfdp r1 | passed | unknown | - | hidden_tests_failed | 0 | - |
| t2_sevenseg_marquee r1 | passed | unknown | - | hidden_tests_failed | 0 | - |
| t2_spi_master_modes r1 | failed | our_flow | unknown | recheck_refuted | 2 | - |
| t2_vga_sprite r1 | failed | our_flow | - | recheck_refuted | 11 | - |

Counts: our_flow 6, unknown 8.
