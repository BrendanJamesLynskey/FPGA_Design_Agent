# Brief 309 report: the four stop causes brief 307 found, fixed, and the login recorded on every Claude Code call

Plain headline: **four faults in the flow, not in the designs, are fixed, each as a generic change with its test written first: a repair can now ask for a change to the approved architecture file (it goes back to stage 1 and through the approval step again, with the diff and the reason recorded); the CDC constraint step finds the clock pin of a block-RAM FIFO memory; a report-gate finding that the constraints file owns goes to the constraints stage; and a spec port name that matches a board port name by a unique normalised name (`clk25`, `clk_25`) is accepted. Re-evaluated on the recorded failures, three of 307's four stopped runs now route or match differently and the fourth (p4 run 2) routes as before, correctly. Nothing was re-run through the agent, so whether those runs would now reach the programming pause is not measured.** A fifth change records where the login comes from on the text calls that carry no init event.

Interview note: the runs that stopped did so on plumbing the agent could not touch: a frozen plan it could not amend, a constraint step that crashed on block RAM, a gate that sent its fix to the wrong stage, and a port named two ways; each is now handled in the flow.
How to say it: "four stop causes, four generic fixes, tests first; re-checked on the saved failures, not re-run; the architecture change goes through the same approval as the first one and leaves a diff."

Executor: Sonnet 5.5, 2026-12-10 (stamps from `date`). Branch `b309-stopcauses` from main `fbc877c7c`, PR 440, not merged. Results: [results/309_pilot_stop_causes/README.md](../results/309_pilot_stop_causes/README.md).

## Done

Failing tests first, committed before any fix (`c8d09103a`: 20 failed and 4 passed on main; the 4 are the distributed-RAM cases, which main already handled and now guard against a regression). Then the fixes (`2bfb4a7`).

