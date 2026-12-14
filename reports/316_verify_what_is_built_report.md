# Brief 316 report: verify what is built; the agent cannot waive its own gates

Plain headline: **RTL (or any file stage 2 reads) that changed after the last passing stage 2 gate is now checked again, with stage 2's own checks, before any later stage can pass or the run can pause for the board; and the agent's roles can no longer write the files that excuse a finding. The review's count is confirmed: 5 of the 9 paused runs in 307 and 310 had RTL written after their last stage 2 visit (4 of 5 in 307, 1 of 4 in 310). Replayed on the saved records, those five would now have been re-checked before their pause; one paused run (310 p5 r2) wrote a waivers file, whose entries would now be proposals that no gate reads. This does not show that any of them would have failed.**

Executor: Sonnet 5.5, 2026-12-14 (stamps from `date`). Branch `b316-verifybuilt` from main `3807fa7b2`. Code and tests only: no Vivado, no board, no model run.

## 1. The F1 recount (reproduced)

Method: for each of the 18 saved runs, `role_usage.jsonl` gives, per role visit, the stage and the files written (`files_written`, by the file tool) and the files changed (`files_changed`, by file time, so a rewrite with the same content also counts). A run's last stage 2 visit is the last row whose stage is `rtl-design-creation`; a later row with an `rtl/*` file in either list is RTL written after it. Script and full output: `results/316_verify_what_is_built/recount.py`, `recount.txt`.

| Runs that reached the pause | `rtl/*` written after the last stage 2 visit |
|---|---|
| 307: p4 r1, p4 r3, p5 r1, p5 r2, p6 r2 | p4 r1 no; p4 r3, p5 r1, p5 r2, p6 r2 yes: **4 of 5** |
| 310: p4 r1, p4 r2, p5 r1, p5 r2 | p4 r2 yes (`rtl/fir_dp.sv`, constraints stage); the other three no: **1 of 4** |

This is the review's table exactly (5 of 9). Two cautions that the records cannot settle: the last stage 2 visit may itself have failed its gate (the saved summaries give the last gate per stage, not per visit), and `files_changed` counts a rewrite with the same bytes. The new check hashes content, so a same-bytes rewrite is not a change. Runs that stopped on a visit limit also wrote RTL after stage 2 (307: p4 r2, p5 r3; 310: p6 r1) and would be re-checked too.

## 2. The F1 rule: re-run stage 2's checks in code, not route to stage 2

**What.** A passing stage 2 gate writes `build/verified_sources.json`: the SHA-256 of every file stage 2's gates read, listed per file. At the start of each later gate (stages 3 to 9, so the stage 9 gate before the pause too) `run.reverify_built` hashes the same files again. If any differ (added, removed or changed) it runs, on the current files and before anything is built: `lint`, the model contract, `simulate` (Verilator then Icarus), the verification gates (and the V3 evidence when the level is V3), the design standards, the derived constants and, when on, the independent spec test, then judges them with the stage 2 gate's own `exit_check` rules.
- **Pass:** the record moves to the new files, the stage goes on with its own build and gate.
- **Fail:** no build runs. The gate fails with `snapshot verification: the files stage 2 verified changed since its last passing gate (<files>); stage 2's checks on the current files fail: <rule lines>`. `classify` already sends `snapshot verification:` to the RTL (stage 2); the owners of the failure (RTL, tests or model) are the ones `stage2_owners` names for these results, and the Designer is shown the changed files and the failing output. Because the same rows are in the failure, it is routed exactly as a stage 2 failure would be.
- **Record:** `reverify_built.jsonl` in the run directory (stage, visit, changed files, result, failing lines, seconds) and `summary.json` keys `reverify_built`, `verified_sources_sha256`.

**Why re-run, not route.** A route to stage 2 costs a stage 2 visit (six; review F4 shows a route to a stage with none left is a certain stop) and a Designer session even when the change was harmless, and it would leave the question "did the RTL change?" to the stage that already passed. The re-run costs local CPU (a few minutes of simulation) and no tokens, and only when a verified file changed; unchanged runs pay a hash. If the re-run fails, the run is routed to stage 2 anyway, so the correctness is the same as routing and the cost is paid only when it is useful. The price: an extra simulation per changing visit, and the Vivado time saved when the design no longer passes.

