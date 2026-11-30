# Brief 229: pre-registration of the seeded-gap runs (written before any run)

Stamped 2026-11-30 03:07 GMT (`date`), executor Sonnet 5.5.

## Packages and the seeded gap

Three of our own pilot designs (227's p1_clkmeter, p2_bram_rom, p3_crc_engine). The package document is 227's complete document (arm C) with **one requirement removed**; the oracle keeps the full document and may answer only by quoting it.

| Package | Removed requirement (the seeded gap) |
|---|---|
| p1_clkmeter | a write of GATE_LEN below 1,000 is stored as 1,000 (clamped), read-back returns the clamped value; a write while BUSY is ignored |
| p2_bram_rom | a host access to RAM_DATA while the march test is BUSY is ignored (writes) or reads 0 |
| p3_crc_engine | INIT takes effect the clock after the write, clears CRC state, BYTE_COUNT and BUSY_CYCLES, and wins over a PUSH in the same clock |

## Arms

- **on**: `--spec-return on` (the change). **off**: the same seeded package, today's behaviour (the control). Both: `--interview oracle --oracle claude_code --hidden-spec <full document> --requirements loose --stop-after 2 --verif-level V2`, Claude Code 2.1.321 (pinned), Sonnet 5.5 effort medium, simulation only, plan-billed, `--max-usd 12 --budget-scale 3.5`, no `--spec-tests` (227's bench built nothing: brief 239).
- Staged by the planner's usage override: **1 run per package per arm first (6 runs)**; the 2nd and 3rd runs per package only if the weekly reading is under 20 % afterwards. n is reported as run, never rounded up to the brief's 3.
- A full redo of the same answer is **not** re-run: the reference is 227's arm C run of the complete document (results/227_requirements_readiness/arms/runs.csv), labelled as such (different run, same answer from the start).

## What is reported per run

Whether a gap report was raised (and by which role, at which stage), the checker's verdict, the question asked and the answer, the new frozen version, the rewind target, files kept against rewritten, tests re-run against kept, whether the run reached the end of stage 2 at V2, the stop reason, tokens, plan-cost estimate and wall time. For the control: the stop reason and the stage it ended at (expected: a stage-limit failure or an answer-less pass).

## What cannot be said

n = 1 per cell: no rate and no significance. A run that passes without any gap report shows only that the removed requirement was not needed to pass the project's own gates (the gate set has no independent check of behaviour, see 227). "Gap found" is by the role's own report; a design that silently chose a reading counts as not found. Verification and synthesis savings are measured only where the run reached them (stage 2 verification; no Vivado in these runs).

## Amendment 1 (2026-11-30 07:52, after the first run)

The first run (stage-0 interview on) showed that the interview itself asks a removed requirement and the oracle answers it at stage 0, so the gap never reaches a later stage. Wave 1b therefore ran with `--interview off` and the oracle used only for the spec-return question (a code change: `spec_return_step` builds the oracle from `--hidden-spec` also when the interview is off). Wave 2 added packages where a value was made to contradict another statement (`_X`). Wave 1 for p3 and the wave 2 controls were dropped because no run raised a gap (a control and a change arm are identical when no gap is raised) and each p2 run takes the 55 min wall. Everything else is as registered.
