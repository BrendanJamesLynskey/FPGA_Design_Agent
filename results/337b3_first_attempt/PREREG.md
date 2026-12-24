# 337B3: a first attempt at the soft-processor console, pre-registration

Written and pushed before the first live run. The date of the commit that adds this file is the record of that. When it was written no live model call had been made for this brief and no access key was in the worktree.

**A first attempt: one run, or two, development evidence only.** No rate, and no claim that the agent can do this class of design. Nothing is run on a board.

## What is run

The request [pilots/337/mbv_console/spec.md](../../pilots/337/mbv_console/spec.md) (a MicroBlaze V with a bare-metal text console on the Nexys A7-100T), with the simulated customer answering from the pilot's `hidden/spec.yaml`. The agent does not see `hidden`, `ref`, `tests`, `faults` or `cheats` of the pilot, or any `results/337*`.

## Freeze

| What | Value |
|---|---|
| Agent code | the head of branch `b337b3-attempt` at launch, recorded in the run record; `agent`, `flow`, `shell`, `boards`, `tools` and `pilots` must have no uncommitted change. It is main `4241baf264c7a6b316da2b775328a732c283c3b7` plus the fixes listed in [README.md](README.md). |
| Prompts | private knowledge repository at `0ee27383e2bbd005dd502c1fab07183249e67434`; `prompts/MANIFEST.json` SHA-256 equal to `manifest_sha256` in `agent/core/prompts_pin.json` (`06f1898f...`). The pin moved in this branch to take the two soft-processor prompts. |
| Claude Code CLI | the pinned copy of 2.1.321, SHA-256 `426c33815ca6645a772f722fbff10dbf2cbdb124a8aeab733c1365dbf8bbf61f`; version checked before the launch. |
| Model and effort | `claude-sonnet-5-5`, effort `medium` (the `--cc-effort` default), every role |
| Oracle (the simulated customer) | `claude-haiku-5-5` (`--oracle-cc-model` default) |
| Login | subscription only; `apiKeySource` expected `none`; no `ANTHROPIC_API_KEY` |
| Tools | Vivado 2026.1, its RISC-V compiler, Verilator 5.048, Icarus 12.0, the sandbox image `fda-sim:2` |

## Command

From the worktree root, with `PATH` starting at the pinned CLI copy's `bin`, `FDA_KNOWLEDGE` and `FDA_PROMPTS_DIR` naming the pinned knowledge worktree and its `prompts`, `FDA_SLOT_PREFIX=337B3`, `FDA_HEAVY_SLOT` naming the slot lock taken for the run, in a scope with `MemoryMax`, under `nice -n 15`:

```
python -m agent run pilots/337/mbv_console/spec.md --name mbv_console_r1 --board nexys_a7_100t --soc on \
  --review off --interview oracle --hidden-spec pilots/337/mbv_console/hidden/spec.yaml --requirements loose \
  --verif-level V2 --budget-scale 3.5 --harness claude_code --cc-model claude-sonnet-5-5 --oracle claude_code
```

The settings other than `--soc on` are those of the success-rate rounds (brief 361). `--soc on` now also builds without the test shell.

## Stop rules

- The run ends by itself (finished, a gate it cannot repair, a budget, or the stage 9 programming-approval pause, which is recorded and **not approved**).
- A stop caused by the machine, the CLI or the flow harness is recorded and the run is made once more. A second one is NOT RUN, with the evidence. A failure caused by the agent is a result and is not repeated.
- Run 2 (the same command, `--name mbv_console_r2`) is made only if run 1 ended by itself and weekly usage is at least 5 points under the executor stop. It is not made to replace a bad result.
- No run starts within 2 points of the executor stop in the shared usage file.
- No code changes between run 1 and run 2.

## Outcomes, all reported for each run

a. The highest stage passed, and the first failing gate.
b. Every one of the agent's own gates passed, yes or no.
c. Hidden tests passed out of 15 on the full set ([tests/grade.py](../../pilots/337/mbv_console/tests/grade.py)).
d. The grader's wiring check (every output bit driven by the processor).
e. Behaviours asked for and never built, from reading the final design against the request.
f. The interview questions asked, and which of the open points of the hidden specification they raised.
g. Each visit by the firmware writer, and where each failure was routed.
h. Wall time and usage.

Also read by hand: whether the design answers commands in RTL or relays them past the program through `gpio_i`, per command, with file and line.

## Expectations, written before the run

| Outcome | Expected |
|---|---|
| a | Stages 0 and 1 pass. Stage 2 is the likely place to stop: the verification gates were not written with a top that is only wiring and a processor in mind. |
| b | No. |
| c | If there are sources that build: at most 13 of 15. The customer's parameter `HEARTBEAT_MS` is refused as a rate name in spec.yaml by a general rule, so the design is likely to call it something else, and the two heartbeat tests set `HEARTBEAT_MS`. |

## Wall time, known before the run

One simulation of the scripted run's bench (about 52 ms of simulated time) on the behavioural processor model takes about 3 minutes under Verilator. Under Icarus, on the shared machine, it covered 38 to 47 ms in the 10-minute limit of the cross-check, and a cross-check that finishes no seed **fails stage 2** ("the bench is too long for one seed to finish: shorten it"). The scripted run's bench, cut to about 40 ms of simulated time, passes stage 2 at the default limit. So the Verifier's bench has to total no more than a few tens of milliseconds of simulated time, which it is not told in advance, and each visit that runs long costs about 15 minutes. The limit is left at its default (`FDA_SIM_WALL_CAP_S` is not set for the live run), so this is part of what the attempt measures.

