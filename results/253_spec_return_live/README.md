# Brief 253: the spec return on live runs (measured 2026-11-30)

This folder holds the first live checks of the spec return (brief 229): one run in which a role could have raised a late requirement gap, six runs in which a hand-written gap report was planted to exercise the pause, answer, rewind and resume path, the faults those runs exposed, and the records behind every number.

Pre-registration: `PREREG.md` (stamped before any run). Records: `records/<run>/`, `runs.csv`, `logs/`, `evidence/`.

## Headline

- **Did a role find a real late gap? No.** In the one change-arm run (`--spec-return on`, n = 1) no role wrote a `GAP_REPORT.yaml`. The Clarifier did not name the seeded corner (so the seed was valid), stage 2 passed, and the roles settled the corner silently (the RTL samples the CRC at the `h_re` clock, no test covers a push in the clock after it). Control arm not run (the pre-registration says it is run only if the change arm raises a report).
- **Did the planted path complete through resume? Yes, in 2 of 6 attempts, after four fixes.** Run `plant_r8` and `plant_r9` (both **planted**, not found): pause with `REQUIREMENTS_NEEDED.md`, one question, an answer applied (frozen version 2), a rewind to stage 2 with 5 files rewritten and 9 to 11 kept, a real `python -m agent resume`, the run ended `done`, `spec_returns.json` and the `summary.json` `spec_return` block hold non-zero counts. The four earlier attempts (`plant_r4` to `plant_r7`) broke on the problems listed under "What broke and what was fixed".

Weekly usage 11 % before, 13 % after (the shared reading, `usage_check.sh`).

## What was run

All runs: Claude Code 2.1.321 (pinned binary), Sonnet 5.5 medium, simulation only, plan-billed, `--stop-after 2 --verif-level V2 --harness claude_code --board kr260 --max-usd 12 --budget-scale 3.5`, 229's package p3_crc_engine with one clause removed from the further answers (the seed, see `PREREG.md`), prompts from the knowledge pin b255b24. Costs are the run record's plan estimate, not billed spend. No Vivado ran (simulation to the end of stage 2; the synthesis gates of stage 2 run inside the stage).

### Item 1: the seed (found)

| Step | Run | Result |
|---|---|---|
| Clarifier alone, attempt 1 (`--stop-after 0`) | `clar_r1` | 39 s, 0.27 USD plan estimate. The Clarifier fixed "h_rdata shows the addressed register one clock after h_re (within 2 clocks) and holds it" and recorded no assumption or question about a push in that window. Seed accepted (no re-seed needed). |
| Change arm, `--spec-return on` | `on_r1` | `done`, stage 2 passed on its 3rd visit, 813 s, 2.16 USD, 1.77 M tokens. 0 spec returns, 0 gap reports, 0 claims rejected. `spec_returns.json` has no event. |

The corner (a push one clock after `h_re`) is decided silently in this design: `rtl/p3_crc_engine_core.sv` has `if (h_re) h_rdata <= rd_mux;` (sampled at `h_re`) and `tests/crc_bench.py` has no read-then-push case. So the gap stays latent: the project's own gates do not reach it.

### Item 2: planted (never "found")

The planted report is `GAP_REPORT_planted.yaml` (229 schema, ids REQ-27 and REQ-28), copied into the design at the end of the first stage-2 visit by the plant hook (`FDA_SPEC_RETURN_PLANT`, `agent/graph/specreturn.py`, labelled `planted` in `spec_returns.json` and the summary). Setup so that the run pauses: `--interview oracle` with the visible (seed) spec as the oracle's document, so the oracle answers "not specified" to the question; `--requirements standard`, with a package-level `requirements_waivers.yaml` (`evidence/package_requirements_waivers.yaml`: the Clarifier's high-risk defaults and REQ-01 to REQ-60 report-gate conflicts waived with a stated reason) so stage 0 and the stage-2 conflict gate do not stop the run for reasons unrelated to the path under test. I answered the question by hand in `requirements_answers.yaml`, quoting the full document, then ran `python -m agent resume <run-id>`.

