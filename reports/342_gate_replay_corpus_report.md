# Brief 342 report: a standing gate-replay corpus

Plain headline: **a change to a gate can now be replayed in about five seconds over the saved evidence of 14 kept scored runs (160 stage-gate evaluations), with no model call, no simulation and no Vivado. At main HEAD the replay reproduces every recorded verdict except nine, and each of those nine is explained by a gate fix made after the run (briefs 339 and 340). Run with the gate code from before brief 340, the same replay flags 338's stage-2 customer gate on REQ-01, REQ-03 and REQ-32, and four attempt-2 pilot runs besides. A planted gate change that is not in the `--expect` file exits 1.** Not measured: any live effect. The tool changes no agent behaviour, so whether it saves live runs is shown only by the briefs that use it.

Executor: Sonnet 5.5 sub-agent, 2026-12-21 (stamps from `date`). Branch `b342-gate-replay` from main `42e2c33fb`. Usage was 0 % of the week at the start (stop 30 %). Progress file `_handoff/fpga_agent/progress/342.log`. No heavy slot taken; the run folders of 333 attempt 3 were read, never written (a scratch copy is made for the customer-gate recomputation; the corpus manifest records a digest of each folder, and the tests prove the replay leaves one unchanged).

## Done

1. **Corpus** ([results/gate_replay/corpus.yaml](../results/gate_replay/corpus.yaml), built by [build_corpus.py](../results/gate_replay/build_corpus.py)): 15 runs listed, **14 replayable, 1 not**.

   | Group | Runs | Replayable | Commit the runs ran at (latest `agent`/`flow` commit before the run started) |
   |---|---|---|---|
   | 333 attempt 1 (p1, p2, p4) | 3 | 3 | `b25082197` |
   | 333 attempt 2 (p1 to p6) | 6 | 6 | `a7654f38e` |
   | 333 attempt 3 (p1 to p5, in progress) | 5 | 4 | `c49eef89d` |
   | 338 p6 run 7 | 1 | 1 | `b25082197` |

   The one not replayable is attempt 3's p5 (still running when the manifest was made: no `.done` marker); it is added when its owner hands back (`build_corpus.py` again, then `--write-baseline`). Each entry holds the path, the commit, the recorded verdict per stage gate and visit, and the sha256 of the evidence read (`checkpoints.sqlite`, `trace.jsonl`, `config.json`, a digest of the design tree). The earlier 327 and 332 runs keep results only, no checkpoints, so they are not in the corpus. The older run folders under `_worktrees` (108 to 210 and others) were not scanned: they predate the stage machine's present state layout and were never part of a gate comparison. The commit for attempt 1 is found by date in the main checkout (that attempt had no worktree of its own), so it is the same approximation for all four groups.

