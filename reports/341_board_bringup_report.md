# Brief 341 report: the first hardware bring-up of an agent-built design, prepared

Plain headline: **the bring-up of an agent-built design on the KR260 is now ready for the owner to run, but it has not been run: the board result is "not yet run".** The design is brief 333's p2_bram_rom (a ROM, a RAM and an on-chip memory test), built by the agent and paused at the stage 9 approval with every gate passing. The p5 async FIFO that this brief first tried to rebuild stopped at stage 2 on a known gate defect, so the scope moved to the p2 build that already existed.

Executor: Sonnet 5.5 sub-agent, 2026-12-19 (stamps from `date`). Branch `b341-p5board` from main `8c1128f6b`, merged with main `fc2d396a9`. Usage 75 % (weekly, all models) at start, 81 % at the end of the work; stop rules 87 % (executor) and 88 % (lane). No Vivado, no board action and no approval were made in the p2 part.

## Done

- **p5 attempt 1 (pre-registered, one run).** Agent commit `8c1128f6b`, same settings as 326 r4. The run stopped at stage 2 after 52 minutes on the customer gate: six requirements failed because their only failing evidence was `post_route:setup`, which cannot exist at stage 2. That is the defect of briefs 338 and 340. No bitstream. Record: [`results/341_board_bringup/P5_ATTEMPT1_NOTE.md`](../results/341_board_bringup/P5_ATTEMPT1_NOTE.md), pre-registration [`PREREG.md`](../results/341_board_bringup/PREREG.md) (commit `9795bb95d`, before the slot was taken).
- **p5 attempt 2 was not run.** It was set up on the post-340 commit and waited for a slot; the planner then changed the scope (333's p2 run 1 had reached the pause) and the waiting launcher was stopped. The change is amendment 2 in the PREREG.
- **The bring-up of p2 r1 prepared**, read-only from 333's run directory: bitstream SHA-256 `e46b76100d448bd5bf7ffc5e4a15a0f14a92c5c1f67d499648d07ff7dd3f3b73` (equal to the hash in the run's pause record), `bringup_ready.json` ok, `power_ok` pass on wall power (0.357 W of 2.0 W, 42.6 C of 85 C, every rail inside its limit), timing WNS +4.373 ns and WHS +0.015 ns. [`BRINGUP.md`](../results/341_board_bringup/BRINGUP.md) lists what is loaded (SRAM only), the four bring-up steps, the 34 bus checks and what each measures, what a failure looks like, and how the single-use approval is bound to the bitstream hash.
- The owner's exact approval and resume commands are in a private hand-off file, not in this repository.

## How it was verified

- The bitstream hash was computed from the file on disk (`sha256sum`) and compared with the hash in the run's `pending.json`.
- `power_ok` was the flow's own `flow.hw.power_ok` function, run on the run's `power.rpt` with the local board file (no board contact).
- Timing, size and gates are read from the run's own `timing_summary.rpt`, `utilization.rpt` and `gates.json`.
- The check list was counted from the design's `hw_checks.py` source (31 own checks plus the 3 common-map checks). They were not run in this brief.
- The p5 stop cause is read from the run's `customer_gate.json` and requirements `report.json` (`results/341_board_bringup/p5_async_fifo/run5/`).

## What is illustrative

Nothing measured on hardware. The timing, power and size figures are the implementation tool's estimates for this build.

## Known gaps

- **No board result.** The 34 checks have not run on the board.
- **The checks are the agent's own,** written from its model and run only against its own mock bus; they sample five RAM words, four ROM words and a clean March run whose pass count is left at the value written (0), where the request asked for all 1,024 words of each memory and a 200-pass run. A pass on the board is real evidence for what is checked, not for the full request.
- **The resume of a stage 9 hardware pause on this machine is an untested path;** if it fails before touching the board the planner should be told.
- p5 was not rebuilt, so no p5 bitstream exists; n = 1 for the attempt.

## Gotchas

- Both heavy slots were held by brief 333's lanes for most of the afternoon; a job that only waits for a free slot does not get one, because a lane retakes its slot within the same second. The run script therefore waited without registering as a waiter, and a slot became free only when the planner paused a lane.
- The usage figure read 75 to 81 % during the work (shared with other sessions).

## Follow-ups for the planner

- After the owner's bring-up, record the result as the first hardware bring-up of an agent-built design; if it fails, keep the run directory as evidence.
- Consider adding to the agent's bring-up checks a full-memory sweep and a long March run (the request's own check), so that a future pass covers the request, not a sample.
