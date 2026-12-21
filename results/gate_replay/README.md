# Gate replay corpus (brief 342)

The manifest, baseline and example expect file for `python -m flow.gate_replay`, which re-runs the current stage gate, router and customer gate over the saved evidence of every kept scored run, with no model call, simulation or Vivado, and compares the verdicts with the recorded ones and with a baseline replay. Method, limits and the rule for briefs that change a gate: [docs/gate_replay.md](../../docs/gate_replay.md); report: [reports/342_gate_replay_corpus_report.md](../../reports/342_gate_replay_corpus_report.md).

## Records

- `corpus.yaml`: every kept scored run folder (333 attempts 1 to 3, 338 p6 run 7): path, the commit it ran at, the recorded verdict per stage gate and visit, the sha256 of the evidence the replay reads, and the hand-written `explained` list for each recorded difference. A run that cannot be replayed is listed with the reason.
- `baseline.json`: the replay at the corpus baseline commit; a replay is compared with it.
- `replay_head.json`: the full replay output at the head of the brief's branch (every event, the differences from the recorded verdicts).
- `expect_example.yaml`: the expect file brief 340 would have written, checked against the gate code from before that brief.
- `build_corpus.py`: rebuilds the manifest from the worktrees that hold the run folders.

## Reproduce

```
.venv/bin/python -m flow.gate_replay                        # exit 0: nothing changed against the baseline
.venv/bin/python -m flow.gate_replay --code-root <pre-340 checkout> --expect results/gate_replay/expect_example.yaml   # exit 0
.venv/bin/python results/gate_replay/build_corpus.py        # after a run finishes; then --write-baseline
```

The run folders are on the build PC under `~/Claude_sandbox/_worktrees`; a different machine needs them at the manifest's paths.

## Known gaps and limits

The run folders are not published, so the replay over the corpus is a local pre-merge step and CI runs only the tool's tests on a synthetic run. Gates whose evidence is a live tool (the re-verification of the built files, the concurrent snapshot gates, the independent spec-test bench, the regrade arm) are not replayed. A recomputed customer gate uses the run's final design files. One run (attempt 3's p5) was still running when the manifest was made and is listed as not replayable.