**Files and gates covered.** Hashed (what stage 2 reads): `rtl/**` (HDL, headers, memory files), `build.yaml`, `model.py`, `spec.yaml`, `architecture.yaml`, and `tests/`, `verif/`, `lint/` and `data/` files of source types (.py, .yaml, .json, .sby, HDL, .mem, .hex, .csv, .vlt and similar); build output (`build/`), `__pycache__`, `sim_build` and simulator output are skipped, and `design.xdc`, `probes.yaml`, `BRINGUP.md` and `hw_checks.py` are not stage 2 inputs (the constraint, build and bring-up gates read them in their own stages). Re-checked gates: lint, model contract, simulate, standards (rtl), constants, verification gates (V2 or V3 as configured), spec test.

**Not covered (stated, not hidden).** The report gates of a stage that builds (synthesis report: `logic_levels`, `control_sets`, `synth_log`) are evaluated only at stages 2, 3 and 4 as before (stages 3 and 4 run them on their own build). A failure at stage 5 retries stage 5, because stage 5's loop list has no stage 2 (a pre-existing routing limit; the failure is still a failure). With concurrency on (off by default) the older snapshot simulation also runs, so the simulation runs twice. A run with a service off is simulation only and has no later stage, so it is unchanged. A run resumed from before this change has no record: it is compared only if its stage 2 was visited in this run, otherwise nothing is checked (the file would have no baseline).

## 3. The F3 rule: a waiver counts only if a person or the planner wrote it

- No role may write `lint/waivers.yaml`, `lint/*.vlt`, `lint/*.yaml`, `waivers.yaml` (the TIMING-47 waivers), `verif/waivers.yaml` or `verif/justifications.yaml` (`RoleJail.resolve`, through `built_check.waiver_refusal`; `lint/*.sv` stubs stay the Designer's). No role may add a `std-waive:`, `verilator lint_off` or `cdc-waive` comment to a source file (`RoleJail.content_refusal`, in the file tool and the Deep Agents backend; a file that already has some keeps them, and `*sim_stubs*` files are exempt as they are from the style rules). The refusal text says what to do.
- Proposals: the Designer may write `waiver_proposals.yaml` (rule, match, reason). No gate reads it (tested), the run record keeps it (`waiver_proposals.yaml` in the run directory, hash in `summary.json` `waiver_proposals`).
- Every run record saves the waivers file in force and its hash (`waivers_in_force.yaml`, `summary.json` `waivers`, `null` when the design has none). Since no role can write it, anything in it was put there by a person or the planner before or between visits.
- Existing human waivers keep working: `flow/lint_ruleset.load_waivers`, the lint tool, the report gate and the standards gate read them as before (tested).
- The prompt (`stage2_rules_note`) no longer tells the Designer to write `lint/waivers.yaml`; it says waivers are a person's and points to the proposals file.
- Not covered: waiver lists inside files the Designer writes (`cdc_waivers` in `architecture.yaml`, `waivers` in `verif/testplan.yaml`, `waive` in `verif/fsm.yaml`) can still gain an entry outside a managed project (managed projects refuse it already), and a `translate_off` pragma is not counted as a waiver. Listed in `docs/agent_core.md`.

## 4. Tests, failing first

- `ab044223c` (F1) and `734d34204` (F3), committed before any fix. On main: F3, 6 of 8 failed (the root `waivers.yaml` write and the stub write already behaved as the new rule wants); F1, 3 of 4 failed on behaviour (a changed RTL passed the constraints gate; no record written; the pause came with a failing re-simulation), the fourth (unchanged sources are not re-run) passes on main and guards the unchanged path.
- Added with the fix: a digest test (content not file time, build output and `design.xdc` ignored).

## 5. Re-evaluation of the saved records (not a pass or fail claim)

- **Would now be re-checked before the pause (RTL written after the last stage 2 visit):** 307 p4 r3, p5 r1, p5 r2, p6 r2; 310 p4 r2. Each would have run stage 2's checks on its final files at the first gate after the change; the records do not say whether they pass, because they hold no per-visit simulation of the final files (this is the review's point). The other four paused runs (307 p4 r1; 310 p4 r1, p5 r1, p5 r2) wrote no RTL after stage 2 and would not be re-run.
- **Would lose a waiver:** the Designer wrote a waivers file in three runs, all at stage 2: 307 p5 r3 and p6 r3 (both stopped on a visit limit, not at the pause) and 310 p5 r2 (paused, one of the two runs 310 counted under its primary measure). The record does not keep the file, so what 310 p5 r2 waived, and whether any gate passed only because of it, is unknown; under the new rule its entries would be proposals that no gate reads and any finding they excused would fail. Nothing here says that run would now fail.
- No saved run is re-scored.

## 6. Checks run
See the PR for CI. Locally: the agent test suite, the flow tests, `site` tests, doccheck strict, `test_105a`, `test_144` (results below).
