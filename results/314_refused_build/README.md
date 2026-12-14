# Brief 314: a refused Vivado build is reported as refused, not as a result

Plain headline: **a build that the flow refuses because another Vivado is running now comes back as `refused: Vivado busy`, waits for the other job inside a bounded wait, and if the wait runs out stops the run as a harness fault with the visit not counted. Before, it came back as the previous build's result and cost a stage visit.**

Code: `agent/core/vivado_busy.py`, `agent/core/tools.py` (`build`, `check`), `agent/graph/run.py` (`vivado_busy_stop`, and the `vivado_busy` entry of `summary.json`), `flow/run_vivado.sh` and `flow/checks/run_vivado_checks.sh` (exit 75). Tests: `agent/tests/test_314_vivado_busy.py`. Report: [reports/314_refused_build_report.md](../../reports/314_refused_build_report.md).

## Records

- `replay.py` replays the fixed visit counting over the saved p5 r3 and p6 r3 records of brief 310 and writes `replay.json`. It reads `../310_failed_pilots_rerun/<design>/run3/run_record.json` and `summary.json`.
- The replay is of saved records, not a live run. The saved records do not hold per-visit tool results (the run's `trace.jsonl` was not kept), so the replay stops each run at the one visit the agent's last message names as refused.

| Run | Visits recorded (310) | Visits under the fix, at most | Not counted |
|---|---|---|---|
| p5 r3 | stage 0: 2, 1: 2, 2: 1, 3: 5 | stage 0: 2, 1: 2, 2: 1, 3: 3 | stage 3: 2 (the refused visit and the entry after it) |
| p6 r3 | stage 0: 2, 1: 4, 2: 7, 3: 2 | stage 0: 2, 1: 4, 2: 6, 3: 1 | stage 2: 1, stage 3: 1 |

## Behaviour

- `flow/run_vivado.sh` and `flow/checks/run_vivado_checks.sh` exit 75 when they refuse for `FDA_VIVADO_MAX`; the earlier build is put back as before.
- The `build` and `check` tools recognise exit 75 or the message `N Vivado job(s) running (PIDs ..), limit FDA_VIVADO_MAX=..`, wait `FDA_VIVADO_POLL_S` (default 30 s) and run again, up to `FDA_VIVADO_WAIT_S` (default 1200 s) in total. The 310 builds took 137 s to 236 s; 20 minutes covers one other job's full build with room to spare, and a job still there after that is a long or stuck job, and waiting longer only spends the run's wall time.
- A refusal that outlasts the wait returns `{"ok": false, "status": "refused: Vivado busy", "vivado_busy": true, ...}` with nothing of an earlier build in it (the key `refused` stays the security flag of the tool registry). No stamp is written.
- `vivado_busy.jsonl` in the run directory records every refusal (`refused`), a wait that ended in a run (`ran_after_wait`) and a wait that ran out (`gave_up`). `summary.json` carries `vivado_busy` (refusals, seconds waited, waits that ran out, distinct busy PIDs).
- A wait that ran out stops the run: `stop` starts `harness fault:`, `stop_detail` has `kind: harness_fault`, `cause: vivado_busy`, `visits_charged: 0`, and the exit status is the harness-fault status, so these stops are counted apart from agent stops. No limit or threshold was changed.

## Reproduce

Set the prompts directory of the knowledge checkout, run the new test file, then run the replay script from the repository root (it rewrites `replay.json`).

```
export FDA_PROMPTS_DIR=<knowledge checkout>/prompts FDA_PROMPTS_UNPINNED=1
python -m pytest agent/tests/test_314_vivado_busy.py
python3 results/314_refused_build/replay.py
```

## Known gaps and limits

- The replay cannot locate refusals in earlier visits; an earlier refused visit would stop the run earlier, so the replay counts are upper bounds. It does not show that either run would have passed; with the wait the busy job may have finished and the run would have carried on to a real build.
- The wait holds the agent's tool call for up to 20 minutes, which counts against the call's wall time.
- A refusal for too little free memory (`only N MiB available`) still exits 1 and is not covered; it has the same stale-result path in the flow and is a follow-up.
- No live agent run, no Vivado run, no board.
