# Brief 325 report: "rtl: did not run", the generate-block pin, the frozen architecture, the fresh-evidence comparison and the Architect line for mux cascades

Plain headline: **the harness now makes the RTL-stage record itself, so the line that ended three of the last eleven pilot runs cannot end a stage 2 on its own again; the reading behind the brief was only half right (the harness had tried a build each time, and the build was refused before synthesis for incomplete constraints, not forgotten by the model); the generate-block pin and the declared-mux spelling are accepted in the forms the flow writes; the frozen architecture file was already refused to later roles, so that item is a test only; skipped tests are compared by their reason; and the b96 record could not be re-recorded here (a one-case edit of a committed record was blocked), so issue 326 stays open with exactly one real difference left.**

Interview note: when a gate says "did not run", check which code path should have run it before telling the agent to run it; here the record needs only an elaboration, which needs no constraints, so the harness can make it whatever the constraint state is.
How to say it: "three stops on one line; the build had been refused by a pre-synthesis check, so the flow's RTL record never existed; the harness now elaborates the RTL on its own once lint passes, and the failing line says what makes the record."

Executor: Sonnet 5.5, 2026-12-17 (stamps from `date`). Branch `b325-stage2` from main `d4d8854f8`; public PR 455; knowledge PR 131 (head `00f23a28848c279b3b88b94d7d4c6a3c504ec726`). Results: [results/325_stage2_fixes/README.md](../results/325_stage2_fixes/README.md). Failing-test commit before every fix: `d8c6dcbde`.

## Done (decisions A to E as made)

