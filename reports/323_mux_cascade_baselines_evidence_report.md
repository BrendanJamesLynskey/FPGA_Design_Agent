# Brief 323 report: clock-mux cascades, the baseline rule for `crossings` and verification depth, `translate_off` in xvlog, the b96 record

Plain headline: **a three-input clock mux declared as two cascaded two-input BUFGCTRLs is now constrained by the flow and Vivado accepts it (five generated clocks, all with a master, the crossings through the cascade still visible); an agent can no longer excuse itself with a `crossings` type or a `depth` argument it wrote during the run; xvlog compiles `translate_off` regions, so the scans now read them; and issue #326 stays open, because three test outcomes (not just two missing tests) differ between the committed b96 record and the scheduled run.**

Executor: Sonnet 5.5, 2026-12-17 (stamps from `date`). Branch `b323-followups` from main `7600e1a1b`. PR 453. Results: [results/323_mux_cascade_baselines_evidence/README.md](../results/323_mux_cascade_baselines_evidence/README.md). Progress: `_handoff/fpga_agent/progress/323.log`.

## Done

| Item | What changed |
|---|---|
| 1. Cascade | Each two-input stage is a `clock_muxes` entry; the output domain of one stage is an input of the next (`mux_roots`, `mux_stages`, `mux_leaves` in `flow/known_constraints.py`). The flow writes generated clocks on each stage's output (a stage fed by an earlier stage takes that stage's clocks as masters, each with `-add`) and one `-physically_exclusive` group over the last stage's generated clocks only; one block per cascade however many input pairs are related. A stage with other than two inputs or a primitive other than BUFGCTRL / BUFGMUX_CTRL, or a stage not found in the RTL, refuses the cascade; a single wider mux is still refused with 322's text. |
| 2. Baseline rule | `flow/waiver_trust.py`: the baseline now records `crossings` (architecture.yaml) and every `depth` entry of every `*.rigour.yaml`. `gates._cdc_margin` ignores crossings the agent added (result key `ignored_agent_crossings`); `formal_rigour.load_sidecar` drops depth entries the agent added or rewrote (key `ignored_agent_depth`), so a bounded assertion is then "no written depth justification". The owner's `approved_waivers.yaml` accepts `crossings`. A baseline taken before this brief (no such key) is not applied to the new kinds. |
| 3. `translate_off` | Measured (results README section 3): xvlog compiles the lines in all three comment forms, no warning. `standards_check.drop_translate_off` returns the text unchanged; the standards and portability scans read the regions. |
| 4. Issue #326 | Not re-recorded; see below. |

Failing-test commits before the fixes: `e5d0501b5` (crossings and depth, 3 failing), the `translate_off` tests commit (3 failing: `test_init_01_deny_is_the_earlier_behaviour`, two in `test_320_waiver_trust`), `3dc30058b` (cascade, 4 failing), `0b8227d67` (`-add` with `-master_clock`, 1 failing; found by Vivado).

## How it was verified

- `flow/tests/test_320_waiver_trust.py`, `test_143c_formal_rigour.py`, `test_207_cdc_margin.py`, `test_standards_check.py`; `agent/tests/test_323_mux_cascade.py`, `test_319`, `test_322`, `test_242`, all pass locally with `FDA_PROMPTS_DIR` at the pin; the wider runs and CI are listed in the PR.
- Vivado 2026.1, two small out-of-context synthesis runs of `p323_cascade` on xc7a35t (slot 1, declared peak 4G, 54 s and 49 s). Run 1 found a real fault the unit tests could not (Vivado 12-672: `-master_clock` needs `-add`, also on the first clock of an output); fixed and re-run: no critical warnings, `check_timing` 0 generated clocks without a source, the crossings from each source clock to each last-stage clock listed by `report_clock_interaction`, the last-stage clocks `Ignored` against each other.
- xvlog: four small files, results README section 3.

## Issue #326 (item 4)

The committed `results/116_traceability/b96_kr260_10g/pytest_junit.xml` is no longer missing tests: brief 236 (PR #355) re-recorded it with 162 tests, and the scheduled run 50014159761 (tree `7600e1a1be`) also has 162, the same names. But the record and the fresh run differ in three outcomes: `test_b96_pyuvm::test_pyuvm_smoke_and_a_mutant_kill` committed skip, fresh pass; `test_b96_uvm::test_uvm_smoke_in_xsim` and `test_126_all3_bypass::test_lock_prefix_96f_...` committed pass, fresh skip (the GitHub runner has no xsim and no board lock). The brief says to stop and report when a test result changed, so nothing was re-recorded and the PR does not say `Fixes #326`. The daily workflow therefore keeps reporting "differs" for V-PYUVM (committed skipped, fresh pass).

## What is illustrative

The cascade design has unsynchronised crossings on purpose; its report numbers show visibility, not a design that passes CDC.

## Known gaps

- Cascade of more than two stages or a four-source tree was not run in Vivado (the code handles any tree of two-input stages by recursion; tested with two stages only). No BUFGMUX (CE) stages. Not routed.
- What Vivado synthesis does with a `translate_off` region was not measured, only xvlog; so a construct only legal in simulation, inside a region, is now flagged by the scans (the `initial` rules under `rtl.initial_values: deny`). Sim-only code belongs in a `*sim_stubs*` file or under `ifndef SYNTHESIS`. Verilator is not installed.
- The baseline of `depth` keys the entry by sidecar path, task and content: an agent that rewrites a person's depth entry loses it (stricter than needed, safe).
- The Architect prompt does not yet describe the cascade form (a change to model-facing text changes the golden requests; avoided here).

## Follow-ups for the planner

- Decide what to do with #326: either re-record the b96 record from a run that has xsim (the owner's PC, `tools/fresh_evidence_local.sh --jobs b96-full-xsim`) or make the comparison treat skip-versus-pass from a tool-less runner as expected.
- A line in the Architect conventions (knowledge repository) for the cascade declaration, with a request golden, if a pilot ever needs a three-clock mux.
- Measure what Vivado synthesis does with `translate_off`, and Verilator when installed.

## Course impact

None.
