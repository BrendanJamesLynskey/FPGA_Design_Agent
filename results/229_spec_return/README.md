# Brief 229: seeded-gap runs (measured 2026-11-30)

Pre-registration: `prereg.md` (stamped before any run). Per-run rows: `runs.csv` (`tools/spec_return_collect.py`; 3 runs that hit the 55 min wall have no summary.json, see below). Logs: `logs/`.

## What was run (n = 1 per cell, stated by the planner's staging; no rates, no significance)

Claude Code 2.1.321, Sonnet 5.5 medium, `--stop-after 2 --verif-level V2`, simulation only, `--requirements loose`, oracle `claude_code` answering only by quoting the full document. Weekly usage 3% before, 6% after all runs.

| Wave | Package (seed) | Arm | Result | Gap report raised | Spec returns |
|---|---|---|---|---|---|
| 1a, stage-0 interview ON (tag `b229_`) | p1_clkmeter (clamp bullet removed) | on | done, stage 2 passed | no | 0 |
| 1b, interview OFF, oracle for the spec return only (`b229L_`) | p1_clkmeter (clamp bullet removed) | on | stopped: stage 2 visited more than 6 times, lint, 7 visits | no | 0 |
| 1b | p1_clkmeter | off (control) | the same stop, lint, 6 identical consecutive failures | n/a | n/a |
| 1b | p2_bram_rom (RAM_DATA-while-BUSY bullet removed) | on | 55 min wall (exit 124), no record | no | 0 |
| 1b | p2_bram_rom | off (control) | 55 min wall (exit 124), no record | n/a | n/a |
| 2 conflict seed (`b229X_`) | p1_clkmeter (clamp value made 2,000 against "minimum 1,000") | on | done, stage 2 passed | no | 0 |
| 2 | p2_bram_rom (MARCH_PASSES 0 treated as 2 against "1 to 65,535") | on | stopped: stage 2 more than 6 visits, lint | no | 0 |
| 2 | p3_crc_engine (TAIL_LEN 0 "pushes one byte" against "pushes nothing") | on | done, stage 2 passed | no | 0 |

Not run: wave 1 for p3_crc_engine (both arms) and the wave 2 control arms; the 2nd and 3rd runs per package (the usage condition was met, 6%, but the result below made more of the same seeding uninformative, and each p2 run takes the whole 55 min wall). 8 runs in all (plus a first run killed for a setup fault and a mis-queued duplicate, kept in `logs/` and `_aborted` only as setup records, never counted).

## Result: the spec return never fired on a real run

- **No role raised a gap report in any run** (0 of 6 runs with `--spec-return on`; the roles were shown the note: `GAP_REPORT` is in their prompts in the claude_code logs). So gaps found: 0, questions asked: 0, answers applied: 0, rewinds: 0. Nothing about the incremental-rewind savings (files kept, tests re-run, model cost, Vivado time) can be measured from these runs; those numbers exist only in the no-model tests (`agent/tests/test_229_spec_return.py`, 26 tests, including impact on a fixture design).
- **Why, as far as the runs show.** (1) With the stage-0 interview on (wave 1a), the existing interview asked the removed requirement itself and the oracle answered from the full document: the seeded gap was closed at stage 0, as it should be. (2) With the interview off, the Clarifier took a recorded default or resolved the seeded value at stage 0 (wave 2 p1: the design carries `GATE_LEN_CLAMP_CYCLES: 2000` and a recorded assumption), so no later stage saw a gap. (3) The stops that did happen (p1 and p2: lint, 6 to 7 stage-2 visits, both arms identical; p2: the wall) are the **lint and design-standard failures of the pilot designs** that brief 227 already reported, not a requirement gap. The control arm stops where the change arm stops.
- **Control against change**: p1 wave 1b, same seeded package, same stop gate (lint), 6 against 7 stage-2 visits, 3.52 against 2.96 USD plan estimate, 1756 against 1102 s. That is run-to-run noise at n = 1, not an effect: no spec return happened in the change arm.
- A seeded gap that the stage-0 interview or the Clarifier closes is not a late gap. A fair test of the return needs a gap the Clarifier cannot see (a conflict between two statements it reads as one, or a consequence found only when a test is written) and a design whose lint path is clean; neither was available here. This is the main open item.

## Known gaps and limits

- Gap found at which stage / question asked / answer applied on a real run: none occurred. The code path from a role's report to the rewind runs in tests with a stub runtime (`test_advance_hook_*`), and the `--interview off` oracle path, the resume hook and the flags were run only as far as: flags accepted, the role prompts carry the note, `spec_returns.json` is written, `summary.json` carries the `spec_return` block (zeroes). The pause and resume through `python -m agent resume` were **not** run against a live run.
- Synthesis and implementation reuse: no run reached Vivado (stage 2 only). The licence note is from brief 100b (incremental implementation refused under Basic, Vivado 12-29181), not re-measured.
- n = 1 per cell; wave 1 for p3_crc_engine, the wave 2 control arms and the 2nd and 3rd runs per package were not run.

## Records

- `prereg.md`: the pre-registration, stamped before any run (one amendment, recorded in it).
- `runs.csv`: one row per run, written by `tools/spec_return_collect.py`; `collect_errors.txt`: the 3 runs that hit the 55 min wall and wrote no `summary.json`.
- `logs/`: the claude_code log of every counted run (`b229_`, `b229L_`, `b229X_` tags as in the table).
- No-model evidence: `agent/tests/test_229_spec_return.py` (26 tests).

## Reproduce

- Tests: `python -m pytest agent/tests/test_229_spec_return.py` (prompts from the pinned knowledge checkout, `FDA_PROMPTS_DIR`).
- A run: the arguments in `prereg.md` (`--interview oracle --oracle claude_code --hidden-spec <full document> --requirements loose --stop-after 2
  --verif-level V2`, plus `--spec-return on` for the change arm) on the seeded packages it names; then `python3 tools/spec_return_collect.py` to rebuild `runs.csv`.
