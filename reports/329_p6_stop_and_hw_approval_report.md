# Brief 329 report: GT reference-clock buffers as clock sources, no unsafe swap for a standards finding, a reserved stage-2 visit, and a hardware approval bound to the bitstream

Plain headline: **five changes, all code, no agent run, no board.** The standards rule that stopped p6 r4 now accepts the transceiver reference-clock buffer as a clock source; a new stage-2 rule refuses the plain-buffer swap the agent used to get past it; stage 2 keeps one visit for a cause a later stage sends back; the constraints stage has 40 turns, not 30; and the permission to program the board is now tied to the SHA-256 of the bitstream shown and can be used once. Each came with a failing test first.

Interview note: the previous round showed that a rule that cannot be satisfied, a budget that does not leave room for a late correction and an approval that is a bare yes can each end a run or let the wrong thing through; this brief closes all three with tests, not with more prompt text.
How to say it: "a standards rule refused the one legal reference-clock buffer, so the agent swapped in a buffer the board cannot take; we taught the rule the buffer, added a rule that catches the swap, kept one visit in reserve for a late correction, and bound the programming approval to the bitstream hash so a rebuild cannot ride on an earlier yes."

Executor: Sonnet 5.5, 2026-12-18 (stamps from `date`). Branch `b329-fixes` from main `2ae09ae6a`. Failing-tests-first commit: `580979a5f`. Progress: `_handoff/fpga_agent/progress/329.log`.

## Done (per decision)

**A. GT reference-clock buffers are clock sources.** `flow/standards_check.py`: `CLOCK_PRIMS` now accepts `IBUFDS_GTE2`, `IBUFDS_GTE3`, `IBUFDS_GTE4`, `IBUFDS_GTE5` (outputs `O` and `ODIV2`; `ODIV2` goes to a `BUFG_GT`, which was already a clock-network primitive). The plain `IBUFDS` acceptance is unchanged. Test: the fixture reproduces the exact p6 r4 finding before ("instance u_bufg_b (BUFG_GT): clock port I is connected to refclk_odiv2 ... output ODIV2 of IBUFDS_GTE4 u_ibufds: a derived clock") and none after; all four families; a register that divides the reference clock in logic is still a derived clock. **Where the code made the brief impossible:** p6 r4's own RTL files are not in the committed records (only `architecture.yaml`, the trace and the summaries), so "p6 r4's RTL as committed" could not be used. The fixture is a reconstruction of its structure from the committed architecture and the trace's description (IBUFDS_GTE4, BUFG_GT, a declared BUFGCTRL, the design's simulation stubs); `flow/tests/test_329_gt_refclk.py` says so in its docstring.

**B. A standards finding cannot buy a hardware-unsafe swap.** New rule `STD-CLK-05` (stage rtl, `Check.rule_gt_refclk`). A top-level input port is on a reference-clock pin when its XDC `PACKAGE_PIN` is an `MGTREFCLK*` pin of the part (`flow/gt_parts/<device>.json`, the same table the constraints checks read) or one of the board's declared reference-clock pins (`boards/<board>/board.yaml` `gt.*.refclk`). The port is followed through the RTL (submodules entered by port name; input-buffer primitives are leaves, so the design's own simulation stubs are not followed) and a plain `IBUFDS`/`IBUF`/`IBUFG` there fails with a line naming the port, the pin and its function, the required primitive (by part family: `IBUFDS_GTE2` for 7 series, `IBUFDS_GTE3` for UltraScale, `IBUFDS_GTE4` for UltraScale+ and Zynq UltraScale+, `IBUFDS_GTE5` for Versal), and the reason. **Where stage 2 has no XDC yet** (the usual case: constraints are stage 3), the narrowest rule that still catches p6's swap is used: an architecture clock domain on that port at the board's reference-clock frequency (within 0.5 %) with `gt` or `refclk` in the port or domain name. That evidence is a heuristic and the finding says so ("no XDC pin yet to say otherwise"). A part or board with no such pins is not checked. A `// std-waive: STD-CLK-05 <reason>` is honoured like any rule's. Tested with the visit-6 swap on the KR260 pins (XDC and no-XDC), the GT buffer on the same pins, a plain buffer on a normal pin, and a board with no reference-clock pins.

