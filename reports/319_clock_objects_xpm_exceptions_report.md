# Brief 319 report: clock objects for muxes and generated clocks, the flow's exceptions beside clock groups, and the architecture-change budget

Plain headline: **three of the four stop causes behind 310's p5 r3 and p6 r2 are fixed in the flow and shown on real synthesis runs or recorded runs; the p5 r3 cause itself is not proven, because its build directory is gone. The flow now writes no pair bound beside a clock group the design wrote (the real run: gate fail to pass), names the clocks on a mux, MMCM or BUFG_GT output, constrains a declared mux with generated clocks on its output instead of a group on its inputs (the check of brief 208 goes from FAIL to pass), counts an architecture change request as its own budget (p6 r2's stage 1 count 5 against a limit of 4 becomes 3), and maps the only clock port of a spec to the board's clock. Synthesis only; no agent run, no board.**

Interview note: the brief said the macros' own constraints override the flow's bound, which is what the agent's last message said too; the row the real tool prints in that case was already information (brief 242), and the row that fails is the one a design's own clock group overrides. The first fix I wrote (recognise the row by what it says, not by its Position) passed a stub and was never shown to be the cause in a real run; the real runs found the case that fails.
How to say it: "the saved record cut off the cause, so I did not claim it: I reproduced the row shape in the real tool with and without a clock group in the design, found the case that fails, fixed that, and kept the earlier fix as a hardening that I label as such."

Executor: Sonnet 5.5, 2026-12-15 (stamps from `date`). Branch `b319-clocks` from main `aecacc20a`. Results: [results/319_clock_objects_xpm_exceptions/README.md](../results/319_clock_objects_xpm_exceptions/README.md). Progress: `_handoff/fpga_agent/progress/319.log`.

## Done

| Fix | Failing test commit (before the fix) | Fix commit | What changed |
|---|---|---|---|
| 3a (C): the pair bound found by what its row says | `1640593b1` | `20ccb24c3` | `flow/exceptions_check.py`: the flow's own `set_max_delay -datapath_only` is recognised, when Vivado lists it overridden by `FP`/`DPO` rows only, by its From and To against the lines of `known_post.xdc`, not by its Position; a pair the design bounds too is not excused. Hardening: no shift was measured. |
| 3b (C): no pair bound beside a design clock group | `e78587894` | `ecd824950` | `flow/known_constraints.py`: when `design.xdc` has a `set_clock_groups` that puts the pair's two clocks in different groups (names read from `create_clock -name`, so `sys_clk_pin` and `gt_refclk` count), the flow writes nothing for the pair. The older test compared only the architecture's names and missed it. |
| 4 (D): own budget, only clock port | `a77def4d7` | `e81b01836` | `agent/graph/stages.py`, `flow/architecture.py`, `agent/graph/run.py`: a taken request starts stage 1's visit count again from zero, and a run takes at most 3 requests (`ARCH_CHANGE_CAP`, then a named stop). `agent/core/constraints.py`, `tools.py`: a spec port that is the only clock-role port maps to the board's `clock.port`. |
| 2 (B): clock objects | `b5820f47c` | `5703f3968` | `flow/known_constraints.py`, `flow/architecture.py`: a clock domain may state `clock_pin: <instance>/<output pin>` (BUFGCTRL, BUFG_GT: `O`; MMCM: `CLKOUTn`) or a validated `clock_object`; the output of a declared mux is named without either; a declaration the flow cannot use is `FDA-CON-19`. A declared two-input mux gets UG949's generated clocks on its output and a group over those only, never a group on its sources (brief 208). |

Decision for fix 4: **its own budget**, not "one stage 1 re-entry". The request re-entry already was one visit; what ended p6 r2 was the two visits before it, which repaired a plan the request replaces. The cap of three requests per run ends a loop of them, since stage 1's limit no longer does. Stage 2 (the stage that asked) keeps its count.

## The 310 stops replayed with the new code (no live run)

`results/319_clock_objects_xpm_exceptions/replay_310.py` (old code read from `aecacc20a`).

