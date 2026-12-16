# Brief 322 report: the Architect told about `clock_pin`, `FDA-CON-19` in the rule lists, and muxes in `generate` blocks

Plain headline: **a declared mux inside a `generate` block is now named the way Vivado names it (`g_mux[0].u_mux/O`, one synthesis run confirms the names), the Architect's stage 1 conventions now tell it when to declare `clock_pin`, `clock_object` and `clock_muxes`, `FDA-CON-19` is in the rule lists with a test that keeps them in step, and a mux of more than two inputs is still refused, with a clearer reason.**

Executor: Sonnet 5.5, 2026-12-16 (stamps from `date`). Branch `b322-clocks` from main `4efeee0cf`. Results: [results/322_clock_followups/README.md](../results/322_clock_followups/README.md). Progress: `_handoff/fpga_agent/progress/322.log`.

## Done

| Item | What changed |
|---|---|
| 1. Architect prompt | Knowledge PR #129 (`prompts/graph/run/conventions.txt`, manifest rebuilt): one passage after `clock_relations` saying a clock with no port name is declared as `clock_pin: <instance>/<pin>` (BUFGCTRL or BUFG_GT `O`, MMCM `CLKOUT0..6`) or `clock_object`, that a mux goes in `clock_muxes` with two input domains, and that the flow then writes generated clocks on the mux output and never a group on the sources. Test `test_the_architect_prompt_names_clock_pin_and_clock_object` reads the conventions template. |
| 2. `FDA-CON-19` | Added to the `flow/known_constraints.py` module docstring and `site/data/expertise.yaml` (`docs/constraints_complete.md` already named it). New test `test_every_fda_con_code_the_code_emits_is_in_the_rule_lists` checks `FDA-CON-16` to `-19` against the two docstrings and the site table. |
| 3. `generate` block | `flow/known_constraints.py`: `generate_prefixes` reads labelled `for`/`if` generate blocks (`begin : label`, numeric bounds, nesting) and `hierarchy` gives the instance its Vivado path (`g_mux[0].u_mux`); an instance named without its label (`u_mux`) is still found. |
| 4. Wider mux | Decision (b): keep the refusal, name the supported form (see below). |

Failing-test commit before the fixes: `191d2165d` (3 mux and refusal tests and the prompt test failed on main; the existing `test_319_clock_objects.plan` helper gained an optional `top` argument).

## Decision on item 4

(b). A cascade of two-input stages needs the second input of stage two to be the output of stage one, whose clocks are then two generated clocks, not one; `-master_clock [get_clocks -of_objects I1]` then names two clocks, and the group list and the clock relations must be rebuilt per stage. That is a measured-design job (a three-input Vivado run on `report_clock_interaction`), more than the usage this brief had. The refusal now says the cascade is not written by the flow yet and offers the two ways out: a two-input mux in the architecture, or the wider mux's clocks in `design.xdc`. (a) is a follow-up.

## How it was verified

- `agent/tests/test_322_clock_followups.py` (5 tests) and `test_319_clock_objects.py` pass with `FDA_PROMPTS_DIR` set to the knowledge branch.
- One Vivado run, tiny: see `results/322_clock_followups/README.md` (design `p322_gen`, slot 2, declared peak 2G, 40 s, names printed).

## Known gaps

- The generated-clock lines for a generate-block mux were not run in Vivado, only the names they use; a loop of more than one iteration is listed per index from a numeric bound and is not run.
- A generate label with a non-numeric loop bound counts as one iteration (index 0).
- No cascade; no BUFGMUX.

## Follow-ups for the planner

- Move `agent/core/prompts_pin.json` to the knowledge SHA after PR #129 merges (head at writing: `3873a4c2d6ade3fa75e53c321177ede37c7e62f5`; the merge commit's SHA is the one to pin).
- 310 p5 r3 / p6 r3 re-runs wait for the weekly reset (not in this brief).
- Cascade of two-input muxes (item 4 (a)) with one three-input Vivado run.

## Course impact

None.
