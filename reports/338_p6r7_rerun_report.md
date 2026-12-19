# Brief 338 report: p6 r7 (glitch-free clock mux) run again after 334 and 336

Plain headline: **the run did not reach the stage 9 programming-approval pause (0 of 1) and stopped at stage 2 (RTL design), earlier than 331 (stage 9) and 335 (stage 3). The reference-clock fix of 336 held (the port was placed on Y6 and Y5 from board data and the clock is on the port), but the customer-requirements gate counted a gate that had not run yet as failed, and two simulations hung for 30 minutes each, so the stage 2 visit limit was reached.**

Interview note: each fix moved the stop to a new place: 331 stopped at stage 9, 335 at stage 3, 338 at stage 2. A new gate (332) can stop a run on evidence that a later stage will make; a fix is not tested until a run gets past the place it fixes. How to say it: "the clock mux run stopped at the design stage because a requirements check read a not-yet-run implementation gate as a failure; n = 1, stages 3 to 9 still untested live."

Executor: Sonnet 5.5, 2026-12-19 (stamps from `date`). Branch `b338-rerun` from main `d4c0326ba`. Results: [results/338_p6r7_rerun/README.md](../results/338_p6r7_rerun/README.md). Pre-registration committed before the run: `fb2dbe86e`, 2026-12-19 08:48:06 UTC (the slot was taken at 08:48:21).

## Done

- Pre-registered, then ran p6 r7 once through the Claude Code arm: pinned CLI 2.1.321 (SHA-256 `426c3381...`), subscription login, 331's flags, prompts at the private checkout equal to the pin `8210e93` (manifest hash equal to `agent/core/prompts_pin.json`), under the heavy slot (declared 5.5G, scope `MemoryMax=7G`).
- Recorded the run, extracted per-visit results, diagnosed the stop, committed the run's `architecture.yaml`, wrote `stage_outcomes.json` for 310, 324, 326, 331, 335 and 338.

| Design | Run | Outcome | First failing gate | Refusals | Wall min | Weekly usage | 310 | 324 | 326 | 331 | 335 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| p6_glitchfree_mux | 7 | stopped at stage 2 (visit limit) | stage 2 visit 1: simulate call idle for 1800 s; last: customer-requirements gate | 0 | 224.9 | 72 to 75 % | stopped, stage 2 and 3 limits | stopped, stage 2 limit | stopped, stage 3 | stopped, stage 9 | stopped, stage 3 |

Primary outcome: **0 of 1** (0 of 5 before). Secondary outcomes (full table in the results README):
- Generated-clock template, `CLKMUX-SRC-GROUPED`, `CLKMUX-NO-GROUPS`: not reached (constraints stage never entered).
- Reference-clock port: placed on Y6 (P) and Y5 (N) from board data, `create_clock` on the port; 336's stage 1 check did not fire (nothing to refuse).
- `STALE-EVID-01`: did not fire. CDC-13 on the mux select: present in the last synthesis check (count 2, Critical), so it recurred.
- Turns: clarify 8, board planning 32, design 120 (160 of 420); stage 9 reserve 0 of 30 (not reached). Visits 0:2, 1:3, 2:6.
- WNS -0.787 ns and WHS -0.321 ns are post-synthesis figures only; no implementation.
- Wall time 13,493 s (224.9 min); plan-cost estimate 5.14 USD; `apiKeySource: none` on every call; usage 72 % to 75 %.
- Slot: `heavy_slot.lock` "338: p6_glitchfree_mux agent run 7 ... expected end +220min, peak 5.5G, Vivado impl", 08:48:21 to 12:40:33; measured scope peak 1.15 GiB, largest call-hint actual 3509 MB.
- Call hints: 2 Vivado hint and actuals pairs keyed to this run, `release` set, `slot_wait_s` 0.0 on both.
- Approval file: **none** (no pause, no bitstream). Nothing was approved; the board was not touched.

## Diagnosis

Class: **new** (not 310 A to D, 324, 326, 331's three, or 335's reference clock).

