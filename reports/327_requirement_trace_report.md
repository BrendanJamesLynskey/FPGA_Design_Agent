# Brief 327 report: where stated requirements are carried, changed or lost between the interview and the build

Plain headline: **with a simulated customer (a model oracle answering from a hidden spec), 130 of 182 statements the customer made (71 %) reached the built design carried, 27 changed and 25 lost; of 354 named items 324 (92 %) kept their exact wording. Almost no change happens in the interview or the spec: 45 of the 56 first changes are in the build, 9 in the summary of the answers.** This is five runs of five pilot designs, built to the end of stage 2, and does not test the claim that every customer is simulated.

Interview note: a requirement the customer states is kept word for word through the interview and spec almost always; what moves is the build, where names change case or form and behaviour is restated, and many of the "lost" are matching limits. How to say it: "I traced every statement from the request and the oracle's answers through the answer record, the spec and the RTL and tests; 92 % of named items stayed verbatim, and the first change was in the build for four out of five."

Executor: Sonnet 5.5, 2026-12-18 (stamps from `date`). Branch `b327-trace` from main `2ae09ae6a`. Results: [results/327_requirement_trace/README.md](../results/327_requirement_trace/README.md); pre-registration [PREREG.md](../results/327_requirement_trace/PREREG.md).

## Done

- Built the trace script first (`tools/requirement_trace/trace.py`, tests and a hand-made tiny run, tests committed failing at `84a3fe3dc`, script at `40b6987a1`).
- Pre-registered (pushed `3195867b0`, 2026-12-18 14:22 UTC) with three dated amendments: `standard` stops at stage 0, so build runs use `loose`; a bit width written as a bit range counts as kept (post hoc); Vivado ran in stage 2 so p5 took a heavy slot.
- Ran p1 (standard, then loose), p2, p3, p4, p5 one at a time; p6 excluded (reads SW0). Traced each, totalled, listed the diagnoses.

| Run | Stage reached | Gates | Wall min | Stated | Carried | Changed | Lost |
|---|---|---|---|---|---|---|---|
| p1 standard | stage 0 stop (spec stage of the record) | n/a | 4 | 42 | 40 | 1 | 1 |
| p1 loose | stage 2 done | pass | 24.8 | 40 | 31 | 3 | 6 |
| p2 loose | stage 2 done | pass | 12.4 | 38 | 24 | 5 | 9 |
| p3 loose | stage 2 done | pass | 6.3 | 31 | 21 | 8 | 2 |
| p4 loose | stage 2 done | pass | 7.2 | 30 | 21 | 6 | 3 |
| p5 loose | stage 2 done | pass | 22.5 | 43 | 33 | 5 | 5 |

Usage: 63 % before p1, 64 % after p1 to p3, 65 % after p4 and p5. Slot: none for p1 to p4 (a deviation, below), `heavy_slot.lock` for p5 (16:44 to 17:26).

## How it was verified

- `pytest flow/tests/test_327_requirement_trace.py`: 14 pass. `flow/tests/test_105a_constraint_gates.py` and `test_144_verified.py`: 31 pass. Every count comes from `results/327_requirement_trace/*/trace.json` through `make_counts.py`; evidence lines are in `atoms.md`.
- Subscription only: `apiKeySource` `none` on every call; CLI 2.1.321 checked before each launch.

## What is illustrative

The percentages: five runs, pooled statements that are not independent. The per-design table is the finding, not the interval.

## Known gaps

See the results README: stage 2 only, deterministic matching (coarse for statements without named items), the model-judged column built but **not run**, context sentences and oracle commentary counted as statements, Vivado ran at stage 2 without a heavy slot for p1 to p4 (Amendment 3: load check missing for p1, which started at load 11.4), no board.

## Gotchas

- `--requirements standard` with an oracle that can only quote stops at stage 0 (as 210 predicted); the brief's flag therefore gave no build.
- `--stop-after 2` still runs Vivado (elaboration and synthesis, up to 4.3 GB); "sim only" does not hold since 325.
- A run's process outlives its `summary.json` by 2 to 3 minutes (handover drafting); record only after exit.

## Recommendations (no agent change made)

- Ask the register-map, reset and module-and-file-name questions first; names and files named in the hidden spec were never elicited in any run.
- Copy the oracle's answer into `resolved_questions` rather than restating it (9 first changes).
- Keep register names as written in the request, or state the mapping in the spec (p2 `MARCH_FIRST_ERR`, p4 `OUT_POP`).

## Course impact

None.

## Follow-ups for the planner

- Run the judged column on the 52 non-carried statements to split matcher misses from losses (cheap, Haiku).
- Decide whether `standard` should stop a hidden-spec run (it hides everything after stage 0).
- Repeat with the constraints stage and with draws per design if a rate is wanted.
