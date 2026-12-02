# Brief 265: designer and verifier at the same time (`--concurrency on`)

Pre-registration: [PREREG.md](PREREG.md), committed before any live run. Records: `records/<run>/`. Every number below is in [table.md](table.md), which `summarise265.py` builds from `records/*/metrics.json`.

## Plain headline
Whether the two lanes finish stage 2 sooner is not settled by this measurement: single-run variation is larger than the effect. In the three pre-registered pairs the concurrent arm was shorter on two designs (irq_regs, sync_fifo) and longer on one (uart_rx), and the model-cost estimate was the same on one (irq_regs), lower on one (sync_fifo, where the sequential run did not pass) and higher on one (uart_rx). The roles walls held: 0 breaches in every run. No wall-clock figure here is a benchmark: other sessions used the same machine (load average 2 to 11 during the runs).

## What was built
The checkpoint bus (`agent/graph/bus.py`), two lanes in stage 2 (`agent/graph/lanes.py`, `run_stage2_lanes`), the synthesis of a snapshot started beside the rest of the verification gate, simulation of an unverified snapshot beside the stage 3 to 9 builds, bitstream acceptance only for a snapshot whose own verification passed, a `bus` tool for the roles (read, post a note, wait), the Navigator Live lanes panel and the site's checkpoint table and figure. All behind `--concurrency on`; the default is unchanged, and so is every prompt (request golden `b265_request_golden.json`: only the tool registry differs, by the new `bus` tool).

## Records
Six pre-registered runs (one pair per design, stages 0 to 2, all three services on, Claude Code `claude-sonnet-5-5` on the plan, simulation plus the stage-2 synthesis in Vivado), and one optional run (`r7_uart_conc2`, see below). Per run: `metrics.json`, `summary.json`, `config.json`, `role_usage.jsonl`, `claude_calls.jsonl`, the design's RTL, tests and model, and for a concurrent run `build/checkpoints/` (the bus logs, `lanes.jsonl`, `refused.jsonl`).

| run | design | arm | stage 2 passed | stage 2 wall s | visits | sum of role walls s | plan-cost est. USD (stage 2) | model calls | repair visits | superseded | walls: audit / bus breaches | jail refusals |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| r1_uart_seq | uart_rx | sequential | yes | 715.5 | 3 | 439.2 | 1.3926 | 6 | 2 | n/a | 0 / n/a | 0 |
| r2_uart_conc | uart_rx | concurrent | yes | 757.1 | 6 | 564.1 | 2.0694 | 11 | 5 | 0 | 0 / 0 | 0 |
| r3_fifo_conc | sync_fifo | concurrent | yes | 236.3 | 2 | 138.6 | 0.5663 | 4 | 1 | 0 | 0 / 0 | 3 |
| r4_fifo_seq | sync_fifo | sequential | NO | 412.2 | 6 | 340.3 | 1.5202 | 8 | 5 | n/a | 0 / n/a | 7 |
| r5_irq_seq | irq_regs | sequential | yes | 304.9 | 1 | 214.7 | 0.7853 | 4 | 0 | n/a | 0 / n/a | 1 |
| r6_irq_conc | irq_regs | concurrent | yes | 265.7 | 1 | 183.4 | 0.7724 | 4 | 0 | 0 | 0 / 0 | 2 |
| r7_uart_conc2 | uart_rx | concurrent | yes | 2965.8 | 3 | 344.0 | 1.0825 | 5 | 2 | 0 | 0 / 0 | 1 |

## Pairs (sequential minus concurrent, stage 2 wall-clock and plan-cost estimate)

| design | n seq / conc | seq wall s | conc wall s | saved s | saved % | seq cost | conc cost | both passed |
|---|---|---|---|---|---|---|---|---|
| irq_regs | 1 / 1 | 304.9 | 265.7 | 39.2 | 12.9 | 0.79 | 0.77 | yes |
| sync_fifo | 1 / 1 | 412.2 | 236.3 | 175.9 | 42.7 | 1.52 | 0.57 | NO |
| uart_rx | 1 / 1 | 715.5 | 757.1 | -41.6 | -5.8 | 1.39 | 2.07 | yes |

Saved per design (percent of the sequential wall): 12.9, 42.7, -5.8; median 12.9; range -5.8 to 42.7. n = 3 designs: no interval is claimed.

`r7_uart_conc2` (the optional run) ran while the machine's load average was above 10 and its partner was not run: it is in the run table (3 visits, 345 s of role walls, 2966 s wall-clock) and not in the pairs.

