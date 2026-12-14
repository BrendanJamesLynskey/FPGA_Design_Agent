# Brief 314 report: a build refused because Vivado is busy is reported as refused, not as a result

Plain headline: **a build that the flow refused because another Vivado was running used to come back as the previous build's result and cost a stage visit; it now comes back as `refused: Vivado busy`, waits up to 20 minutes for the other job, and if the wait runs out stops the run as a harness fault with the visit not counted. Replayed over the two 310 runs that met it, the fixed counting gives the p5 r3 constraints stage at most 3 visits (recorded 5) and the p6 r3 design stage at most 6 (recorded 7); that does not show either run would have passed.**

Executor: Sonnet 5.5, 2026-12-13 to 2026-12-14 (stamps from `date`). Branch `b314-refused` from main `6c159df2a`. Results: [results/314_refused_build/README.md](../results/314_refused_build/README.md). No board, no Vivado run, no model run.

## Done

- **Path found, from the code and the 310 records.**
  1. `flow/run_vivado.sh` runs a preflight before Vivado starts. When `FDA_VIVADO_MAX` Vivado jobs are already running it prints `N Vivado job(s) running (PIDs ..), limit FDA_VIVADO_MAX=1 on this PC`, puts the earlier build directory back (`build/<variant>.prev` moved back) and exits 1.
  2. The `build` tool (`agent/core/tools.py`) ignored the reason. It read `build/<variant>/run.json`, which is the earlier build's file, and returned its wall time and build stamp with `returncode: 1`; for any stop before the bitstream it set `ok` true because the earlier run's `exit_code` was 0. The 310 agents saw the same stamp (`0ceed3fe`, 136.7 s in p5 r3; `79ee7668`, 235.6 s in p6 r3) a few seconds after each call.
  3. `gates` then re-read the earlier build's reports (marked stale against the changed `design.xdc`, but still returned), so the stage gate failed again on the old evidence. The stage entry that followed was counted in `node_work` (`visits[n] + 1`), until the stage limit stopped the run (p5 r3: stage 3, 5 entries, limit 4; p6 r3: stage 2, 7 entries, limit 6). Counts: 15 and 6 refusals in the two runs, from 3 and 2 other Vivado processes.
- **Tests first.** `agent/tests/test_314_vivado_busy.py`, committed as `7503151cd` and corrected in `40bcf5cb1` before the fix: 5 of 6 failed on main (the sixth, a failed build that is not a refusal, passes on main and guards the unchanged path). After the planner's note, two tests that drive the real `run_vivado.sh` refusal branch (busy count forced, earlier build put back) were added; the build-tool one was run on a main checkout and fails there (`ok` true with the old stamp). The failures on main: `ok` true with the old stamp for a refused build, no wait, no record, no stop, no summary entry.
- **Fix.**
  - `flow/run_vivado.sh` and `flow/checks/run_vivado_checks.sh` exit 75 for this refusal (other preflight failures still exit 1).
  - `agent/core/vivado_busy.py`: recognises the refusal (exit 75, or the message), waits and runs again, records each event in `vivado_busy.jsonl` in the run directory.
  - `build` (and `check`, which had the same refusal) return `{"ok": false, "status": "refused: Vivado busy", "vivado_busy": true, ...}` when the wait runs out, with no old stamp, wall time or report in it. The key `refused` is not used because the tool registry uses it as the security flag.
  - The gate's own build (`agent.graph.run._build`, which is where the stage gates build) raises `VivadoBusy` when the tool's wait ran out; `node_gate` turns it into the same harness-fault stop with the visit given back, nothing is cached and no gate reads old reports. A refused build is never `ok`, never stamped in `lineage.json`, never a visit. The older 82p2 wait loop in `_build` still applies to a result that carries the raw message; the tool's own result does not, so there is no second wait.
  - `node_work` (`vivado_busy_stop`): a wait that ran out during the visit stops the run with `stop: harness fault: Vivado busy: ...`, `stop_detail.kind: harness_fault`, `cause: vivado_busy`, `visits_charged: 0`, and gives the visit back. The existing exit status for a harness fault applies, so the run record counts it apart from agent stops. `summary.json` gets a `vivado_busy` entry (refusals, seconds waited, waits that ran out, distinct busy PIDs).
  - No threshold or limit changed (`FDA_VIVADO_MAX`, stage visit limits, turn limits are as before).
- **Wait rule.** Poll every 30 s (`FDA_VIVADO_POLL_S`), at most 1200 s per call (`FDA_VIVADO_WAIT_S`). Why: the builds in 310 took 137 s and 236 s, so one other job's full build or place and route is covered; in p5 r3 the same process refused three builds in a row and the run saw 3 busy processes in all, so a job that outlasts 20 minutes is a long or stuck job, and waiting longer only spends the run's wall time.
- **Replay** (`results/314_refused_build/replay.py`, output `replay.json`): the saved 310 records, not a live run. Stage visits recorded, then under the fix at most:

| Run | Recorded | Under the fix, at most |
|---|---|---|
| p5 r3 | stage 0: 2, 1: 2, 2: 1, 3: 5 | stage 0: 2, 1: 2, 2: 1, 3: 3 |
| p6 r3 | stage 0: 2, 1: 4, 2: 7, 3: 2 | stage 0: 2, 1: 4, 2: 6, 3: 1 |

  The saved records do not hold per-visit tool results, so the replay stops each run at the visit the agent's last message names as the one whose builds were refused (p5 r3: stage 3 visit 4; p6 r3: stage 3 visit 2); the refused visit and the entries after it are not counted, and the stop is a harness fault, not a stage limit. An earlier visit with a refusal would stop the run earlier, so these are upper bounds. **This does not show that either run would have passed.** If the other job had finished within the wait, the build would have run and the visits would depend on what the real reports said, which is not known.

## How it was verified

- `FDA_PROMPTS_DIR=<knowledge prompts> FDA_PROMPTS_UNPINNED=1 python -m pytest agent/tests/test_314_vivado_busy.py`: 10 passed (refused build is not an old result; wait then run; bounded wait; a non-refusal failure unchanged; a visit that meets a wait that ran out is not counted and stops as a harness fault; the summary entry; the real `run_vivado.sh` exits 75 and puts the earlier build back with the busy count forced; the replay counts).
- Full results of the suites, site regeneration, doccheck strict, test_105a, test_144 and the flow tests: see the end of `_handoff/fpga_agent/progress/314.log` and the PR's CI.

## What is illustrative

- The replay counts are upper bounds from saved records, as above. The 20-minute wait is a chosen bound from two measured build times, not a tuned value; no live run met a busy machine after the fix.

## Known gaps

- A refusal for too little free memory (`only N MiB available, need ..`) exits 1 and has the same old-result path; it is not covered.
- The `check` tool's wait uses the same rule; its refusal message has no PIDs.
- The wait holds one tool call for up to 20 minutes and counts against the role call's wall time.
- No live agent run was made; the stop path is tested with a fake runner and a stubbed role.

## Gotchas

- `refused` in a tool result is the registry's security flag (a boolean); a refusal for the machine is reported under `status` and `vivado_busy`.
- The visit counter is incremented at the start of `node_work`; the give-back follows the same pattern as the brief 280 harness fault.

## Follow-ups for the planner

- Re-run p5 r3 and p6 r3 style runs when a live check is wanted; 310's two infrastructure candidates were never repeated.
- Cover the low-memory refusal in the same way if it is seen.

## Course impact

None (a change to the agent's tool, no new fact about a device or the vendor tool).