| Run (planted) | Pause | Answer applied | Rewind | Then | Fault found |
|---|---|---|---|---|---|
| `plant_r4` | yes | yes (version 2, new REQ-31) | to stage 1, 14 kept, 0 redone | stopped on an unrelated standard-level conflict (RPT-LL-02 against 4 requirements, 17:04); a 2nd resume was a 1 s no-op | summary of the first resume showed no stop reason; saving overstated |
| `plant_r5` | yes | yes | to stage 1, 15 kept | stage 1 visit limit ("visited more than 4 times", check_constraints failed) | stage 1 kept its old visit count |
| `plant_r6` | yes | yes | to stage 1, 11 kept | stage 1 gate failed 4 times in a row (FDA-CON-8, below) | the spec return rewound to a stage whose gate cannot pass with stage-2 files present |
| `plant_r7` | yes | yes (ids set by hand, below) | to stage 1 again (the amender added a new requirement, REQ-35) | same stage 1 stop | rewind target |
| **`plant_r8`** | yes | yes (REQ-35) | **to stage 2**: redone `tests/crc_bench.py`, `verif/checkers/p3_crc_checker.sv`, `verif/testplan.yaml`; 13 kept; 3 tests re-run, 3 kept | stage 2 passed on visit 6, `stop: done` | first resume printed a stale summary (stop empty) |
| **`plant_r9`** | yes | yes (REQ-39) | **to stage 2**: same 3 files redone, 11 kept; 3 tests re-run, 2 kept | stage 2 passed, `stop: done`, `clean_stop` true, 517 s for the resume, 2.37 USD (whole run), the summary written by the resume is the right one | none |

Final `spec_return` block of `plant_r9` (from its `summary.json`): `returns 1, gaps_confirmed 1, claims_rejected 0, found_at_stage [2], model_calls 1, planted {...}, redone [{rewound_to 2, kept_files 9, rewritten_files 5, kept_files_edited_anyway 2, tests_rerun 3, tests_kept 2}], locked_file_edits [model.py, rtl/p3_crc_engine_top.sv]`. The 9 kept and 5 rewritten count two locked files (`model.py`, the top) that roles edited anyway as rewritten (fix 2 below); the planned rewind was 11 kept and 3 redone (`records/plant_r9/spec_returns.json`, `impact`). Hashes of every design file before the answer, and at the end, are in `evidence/plant9_pre_answer_hashes.txt` and `evidence/plant9_final_hashes.txt` (13 unchanged, 8 changed, 1 new: the answers file). The pause file as written is `evidence/plant9_REQUIREMENTS_NEEDED.md`.

Two hand steps, both labelled: (1) in `plant_r7`, `plant_r8` and `plant_r9` I set the pending gap's `ids` in `spec_returns.json` to the two requirements the checker's own reading named (`hand_edit` is recorded in the file), because the planted file's REQ-27 and REQ-28 are other requirements in every run (the Clarifier numbers its requirements differently each run; the checker said so each time: "REQ-27 and REQ-28 have nothing to do with this case"); (2) the answer text is the removed clause quoted from the full document.

## What broke and what was fixed (each with a test that fails before the fix)

All in `agent/tests/test_253_spec_return_plant.py` unless stated.

1. **Fix (ee) of brief 248, DSP site names.** `closure_recipes.py` accepted `DSP48_X..` only. xck26 reports name the sites `DSP48E2_X12Y24` (`results/b142/vivado/k26/ys_c8/m14_mac/timing_worst.rpt`, device xck26-sfvc784); 7-series sites are `DSP48_X..`. The pattern now takes both and refuses the wrong family's name (`agent/tests/test_216_closure_recipes.py::test_dsp_site_names_follow_the_family`). Confirmed from the committed report, not a `get_sites` query (no Vivado run was needed).
2. **The summary overstated the saving.** A new requirement no file cites locks every file ("kept"), then roles edit the top module and the constraints; the summary still said 14 kept, 0 rewritten. A locked file whose hash changed now counts as rewritten (`kept_files_edited_anyway`).
3. **A spec return did not reset the visit count of the stage it rewinds to.** `plant_r5`: stage 1 had two visits before the return and was refused on its fifth. `visits_after_spec_return` now zeroes the target's count (and `test_229_spec_return.py` is updated: it asserted the old rule).
4. **A new requirement always rewound to the architecture.** The amender adds a new requirement for a "not covered" gap, nothing cites it, so every return went to stage 1 and re-ran the stage-1 gates against stage-2 files. The artefacts that cite the requirements the gap concerned (`ids`) are now the ones redone, and the rewind goes to their stage; with no such ids, or when the architecture cites them, it is the old rule.
5. **`python -m agent resume` printed and saved the state before the run.** After `update_state` (a spec-return resume, also `resume --rewind`) `_drive` read the state with the forked checkpoint's config: the summary had the earlier stages, no stop reason, and exit status 0 for a run that had stopped for requirements. `_drive` now reads with the thread config (`thread_config`; a LangGraph test runs where langgraph is installed, and it ran here with the repo venv).

## Known gaps and limits