## Reading
- **Wall-clock to the stage-2 pass** (start of stage 2 to its first passing gate; includes every repair visit and the synthesis): concurrent minus sequential per pair in [table.md](table.md). The first visit alone is where the lanes help: the Designer's call overlapped the Verifier's (the `overlap_s` of each concurrent run in `lanes.jsonl`, 25 to 58 s when both lanes ran). The number of repair visits, which the lanes do not change, decides most of the total.
- **Passing.** sync_fifo sequential did not pass in 6 visits (the same assertion on six visits); sync_fifo concurrent passed in 2. uart_rx concurrent needed 6 visits to the sequential run's 3. These differences are what one run of each shows, not an effect of the mode that this data can separate from chance.
- **The Designer's calls were shorter without the bench on disk where the visit counts match**: irq_regs, one visit in both arms, the Designer took 75.1 s in turn and 30.0 s at once. The other pairs differ in visit count (table), so their role walls do not compare. In the concurrent arm the Designer never saw the Verifier's tests before writing; whether that helped or hurt the pass is not separable here.
- **Notes.** The Designer found the `bus` tool unprompted and posted notes to the Verifier saying the bench was wrong (3 notes in `r2_uart_conc`). The Verifier never called `bus`, so no note was read: the tool is described to the model, not mentioned in a prompt. Delivering unread notes with the next call needs prompt text and is left to a follow-up.
- **Walls.** 0 bus breaches and 0 audit breaches in every run. The bus refused 3 posts in `r2_uart_conc`: the failing test's name and message (which quote the bench) were refused for the Modeller and requirements readers, and the ids alone were posted. After this PR's review fix the replay text is a content field that is cut for every role that may not read the RTL, instead of being refused; the runs here were made with the earlier rule.
- **Cost.** Plan-cost estimates of the stage-2 model calls, not billed spend. Both lanes run at once, so the instantaneous spend doubles; the totals are what the table shows.

## Known gaps and limits
- n = 1 per arm per design (three pairs) plus one optional unpaired run: no interval or significance is claimed.
- The runs stop after stage 2. The overlap of synthesis with verification (gate) is exercised live only trivially: at verification level V2 the gate after the simulation is short, and in these designs the first visits' synthesis was refused at once for incomplete constraints (brief 230) and passed only after the Designer's repair. Stages 3 to 9 (simulation of an unverified snapshot beside a build, bitstream acceptance) are covered by fixture tests only; no bitstream was built and no board was used.
- Not wired: the `tests_compile_stub` checkpoint (defined and read-restricted, never posted), `coverage_holes`, `implementation_done`, `requirement_changed` after a spec return, and a verifier wait inside the stage-2 lane (the bench is run once, at the gate).
- The first optional run was slow because other sessions loaded the machine (load average above 10); its wall-clock is not comparable. The optional pairs for `sync_fifo`, and the sequential partner of `r7_uart_conc2`, were not run: the stop was a decision to end measurement once the machine was loaded, not a usage stop (usage stayed at 30 to 31 per cent).
- Per-role turn and token figures in `role_usage.jsonl` are marked `lane_shared` while both lanes ran. The Claude Code arm's list of files a call wrote includes the other lane's files (known; `files_written` of a concurrent run is not per role).
- Review findings left open (one review, one fix round): an unjoined synthesis or simulation thread if a gate step between its start and its join raises; the stage turn reserve is per thread, so the Designer lane can use turns held for the Verifier lane; the truncation and budget-note counters are shared between lanes (a cut-off reply of one lane can be counted for the other); a leftover empty call-record file if a Claude Code call raises before it is written; `ReverifyJob` credits a pass from the simulation only (no coverage or mutation). Fixed after the review: the console's tee file (a shared runner attribute) is per thread; `post_snapshot` callers cannot raise into the run; a snapshot the RTL returns to is not permanently superseded; the replay is cut, not refused; the guard also reads the architecture and constraint files.
- Request goldens: `b265_request_golden.json` (only `tool_registry` differs from the b255 pin golden). No prompt text changed, so there is no knowledge-repository PR.

## Reproduce
```
# stages 0 to 2, one run; takes a heavy slot for the stage-2 synthesis (see the script)
results/265_concurrent_roles/run265.sh <tag> <uart_rx|sync_fifo|irq_regs> <sequential|concurrent>
python results/265_concurrent_roles/collect265.py runs/<run_id>:<tag>:<design>:<arm>
python results/265_concurrent_roles/summarise265.py
```
Tests with no model: `pytest agent/tests/test_265_bus.py agent/tests/test_265_concurrency.py navigator/tests/test_265_lanes.py site/tests/test_concurrency_page.py`.