1. **Frozen architecture file (s7).** Cause: after stage 1 the Designer's jail refuses writes to `architecture.yaml` (`agent/graph/roles.py:95`), and a standards finding that asks for a declaration the file lacks (`STD-CLK-01`, "a clock mux not declared in architecture.yaml clock_muxes", `flow/standards_check.py:720`) was classified `rtl` because `classify` sent only findings that start with `architecture.yaml:` to stage 1 (`agent/graph/stages.py`, stage 2 branch). Fix: (a) a finding that says it needs a declaration in `architecture.yaml` now classifies `arch` and goes to stage 1 (`stages.py`, `_ARCH_DECLARATION`); (b) for every other case the Designer may write `ARCH_CHANGE_REQUEST.yaml` (`reason`, `change`; `flow/architecture.py` `CHANGE_REQUEST`, allowed in `roles.py` and named in the refusal message); at the end of any later visit `agent/graph/run.py` `arch_change_step` takes it, logs `arch_change_requested`, and routes to stage 1 with both texts as the note. A request with no reason or no change is logged as unusable and removed. (c) `flow/architecture.py` `write_approval` keeps a copy of the approved files and, on an approval whose files differ from it, appends the unified diff, the reason, who approved it and the requesting stage to `build/approvals/architecture_changes.json`. **Approval behaviour chosen: the existing approval step, unchanged.** With `--review on` or ask mode the run pauses at the end of stage 1 for the owner as for the first approval; with `--review off` (every unattended run, including 307's) the approval is written at once and recorded as `auto`, which is exactly how the first approval behaves. Chosen over the delegated-approval rule (decision 23) and over a named stop "architecture change needs approval" because the first approval already behaves this way, no second approval path is added, and a stop would end an unattended run on the very case this item exists to let through; the safeguard is the record (diff, reason, who) and that a silent edit still fails the `arch_approved` gate. The visit counter bounds the loop: the route does not reset stage 1's count (`visits_after_route`), so stage 1's limit of four visits ends repeated requests. Docs: `docs/methodology.md` ("Architecture first", the stage 2 row).
2. **Block-RAM FIFO in the CDC constraint step (t7).** Cause: `flow/xpm_cdc.tcl` looked for RAM clock pins named `CLK` or `WCLK`; a RAMB18/RAMB36 names its write clock `CLKBWRCLK` (and its read clock `CLKARDCLK`), so the list was empty and the proc raised "no RAM clock or output pins found" (line 119 on main). Fix: `xpm_ram_write_clk_pins` returns `CLK`, `WCLK` (distributed RAM) and `CLKBWRCLK` (block RAM, 7-series E1 and UltraScale+ E2); the read clock is never named, so the read clock's own paths to the read-side registers are not relaxed. Before and after, with the Vivado commands stubbed under tclsh: `results/309_pilot_stop_causes/xpm_fifo_ram/records/stub_before_after.txt` (before: the error above for RAMB36E2 and RAMB36E1; after: `set_max_delay -datapath_only -from CLKBWRCLK ...` and "1 FIFO memories"; the two distributed-RAM cases are identical before and after). The Vivado measurement on a real `xpm_fifo_async` had not run when this was written: the heavy slots were taken (slot 1 by another lane, slot 2 needs more than 12 GiB free).
3. **Report-gate failures routed by where the fix lives (u7).** Cause: every `report gate RPT-` failure classified `rtl` (`stages.py:388` on main), and stage 2 could not hand a failure forward. Fix: `report_gate_cause` returns `constraints` only when every failing line is an `RPT-LL-02` that the XDC owns (a 0 ns requirement, an endpoint on an asynchronous set or clear pin, a path from or to a Gray-coded pointer) and nothing else failed; one logic finding, any other code or any other failing gate keeps `rtl`. Stage 2's `loops_to` gains stage 3, so the route can be taken; stage 3 owns `design.xdc` and builds, so the report it reads is fresh; at stage 3 itself a constraint-side finding is repaired in place and a logic one goes back to stage 2. The same-signature stop (brief 246) is unchanged and still ends a loop. Docs: `docs/methodology.md` (stage 2 row).
4. **Board port name against spec port name (v7).** Cause: spec `clk25`, board file `clk_25`; FDA-CON-7 refused `clk25` in the XDC (not a master name) and FDA-CON-8 refused `clk_25` on the top (the spec's port is missing). Fix (`agent/core/constraints.py`): `match_board_ports` matches a spec port to a master-XDC port by a normalised name (case, underscores and hyphens ignored, a bus index dropped) only when exactly one board port matches; `check_xdc(spec_ports=...)` accepts the spec's name in the XDC (pin and standard are then checked by pin, as for any design name) and `check_top_ports` accepts either name on the top. The `check_constraints` tool writes the mapping to `build/constraints_port_map.json` and prints it; an ambiguous match is not made and the FDA-CON-7 finding names the candidates. Docs: `docs/agent_core.md`, the module docstring.
5. **Login on every text call (w7).** Cause: the 55 doc-writer calls use `--output-format json`, which has no init event, so no `apiKeySource` was recorded. Fix (`agent/models/claude_cli.py`): `login_source` asks the CLI once per process, in the same isolated environment, `claude auth status --json` (no model call), keeps only `loggedIn`, `authMethod` and `apiProvider` (the answer also holds an account directory, which is dropped; the token is never read into the record), and `text_call` returns it as `fda_login`; a CLI that puts `apiKeySource` in the result adds it. The resolver's text-call log, the oracle log and the endpoint log carry it as `login`. When the CLI cannot be asked the record says `auth_method: unknown` and `logged_in: null`: a recorded gap, never an error. On this machine the isolated environment answers `authMethod: oauth_token`, `apiProvider: firstParty`.
6. **Re-check on 307's records (read only).** `results/309_pilot_stop_causes/recheck.py`, table below.

## Re-check on 307's four stopped runs

| Run | Recorded failure | Before (main `fbc877c7c`) | After (this branch) |
|---|---|---|---|
| p6 r1 | stage 2 `STD-CLK-01`, an undeclared clock mux (the checker's own message for it; the record keeps only the agent's last message) | classified `rtl`, stays at stage 2 | classified `arch`, goes to stage 1, which declares the mux and runs the approval step. With a second, RTL-side finding (the agent described one; written in as constructed) the mix still goes to stage 2 first; the write refusal there now points to `ARCH_CHANGE_REQUEST.yaml` |
| p4 r2 | stage 4 `resources_in_range`: 2922 LUT against 400 to 1300, 0 BRAM against 2 to 4 | `rtl`, stage 2 | `rtl`, stage 2 (correct: a RAM that did not map while logic is over is the RTL's). What ended the run was the block-RAM attempt failing in the CDC step (item 2) and a range it could not amend (item 1) |
| p5 r3 | spec port `clk25` against the KR260 board file's `clk_25` | XDC with `clk25`: FDA-CON-7; top with `clk_25`: FDA-CON-8 | neither; mapping `clk25` to `clk_25` recorded. The `EXC-IGNORED` finding the agent also met is none of the four causes and is unchanged |
| p6 r3 | stage 2 `RPT-LL-02`: reset path with a 0.0 ns requirement into an asynchronous-set pin, and a Gray-pointer path (recorded lines) | `rtl`, stage 2 (visits 4 to 6 spent) | `constraints`, stage 3 |

## How it was verified

- `python -m pytest agent/tests/test_309_stop_causes.py flow/tests/test_309_xpm_fifo_ram_pins.py`: 19 + 6 pass (tests first: 20 failed on main). Full `agent/tests` run (without `FDA_PROMPTS_UNPINNED` or other local overrides; `FDA_PROMPTS_DIR` pointing at the pinned prompts checkout, as CI does): 2234 passed, 10 skipped (the first run found `test_08f_golden_requests` failing because the change-request file was named in `ROLES`, which the request golden hashes; moved out in `roles.py`, then the full run was repeated).
- `flow/tests/test_105a_constraint_gates.py`, `test_144_verified.py`, `test_xpm_cdc_flow.py`, `test_standards_check.py`, and the doccheck strict run.
- `python3 results/309_pilot_stop_causes/recheck.py` (the table above).


## What is illustrative

The re-check rows use the failure text of one run each; p6 run 1's finding text is the checker's message from a fixture and the second finding is constructed. The diff-and-reason record was exercised on the files of the test design, not in a live run through stage 1.

## Known gaps

- No agent run was made: the table says where a failure goes, not that the run then finishes.
- The change path was tested in parts (request file, routing, record at approval), not through a live stage 1 and its owner pause.
- Item 5 records the login source from the CLI's own status, once per process; it is not a per-call field of the result. A login that changes mid-process would not show.
- `flow/xpm_cdc.tcl` was measured out of context on two small FIFOs and two parts; a FIFO in true dual-port block RAM or a UltraRAM FIFO is not covered.

## Gotchas

- The request file is deliberately outside `ROLES` (its hash is in the request golden).
- Stage 2 may now hand a failure forward to stage 3; `visits_after_route` does nothing for a forward move, so each stage's own visit limit bounds the cycle between them.
- `claude auth status --json` includes the account directory; the record keeps three fields only.

## Course impact

None: no lesson names these routes, the XPM step or the port-name rule.

## Follow-ups for the planner

1. A fresh set of the nine runs would be the comparison this brief cannot make; the four stop causes are removed, the EXC-IGNORED finding of p5 run 3 is not.
2. The journal line: "309: the four plumbing faults that stopped 307's runs are fixed generically (architecture change path with diff record, block-RAM FIFO pins, report-gate routing by fix location, port-name matching); re-checked on the saved failures, not re-run."