2. **Replay command** ([flow/gate_replay.py](../flow/gate_replay.py), `python -m flow.gate_replay`). Per run and per stage gate (checkpoint evidence), it re-runs `exit_check`, `failed_gates`, `classify`/`route_failure`, and the customer gate (`trace_record` plus `gate_for_design` on the run's kept design files, for the last gate of stage 2 and of stage 9 in each run; earlier visits use the recorded customer result). It prints the recorded and the replayed verdict, first failing gate, customer-gate result and route, then two comparisons: against the recorded verdict (each difference is explained in `corpus.yaml` or flagged UNEXPLAINED) and against the baseline replay ([baseline.json](../results/gate_replay/baseline.json), the replay at the corpus baseline commit `42e2c33fb`). `--expect` names predicted changes (exit 1 on an unexpected one, exit 3 on a predicted one that does not happen); a changed run folder exits 2; `--code-root` runs the replay with another checkout's gate code. Documentation: [docs/gate_replay.md](../docs/gate_replay.md).

3. **Proof, tests first** ([flow/tests/test_342_gate_replay.py](../flow/tests/test_342_gate_replay.py); tests committed failing at `06433f2cc`, tool after it).
   - Reproduction at HEAD: see the table below.
   - The 340 bug is caught: with the gate code of `8c1128f6b` (main before brief 340) the replay of 338 p6 r7 stage 2 differs from the baseline on the customer gate, and the three problem lines are `REQ-01`, `REQ-03` and `REQ-32` (all "analysis did not pass (fail)", the `post_route:setup` citation). The same run also flags attempt 2's p1, p3, p4, p5 and p6 stage-2 gates and attempt 1's three; [expect_example.yaml](../results/gate_replay/expect_example.yaml) names exactly those changes and, run with `--code-root` at the pre-340 checkout, exits 0, so the file is what brief 340 would have written.
   - A planted gate change (stage 0's exit check forced to pass) that is not in `--expect` exits 1; a prediction too narrow (a field changed that it did not name) exits 1; a prediction that matches nothing exits 3 (synthetic run folder with a real LangGraph checkpoint file: runs in CI).
4. **Rule**: added to `_handoff/fpga_agent/fpga_agent_house_rules.md` (a new section at the end, wording for the planner to review) and to the repo README ("Changing a gate (brief 342)"). **No CI job over the corpus**: the run folders hold run records (they can carry private prompt text, see the access-control section of the house rules) and are gigabytes together, so they cannot be made available to CI; the replay over the real corpus is a local pre-merge step, and CI runs the tool's own tests on a synthetic run (the three real-corpus tests skip without the folders).
5. **Site**: a drawer on the "How it works" page ("gate changes are replayed over every kept run before a live run"), no number in its text, nothing deleted; the "What's new" entry and the merged-PR line follow the PR number.

## Reproduction at HEAD (the reproduction table)

160 stage-gate evaluations of 14 runs; one is skipped (a `reverify_built` event, evidence is a live file), 159 compared on verdict, first failing gate and customer-gate result. [replay_head.json](../results/gate_replay/replay_head.json).

| Result | Count |
|---|---|
| reproduce the recorded verdict, first failing gate and customer gate | 150 |
| differ from the recorded value, explained in `corpus.yaml` | 9 |
| differ and unexplained | 0 |

The nine (all in a stage-2 customer gate, all from runs recorded before the fix):

| Run / visit | Recorded | At HEAD | Why |
|---|---|---|---|
| 333 a1 p1 2.3, p2 2.2, p4 2.2 | customer gate 26, 32, 49 problems | 18, 25, 40 | recorded before 339 (conventions) and 340; verdict unchanged |
| 333 a2 p3, p4, p5, p6 2.6 | failed on `customer_reqs` (4, 3, 7, 2 problems) | passed | the 340 defer bug (a `post_route` gate stage 9 makes counted as failed) |
| 333 a2 p1 2.6 | customer gate 3 problems | 0, stage still fails on `STD-CLK-01` | same bug, other gate unchanged |
| 338 p6 r7 2.6 | first failing gate `customer_reqs`, 9 problems | `report_gates` (RPT-LL-02), customer gate 0 | the 340 defer bug; the recorded 9 versus the 3 of the end-state files is brief 340's finding |

Attempt 3 (run at `c49eef89d`, after 340) reproduces without a difference, which is the expected control.

## How it was verified

- `.venv/bin/python -m pytest flow/tests/test_342_gate_replay.py -q`: 10 passed locally (7 on the synthetic run, which run in CI, and 3 on the real corpus, which skip without the run folders).
- `.venv/bin/python -m flow.gate_replay`: exit 0, 160 events, 9 differences all explained, 0 changes against the baseline.
- `.venv/bin/python -m flow.gate_replay --code-root <pre-340 checkout> --expect results/gate_replay/expect_example.yaml`: exit 0; without `--expect`: exit 1 with the REQ-01/03/32 lines.
- Site: `python3 site/build.py --check` ok (numbers all in data); site tests: see the PR for the run.
- `leak_scan --prompts-dir ~/Claude_sandbox/_worktrees/kb-prompts-pin/prompts` and the session-name grep: run before the push, results in the PR description.

## What is illustrative

The replay of a customer gate at the LAST stage-2 visit of a run uses that run's end-state design files, exact for 338 (which stopped there) and the attempt-2 runs that stopped at stage 2, an approximation for a run that went on to later stages (its files had changed by then). The "commit the run ran at" is the nearest `agent`/`flow` commit before the start, not a recorded stamp (attempt 3's records have `agent_commit` unset, as the comparison rules noted).

## Known gaps

- Gates whose evidence is a live tool are not replayed: `reverify_built`, the concurrent-verification snapshot gates (brief 265), the independent spec-test bench, the regrade arm. A change to those is not covered by this tool.
- An earlier visit's customer gate is the recorded result, not a recomputation (the files of that moment are not kept).
- Stage 9 is "deferred" by a heuristic from the evidence (no `bringup` key: the board approval was not given; no `gates_ila` key: a JTAG-bus design); the replay at HEAD agrees with all five recorded stage-9 events.
- The corpus is 14 runs of 6 pilot designs from one week; it cannot catch a bug that none of them exercises. Runs recorded before the stage machine's present layout are not included.
- The report has not had a separate review pass (check once, house rules).

## Gotchas

- The visit counter rises when a stage is entered, before its gate has run, so the checkpoints at entry still hold the previous gate's result under the new visit number. The replay takes the LAST checkpoint of each (stage, visit); taking the first one (an earlier version of the tool) read a stale failure as visit 3's result in attempt 3's p4.
- The gate code resolves a testplan's paths against its own `ROOT`; the replay points that module attribute at a scratch directory while it recomputes the customer gate and restores it afterwards (brief 340's replay copied the design into the repo instead).
- `trace_record` and `gate_for_design` gained a `stage` argument in 340; the tool passes it only when the checkout's function takes one, so `--code-root` works on older code.