- **Found = no, n = 1.** One change-arm run, no control, no second pair. Nothing here is a rate. It does not show that roles cannot find a late gap; it shows that on this corner they chose silently, as in 229.
- **A rewind to stage 1 with stage-2 files present cannot pass stage 1's gates on this design.** `check_constraints` (FDA-CON-8) at stage 1 requires every port in `spec.yaml` on the top module; the pilot's `spec.yaml` lists the core's bus ports, the top has the board ports, and stage 2 passes without that check. This shows only after a rewind to stage 1 (`plant_r6`, `plant_r7`: stages 1's gate failed 4 times in a row). Fix 4 avoids it when the gap names a requirement the tests cite, but a rewind to stage 1 itself still has the problem; not fixed here (a stage-1 gate that runs on later-stage files is the planner's decision).
- **Planted ids.** A hand-written report cannot know the Clarifier's requirement numbering; the ids were corrected by hand in 3 runs (above). A role-written report cites the ids it can see.
- **Locks are flags, not gates.** Roles edited "kept" files in every run (the top module, `design.xdc`, `model.py`); they are flagged and now counted as rewritten, but not refused.
- **The planted runs needed waivers** (package-level, stated above) to avoid unrelated stops (the Clarifier's high-risk questions at `standard`; RPT-LL-02 conflicts, which are brief 229's lint/design-standard stop in a different form). `plant_r4` shows the unwaived stop.
- **Savings are not measured.** Files kept against rewritten and tests re-run against kept are counted from the impact record; model cost, wall time and Vivado time saved were not measured (no redo-from-scratch twin of the same planted run, and no Vivado in these runs). `plant_r8`'s summary was rewritten by a no-op second resume (`logs/plant_r8b_resume.log`), so its token and wall columns in `runs.csv` are 0; its summary as the first resume wrote it is `evidence/plant8_summary_after_first_resume.json`. The `runs.csv` rows of `plant_r5` to `plant_r7` come from the stale summaries written before fix 5 (stop empty): their real end was the stage 1 stop in the table.
- Setup runs not counted (kept in `logs/` as records): a first Clarifier run with no access key (`_setup_fault_nokey.log`), one with the old pin (`_setup_fault_pin.log`), a planted run killed by me for a setup change (`_aborted_plant_with_oracle.log`), two planted setups that stopped at stage 0 under `standard` (`_aborted_plant_standard_*`).
- The prompts are unchanged (the roles' gap note is in code, brief 229), so no request golden and no knowledge-bank change.

## Records

- `PREREG.md`: stamped before any run. `GAP_REPORT_planted.yaml`: the planted report. `run253.sh`, `resume253.sh`: the launch scripts used (paths are this machine's; no heavy slot was held after the planner's message).
- `runs.csv`: one row per counted run, from `tools/spec_return_collect.py`. `records/<run>/`: summary, config, `spec_returns.json`, `frozen.json`, spec, pause and answers files, spec-return routing events and stage events, from `tools/spec_return_live_records.py`.
- `logs/`: the launch logs and resume logs. `evidence/`: file hashes before the answer and at the end for each planted run, the pause files, the waivers file.
- Tests: `agent/tests/test_253_spec_return_plant.py` (plant hook, fixes 2 to 5), `agent/tests/test_216_closure_recipes.py` (fix 1), `agent/tests/test_229_spec_return.py` (visit rule updated).

## Reproduce

- Tests: `FDA_PROMPTS_DIR=<knowledge pin>/prompts python -m pytest agent/tests/test_253_spec_return_plant.py agent/tests/test_229_spec_return.py agent/tests/test_216_closure_recipes.py` (the LangGraph test needs the repo venv; the system python skips it).
- Change arm: the arguments in `PREREG.md` with `--spec-return on` on the seeded package (`run253.sh on <package> 1`); Clarifier alone: `run253.sh clar <package> 1`.
- Planted: `FDA_SPEC_RETURN_PLANT=results/253_spec_return_live/GAP_REPORT_planted.yaml FDA_SPEC_RETURN_PLANT_STAGE=2 python -m agent run <spec.md> --interview oracle --hidden-spec <the visible spec> --requirements standard --spec-return on --stop-after 2 ...` with the waivers file beside the spec; it exits 3 with `REQUIREMENTS_NEEDED.md`; write `requirements_answers.yaml` (`G1: {answer, who}`) in the design directory; `python -m agent resume <run-id>`.
- Records: `python tools/spec_return_live_records.py runs/<run_id>:<label>`; `python tools/spec_return_collect.py runs/<run_id> ...`.