1. **First failing gate.** Stage 2 visit 1: the RTL role's `simulate` call sent no progress for 1800 s and the tool server aborted it, so the visit recorded 0 turns and 3447 s and the stage routed back (stage 1 visit 3, where the role rewrote `architecture.yaml` and the core). Visit 4 took 1987 s. The agent's account of the last one (visit 5): the cocotb bench drove `gt_refclk_n` from a coroutine that wakes every 1 ps, about 6,400 events per 6.4 ns clock period, so the simulation ran past 1800 s; it moved `IBUFDS_GTE4` and `BUFG_GT` from the core into the top and the bench passed on Verilator in 12.5 s. This is the agent's reading; the two earlier hangs were not independently traced.
2. **The customer-requirements gate.** On the last stage 2 visits the gate failed: `customer requirement CUST-02, CUST-34 (REQ-01): analysis did not pass (fail)` and eight like it (REQ-01, 02, 03, 21, 29, 30, 31, 32, 38). The saved requirements report (`build/requirements/report.json`, written after the stop) shows REQ-01, REQ-03 and REQ-32 with analysis evidence `post_route:setup`, `gate post_route:setup = None`, status `fail`. At stage 2 no implementation has run, so that gate cannot exist. `flow/customer_ledger.py` defers a method whose evidence a later stage makes only when its status is `pending` (`m["status"] == "pending" and m["method"] in defer`); this evidence has status `fail` with a `None` gate value, so it is counted. In 335 the gate passed at stage 2 on its first visit, so whether it blocks depends on which gates the testplan cites; this run's testplan cited `post_route:setup`. The other six requirements in the gate's list show passing evidence in the saved report, so the list and the report are from different moments; I did not reconcile them.
3. **Other findings open at the last visit.** `RPT-LL-02` (setup path from `u_sync_sel` to the `BUFGCTRL` select, `gt_refclk`, slack -0.592 ns, 0.304 ns of it net delay); `STD-CLK-01` on the `BUFGCTRL` instance reported as positional connection although the agent's code names its ports (it could not read the checker); `STD-CDC-01` entries for the simulation stubs, and an edit of the frozen `architecture.yaml` to make block names match, which the agent said may need sign-off.
4. **What did not get tested:** everything from stage 3 on: the UG949 template and its two checks, the stage 9 reserve, `STALE-EVID-01`, and the constraints-time view of CDC-13.

Evidence: `results/338_p6r7_rerun/p6_glitchfree_mux/run7/` (`summary.json`: `stop_detail`, `turn_trace`, `routing_events`, `last_rtl_message`; `stage_visits.json`; `run_record.json`), and the run directory's `build/trace/customer_gate.json` and `build/requirements/report.json`.

## Recommendations (no agent change in this brief)

1. In `flow/customer_ledger.py` treat a method whose only failing evidence is a gate the current stage cannot have run (a `post_route:` gate at stage 2, value `None`) as pending and deferred, not failed; keep failing a gate that ran and is false. Test it first with this run's `report.json` as a fixture.
2. Give a `simulate` call a progress heartbeat or a shorter, named wall cap (for example 600 s) with a message that says the bench is too slow, so the role learns in minutes, not after 1800 s of tool idle; and put the clock-driving guidance (never a 1 ps coroutine for a clock; use a period-sized timer, or drive the post-buffer clock) where the Tests role reads it (a knowledge change, not code).
3. Check whether the testplan's citing of `post_route:setup` at stage 2 should be written by the Tests role at all, or added only when stage 6 runs.
4. Re-run p6 after 1 to test 334's stage 9 reserve and `STALE-EVID-01`, which three runs in a row have not reached.

## Known gaps and limits

- n = 1: no rate. Stages 3 to 9 not exercised.
- The reading about the 1 ps coroutine is from the agent's own message of visit 5, not from traces of visits 1 and 4.
- The customer-gate problem list and the saved report are not reconciled (see Diagnosis 2).
- Post-synthesis timing only; no WNS or WHS from implementation.
- Slot 2 was held by another brief during the run; load stayed under 6 at launch (0.45).
- Leak scan (`tools/prompts/leak_scan.py`) and `test_99_prompts.py` with the pinned prompts run before the first push of records.

## Course impact

None: no new measured fact about a device family or a tool the course teaches. (The cocotb clock-driving point is a testbench practice; the verification course may want it, for the planner to decide.)

## Gotchas

- The tool server's idle limit (1800 s, `CLAUDE_CODE_MCP_TOOL_IDLE_TIMEOUT`) is what ended the hung simulations; the run record shows it as 0 turns for the visit.
- `call_hints.jsonl` is outside the repository; several briefs write to it at once, so count lines by the run's key (`p6_glitchfree_mux_r7`), not by the file's growth.

## Follow-ups for the planner

- The brief has a Goal link; nothing in it works against the programme's requirements.
- Recommendations 1 to 4 above. Recommendation 1 looks like a small tests-first brief of its own.
- Usage rose 72 to 75 % over this run; the later stop change (executors at 87 %) did not matter here.
