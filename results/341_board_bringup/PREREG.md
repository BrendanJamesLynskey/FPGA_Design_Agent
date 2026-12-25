# 341: p5 (async FIFO) built again to the stage 9 pause, with the KR260 bring-up prepared: pre-registration

Written from `date` at commit time (see the commit), before the run. Repeats [326's method](../326_p5r4_p6r4_rerun/PREREG.md); where this file is silent, that file holds.

## Question

Brief 326 took p5 r4 to the programming-approval pause with every gate passing, but its worktree is gone, so the bitstream no longer exists. The "hardware bring-up on a sample" goal row has been empty for the whole programme. Can p5 be built again to the same pause on current main, so that the owner can load it on the KR260? This brief only prepares the bring-up; the owner loads the board, and nothing is programmed here.

## Run

One agent run of p5_async_fifo (run 5), at most 2 attempts. A second attempt is made only if the first fails for a cause that is not an agent bug (infrastructure, slot, CLI). If the first fails on a gate-deferral bug (the 338/340 kind) or another agent bug, the run stops and the cause is reported. n = 1: this shows a build exists, not a rate.

## Settings (as 326 r4)

- Agent: current main at `8c1128f6b` (worktree `_worktrees/341-p5board`, branch `b341-p5board`).
- Command: `python -m agent run pilots/209/p5_async_fifo/spec.md --name p5_async_fifo_r5 --board kr260 --review off --interview off --verif-level V2 --budget-scale 3.5 --harness claude_code --cc-model claude-sonnet-5-5 --oracle claude_code`. Task text, `spec.md` and `data/` unchanged.
- Prompts: private repository checkout `_worktrees/kb-prompts-pin`, manifest SHA-256 `f5c0fb672ea3819e96b2cffd46c9ee64fb5fd4634a189cb9aecc83d39d492d77`, equal to `manifest_sha256` in `agent/core/prompts_pin.json` at the agent commit.
- Claude Code CLI: pinned copy of 2.1.321 (`_worktrees/307-evalbin/bin/claude`), version checked before launch.
- Pace: inside a heavy slot taken with `take_heavy_slot.sh` (prefix `341`, `peak 6G`, `Vivado impl`), scope `MemoryMax=7G`, `nice -n 15`. Brief 333's runs and partner-project jobs have priority: the run waits for admission and never queues ahead.
- Usage: no run starts at 85 % or above (this lane's executor stop is 87 %); readings before and after.

## Primary measure

The run reaches the stage 9 pause (paused at the programming approval, nothing programmed) with every gate passing, read as in 326: the summary stop is the stage 9 pause, the final `build/base/gates.json` has `pass: true`, every entry of `gates_last` is true.

## Secondary measures

Stage visits, wall time, Vivado scope peak, `apiKeySource` on every call, slot use, the bitstream SHA-256 (326's was `3f0bce6a9a24ef9925fd972ad2d24d9567d6c63183e1d2ae996211b12f5c290e`; a rebuilt design will differ), the bring-up readiness record (`bringup_ready.json`) and whether `power_ok` passes.

## What is not claimed

No rate. A pass here is one more draw beside 326 r4. Hardware bring-up itself is not done in this brief; the report states the board result as not yet run.

## Amendment, 2026-12-19 19:31 (attempt 2)

Attempt 1 (run 5, agent commit `8c1128f6b`) stopped at stage 2 on the gate-deferral defect of briefs 338 and 340 (customer requirements failing on `post_route:setup` evidence at stage 2); record in [README.md](README.md). That is an agent bug, so attempt 2 (run 6, `p5_async_fifo_r6`) uses the agent commit `fc2d396a9` (main with 340 merged); everything else is unchanged. If attempt 2 stops before stage 9 on an agent bug, it is recorded and there is no third attempt. The usage stop for the run is 85 % (executor stop 87 %).

## Amendment 2, 2026-12-19 19:47: scope changed, no p5 attempt 2

The planner changed the scope: attempt 2 is not run. Brief 333's p2_bram_rom run 1 reached the stage 9 pause with every gate passing, and its bitstream is on disk, so this brief prepares the bring-up of that design instead (no agent run, no Vivado, no slot, no board). The p5 attempt-1 record stays as [P5_ATTEMPT1_NOTE.md](P5_ATTEMPT1_NOTE.md). The two amendments above (attempt 2 on `fc2d396a9`) are superseded; the run script was stopped while waiting for a slot and never started a run 6.