## Course impact

None (a harness tool; no measured hardware or tool fact).

## Ledger line

`reports/agent_improvement_ledger.md` (in `_handoff/fpga_agent/reports/`): status **KEPT**. Predicted effect: a gate change that moves a verdict on a kept run is seen before a live run, as 340's defer bug would have been (attempt 1 lost three of three, attempt 2 four of six). Could the planned check detect it? For gate bugs whose evidence is a saved file, yes, shown here against the real 340 bug. No, for gates that need a live tool, bugs that need a design no kept run exercises, and model behaviour. It cannot show a live effect before a later brief uses it, so the ledger's "after" column reads "pending first use".

## What the process taught us

- The brief's own premise held on the data: the same mistake that cost 338 its run also explains four of attempt 2's six stage-2 stops. Replaying across all the kept folders, not only the one run, is what showed it.
- The first version of the replay read a stale checkpoint and reproduced 338 and attempt 2 but not attempt 3's p4; the mismatch against a run that ran AFTER the fix was the tell (a control that should not differ, differing). Always include a run recorded after the fix as a control.
- A tool test that needs the real corpus cannot run in CI; the synthetic run folder with a real LangGraph checkpoint gives CI the contract (reproduce, expect, planted change, changed folder) at no data cost.
- A replay of an end-state design is exact only for a run that stopped there; say so beside every recomputed number.

## Know-how candidates

1. Statement: before a live run, replay a gate change over the saved evidence of every kept run, with the predicted changes written first; an unpredicted change is a bug until explained. Provenance: this report, `results/gate_replay/`, the 340 catch. Confidence: measured (one real bug, 338/340, caught). Applies: the stage machine's gates, router and recorder of the FPGA agent. Retire if: a gate change is found that the replay passes and a live run fails on a replayable gate.
2. Statement: include a run recorded after a fix as a control in any retrospective replay; a difference there points at the replay, not the gate. Provenance: attempt 3's p4 stale-checkpoint mismatch in this brief. Confidence: measured. Applies: any retrospective check over run records. Retire if: the control never helps.

Both proposed as status `uncurated` for `FPGA_Design_Agent_Knowledge` (listed here, not merged).

## Follow-ups for the planner

- Add 333 attempt 3's p5 (and later runs) with `build_corpus.py` and `--write-baseline` when 333 hands back; every later live round should join the corpus.
- Review the new house-rules section's wording (end of the file).
- Briefs that touch a gate (including 343 onwards) should attach `flow.gate_replay --expect` output; the example file shows the format.
- Consider storing a small, secret-free extract of each run's checkpoint evidence in the repo so CI can run the real corpus; not done here (the extracts would need the same leak review as run records).

## How to explain this in an interview

A gate is code that decides whether a stage passed, and a mistake in one costs a day of live runs; we keep the evidence of every past run and replay a gate change over all of it first, with the changes we expect written down in advance. It caught the real defer bug that had stopped four of six runs, from the old code, in seconds.
