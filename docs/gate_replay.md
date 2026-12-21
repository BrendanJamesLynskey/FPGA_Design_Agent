# Gate replay corpus (brief 342)

A change to a gate can be wrong in a way no unit test shows and a live run shows only after a day and a model bill: brief 340's bug read "not made yet" as "failed" and
stopped 338's run at stage 2, and 333's attempt 2 lost four of six runs to it. The kept run folders already hold everything needed to see such a change in minutes, so the
replay re-runs the current gate code over them.

```
.venv/bin/python -m flow.gate_replay                         # replay every kept run; compare with the baseline; exit 0 if nothing changed
.venv/bin/python -m flow.gate_replay --expect results/<brief>/expect.yaml     # a brief that changes a gate names its predicted changes first
.venv/bin/python -m flow.gate_replay --code-root <checkout of another commit>  # run the replay with that commit's gate code
.venv/bin/python -m flow.gate_replay --write-baseline        # after a merge that changes verdicts on purpose: record the new baseline
.venv/bin/python results/gate_replay/build_corpus.py         # rebuild the manifest (keeps the hand-written 'explained' lists)
```

Files: [flow/gate_replay.py](../flow/gate_replay.py) (the tool), [results/gate_replay/corpus.yaml](../results/gate_replay/corpus.yaml) (the manifest),
[results/gate_replay/baseline.json](../results/gate_replay/baseline.json) (the replay at the corpus baseline commit), [results/gate_replay/expect_example.yaml](../results/gate_replay/expect_example.yaml),
tests [flow/tests/test_342_gate_replay.py](../flow/tests/test_342_gate_replay.py), the report [reports/342_gate_replay_corpus_report.md](../reports/342_gate_replay_corpus_report.md).

## What it replays

For each run and each stage gate the run evaluated (from the run's LangGraph checkpoints, which keep the gate's evidence), with no model call, no simulation and no Vivado:

| Part | Code replayed | Evidence read |
|---|---|---|
| stage verdict and first failing gate | `agent/graph/stages.py` `exit_check`, `failed_gates`, with the gate list `_node_gate` checks (services off, stage 9 without the hardware approval) | the checkpoint's `evidence` |
| route a failure takes | `stages.classify`, `stages.route_failure` | the recorded failure lines |
| customer gate (stages 2 and 9) | `agent/graph/run.py` `trace_record` and `flow/customer_ledger.py` `gate_for_design` | the run's kept design files, on a scratch copy; only for the last gate of the stage in the run |

Verdicts are `passed`, `failed` (with the first failing gate) and `deferred` (stage 9 waiting for the hardware approval).

## What it cannot replay

Gates whose evidence is a live tool, not a file: `reverify_built` (an event with only that failing gate is listed as skipped), the concurrent-verification snapshot gates of
brief 265, the independent spec-test bench and the regrade arm. A recomputed customer gate uses the run's END-state design files, exact for a run that stopped at that stage
and an approximation for one that went on (a later stage may have changed a file). Earlier visits use the customer-gate result the run recorded. The commit a run ran at is
the latest commit touching `agent` or `flow` before its start; for attempt 1 that is found in the main checkout by date.

## The corpus

`corpus.yaml` lists every kept scored run folder: its path, the commit it ran at, the recorded verdict per stage gate and visit, and the sha256 of the evidence the replay
reads (the run's `checkpoints.sqlite`, `trace.jsonl`, `config.json` and a digest of the design tree). The folders stay where they are (they are large and hold run records, so they
are not in the repository): a changed folder is detected by its hashes (exit 2) and not replayed. A run whose evidence is incomplete or unfinished is listed as not replayable
with the reason.

## Two comparisons

* **vs recorded**: the replayed verdict against the one the run recorded. A difference must be explained in the run's `explained` list in `corpus.yaml` (fields and reason), or it is
  printed as UNEXPLAINED. A run recorded before a gate fix is expected to differ.
* **vs baseline**: the replayed verdict against the replay at the corpus baseline commit. With `--expect` a brief names the verdicts it predicts to change (see
  `expect_example.yaml`): a change not named exits 1, a predicted change that does not happen exits 3. Without `--expect` any change exits 1.

## The rule

A brief that touches `flow/gates*`, `flow/customer_ledger.py`, `agent/graph/stages.py`, `_node_gate` in `agent/graph/run.py` or the recorder (`trace_record`, `flow/traceability.py`)
writes an expect file before any live run, runs the replay with it, and attaches the output to its PR. After the merge, `--write-baseline` records the new baseline in the same PR
when the change is intended. CI runs the tool's tests on a small synthetic run folder; the corpus itself cannot run in CI (the run folders hold run records that are not published
and are gigabytes together), so the replay over the real corpus is a local pre-merge step.
