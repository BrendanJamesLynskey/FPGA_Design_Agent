# Brief 330 report: the release stamp on every call record, the remaining hint wiring, and the 328/329 follow-ups

Plain headline: **every call record now says which tool version and which agent code made it, seven more heavy callers and every pytest cocotb run can write a hint and its actuals, a reusable board grant can no longer skip the bitstream check, and an architecture can declare which port is a transceiver reference clock.** Code only: no agent run, no board.

Interview note: a measurement is only comparable if it says what produced it, so each actuals line now carries the tool version, the agent's commit and whether the checkout was modified; and a safety check that covers only one kind of grant is not a check, so the bitstream binding now covers every grant of a programming action.
How to say it: "each call record names its tool version and the agent commit, null when unknown; the approval check no longer depends on how the grant was made; the Architect can state the reference-clock port instead of the standards rule guessing it from names."

Executor: Sonnet 5.5, 2026-12-18 (stamps from `date`). Branch `b330-followups` from main `63445d27e` (brief 329 merged). Failing-tests-first commit: `f3aa96b2b`. Progress: `_handoff/fpga_agent/progress/330.log`.

## Done (per item)

1. **`release` on every actuals line.** `flow/call_hints.py`: `release_info(tool, log)` returns `{"tool": "<name> <version>", "agent_sha": <HEAD>, "agent_dirty": bool}`, each part `null` when unknown, cached per process. It sits on the line beside `ok` and `exit_code` (both unchanged), not inside `actuals`, so `CallActuals` still mirrors the partner project's fields. Sources: Vivado, the header of the build's own `vivado.log` (`flow.call_hints finish --log`, which `run_vivado.sh` now passes), else the folder of the pinned Vivado binary; `xsim`, `xsim -version` of the pinned Vivado, else the one on the path; `verilator --version`; `iverilog -V` first line. No Vivado process is started to read a version. `agent_dirty` ignores untracked files. Documented in `docs/call_hints.md` ("The release stamp").
2. **Remaining heavy callers wired.** New library helpers `hinted_run` (a `subprocess.run` replacement with the same keyword arguments, process group sampled once a second) and `hinted_function` (wraps an in-process call, children's CPU from `getrusage`, memory from the direct children of the pytest process). Wired: `hil/rp_bus_sim/run_xsim.py` (xvlog, xelab and xsim), the b96 `rm_gp_itch` xsim scripts (`sim/xsim_core.sh`, `verif/uvm/scripts/run_regress.sh`, `verif/uvm/scripts/mutant_bench.sh`), `designs/b56a_gth_serdes/sim/run_xsim.sh`, `flow/assurance.py` (the OOC Vivado run, the xsim latency bench and the Icarus latency bench) and the recipe `flow/power_saif.py` writes (its Vivado and xsim steps now start with `python -m flow.call_hints run`; that module runs nothing itself, so the test accepts either wrapper). Cocotb from pytest: an autouse session fixture in the root `conftest.py` wraps `flow.cocotb_run.run`, the one funnel every RTL test uses, and does so **only when `FDA_CALL_HINTS` names a real file** (the conftest otherwise sets it to `/dev/null`, so plain pytest and CI record nothing). Shell wrappers fall back to running the bare command when `flow/call_hints.py` is missing; a write failure never fails a call (tested).
3. **`FDA_SLOT_PREFIX` set by the callers that take a slot.** `agent/repro/runner.py` (the example runner, from its lock text, via the new `call_hints.slot_prefix`) and `agent/repro/tools.py` (prefix `195`) pass it to the builds they start; `agent/core/runner.py` already forwards it. Not set: `agent/graph/ip_closure_task.py`, `flow/tournament.py` and `flow/ipchar.py` callers start Vivado directly and are not call-hint callers yet (below).
4. **Every board-programming grant gets the bitstream check.** `agent/core/permissions.py` `tool_gate`: any grant of an action in `HW_APPROVAL_ACTIONS` (single-use or reusable) now requires `hw_approval_problem(...) is None`; a reusable grant with no approval record, a used one or a changed bitstream is refused (`hw-approval-used` or `hw-approval-hash`), and a passing call marks the approval used. A mode that allows the actions by rule (Full, or an override) is still not bound, as 329 stated: the grant the run writes for it (`agent/graph/run.py` `hw_authorised`) is now marked `by_rule`, and a grant that already exists is left as it was, so a reusable file grant is not turned into a by-rule one; tests pin both. CI's first run found two defects in my first version, both fixed in the next commit with tests: the gate bound Full mode's own grants too (`test_222_permission_modes`), and a clean checkout read as `agent_dirty: null` because an empty `git status` was taken for a failure. `docs/agent.md` says so.
5. **Declared `gt_refclk: true`.** `flow/architecture.py` accepts a boolean `gt_refclk` on a `clock_domains` entry (anything else is refused with the reason). `flow/standards_check.py` STD-CLK-05 (standards v1.8) uses, in order: an XDC pin on an MGTREFCLK pin; the declaration (`true` flags the port; `false` switches the guess off for it); the name-and-frequency heuristic. The finding says "declares gt_refclk: true" when the declaration was the evidence. Knowledge repository: **PR #132** (branch `b330-gt-refclk`, commit `765de74`, one passage in `graph/run/conventions`, manifest rebuilt, manifest SHA-256 in `agent/core/prompts_pin.json`); the agent's pin moved to that commit and **`b330_request_golden.json`** was recorded with the reason in `test_08f_golden_requests.py`: only `conventions`, `conventions_text_noshell_False` and `conventions_text_noshell_True` differ from the brief 329 golden (the prompt text and STD-CLK-05's rule text), nothing else. `b99_prompt_hashes.json` has the new `graph/run/conventions` hash. Documented in `docs/design_standards.md` and `docs/constraints_complete.md`.
6. **Journal lines** for 328, 329 and 330 appended to the log of `_handoff/fpga_agent/agent_engineering_journal.md` (the brief names `docs/agent_engineering_journal.md`, which does not exist in this repository; the journal is the planner's file in `_handoff/fpga_agent/`).
7. **Public:** this report, the README row, a site changes entry and merged-PR line, `numbers_allow.txt`, site regenerated.

## How it was verified

- Failing tests first: `flow/tests/test_330_release_and_wiring.py` (release fields, parsing of four tools, null for unknown, cache, the Vivado log header through the CLI, `hinted_run`, `hinted_function`, shell wiring with `bash -n`, the fallback line, the conftest hook, the slot prefix), `flow/tests/test_330_gt_refclk_declared.py` and `agent/tests/test_330_reusable_grant.py`, committed alone at `f3aa96b2b` (the whole new set failed). One test was corrected afterwards, in this commit: `flow/power_saif.py` runs nothing itself, so its wiring test accepts a recipe that starts steps through `python -m flow.call_hints run` as well as `hinted_run`.
- A live check of the cocotb funnel: `FDA_CALL_HINTS=<scratch file> python -m pytest designs/t1_dimmer_counter/tests/test_t1_rtl.py` (Icarus, one small bench, 30 s): one hint line and one actuals line, `release.tool` `iverilog 12.0`, peak 72.6 MB, 29.4 s of user CPU, and the agent SHA with `agent_dirty` true (the work was uncommitted at the time). `release_info` on this machine: xsim 2026.1 (pinned), vivado 2026.1 (pinned binary path, no log), iverilog 12.0, verilator `null` (not installed).
- Regression: see the PR's CI and the local runs listed in the hand-back (`agent/tests`, `flow/tests`, `test_99_prompts.py` with `FDA_PROMPTS_DIR` at the pinned branch's prompts, doccheck strict, site tests, lint).
- Not exercised: a real Vivado build through the edited `run_vivado.sh` (no Vivado run was needed for the wiring, and the heavy slots were the partner project's); the shell wrappers were checked with `bash -n` and the wrapper CLI, not by a real xsim regression.

## What is illustrative

- The live check above is one 30 s Icarus bench, not a sample of the machine's load.
- The cocotb memory figure is the direct children of the pytest process sampled once a second (a lower bound); the CPU figures are `getrusage` deltas for the children.

## Known gaps

- **The remaining Vivado callers that start Vivado directly** (`flow/ipchar.py` and its users, `flow/tournament.py`, `agent/graph/ip_closure_task.py`, `flow/hw.py` paths other than `run_vivado.sh`) are still not call-hint callers, so their slot prefix is not set either; `hinted_run` is the one-line change for each.
- `slot_wait_s` is filled only for the example runner and the example tool check; the agent's own builds inside a run set no prefix unless the caller exports `FDA_SLOT_PREFIX`.
- The KB pin points at the **branch commit of KB PR #132**. If that PR is squash-merged the commit changes and the pin must move to the merged commit (the manifest SHA-256 stays the same only if the prompt bytes are unchanged, which a squash does not alter).
- `agent_dirty` ignores untracked files and is read once per process: a long-lived process that is modified after its first record keeps its first answer.
- Verilator is not installed here, so its release string was tested through the parser only.
- Review: no separate review pass was run by this executor (brief 329's "check once" applies: the planner's single verification).

## Gotchas

- `FDA_PROMPTS_DIR` is the `prompts/` folder of the knowledge checkout; the pin file and the request golden both follow the KB commit, so test runs need the branch's prompts until PR #132 is merged.
- Tests that start a real `iverilog` need `FDA_CALL_HINTS` unset or `/dev/null`: the conftest sets the latter unless the caller set it.
- `release` is on the actuals line, not in `CallActuals`; anything that rebuilds a `CallActuals` from a line ignores it by design.

## Course impact

None (measurement and agent-flow behaviour; no new fact about a device or a tool for a lesson).

## Follow-ups for the planner

1. Merge KB PR #132 first, then re-pin the agent to the merged commit if it differs (the golden does not change).
2. Wire the direct-Vivado callers listed under Known gaps when a study needs them; give the partner project the `release` field description from `docs/call_hints.md`.
3. The Architect conventions now ask for `gt_refclk`; the next p6 run (326 follow-up 5) is the first live use.
4. Journal lines for 328, 329 and 330 are in the journal log; the HTML copy `agent_engineering_journal.html` is built by `tools/journal/build.py` and was not rebuilt here.

## Journal line (for the planner's journal)

2026-12-18: 330. Each heavy-call record now names the tool version, the agent's commit and whether the checkout was modified; seven more callers and every pytest cocotb run can write hints; the bitstream check on a board approval no longer depends on how the grant was made; the Architect can declare the reference-clock port.