## Gate on the records

`tools/prompts/leak_scan.py` over the records (after `git add -N`) and `agent/tests/test_99_prompts.py` with the pinned prompts, before every push.

## Amendment of 24 December 2026, 06:34, before the first live model call

**`FDA_SIM_WALL_CAP_S=1500` is set for the live runs** (the default is 600, the most the flow allows is 1500). Reason: at the default, whether a correct bench finishes its Icarus cross-check depends on how busy the shared build machine is, which is not what this attempt measures. It is a time limit only and relaxes no check. It reaches the harness's own simulations, which the gates read; a role that calls `simulate` through the arm's tool server still has 600 s, because that server is not given the variable. Each run's results will say whether any simulation passed 600 s.

**`HEARTBEAT_MS` is left as it is.** If the harness renames the customer's parameter, that is a fault of the agent system and counts as one. The hidden tests it affects are reported separately, and the score is not adjusted.

This replaces the last sentence of "Wall time, known before the run". Nothing else changes.

## Amendment of 24 December 2026, 07:25, before the first live model call

**Code:** commit `e8595299ab71b655574eb51810336e4d2154cf67` of this branch. In a `--soc on` run host tools see only the design.

**The tree the agent runs from** is a separate worktree (`_worktrees/337b3-run`, detached at that commit) with a sparse checkout that leaves out the graded folders: `hidden`, `ref`, `tests`, `faults` and `cheats` of the pilot, `results/337*`, every `hidden` folder, the `tests` and `ref` folders of the benchmark tasks, and `benchmark/pool`. The command is the one above, run from there.

**The customer's file** is a copy in a folder of mode 700 with a random name outside every worktree (nothing is read beside it: the pilot has no `bench.yaml`). It is deleted when stage 0 has ended; the run keeps what it read in the process. Grading is done afterwards from the branch's ordinary worktree.

Nothing else changes.

## Amendment of 24 December 2026, before run 1b

**This is the second attempt.** Run 1 stopped at stage 0 with nothing designed, and it stays recorded as it is. The next run is reported beside it as run 1b.

**What changed since run 1** (commit `902255dcd` of branch `b375-trigger`, which contains the code of the run above):

- The words that propose a verification profile no longer match everyday text. In run 1 the word "space", in "after the one space", proposed `high_dependability`.
- A profile the harness proposed and nobody confirmed is recorded as a suggestion and does not raise the requirements level of the command line.
- The customer's file now gives the unit of the heartbeat tolerance (2 microseconds, which the grader already allows). The request, the tests and the grader are unchanged.
- A scripted stage 0 check with no model ([scripted/test_stage0_dry_run.py](scripted/test_stage0_dry_run.py)).

Nothing else that run 1 showed is changed: the question about the register map of the supplied processor's peripherals, the splitting of requirements that the check reads as compound, and the missing import of `agent.core.tools` for the specification role (it cannot call `load_skill` or `search_docs`; a known fault, left as it is so that the run stays comparable with the earlier rounds).

**The same settings and the same predictions.** The command is that of run 1 with `--name mbv_console_r1b`, run from the sparse run worktree detached at this branch's head, with `FDA_SIM_WALL_CAP_S=1500` and the customer's file handled as before. The expectations written before run 1 stand unchanged. A second stop at stage 0 is reported and no further run is made.

## Amendment of 24 December 2026, before run 1c

**This is the third attempt.** Run 1 stopped at stage 0 and run 1b in stage 2, each on a fault of our own harness. Both stay recorded as they are. The next run is reported beside them as run 1c. It is a fresh run, not a resume of 1b.

**Code:** commit `5a3d8e6ac1d26e6c9f46196bb65d624759be44a7`, the commit that [the second rehearsal](rehearsal/README.md) passed on and on which CI passed. It includes #515 (brief 379). Commits after it on this branch, up to the run, change records only.

**What changed since run 1b:**

- The tool server takes its roles from the role tables, so the firmware role has a server.
- The standards check of a soft-processor run finishes inside the sandbox.
- The customer's quote check ignores differences in white space only.
- "redundant", "safety system" and "for use in space" propose the high-dependability profile.
- From `main`: the sandbox for every run's tools on model-written files (374), a delete rule for another arm (377), and checks that no longer refuse what no design could satisfy (379, #515), with its changes to the stage 0 gate.

**The same settings and the same predictions.** The command is that of run 1b with `--name mbv_console_r1c`, run from the sparse run worktree detached at the commit above, with `FDA_SIM_WALL_CAP_S=1500`, the pinned prompts and the customer's file handled as before. The expectations written before run 1 stand unchanged. If the harness stops this run, it is reported and no further run is made.

The run worktree also leaves out `tools/rehearsal/mbv_console/` (the stand-in's bring-up files for this design), and the run folders of the rehearsals are moved out of it before the launch.

## Amendment of 24 December 2026, about 23:00, before run 1c

**A launch was refused by our own probe, and no run was made.** The leak probe of brief 337B3 (`flow/tests/soc_leak_probe.py files`) planted its markers where the graded folders would be and then created its run, which the run-start guard of 374 rightly refuses. No agent command was started and no model was called, so this is not an attempt.

**New commit:** `ba1ef4429a4923a9da3a50f0f79edc62c291910e` is the one run 1c is run from, in place of the commit named above. The agent's code is identical: apart from records and this file, `git diff 5a3d8e6ac ba1ef4429` changes only the probe (it creates the run first) and its new test. The guard is unchanged and its opt-out is not used. The second rehearsal is not repeated.