**C. One stage-2 visit is held in reserve.** `agent/graph/stages.py`: `STAGE_RESERVED_VISITS = {2: 1}` and `entry_limit(stage, run_limits, routed_in)`: stage 2 still has 6 visits in all; its own loop (a failure of stage 2 sends it to stage 2 again) may use 5; an entry routed in from another stage's failure (`run.entered_by_route`, from the last history row) may use the sixth. `node_work` uses `entry_limit`; the router (`route_exhausted_stop`) still compares with the total, so the reserve is spent once. An explicit lower `visits_per_stage` has no reserve inside it. Tests: stage 2's own loop stops at "visited more than 5 times"; a state at stage 3 whose stage 2 own visits are used (5) routes back to stage 2 instead of `route_refused_no_visits`; with all 6 used it is still refused; a replay of p6 r4's committed `stage_visits.json` (below). `docs/agent.md` states the budgets.

**D. The constraints stage's turn cap is 40** (was 30). `agent/graph/stages.py`, with the reason beside the number: p5 r4 used 30 of 30 and passed on its last turn; p6 r4 used 31 of 30 and ended on "I'll build again". Seconds and USD are unchanged; the other stages' turn caps are pinned by a test.

**E. The hardware approval is bound to the bitstream and used once.** `agent/core/permissions.py` and `agent/graph/run.py`:
- At the stage-9 pause the review page and the interrupt show the SHA-256 of every bitstream (`build/base/*.bit`, `build/ila/*.bit`). Approving writes `<run>/hw_approval.json` (the hashes, design, run id, who, when, `used: false`) and grants the two board actions as single-use grants.
- The tool gate (`tool_gate`, run before every tool, also in the Claude Code arm's tool server) re-hashes the bitstreams for any tool that programs or writes the board (`program`, `bringup`, `axi_board_run`, `debug_capture`): a different hash refuses with `hw-approval-hash` and the stage asks again (a refusal does not use the approval up); a passing call marks the record used and drops both grants, and the next call is refused with `hw-approval-used`.
- `hw_authorised` (the graph) applies the same check before stage 9 goes to the board: a used, missing or mismatched approval revokes the grants, sets `rt.hw_revoked` and returns False, so the stage pauses for a new approval (`hw_pause` also fires when an earlier approval was spent). A mode that allows the actions by rule (Full, or an override) has no record and is not bound; read-only board actions are not bound.
- `by` is labelled "stated, not authenticated" in `hw_approval.json` (`by_status`), the review page and index, the history row's `approval.by_status`, `permissions.json` grants and consumed grants, `permissions.jsonl`, and BUILD_NOTE.md. `permissions.json` also keeps a `consumed` map so the run summary still says who allowed what (`summary.json` `permissions.consumed`). Tests use fakes (a file of bytes for the bitstream, a session stand-in); no board was touched.

## Replay of p6 r4's stop under A to D (from the committed records; `results/329_p6_stop_replay/replay.json`, script `replay.py`)

| Line of the p6 r4 record | Before | Under 329 |
|---|---|---|
| Stage 2 visits 1 to 5: STD-CLK-01 "u_bufg_b (BUFG_GT): clock port I ... ODIV2 of IBUFDS_GTE4 u_ibufds: a derived clock" | finding | no finding (A); the BUFGCTRL "connected by position" finding of visit 1 is another rule and is unchanged |
| Stage 2 visit 6: the plain `IBUFDS` swap passes STD-CLK-01 and stage 2 | pass | **fails STD-CLK-05**, naming `gt_refclk_p` on Y6 (MGTREFCLK0P_224) and `IBUFDS_GTE4`, with or without an XDC (B) |
| Stage 2 entry 6 (from its own failure) | allowed, passed | refused at 5 own entries (C): the replay of `stage_visits.json` stops at stage 2 entry 6, routed_in false |
| Stage 3 visit 1: 31 of 30 turns, ended on "I'll build again" | turn cap | 40 turns (D) |
| Route back to stage 2 after stage 3: `route_refused_no_visits` (6 of 6 used) | stop | reachable only if stage 2's own loop stopped by 5; with A and B removing the first five visits' cause, the reserve is what remains (C) |

This is a replay of the counting and of the standards rules on a reconstructed top module, not a replay of what the agent would have written; p6 stages 4 to 9 have still never run in a live agent run (326's follow-up 5 stands).

## How it was verified

- Failing tests first: `flow/tests/test_329_gt_refclk.py` (12) and `agent/tests/test_329_visits_and_hw_approval.py` (13; a 14th, the replay of p6 r4's stage visits, came with the replay), committed alone at `580979a5f` with 21 failing and 4 passing (the passing ones pin behaviour that must not change); after the fixes all pass.
- Replay: `python results/329_p6_stop_replay/replay.py` (output committed).
- Regression: see the PR for CI; local runs recorded in `progress/329.log`: the whole `agent/tests` suite, `flow/tests/test_standards_check.py`, `test_105a_constraint_gates.py`, `test_144_verified.py`, doccheck strict, site tests, lint and the prompt-leak test.
- Golden and schema: `agent/tests/fixtures/b329_request_golden.json` (below). `tool_schemas.json` and `SCHEMA_VERSION` are unchanged: no tool's arguments or text changed.

## Golden and schema changes

`b329_request_golden.json`: only `conventions_text_noshell_False` and `conventions_text_noshell_True` differ from the b325 golden (the design-standards summary in the conventions gained STD-CLK-05 and the GT buffer wording of STD-CLK-01; standards v1.7, `docs/design_standards.md`). `test_08f_golden_requests.py` points at it and records the reason. Prompts pin unchanged (knowledge 00f23a2): no knowledge PR. The visit reserve, the turn cap and the approval are not request paths. Runs before this change belong to the earlier goldens.

## What is illustrative

- The p6 fixture RTL is a reconstruction (the run's RTL is not committed). The without-XDC evidence for STD-CLK-05 is a frequency-and-name heuristic.
- The replay counts visits and runs two standards rules; it does not replay the agent.

## Known gaps

- No agent run, no Vivado, no board: the new approval was driven by fakes. The end-to-end mock-board tests of brief 222 (stage 9 pause, approval, bring-up) pass with the binding on, which exercises the real graph path on a mock programmer, not the bitstream of a real build. Vivado's header or timestamp in a real `.bit` could make two builds of the same sources differ; the graph's own build cache (`_build`) reuses the build when the sources hash is unchanged, so the approved file is the one programmed, but a forced rebuild would (correctly) ask again.
- STD-CLK-05 does not look inside `ifdef` branches differently from the other rules, and it follows ports through module instances by name, not through generate-block arrays of ports.
- Part-family mapping of the GT buffer name (`_gt_buffer_for`) is from the vendor family names, not from a part table; an unknown family says `IBUFDS_GTE*`.
- Single-use consumption is per approval: after one programming call every board grant goes, so a stage-9 agent that calls `program` and later `bringup` is asked again for the second. That is the intended strictness; it can cost one more pause.
- The review (one Sonnet correctness review and one fix round, brief "check once") was not run by this executor; the planner's single verification applies.

## Gotchas

- `FDA_PROMPTS_DIR` is the `prompts/` folder inside `kb-prompts-pin`, not the pin's root.
- A scratch test outside the repo does not get the repo's access-gate bypass; the golden was regenerated from a temporary test file inside `agent/tests` (removed).
- Copying the access key into the worktree was refused by the permission check in this session; nothing here needed it, so no route around it was taken.

## Follow-ups for the planner

1. Re-run p6 from stage 2 now (326's follow-up 5): stages 4 to 9 of the clock mux have never run live. The reserve and STD-CLK-05 change what stage 2 and 3 do for it.
2. STD-CLK-05's no-XDC evidence is a heuristic; the Architect could declare the reference-clock port explicitly (a `gt_refclk` field in `clock_domains`), which would replace the name test. A knowledge prompt change if wanted.
3. Hash the architecture approval the way the hardware approval is now hashed (326's recommendation 4); not done here.
4. `by` is still free text; signing it needs a token the CLI creates (326's recommendation 3).

## Course impact

None (agent-flow behaviour only; no new measured fact about a device or a tool).

## Journal line (for the planner's journal)

2026-12-18: 329. A rule that refuses the only legal buffer, a budget with no room for a late correction and an approval that is a bare yes were each fixed in code with the failing test first; the plain-buffer swap that got p6 past its rule is now itself a finding. Not yet seen in a live run.