| 310 stop | Cause group | With this code |
|---|---|---|
| p6 r2, stage 1 limit | D, B | **changes.** Stage 1 visit count after the sequence of its summary (`[0,0,1,1,2,2,1,1,1]`): 5 on main (over the limit of 4 at the fifth entry), 3 now. The spec's `clk` maps to `clk_25` (main: not mapped). The mux output and the BUFG_GT output can be named, and the mux is constrained with generated clocks, so the groups the agent could not write can be written. Whether the run then passes is not known: its simulation failure (`test_random_switches`) is unrelated and was not touched. |
| p5 r3, stage 3 limit | C (and A) | **the failing row can change; the stop may not.** If the cause was a design clock group (the measured candidate), the flow no longer writes the two rows and the gate no longer fails on them (real run: fail to pass). The same run also failed `post_synth_methodology_no_critical` (TIMING-6/7 between `usr_cclk` and the board clock), which is the design's own and is not changed; and its rebuilds were refused (brief 317's fix, merged). |
| p6 r1, stage 3 limit (EXC-IGNORED on the design's own `set_clock_groups -physically_exclusive`) | other | unchanged: it is the design's own line, which the flow never edits; with a declared mux the flow's own constraint is now the generated-clock form. |
| p6 r3 (Vivado refusals), p4 r3 (`rtl: did not run` x6) | A, other | unchanged: not in the code this brief changes. |

## How it was verified

- Failing tests first, committed alone (SHAs above): 1 failed (3a), 1 failed (3b), 5 failed (D), 9 failed (B) on main. After: `agent/tests/test_319_*.py`, `test_242_clock_groups.py`, `test_309_stop_causes.py`, `test_07a2_fix2.py` pass (see the PR's CI for the full run). Two existing tests were changed on purpose: `test_242_clock_groups.py::test_exclusive_needs_a_declared_clock_mux` (a mux now needs to be in the RTL and is written as generated clocks) and `test_309_stop_causes.py` (stage 1's count is reset by a request).
- **Real Vivado 2026.1, synthesis only, slot 2, `MemoryMax=5G`, declared peak 4G:** (1) three xc7a35t jobs in one session (the mux arms), about 3.7 minutes wall; (2) four xck26 runs of the p5 FIFO design of 242's replay (`clean`, `plant_cg` before, `plant_cg_after`, `plant_bound`), about 5 minutes each. A first xck26 run and a first mux run were discarded: a `foreach` in `design.xdc` is refused by Vivado (Designutils 20-1307), and a `puts` in an XDC arm likewise; both runs were repeated without them.
- Results: the mux arm that main would write fails `CLKMUX-SRC-GROUPED`, the arm this branch writes passes; the p5 design with a design clock group had the flow's two rows listed "Totally overridden path by CG 8" and failed the gate (`EXC-IGNORED` x2, `TIMING-24` x2), and with the rule has no ignored row and passes; a design-written bound overridden by the macros fails the gate on both codes (the gate still fails a design's own overridden exception), the flow's own two rows being information; the `clean` run passes on both codes.
- Heavy slot: slot 2 only (a partner project held slot 1 throughout); posted in `_handoff/confer_2026-12-07.md` before and after each take. Usage at the start 31 %, 32 % at the last check.

## What is illustrative

One FIFO design on UltraScale+ and one two-input mux on 7 series, synthesis only, each question answered by one run. The design-group case is a planted one: it reproduces the row shape of 310 (`max_dpo=6.4` from the 25 MHz clock to the GT reference clock, overridden), not 310's own build.

## Known gaps

- 310's p5 r3 build directory was removed and its record keeps "Totally o": the cause is a candidate (see the README). The earlier unit-tested hardening (Positions) was not the cause in any measured run.
- Not run in Vivado: placement and routing, an MMCM or BUFG_GT output used in a group, a mux inside a `generate` block, a mux of more than two inputs (refused with the reason), BUFGMUX (CE-switched; not a declared-mux primitive, brief 208).
- The architect prompt (private knowledge bank, planner-owned pin) does not mention `clock_pin` or `clock_object`; the refusal text of `check_constraints` does.
- A design that gives its own group naming only Vivado clock names is now seen; one that groups clocks by `-of_objects` pins is not (the flow cannot name them from text).

## Gotchas

- Vivado's XDC accepts neither `foreach` nor `puts` (Designutils 20-1307): a design cannot build constraints in a loop, so a position count by text is close to what Vivado counts.
- `flow/exceptions_check.py` finds the repository root from its own file path: a copy of it loaded from a temporary directory reads no design XDC and fails every position (my first comparison against main did this).
- `get_clocks -of_objects [get_pins {mux/O}]` is the two source clocks until generated clocks exist on the pin, then the generated ones (measured, `vivado/names_probe.txt`).

## Follow-ups for the planner

- Architect prompt line (kb-prompts-pin): the architecture may declare `clock_pin: <instance>/<pin>` for a BUFGCTRL, MMCM or BUFG_GT output.
- A p5 run under 317's fix (no refusal hiding the rebuild) would show whether p5 r3's stop was the design group; brief 310's re-run of p5 r3 and p6 r3 is still open.
- `FDA-CON-19` is new (the clock declaration the flow cannot use); the hdl/constraint rule lists do not name it yet.

## Course impact

None changed here. Candidate for a course-sync brief: the lessons on timing exceptions (`FPGA_Design_Course/lessons/part2/07_timing_reports_and_exceptions.md`, `part3/04_...`) could say that an exception listed as ignored by `CG n` is overridden by a clock group, measured here (a design group over two clocks made two `set_max_delay -datapath_only` rows of the same pair "Totally overridden path by CG 8"), and that the mux template of UG949 (generated clocks on the output) keeps the crossing that a group on the sources hides (brief 208, confirmed here on one design).
