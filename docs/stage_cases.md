# Stage-level cases

A whole run costs hours and answers "did this design pass once". A stage-level case starts again from a **kept run, at a stage it failed**, and runs
only until that stage passes or the run stops. It costs minutes, so it can be repeated, and it asks one narrow question: from this state, does the
agent as it is now get through this stage?

Code: [`agent/graph/stage_case.py`](../agent/graph/stage_case.py). Cases: [`results/394_stage_cases/`](../results/394_stage_cases/README.md).

```bash
python -m agent.graph.stage_case list
python -m agent.graph.stage_case probe all --runs <kept runs> [--runs <more>]          # no model, no tools
python -m agent.graph.stage_case run CASE --runs <kept runs> --repeats 5 --out <dir>   # a live run: access key, model calls, tools
```

## What a case does

1. Copies the kept run folder (the original is only read) to `runs/<its run id>/`, and refuses if that folder exists.
2. Restores the design to the snapshot taken at the end of the failed visit.
3. Continues the graph from the checkpoint whose next step is the repair of that failure, with the case's stage as the last one and human review off.
   A failure owned by an earlier stage still routes back to it.
4. Records: did the stage pass, which visits ran, calls, tokens, wall time, the stop text and the [failure kind](failure_kind.md) of the last failed visit.
5. Moves the run folder to `<out>/<case>/r<k>` and starts the next repeat from a fresh copy. A repeat that raised is a fault: counted, not scored.

A case names its failed visit by stage, visit number **and row**, the visit's place in the run's history: visit numbers start again after a route back,
so stage and number alone can name two different failures. The catalogue's kind of failure is the one the runner's own restore gives.

## What it does not restore

- **The model turns.** The Claude Code harness starts every role turn as a new session from the files and the prompt, and such a turn cannot be served
  from a tape. Nothing about a repair is proved without a live call.
- **The spend so far.** A case starts with a full stage and run budget; the kept run had used part of its run budget.
- **Today's versions.** The prompts, the knowledge base, the flow and the tools are those of the checkout that runs the case. That is the purpose,
  and it means a case's kept outcome is history, not a baseline: run the unchanged agent on the case beside the changed one.
- **A checkpoint file a later visit overwrote** (`.dcp` files are kept per stage, not per visit). It is removed; the repair builds it again.

## Before a live run

- Run it from a checkout without the graded folders of the task (a sparse worktree), as the success-rate rounds are: a run whose graded answers are in
  its own tree does not start.
- A case at stage 3 needs Vivado, so a heavy slot. A case at stage 0 or 2 does not.
- `--runs` names the folders that hold the kept run folders. They are large and stay on the build machine, like the
  [gate replay](gate_replay.md)'s corpus.
