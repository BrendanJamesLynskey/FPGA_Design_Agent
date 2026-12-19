# Brief 339 report: interview answers reach the customer ledger before the spec is finished

Plain headline: **the answers a customer gives in the interview now join the numbered customer list when the interview ends, so the Clarifier is shown them, with their ids, on its next visit instead of after stage 2 has already failed on them; naming answers (module names, file names, the language) are checked against the spec and no longer need a test; and the Clarifier stage has one reserved visit for a cause the design stage sends back.** Offline only: 333's three paused runs and 332's replay of 327's five runs were replayed through the new rules; no agent run, no Vivado, no board. Whether the Clarifier now links the answers on its own is not measured: that needs a live run (333's restart).

Executor: Sonnet 5.5 sub-agent, 2026-12-19 (stamps from `date`). Branch `b339-gatetime` from main `d4c0326ba`; PR 469. Usage 75 % (weekly, all models) at start; stop rules 87 % (executor) and 88 % (lane).

## Done

- **Item 1, the order of events** (from the three runs' LangGraph checkpoints, `results/339_gate_answer_timing/replay.json`, `pilots.*.timeline`).
  - **The cause the brief named is right, with one correction.** The interview does not run before the Clarifier's first visit: its questions come from that visit's `open_questions` (plus the harness's own), so the answers exist only after visit 1's gate. In all three runs the interview is known from the first checkpoint after stage 0's visit 1. The ledger, in the code at `d4c0326ba`, gained the answers in one place only, the stage-2 gate (`_customer_ledger_refresh`), so the Clarifier's visits 2 and 3 saw a ledger with the request and no answers.
  - **Where the four Clarify visits went** (p2): visit 1 and 2 failed on 15 "requirement is compound" lines, visit 3 on 4 more, then stage 0 passed on visit 3; stage 2 visit 1 failed on 27 lines (a failing simulation test and 12 unlinked answers among them) and was routed back to stage 0 as visit 4; stage 2 visit 2 failed again and the router refused (`route_refused_no_visits`, 4 of 4). p1: visits 1 to 3 on compound requirements (2, 2, 1 lines), stage 2 visit 1 failed on 18 lines, visit 4, refused at stage 2 visit 3. p4: visits 1 and 2 on 5 compound lines, stage 2 visit 1 failed on 38 lines and went back as visit 3, which left 4 new compound lines for visit 4; refused at stage 2 visit 2.
  - **A second cause the brief did not name.** In p2, visit 4 did get the list: the 12 unlinked customer lines were in the 27 routed lines and the ledger on disk then held the answers. The Clarifier's closing message talks only about the failing simulation test, and the spec it wrote links none of CUST-38 to CUST-55. The gate message the Clarifier receives is the stage's output cut at 3,000 characters, with the simulation text first; the customer lines come from the gate's own list and are not in it. The prompts are kept as hashes in the run record, so what visit 4's message held is not recoverable: the cut-off message is the likely reason, not a proven one. The fix below does not depend on it: the owed list is given in full, in its own block.
- **Item 2, the timing** (`agent/graph/run.py`). New `_clarify_customer_links`, called at the stage-0 exit after the interview (and the readiness rounds): it extends the ledger with the interview's answers and returns the link problems, which go into the stage's own errors. A customer statement the spec does not account for therefore fails stage 0 with its id, so the next Clarifier visit has the whole list. The stage-2 refresh stays and, with nothing new, writes the same bytes (tested). Request ids never move, and since this brief an answer keeps its id too: `extend_ledger` keeps the answer entries already on disk, gives a new answer the next free id and drops an answer no longer given. With `--interview off`, answers come only from `_interview` (oracle, person, or defaults), so the one call covers every mode; a defaulted question is the agent's own default and never joins. With the tests given (no `verif` service) none of this applies, as for 332.
- **Item 2, shown with ids.** `_customer_owed_note` gives the Clarifier a block of every unaccounted statement: id, source (`request` or `answer qN`), kind, text, up to 9,000 characters, in front of the gate message. The ledger file was already in its read list, so no prompt change was needed (below).
- **Item 3, conventions: chosen, the `convention` kind, not a Clarifier link.** `classify_statement` marks a sentence a convention when it is about the top module, a core or module, or the files, quotes a source path, says "named" or "called", or names the language, and holds none of the behaviour words (read, write, count, clock, reset, error, fault, and so on). The gate accounts for a convention by a link or a decline as before, or by the spec itself: every name quoted is in the spec, the top module's name is the spec's `top`, a language statement matches the spec's `language` (absent: SystemVerilog). It never asks a test of one. Why this and not a link to a naming requirement: the Clarifier would otherwise write a requirement with no checkable behaviour, which the compound and quality checks then argue with, and the names are already in `top`, `language` and the ports; a check against those fields is exact and costs no visit. A behavioural answer is never a convention (tested on the six p2 answers about faults, counts and addresses). A convention the spec does not carry fails as `customer convention CUST-nn (answer qN) is not in the spec: ...`, routed to the spec like the other customer lines.
- **Item 4, the recovery path.** The route from stage 2 to stage 0 already carried the customer lines. What was missing was a visit: stage 0 now has five in all and its own loop four (`STAGE_VISITS`, `STAGE_RESERVED_VISITS`, the same rule as 329's reserve for stage 2). If the router still has to refuse, the stop line names the gate and the ids: `... gate customer_reqs: N customer statements still not in the spec after the reserved clarify visit (CUST-38, ...)`, with `stop_detail.customer_ids`.
- **Item 6, the prompt: no change, no knowledge PR.** The Clarifier prompt (332's, pinned at knowledge `8210e93`) already asks for `from` links and the ledger is already in the Clarifier's read list; the new block is harness text, in code. `test_99_prompts` ran against the pinned prompts and passed. If a live run shows the Clarifier ignoring the new block, a prompt line is the next step and goes through `b339-kb`.
- **Tests first:** `flow/tests/test_339_convention_answers.py` (10 tests) and `agent/tests/test_339_gate_answer_timing.py` (9), committed failing at `60562f4d0` (with the two fixed-limit assertions of `test_07a2_fix4` and `test_329_visits_and_hw_approval` moved for stage 0's new limit); code at `a7654f38e`. The conftest's context-everything switch (332's) now also skips the 339 modules.

## Replay (item 5), `results/339_gate_answer_timing/replay.json`

Read-only from 333's paused worktree (the request's statements are taken from each run's own ledger, because `spec.md` gained a data-files note after the ledger was written).

| Run | Problems the gate listed | Link problems | Of those, conventions now | Behavioural, still need a link | Test or pass problems |
|---|---|---|---|---|---|
| p1 clkmeter r1 | 26 | 18 | 2 (CUST-41, CUST-43) | 16 | 8 |
| p2 bram_rom r1 | 32 | 12 | 3 (CUST-38, CUST-39, CUST-40) | 9 | 20 |
| p4 fir_dsp r1 | 49 | 2 | 0 | 2 | 47 |

- **p2: 3 of the 32 problems are conventions** (the top module's name and file, the core's, "files are SystemVerilog"); the final spec already names all of them, so under the new rule they would not have been problems. 9 are behavioural answers that need a link, and 20 are test or pass problems that this brief does not touch. **The conventions rule alone would not have let p2 through.** What changes is when the Clarifier is shown the nine, and how.
- **At the Clarifier's first visit after the interview** it is shown 20 (p2), 24 (p1) and 15 (p4) answer entries of every kind, with their ids, and the owed list, computed against the spec each run ended with (the spec of that visit is not kept, so this is a lower bound): 9 (p2), 16 (p1) and 2 (p4) statements. At its very first visit nothing can be shown: there are no answers yet.
- **327's five runs through 332's replay, with the new classification:** no field of the recorded replay moved (0 changes): the runs stopped by proxy stay at 3 of 5, on the same ids. A first, looser convention rule moved the request's one sentence about reaching the design through `data/jtag_bus.sv` to `convention` in every run; the rule was tightened to need a naming subject (the top module, a core, the files, the language), and that sentence is a requirement again.

## How it was verified

- `pytest flow/tests/test_339_convention_answers.py flow/tests/test_332_customer_gate.py agent/tests/test_339_gate_answer_timing.py agent/tests/test_332_customer_gate_in_the_run.py agent/tests/test_07a2_fix4.py agent/tests/test_329_visits_and_hw_approval.py`: all passed.
- With `FDA_PROMPTS_DIR` at the pinned knowledge prompts: `test_08f_golden_requests`, `test_99_prompts`, `test_episode`, `test_interview`, `test_stages`, `test_234_run_limits`, `test_308_route_gate`, `test_317_routing_faults`, `test_319_arch_change_ports`, `test_213_repair_feedback`, `test_221_lab_interview`, `test_102_stage2`, `test_239_stage2_fixes`, `test_325_stage2`: 247 passed, 1 skipped. `flow/tests/test_105a_constraint_gates.py` and `test_144_verified.py`: 31 passed. `test_episode` needed no change: its scripted Clarifier links nothing and its requests are context by the conftest switch.
- The full `agent/tests` suite was started and stopped after the first cocotb simulation test had run for minutes (a simulation-only run, killed by its own PID); CI runs it.
- `python3 results/339_gate_answer_timing/replay.py` (the repo venv, which has LangGraph for the checkpoints) rewrites `replay.json`.
- Site: see the hand-back line.

## What is illustrative

The convention rule is fixed patterns and can be wrong both ways. The replay's owed lists use the runs' final specs. The cut-off of the gate message as the reason visit 4 did not link is an inference.

## Known gaps

- **Not measured: whether the Clarifier now links the answers.** Only a live run shows it (333's restart). The prompt may need a line for the new block.
- The stage-0 exit now fails on unlinked customer statements, so a Clarifier that never links stops at stage 0 (after five visits) instead of at stage 2: earlier and cheaper, but still a stop.
- The Clarifier's own compound-requirement checks still take visits 1 to 3 in all three runs. The owed list now arrives on the same visits, but those checks are the other half of the problem and are not touched here.
- The readiness rounds (brief 227) change answers after the stage-0 refresh only through the interview summary; an answer given in a later spec return is added at the next gate, as before.
- The stage-0 link check follows `_customer_checks_apply` (both `verif` and `design` services), as the gate does.
- A visit-4-style message cannot be recovered from the run records (prompts are hashed); the next run should keep the owed block in the call record.

## Gotchas

- `spec.md` changes after the ledger is written (a data-files note), so a ledger rebuilt from `spec.md` has different ids: always extend the ledger on disk.
- The conftest of `agent/tests` turns every statement into context unless the module name holds 332 or 339.
- `visit_limit(0)` is now 5, so any test or message that assumed "4 of 4" for stage 0 changes.

## Follow-ups for the planner

- **333's restart PREREG:** record the stage-0 visit count and whether stage 0 ended on its own link check; report each run's owed list at the first Clarifier visit after the interview; keep the owed block in the call record; count how many of the interview's behavioural answers the Clarifier links without a stage-2 route. Expect conventions never to appear in a stop line. Treat p2's 20 test or pass problems (a failing `test_march_single`) as a separate finding from the link problems.
- If the Clarifier still ignores the owed block in a live run, add a line to its prompt on `b339-kb` (not made here).
- Consider a compact rewrite of the Clarifier's compound-requirement errors (the other use of visits 1 to 3).

## Course impact

None (agent harness only; no measured hardware or tool fact).

## How to explain this in an interview

The agent keeps a numbered list of what the customer said; the interview's answers were joining it too late, after the stage that checks them had no visits left, so they now join when the interview ends and the clarifying stage is shown exactly what is still owed. Naming answers are checked against the spec's own fields rather than needing a test, and the offline replay of three paused runs says what changes and what does not (p2's nine behavioural answers and twenty test problems still need the Clarifier and the design stage).