| | Decision | What was done |
|---|---|---|
| A | The harness elaborates the RTL itself | `agent.graph.run.ensure_rtl_record` runs at the end of the stage 2 gate: with lint passing, no run-less service and no `methodology_rtl.rpt` for this RTL, it builds `until="rtl"` and reads the gates from that build. The build tool gained the stop `rtl` (`synth_design -rtl` and `report_methodology`, then `stop_here rtl` in `flow/build.tcl`; `flow/prepare.py`, `flow/build_cache.py` know the stop). The elaboration is not held up by the pre-synthesis constraint check (FDA-CON-14/15) and leaves no stamp that would pass for synthesis evidence. A refusal for the Vivado limit goes through the same wait and fault path as any build (314: harness fault, visit given back), and its text now says "RTL elaboration (build until rtl)". When there is still no record the failing line says why and names the tool call: `rtl: did not run: <lint does not pass | the RTL elaboration failed: <error>>. ... the tool call build(until="rtl") ...; it is not a clock, constraint or simulation problem`. |
| B | BUFG_GT in a labelled generate block | `u_clk_rd_buf/u_bufg_gt/O` was refused ("no instance u_clk_rd_buf/u_bufg_gt"): Vivado names the instance `u_clk_rd_buf.u_bufg_gt` (generate label joined with a dot; one elaboration, 2026.1, names in the results folder) and the flow accepted only that. `resolve_instance` now matches a path by its tokens, whether joined by a dot or a slash, and writes Vivado's own name; a path that matches nothing lists the instances of that name. STD-CLK-01's declared-mux and declared-gate matching now compares the instance's leaf name, so `u_mux`, `g_mux[0].u_mux`, `g_mux.u_mux` and `top/g_mux[0].u_mux` all name the same instance in both rules. The wrapper module the p5 agent tried is still refused by STD-CLK-01, as it should be (test). |
| C | Frozen `architecture.yaml` | Already true on main: `RoleJail.resolve` refuses a write of `architecture.yaml` or `ARCHITECTURE.md` by the rtl role while the approval record exists, and the refusal names `ARCH_CHANGE_REQUEST.yaml`. The failing test asked for could not fail, so the tests (three stages, four spellings, plus the change-request file still writable) pin the behaviour. **No code change.** 324's call table puts an rtl-role call at stage 1 (call 009, the visit after the route back from stage 2) between the stage 2 calls; an Architect rewrite at a stage 1 revisit is lawful and the entry would then carry the "visited again after a failure" reason. I cannot show that was where the rename happened (the run's design directory and `architecture_changes.json` are gone), so the 324 reading "a stage 2 agent edited a frozen file" is not supported by the records. |
| D | Issue 326 | `flow/fresh_evidence.py` compares a skipped test by its reason: a fresh skip for a missing tool on the runner (the b96 skip messages: xsim's settings script not found, the board script outside the repository, an uninstalled package) agrees with a committed pass; a fresh skip for any other reason differs; a committed skip against a fresh pass or fail differs (the record was made without the test). Both the record comparison and the per-item reading use the same helper. **The b96 JUnit was not re-recorded**: splicing the fresh run's case for the one real change into the committed file was blocked by the permission classifier in this session, and I did not try another route. Instead the committed record was compared read-only with the assembled scheduled artefacts: exactly one difference remains, `test_b96_pyuvm::test_pyuvm_smoke_and_a_mutant_kill` (committed skip, fresh pass); the xsim and board-script cases agree (`results/325_stage2_fixes/fresh_compare_b96.json`). The PR does not say `Fixes #326`. |
| E | Architect line | Knowledge PR 131: the conventions' clock-mux passage now says each entry is a two-input mux, a wider mux is a cascade of such entries (the form 323 accepts), and a generate-block instance is named with its label and a dot. Manifest rebuilt; `agent/core/prompts_pin.json` moved to `00f23a2`; leak scan (`test_99_prompts.py`) passes with the knowledge branch's prompts (my first docstring repeated the prompt wording and was caught by the scan; reworded). |

Golden paths changed (`agent/tests/fixtures/b325_request_golden.json`, listed in `test_08f_golden_requests.py`): `conventions`, `conventions_text_noshell_False`, `conventions_text_noshell_True` (the knowledge sentences) and `tool_registry` (the build tool's `until` gained `rtl`). The stage 2 failing line is built at run time and is in no hashed request path. `agent/tests/fixtures/b99_prompt_hashes.json`: the `graph/run/conventions` hash.

## How it was verified

- Failing tests first (commit `d8c6dcbde`: 17 of the 35 tests in `agent/tests/test_325_stage2.py` failed and the 18 others, the C tests among them, passed; 5 of the 12 in `flow/tests/test_325_fresh_skip.py` failed, the 7 that pass there already held on main because the old rule counted any skip as not re-run), then the fixes; after them all pass. `test_143d_fresh_evidence.py` had one test whose skip message was the placeholder `x`; it now uses a missing-tool message, since a skip counts by its reason.
- One real Vivado run of the rtl stop through `flow/run_vivado.sh` (t1 design, 2026.1): rtl passes, the later stages are "not run"; one elaboration probe of the generate-block names (2026.1). Both in the results folder, slot 1, posts in `confer_2026-12-07.md` before and after.
- Replay (`results/325_stage2_fixes/replay.py`): all three stop records had the rtl line as the only failing line of their last visit.

| Record | Last failing line (recorded) | New code, elaboration passes | New code, elaboration fails |
|---|---|---|---|
| 310 p4 r3 | `rtl: did not run` (stop at the stage 2 limit, 7 visits) | harness builds until rtl; the gate passes; this stop cannot recur | line carries the error and names `build(until="rtl")` |
| 324 p5 r3 | `rtl: did not run (the rtl stage is in the gates record but not marked as run)` (7 visits) | same | same |
| 324 p6 r3 | the same (7 visits) | same | same |

Whether any of them would have gone on past stage 2 depends on what the elaboration finds and on the next gates; the records cannot say (n = 3, no RTL kept).
- Tests run: the new test files, the 08f golden and 99 prompt tests, the clock, standards, build-cache, 314, 317, 309, 320, 143d tests; the full `agent/tests`, doccheck strict, test_105a, test_144 and the site checks are listed in `progress/325.log` and the PR.

## What is illustrative

- The replay is of saved lines, with stand-in elaborations; it shows the code path, not the designs' outcomes.
- The generate-block names were measured for an `if` generate block (one BUFG_GT); the `for` form was measured in 322 (a mux). A loop with several iterations was not run in Vivado.

## Known gaps

- **The b96 record is not re-recorded**; #326 stays open until someone splices or re-makes the one case (below).
- The cause of the stop is read from code and the records (the build directories are gone): all other gates passed on the last visit, so `_build(synth)` was called; `build` refuses before synthesis when the constraints are incomplete (brief 230), and p6's own last message names the flow's "no Vivado clock named clk_b". I cannot show the refusal text itself.
- A stage 2 now passes on the RTL record alone when the full build was refused for incomplete constraints; the constraints are then stage 3's work (its gates and the same refusal text). That is intended, but it moves where such a design stops.
- An elaboration on every stage 2 visit with no record adds about 35 s of Vivado per such visit (measured 34 s on t1); a design that fails lint never starts one.
- n = 1 per check, one Vivado version (2026.1).

## Gotchas

- `FDA_PROMPTS_UNPINNED=1` is needed for the cascade test and the prompt scan until the knowledge PR is merged and the pin re-checked; the pin file already points at `00f23a2`.
- The PR includes no record of PR 454 (two 324 rows of the replay read those records when they are present).
- A worktree that runs the agent needs the access-key copy (`.env`, git-ignored); I removed it with the worktree.

## Follow-ups for the planner

1. **Re-record the b96 JUnit** (one case): replace the committed `test_pyuvm_smoke_and_a_mutant_kill` element with the fresh one (run 50014159761, artefact `fresh-b96-rest` 17097267737, commit `7600e1a1be`), set the suite's skipped count to 0, then `python -m flow.trace_v1 pin designs/b96_kr260_10g` and `write designs/b96_kr260_10g`; or have the owner re-make the whole record with `tools/fresh_evidence_local.sh --jobs b96-full-xsim` (pyuvm installed). After that the comparison agrees on that tree and #326 can close. I did not do this edit because the permission classifier blocked it.
2. Merge knowledge PR 131 first and re-check the pin and `FDA_PROMPTS_DIR` tests, then PR 455.
3. The next live run of p5 or p6 now reaches stage 2's end with an RTL record whatever the constraints; the 314, 317 and 319 paths are exercised only if it goes on to stage 3.
4. The 324 report's follow-up 4 (a stage 2 agent changing the frozen file) should be read as: no stage 2 write is possible; a stage 1 revisit can change it with an approval record. If that route (classify sends a stage 2 STD-CLK-01 finding back to stage 1) is not what is wanted for architecture findings, it is a routing decision for the planner.

## Course impact

None: no new measured fact about a device or the flow's results; the stage 2 record and the name spelling are agent-flow behaviour, and the Vivado names are recorded in the results folder.
