# Brief 320 report: the four flow tests that failed on clean main, and the waiver lists 316 left agent-written

Plain headline: **The four flow tests did not fail because of a regression in the agent: two failed because another test deleted `FDA_PROMPTS_UNPINNED` for the tests after it, one needs private prompts that a worktree does not have (now a named skip), and one asked the Lean tool for its version from the wrong folder and got the default toolchain instead of the pinned one (and its driver test needed elan on PATH). A waiver an agent run adds to `architecture.yaml`, `verif/testplan.yaml` or `verif/fsm.yaml` now excuses nothing. A `translate_off` region in a file the agent wrote no longer hides lines from the standards and portability scans. The synthesis-report gates now also judge the synthesis a later build wrote.**

Executor: Sonnet 5.5, 2026-12-15 (stamps from `date`). Branch `b320-tests` from main `aecacc20a`. Code and tests only: no Vivado, no board, no model run.

## 1. The four flow tests (item 1)

Each was run on clean main `aecacc20a` first (worktree and the main checkout), alone and with the environment the earlier briefs used (`FDA_PROMPTS_DIR` set, `FDA_PROMPTS_UNPINNED=1`), and then in the whole `flow/tests` run. The four do not fail the same way, and two of the causes are in the tests themselves.

| Test | Cause | Fix |
|---|---|---|
| `test_55_vhdl::test_vhdl_conventions_name_the_boundary` and `test_73_axi_profile::test_the_clarify_and_rtl_prompts_describe_the_three_profiles` | test pollution: `test_114_doc_crossread` set `FDA_PROMPTS_UNPINNED=1` and then **deleted** it, so the owner's own setting was gone for every later test. 55 and 73 sort after 114 and fail with "prompt manifest hash ... is not the pinned ..." (reproduced on main: `pytest flow/tests/test_114_doc_crossread.py flow/tests/test_55_vhdl.py flow/tests/test_73_axi_profile.py` with the variables set fails 2 of 64) | `test_114` uses `monkeypatch.setenv`, which restores the value; 64 pass |
| `test_05n_floors::test_tests_role_checklist_and_prompt_state_the_floors_and_name_no_missing_tool` | environment: needs the private Verifier prompt. It sorts before 114, so it fails only without the variables, or in a worktree (no `FDA_Design_Agent_Knowledge` beside it): `PromptUnavailable` | skip, naming the reason, when the prompts are not available at the pin (`needs_prompts` in `agent/tests/prompt_checks.py`; also applied to 55 and 73) |
| `test_125_lean_tier` (`test_a_live_build_agrees_with_the_committed_record`, and `test_the_driver_feeds_the_checker_back_and_stops_when_it_builds`) | two faults. `flow/lean_tier.build_live` asked `lean --version` from the repo root, where elan answers with its default toolchain (4.37.0 here) while the build ran on the pinned 4.36.0: a real fault in the recorded version (fixed: ask from inside the project). The driver test ran `prove.py`, which calls a bare `lake`, with elan's folder missing from PATH outside a login shell (fixed: the test puts it on PATH) | both fixed; 31 pass in 197 s (they need elan and both toolchains: CI skips them as before) |

- No assertion was changed or weakened. The skip for the prompt tests is for a machine that does not have the prompts at the pin; CI has them (it checks the private repository out at the pin) and runs the tests.
- The failing-test state before each fix is main `aecacc20a` itself (the tests exist there and fail as above). Tests added for the causes: `test_the_version_is_asked_from_inside_the_project`; the pollution is checked by the 64-test command above.
- Whole `flow/tests` after the fixes on this branch (with the variables set): 2564 passed, 3 failed, 18 skipped before the 114 and driver fixes (the 3 were exactly 55, 73 and the Lean driver test); after them the three files pass.
- Still failing in this environment, not in the brief and not changed: 4 agent tests that compare against the pinned private prompts and fail wherever the private checkout is newer than the pin (`test_08f_golden_requests::test_every_request_path_is_unchanged_from_the_golden`, `test_99_prompts` two tests, `test_104_options::test_more_assigns_unique_ids_and_edit_keeps_the_order`); all four fail the same way on clean main in the main checkout with the same variables (run for this report). CI runs them at the pin.

## 2. Waiver lists (item 2)

