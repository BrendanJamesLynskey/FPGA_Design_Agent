# 361: round 2 of the success rate, on one frozen main: pre-registration

Written and pushed before the first scored run. The date of the commit that adds this file is the record of that. No run of round 2 has been made, and no access key is in this worktree, at the time of writing. Method of [333's PREREG](../333_rate_baseline/PREREG.md) where this file is silent.

## Question

On the same set, settings and commands as round 1, does a later main get a request to a verified bitstream more often?

## Freeze (one of each for the whole round)

| What | Value |
|---|---|
| Agent code | main `79b78e76624cdf9dcfde1fd16d7e29dd5800de55`. The branch adds only files under `results/361_rate_round2/`, `agent/tests/`, docs and the site. `run_one.sh` refuses to run if `agent`, `flow`, `benchmark`, `shell`, `boards`, `tools` or `pilots` differ from that commit (tests of the agent excepted). A move of main does not change it. |
| Prompts | private knowledge repository at `040d3470a06c6fd42f6d19a55f5de94c54b78ff6`; `prompts/MANIFEST.json` SHA-256 `420455a6c41be1fa050695d18f3203d7583a1363c5bc650af058e160a7cb4874`, equal to `manifest_sha256` in `agent/core/prompts_pin.json`. Checked before every run. |
| Claude Code CLI | 333's pinned copy of 2.1.321 (`_worktrees/307-evalbin/bin/claude`), SHA-256 `426c33815ca6645a772f722fbff10dbf2cbdb124a8aeab733c1365dbf8bbf61f`; version checked before every launch. |
| Tools | Vivado 2026.1 (flow default), Verilator 5.048 (`~/.local/opt/verilator-5048`), Icarus 12.0, Python 3.12.3, venv `_worktrees/88-venv`. No `apt`, `pip` or Docker pulls during the set. |
| Model and effort per role | `claude-sonnet-5-5` at effort `medium` for every role (`--cc-model claude-sonnet-5-5`, `--cc-effort` default `medium`; in round 1's records the purposes `interpret`, `model`, `rtl`, `tests`, `constraints` and `doc` all ran so). |
| Oracle (the simulated customer) | `claude-haiku-5-5` (`--oracle-cc-model` default). The harness passes it no effort flag, so the pinned CLI's own default applies; the value is not recorded by the flow. |
| Login | subscription only; `apiKeySource` expected `none`; no `ANTHROPIC_API_KEY`. |

Departure from the run checklist, carried from round 1: `~/.claude/settings.json` has no `env.DISABLE_AUTOUPDATER` and the executor does not edit it. The pinned copy, the version check and the arm's per-turn `DISABLE_AUTOUPDATER=1` cover auto-update.

## The set, the commands and the order

[SET.md](SET.md) is 333's file, unchanged: 16 benchmark v1 development tasks (one run each) and 6 pilots (three runs each), 34 runs. No held-out task is in it, opened or run. All 34 runs are **development evidence only**: the fixes were made from these tasks and designs.

- Pilots: `python -m agent run pilots/209/<id>/spec.md --name <id>_r<k> --board kr260 --review off --interview oracle --hidden-spec results/227_requirements_readiness/pilot_hidden_specs/<id>.md --requirements loose --verif-level V2 --budget-scale 3.5 --harness claude_code --cc-model claude-sonnet-5-5 --oracle claude_code`
- Benchmark: the same with `benchmark/tasks/<id>/spec.md`, `--board nexys_a7_100t` and `--hidden-spec benchmark/tasks/<id>/hidden/spec.yaml`.

Order ([queue.txt](queue.txt), the one change against round 1's queue): the 16 development tasks, then the pilots at r1, r2, r3.

## Outcomes

- **Primary** (all 34 runs): the run reaches the stage 9 programming-approval pause with every gate passing, including the customer-requirements gate; read as in 333's PREREG. The one change is how the pause is recorded: since brief 355 the paused record counts the waiting visit, and round 1's runs are re-scored the same way.
- **Key secondary** (the 16 development tasks): **both** the own gates and the grader (every hidden test, post-route WNS and WHS at least 0, a bitstream). This is the one measure where a gain is likely to be visible. No other measure is promoted after the runs.
- A grader result of **not graded** (`grade`, set by the grader) is not a failed design: it is looked at, its pair is left out of the key secondary if the run's own gates passed, and it is listed.
- Other secondary measures: 333's (statements carried, changed and lost; first failing visit; failing gates; stage reached; WNS and WHS; wall time; usage and plan-cost estimate; `apiKeySource`; endpoints; CLI version; scope peak) and those of section 2 below (highest stage passed, gate visits and stop class, share of hidden tests passed).

## Round 1, as published and as scored again

Round 1's published count does **not** change. For the comparison its kept runs were scored again with round 2's recorder and the grader of the frozen commit ([rescore.py](rescore.py), [rescore.json](rescore.json)), so that both rounds are read by the same rules.

| Count | Published (333) | Scored again (the baseline of the paired tests) |
|---|---|---|
| Own gates, all runs | 24 of 34 | **25 of 34** |
| Own gates, pilots | 13 of 18 | 13 of 18 |
| Own gates, development tasks | 11 of 16 | 12 of 16 |
| Hidden-test grader, development tasks | 6 of 16 | 7 of 16 |
| Both, development tasks | 5 of 16 | **7 of 16** |
| Not graded | (not a state then) | none |

Rows whose outcome differs, and why:

| Run | Published | Scored again | Why |
|---|---|---|---|
| `t1_bcd_updown` r1 | own gates no, both no | yes, yes | Stage 9 had failed once, was repaired and then passed. The run's code recorded the pause with the earlier, failed visit (fixed by brief 355 in the agent's paused record). The recorder now counts the waiting visit from the run's own saved state, with the agent's own function. |
| `t2_qspi_sfdp` r1 | grader "fail" with 0 tests, both no | grader passed 5 of 5, both yes | The design and the grader both define `STARTUPE2`, so the bench did not build. Brief 356's grader uses its own module and says so; the old recorder dropped `built` and `error` and recorded a build failure as a failed design. |

24 other paused runs gain a `configuration-and-debug: true` entry in `gates_last` (it was absent, so their outcomes do not change). Nothing else differs: the other grader results, the customer statements, timing and stops are the same.

## The bar, written before the first run

- **Expected direction:** more runs pass, on both named measures.
- **Test:** exact McNemar on pairs by task and repeat index, two-sided, 5 % ([compare.py](compare.py)). A **gain is confirmed** for a measure only when p < 0.05 and more pairs improved than regressed; a loss likewise. Anything else is reported as **not separable**, with both Wilson intervals, never as "no effect", "a gain" or "a loss".
- The two measures each have their own 5 % bar; no correction for testing two is made, so the chance that at least one passes by luck is above 5 % (at most 10 %). A claim names the measure.
- **Label: "now against then".** No same-week control run of round 1's commit is approved.

## What this set can show (from the re-scored round 1; `python3 results/361_rate_round2/compare.py --plan`)

Both named measures have 9 failures that could improve (own gates 25 of 34; both 7 of 16).

| Regressions (passed before, fails now) | Improvements needed to confirm a gain |
|---|---|
| 0 | 6 |
| 1 | 8 |
| 2 or more | cannot be confirmed with 9 failures to fix |

Chance of a confirmed gain, if each earlier failure is fixed with the given chance and each earlier pass is lost with the given chance, independently (an assumption for planning, not a measurement):

| Measure | Passes lost | Fixing 50 % | Fixing 70 % | Fixing 90 % |
|---|---|---|---|---|
| Own gates, 34 runs | none | 0.25 | 0.73 | 0.99 |
| Own gates, 34 runs | 1 in 10 | 0.02 | 0.09 | 0.23 |
| Both, 16 tasks | none | 0.25 | 0.73 | 0.99 |
| Both, 16 tasks | 1 in 10 | 0.13 | 0.42 | 0.76 |

So **"not separable" is the likely result unless the fixes remove most failures and lose almost no passes**, and more so than the brief's figures (which used round 1 as published: 10 and 11 failures to fix).

## What differs from round 1 (measured together; the round cannot say which moved a result)

The brief named the fixes of 355, 356, 358 and 359. The frozen main carries more than those against round 1's two commits (`ad5cce61e` and `0577d90a6`):

| Merged pull request | Change that can reach a run |
|---|---|
| #487, #488, #489 (brief 355) | the simulation cross-check's time cap, one exception-gate false alarm, the paused record |
| #493, #494 (356) | which end of a board's digits is on the left; the test shell's parameters (prompts and a new rule) |
| #492 (356) | the grader only: round 1 is re-scored with it |
| #497 (358) | board port widths in every role's request; a new pin-group check |
| #499 (359) | a failed assertion is no longer read as a compile error |
| #491 (352) | the simulated customer may quote several places: round 1 discarded four correct answers |
| #480 (344) | the customer gate also fails stale linked requirements and a missing trace at stage 9 (stricter) |
| #484 (348) | a resume after the hardware pause (not reached in this set) |
| #490, #495 (351 to 353) | the DE10-Lite (Quartus) path; stated not to change behaviour on the AMD boards used here |
| #498 (346) | a command no gate reads |

The prompts pin moved from `8210e93` to `040d347`. The customer (the model oracle) is the same model, but what it may quote changed (#491), so its answers are not the same customer in the strict sense. The CLI, the models, the efforts and the tools are unchanged.

## Infrastructure, stops and pace

- A failure outside the agent (CLI, token, tool server, slot, machine, flow harness) is recorded, re-run once, and a second one is NOT RUN with evidence. No run is repeated or dropped for a better result. A pair with a run not made is left out of both measures and listed.
- A flow fault that would need an agent code change stops the set and goes to the planner; the commit is not changed by the executor.
- At most two lanes, each run only with a heavy slot from `take_heavy_slot.sh` (prefix `361`, `Vivado impl`, the peak `vivado_peak.py` gives, scope `MemoryMax` = peak plus 3 GiB, `nice -n 15`); 120 s between runs. The benchmark grader runs one at a time under its own lock.
- Usage: the FPGA Force executor stop is read from `_handoff/usage_stops.md` before every run (89 % on 23 December); no run starts within 2 points of it. A resume continues the queue from the first run without a record, at the same commit.
- At the stage 9 pause the approval is recorded and **not approved**; no board is touched.
- The agent's access key is a temporary copy of `.env` in this worktree (git-ignored, never printed or committed), made when the runs start and deleted when they end, stop or are handed over.

**23 December 2026, before the first scored run (scripts only; no measure, set or bar changes):** the usage stop is read by [stop_pct.sh](stop_pct.sh), the first whole number followed by % in the cell, refused unless between 1 and 100 (the earlier parser kept every digit in the cell); `driver.sh` stops every lane when a run leaves no `run_record.json`, and can be told to stop after a number of runs, so that the first queued run is made alone and checked by hand before a second lane starts.

## Reporting and leak gate

Nulls first. Per design k/3, pilots k/18, development tasks k/16, the whole set k/34, each with a 95 % Wilson interval; the two paired tests; one row in `results/rate_tracker.json` and `docs/success_rate.md`. `tools/prompts/leak_scan.py` over the records (after `git add -N`, so that new files are read) and `agent/tests/test_99_prompts.py` with the pinned prompts, before every push of run records.

## Not claimed

A rate for real customers; a rate under `standard` or `strict`; anything about the 8 held-out tasks; which of the changes above caused a difference.

## Amendment of 23 December 2026, 14:55: the set is stopped and restarts whole at a new commit

**One run had been made, and its result was known, when the set was stopped.** That was `t1_bcd_updown` r1 at `79b78e766`: its own gates passed, and the hidden tests failed (6 of 11). Stopping after seeing a bad result is a departure from this pre-registration, and **the report must state it near the top**.

**Reason: a fault in fixed flow code, which needs an agent code change.** `widths_note()` in `agent/core/boards.py` (brief 358) tells every role the widths of the board's multi-bit ports "from the board's pin file", and lists `seg: 8 pins`. The pin file has no port called `seg`: it is only a label in `board.yaml`. In the run, the design's top declares `seg[7:0]` instead of the master XDC's `CA` to `CG` and `DP`, which the task's test hooks require; all five failing tests stop on the missing port. That the note led the design to the name is an inference from one run; that the note states a port the board does not have is read from the code. Three of the 16 development tasks use the display (`t1_bcd_updown`, `t1_lfsr_dice`, `t2_sevenseg_marquee`); the first two passed "both" in round 1 as scored again, and two such losses would make a confirmed gain on the key secondary impossible.

**What happens.**

- The run is kept exactly as recorded in [superseded_358_seg_note/](superseded_358_seg_note/). It is published and is **not** part of the restarted round: it enters no count and no pair.
- Two further runs had been claimed by the lanes (`t1_debounce_bank` r1, `t1_elevator_fsm` r1). Both were still waiting for a slot when they were ended: no agent process started and there is nothing to score.
- **The whole round restarts from the first task of the queue at a new commit, `t1_bcd_updown` r1 included.** No run made at `79b78e766` is mixed with runs at the new commit.
- The set, the queue order, the two measures, the tests and the bar **do not change**. Neither does round 1 or its re-score.
- **New agent commit, for the whole restarted round: main `63012fb12804ca21529a18a8ef41775cab8b298c`** (merge of pull request #503). It replaces the `79b78e766` of the freeze table above, which is left as first written. `run_one.sh` and `driver.sh` name it, and `run_one.sh` refuses to run if `agent`, `flow`, `benchmark`, `shell`, `boards`, `tools` or `pilots` differ from it (tests of the agent excepted). No later main is merged during the round.
- **Unchanged, checked again before the restart:** the prompts pin `040d3470a06c6fd42f6d19a55f5de94c54b78ff6` with `prompts/MANIFEST.json` SHA-256 `420455a6c41be1fa050695d18f3203d7583a1363c5bc650af058e160a7cb4874`; the CLI copy, 2.1.321, SHA-256 `426c33815ca6645a772f722fbff10dbf2cbdb124a8aeab733c1365dbf8bbf61f`; models, efforts, oracle and login.

**What differs on the new commit from `79b78e766`** (from git: `git log 79b78e766..63012fb12` is one commit, `990eaef41`, and its merge; #503, brief 362):

| File | Change |
|---|---|
| `agent/core/boards.py` | the port-width note given to every role names a board group's one-bit ports (CA to CG and DP on the Nexys A7), says the pin file has no bus for them, and no longer says the label `seg` |
| `flow/pin_groups.py` | the `FDA-CON-20` messages (the note to the Clarifier and the gate failure) name the same pins in place of the label. The diff changes message text, not which designs pass or fail |
| `agent/tests/test_358a_board_widths.py`, `agent/tests/test_358b_pin_groups.py` | tests of the two changes |
| `docs/board_pin_groups.md`, `docs/status.md`, `site/` (four files) | text and change pages; not read by a run |

Nothing under `benchmark`, `shell`, `boards`, `tools` or `pilots` changed, nor the grader, so the re-score of round 1 above stands. The correction was made because of a run on a development task of this set, so it is, like the other fixes, development evidence only. The table of differences from round 1 gains this pull request.

**24 December 2026, 05:29, during the restarted round (recorder only).** The leak gate stopped the lanes on the record of `t2_qspi_sfdp` r1, not yet committed: two of its files quoted a private question in a wording the recorder's cut did not cover. One pattern was added to `redact()` in [record_run.py](record_run.py), those two files were cut, the scan then found nothing, and the stopped lane was started again. No outcome field, measure, set or bar changed, nothing was re-run, and the agent commit and prompts pin are as above. Records made before the change were already clean; later ones pass through the same cut.

## Comparison rules (copied word for word; only the writer's session name is removed from the opening paragraph)

### 333 comparison rules (FF-a): what the success-rate set can and cannot detect

Goal link: success-rate row; "good example" row (partner-project note FF1, item FF-a). Written by the planner on 2026-12-20, before
333 round 1 has finished and before any round 2. No runs. These rules bind every brief that compares a later commit with 333's
round 1, and they go into the PREREG of that round-2 brief word for word.

#### 1. Smallest detectable change (primary measure: run reaches the stage-9 pause with every gate passing)
Normal approximation, two-sided 5 %, 80 % power, unpaired (planner script, 20 Dec). A paired analysis on 333's real per-task
data will give smaller numbers; the round-2 brief recomputes them from round 1's outcomes before its first run.

| Set | n | baseline 10 % | 30 % | 50 % |
|---|---|---|---|---|
| Whole set (16 dev tasks k=1 + 6 pilots k=3) | 34 | 28 points | 33 points | 31 points |
| Pilots only (k=3) | 18 | 39 | 43 | 39 |
| Dev tasks only (k=1) | 16 | 41 | 45 | 41 |

So round 2 against round 1 can only confirm a change of about 30 points or more on the whole set. A smaller difference is
reported as "not separable", with both Wilson intervals, never as a gain or a loss.

#### 2. Graded secondary measures (used to compare fixes; the primary stays all-or-nothing)
Reported per run, and compared paired by task:
- highest stage passed (0-9);
- gate visits used at each stage, and the stop class;
- for benchmark dev tasks: the share of hidden tests passed (from the grader);
- customer statements carried / changed / lost (327 matcher, with a judged sample when a gate-ok run shows lost statements).

#### 3. Comparison rules
- Paired by task and repeat index. A task missing from either round is excluded from both, and the exclusion is listed.
- The label is "now against then" (lesson from 307), unless round 2 also re-runs round 1's commit on at least the 6 pilots r1
  as a control in the same week. A round-2 brief states which.
- The pre-registered bar is written before the first round-2 run: the expected direction, the measure, and the threshold.
- A fix judged on the pilots it was made from is development evidence only. Expect a third to a half of the gain on unseen tasks
  (partner-project briefs HO3/HO4/GP1/DP2). No held-out claim follows from it.

#### 4. Pins the next PREREG names explicitly (partner-project note FF1, row 7)
- the reasoning effort per role (not "the arm's default");
- the oracle model and its effort (today `claude-haiku-5-5`, `agent/__main__.py`);
- `agent_commit` in every run record (attempt 3's first record had it UNSET).

#### 5. Held-out rule (FF-f, planner half)
No held-out round until a fix set has been judged on the 16 dev tasks and on a second, grader-checked practice pool. Each held-out
PREREG writes its expected gain as a third to a half of the dev gain. The 8 held-out tasks run at k=3, or are reported as descriptive.
