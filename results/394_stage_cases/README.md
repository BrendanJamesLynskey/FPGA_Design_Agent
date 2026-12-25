# Stage-level cases from rounds 1 and 2 (brief 394)

29 cases taken from kept failures of the two success-rate rounds (public development tasks and pilots only). Each starts a kept run again at a
stage it failed, so that one question can be asked in minutes and repeated. **No case has been run live: the outcomes below are those of the kept
runs.** By stage: 4 at stage 0, 15 at stage 2, 10 at stage 3. By purpose: 8 where the flow itself was at fault, 10 where
the run stopped at that stage, 11 controls that the kept run repaired (a change must not make these worse).

How a case works and what it does not restore: [docs/stage_cases.md](../../docs/stage_cases.md).

| Case | Purpose | Stage | Starts after visit | Kept run | Kind of the failure | False gates |
|---|---|---|---|---|---|---|
| `r1-t2_pdm_vu_r1-s0` | flow | 0 | 2 | did not pass | unknown | `spec_signed` |
| `r2-t2_pdm_vu_r1-s0` | flow | 0 | 2 | did not pass | unknown | `spec_signed` |
| `r2-t2_spi_master_modes_r1-s0` | flow | 0 | 2 | did not pass | unknown | `spec_signed` |
| `r2-t2_vga_sprite_r1-s0` | flow | 0 | 2 | did not pass | unknown | `spec_signed` |
| `r1-p6_glitchfree_mux_r2-s3` | flow | 3 | 1 | passed at visit 2 | our_flow | `constraints_post_synth` |
| `r1-p6_glitchfree_mux_r3-s3` | flow | 3 | 1 | passed at visit 2 | our_flow | `constraints_post_synth` |
| `r2-p6_glitchfree_mux_r2-s3` | flow | 3 | 1 | passed at visit 3 | our_flow | `constraints_post_synth` |
| `r2-p6_glitchfree_mux_r3-s3` | flow | 3 | 1 | passed at visit 4 | our_flow | `constraints_post_synth` |
| `r2-p3_crc_engine_r1-s3` | stopped | 3 | 1 | did not pass | unknown | `constraints_post_synth` |
| `r2-p3_crc_engine_r2-s3` | stopped | 3 | 1 | did not pass | unknown | `constraints_post_synth` |
| `r2-t2_i2c_cmd_master_r1-s2` | stopped | 2 | 1 | did not pass | unknown | `lint`, `simulate`, `verif_v3`, `stage_rtl`, `customer_reqs` |
| `r2-t2_i2c_scanner_r1-s2` | stopped | 2 | 1 | did not pass | unknown | `simulate`, `verif_v3`, `customer_reqs` |
| `r2-p4_fir_dsp_r3-s2` | stopped | 2 | 1 | did not pass | unknown | `simulate`, `verif_v3`, `customer_reqs` |
| `r1-p4_fir_dsp_r1-s2` | stopped | 2 | 1 | did not pass | unknown | `simulate`, `verif_v3`, `customer_reqs` |
| `r1-t1_press_classifier_r1-s2` | stopped | 2 | 1 | did not pass | unknown | `simulate`, `verif_v3`, `customer_reqs` |
| `r1-p5_async_fifo_r3-s2` | stopped | 2 | 1 | did not pass | missing_evidence | `customer_reqs` |
| `r1-t2_vga_sprite_r1-s2` | stopped | 2 | 1 | did not pass | unknown | `simulate` |
| `r1-t1_debounce_bank_r1-s3` | stopped | 3 | 1 | did not pass | unknown | `constraints_post_synth` |
| `r2-p2_bram_rom_r1-s2` | control | 2 | 1 | passed at visit 4 | unknown | `simulate`, `verif_v3`, `customer_reqs` |
| `r2-t1_sync_fifo_regs_r1-s2` | control | 2 | 1 | passed at visit 3 | unknown | `simulate`, `verif_v3`, `customer_reqs` |
| `r2-t1_pattern_sequencer_r1-s2` | control | 2 | 1 | passed at visit 4 | unknown | `simulate`, `verif_v3`, `customer_reqs` |
| `r1-t2_adt7420_alarm_r1-s2` | control | 2 | 1 | passed at visit 4 | unknown | `simulate`, `verif_v3`, `customer_reqs` |
| `r2-p3_crc_engine_r3-s2` | control | 2 | 1 | passed at visit 3 | unknown | `simulate`, `verif_v3` |
| `r1-t1_debounce_bank_r1-s2` | control | 2 | 1 | passed at visit 3 | unknown | `simulate`, `verif_v3`, `customer_reqs` |
| `r1-p1_clkmeter_r1-s2` | control | 2 | 1 | passed at visit 3 | design | `report_gates` |
| `r2-p3_crc_engine_r1-s2` | control | 2 | 1 | passed at visit 2 | design | `report_gates` |
| `r1-t1_bcd_updown_r1-s3` | control | 3 | 1 | passed at visit 2 | unknown | `constraints_post_synth` |
| `r2-p5_async_fifo_r1-s3` | control | 3 | 1 | passed at visit 2 | tool_infrastructure | `constraints_post_synth` |
| `r1-p4_fir_dsp_r2-s3` | control | 3 | 1 | passed at visit 3 | unknown | `constraints_post_synth` |

For each case `cases.json` says what is shown without a model (`shown_without_a_model`) and what only a live run can show (`live_shows`).

- **Shown without a model, all 29:** the case sets up from the kept run and its files are those of the failed visit (`probe.json`).
- **The four stage-0 cases, in addition:** today's clarify checks no longer make the refusal the kept run got (brief 379).
- **Shown on the build machine for two cases** (`r2-t2_i2c_scanner_r1-s2`, `r1-p6_glitchfree_mux_r2-s3`): the graph continues at the case's stage and
  visit, with a stand-in model that writes nothing.
- **Only a live run can show:** that any repair happens.

## Files

| File | Holds |
|---|---|
| `cases.json` | The catalogue the runner reads |
| `probe.json` | What the no-model probe found for each case: files exact, checkpoint files removed, failing lines, kind |
| `build_cases.py` | Writes both, from the records and the kept run folders; the chosen cases are listed in it |

## Reproduce

```bash
python results/394_stage_cases/build_cases.py --round1-runs <dir> --round2-runs <dir>
python -m agent.graph.stage_case probe all --runs <dir> --runs <dir>
```

Both need the kept run folders, which stay on the build machine; neither calls a model or runs a tool.

## Known gaps and limits

- No live run: how often a case passes with the unchanged agent is not known, so no case is yet known to be stable enough for a per-case rule.
- The cases are chosen by hand from failures, so their pass rate says nothing about the success rate on the whole set.
- Most failing lines have no rule in the failure-kind sorter yet (`unknown`).
- No case at stages 4 to 9: those need the board or a full build, and the kept failures there are few.