**Reproduced first** (commit `fc668348c`, tests only, on main's behaviour): with a baseline taken at the start, an entry the agent adds afterwards still excused the finding in all three places: a `cdc_waivers` entry made an unsafe crossing pass (`cdcfx_m3`, cell `s1_reg`), a `waivers.functional_bins` entry in the testplan was read by the V3 gate, a `waive` list in `fsm.yaml` made a missing state pass. 4 of the 7 tests of that commit failed (the other 3 pin the unchanged behaviour: a waiver that was there at the start still counts; no baseline means every entry counts).

**Rule** (`flow/waiver_trust.py`): an agent run takes a baseline of the three lists before its first role speaks (`run._pin_run` calls `snapshot`; `build/waiver_baseline.json`, which no role can write; a resumed run keeps its first). An entry is trusted when it is in the baseline (it came with the design, the user's package or a person's edit) or in `approved_waivers.yaml` (the owner's; no role can write it). Any other entry is ignored by the gate and listed as `ignored_agent_waivers` in the gate's result; what the agent would waive goes to `waiver_proposals.yaml` (316). Wired into `flow/gates.py` (`_cdc_structure`), `flow/verif_gates.py` (`load_inputs`, so the traceability matrix reads the same plan) and `flow/fsm_coverage.py`. The run record keeps the baseline and the owner's file with their hashes (`waiver_baseline`, `approved_waivers` in `summary.json`).

**Limits.** With no baseline, every entry counts (a person running the flow; every design before an agent run; the CI tests). A fresh agent run in a design that an earlier agent run already changed takes its baseline from what is there, so waivers the earlier run wrote count in the later one. `// std-waive:` comments already in a file before the run also stay (316 stops the count rising).

**Other agent-writable files that can silence or soften a gate** (the brief asked to close or record each):

| File and key | Written by | Effect | Status |
|---|---|---|---|
| `architecture.yaml` `cdc_waivers`, `verif/testplan.yaml` `waivers`, `verif/fsm.yaml` `waive` | Designer, Verifier | excuse findings | closed here |
| `architecture.yaml` `crossings` (a `static` or `reset` type) | Designer | `flow/cdc_margin.py` writes a "quasi-static, waived" line and skips the skew bound for that crossing; the structure gate is not affected | recorded, not closed |
| `<job>.rigour.yaml` `depth` (`why`, `enough`) and `unclaimed` | Verifier | a written depth justification changes a bounded formal result from "unjustified" to "justified"; the label stays `bounded` | recorded, not closed |
| `design.xdc` exceptions | Designer | judged by the exceptions gate; only a root `waivers.yaml` (blocked since 316) can waive TIMING-47 | no gap |
| `verif/testplan.yaml` `thresholds` | Verifier | cannot go below the floors (brief 05n) | no gap |
| `// std-waive:`, `verilator lint_off`, `cdc-waive` in RTL | Designer | refused when the count rises (316) | closed in 316 |

## 3. translate_off (item 3)

`translate_off` ... `translate_on` removed lines from the standards scan (`STD-COMB-01`, `STD-INIT-01`, the register-initial-value scan) and the portable-RTL scan. In an agent run the baseline records how many such pragmas each `rtl/*` file held at the start. A region hides lines only when the file was there at the start and has no more pragmas than it had; in a file the agent wrote or added a pragma to, the lines inside are scanned and a finding is reported (tests: `test_translate_off_in_an_agent_written_file_hides_nothing`, `..._supplied_at_the_start_still_hides`). Files outside the design's own `rtl/` (vendor, shell, the user's `data/`) are never scanned by those rules; `*sim_stubs*` files are exempt as they are from the style rules; with no baseline nothing changes.

**Not done:** lint itself. Whether Verilator, Icarus or xvlog skip a `translate_off` region was not measured (no Verilator on the workstation); the standards and portability scans were the ones that provably hid lines. A design that uses `translate_off` for simulation-only code in its own new files will now see findings in those lines in an agent run: that is the intended effect, and a person can approve a region by supplying the file at the start.

## 4. Synthesis-report checks (item 4)

Evidence (`results/320_flow_tests_waiver_lists/recount.py`, `recount.txt`): of the 18 saved runs of 307 and 310, **2 wrote `rtl/*` at a stage after synthesis** (307 p5 r1 in timing closure; 307 p5 r2 in timing and DRC closure), both paused runs (2 of 9). The report gates (`logic_levels`, `control_sets`, `synth_log`) ran only at stages 2, 3 and 4, so those RTL changes were never judged by them. `flow/build.tcl` runs `synth_design` and writes `timing_summary_synth.rpt` in every build that starts from RTL, so the report on disk after a later build is the later synthesis. Re-running the checks is a read of records, with no Vivado session, so it was cheap: **implemented**. `report_gates` is now a gate of stages 5 to 9, evaluated after the stage's build (`run.node_work`), and a blocking RPT-LL-02, RPT-CS-02 or RPT-LOG-03 fails it with the finding's text, as at stage 3 and 4. It is `None` (no failure) when the build wrote no synthesis report. It runs after the build, not at 316's re-verify moment, because the re-verify fires before the build and the report on disk is then the previous build's.

**Not shown:** that the later builds' synthesis report is rewritten (read from `build.tcl`, not seen in a live build) and what the gate does to a real run (no Vivado). The gate on an unchanged synthesis returns what stage 4 returned, so a passing design is not affected.

## 5. Checks run

See the end of `_handoff/fpga_agent/progress/320.log` and the PR's CI. New tests: `flow/tests/test_320_waiver_trust.py` (9), `agent/tests/test_320_gates_and_files.py` (20), `test_the_version_is_asked_from_inside_the_project`.

## What is illustrative

The three waiver tests use one fixture each (`cdcfx_m3`, the `t1_dimmer_counter` testplan, a small FSM); no saved agent run is re-scored. The recount counts files the roles wrote, not whether a gate would have failed.

## Known gaps

The two files in the table above (`crossings`, `rigour.yaml`); lint and `translate_off`; the baseline of a second agent run in the same design; the later-build report gate not seen live; the prompt tests skip when the prompts are not at the pin; four agent tests that need the pinned prompts still fail against a newer private checkout.

## Gotchas

The skip reason prints the pin mismatch, not prompt text. `build/waiver_baseline.json` makes a `build/` directory in the design at the start of a run (a design with no `build/` yet gains one).

## Follow-ups for the planner

1. Decide whether `crossings` types and `rigour.yaml` `depth` entries get the same baseline rule (small: the same module, two more kinds).
2. Measure how Verilator and xvlog treat `translate_off` once a Verilator is available, so lint can follow.
3. Course impact: none.
