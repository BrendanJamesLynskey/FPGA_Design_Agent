# Brief 327: where stated requirements are carried, changed or lost between the interview and the build

**The customer is simulated.** In every run the customer is a model oracle that answers an interview question only with a quote from a hidden spec. This measures what survives FPGA Force's real interview, spec, build and checks. It does **not** test the claim that every customer is simulated, and says nothing about how real customers write.

Pre-registration: [PREREG.md](PREREG.md) (pushed before the first run, three dated amendments). Script: [tools/requirement_trace/trace.py](../../tools/requirement_trace/trace.py), tests [flow/tests/test_327_requirement_trace.py](../../flow/tests/test_327_requirement_trace.py) (tests first at `84a3fe3dc`, script at `40b6987a1`). Report: [reports/327_requirement_trace_report.md](../../reports/327_requirement_trace_report.md). Nothing touched a board.

## Result, nulls first

Five designs (p1 to p5 of the 209 pilots; p6 excluded because it reads SW0), one run each, built to the end of stage 2 (RTL, tests, lint, simulation, standards, spec-only bench; no constraints stage, no bitstream), `--requirements loose`. n = 5 runs: counts, not rates.

| Design | Stated | Carried | Changed | Lost | Not elicited | Named items | Verbatim | Paraphrased | Dropped |
|---|---|---|---|---|---|---|---|---|---|
| p1_clkmeter | 40 | 31 | 3 | 6 | 7 | 71 | 67 | 0 | 4 |
| p2_bram_rom | 38 | 24 | 5 | 9 | 10 | 78 | 71 | 1 | 6 |
| p3_crc_engine | 31 | 21 | 8 | 2 | 6 | 68 | 59 | 6 | 3 |
| p4_fir_dsp | 30 | 21 | 6 | 3 | 10 | 61 | 56 | 3 | 2 |
| p5_async_fifo | 43 | 33 | 5 | 5 | 10 | 76 | 71 | 2 | 3 |
| **Total** | 182 | 130 | 27 | 25 | 43 | 354 | 324 | 12 | 18 |

- Of 182 stated statements, 130 carried (71 %, 95 % interval 65 to 78 %), 27 changed (15 %, 10 to 21 %), 25 lost (14 %, 10 to 20 %) at the last stage reached. 43 hidden-spec statements were never given to the agent (not elicited; not counted as lost). Intervals pool statements that are not independent (one design, one hidden spec, one run each): descriptive only.
- Of 354 named items, 324 verbatim (92 %, 88 to 94 %), 12 paraphrased, 18 dropped.
- **Where the first change happens** (56 statements changed or lost at some stage): interview 0, summary 9, spec 2, build 45. Named items first changed or dropped: summary 5, spec 2, build 28 (35).
- **Customer answers vs the request:** 112 of 152 request statements carried; 18 of 30 answer statements carried, 10 lost. Most lost answers are the oracle's own commentary ("the spec does not say ...") that the agent was right not to write down as a requirement, so they are a limit of the measure, not of the agent.
- About a dozen non-carried statements are context sentences in the request ("There is no UART on this board", "The board is the Kria KR260", "The 25 MHz clock is the C3 pin") that are not behaviour; the matcher cannot tell, and counts them (12 of the 52 changed or lost).
- **Under `--requirements standard`** (the brief's flag) the one run made (p1) stopped at stage 0 in under four minutes: five high-risk questions (register map, reset, clock crossings, one-off events, production build) got "not specified" from the oracle and the level does not let a default stand. Nothing was built. That run is traced up to the spec stage (42 stated, 40 carried) and kept apart.
- Statements found in a **test** file and with the run's gates passing at the stage reached: 139 of 182 (a statement cited by a test is not proof the test checks it).
- Which items the hidden spec names but nobody asked about (43) include the top-module and file names ("Names and files: ...") in every design, which the built designs did not follow: not elicited, not lost.

## Records

- [counts.json](counts.json): totals, per design, intervals, first-change stages (fields below); [table.md](table.md) the same as a table.
- One folder per run, `<design>_loose` (and `p1_clkmeter_std`): `trace.json` (every statement, its items, the status and evidence line at each stage, first change, final), `counts.json`, [atoms.md](p1_clkmeter_loose/atoms.md) (every statement not carried, readable), `run_record.json`, `summary.json`, `role_usage.jsonl`, and the design files the trace read (`design/`: spec, test plan, RTL, tests, constraints; no bitstream, no checkpoint).
- [redact.py](redact.py) removes private prompt text from the kept records (the data-files section appended to spec.md, the register-map question text, `oracle_calls.jsonl`) and re-traces; the counts did not change. Scripts: [run_one.sh](run_one.sh) (p1 to p4), [run_one_slot.sh](run_one_slot.sh) (p5, in a heavy slot), [record_run.py](record_run.py), [make_counts.py](make_counts.py), [make_atoms_md.py](make_atoms_md.py).

`counts.json` fields: `designs.<run>` and `totals`: `stated` (request statements plus answered oracle answers), `carried`, `changed`, `lost` (result at the last stage reached), `not_reached`, `not_elicited`, `items_given`, `items_verbatim`, `items_paraphrased`, `items_dropped` (named items, result at the last stage reached), `first_change_by_stage` and `item_first_change_by_stage` (interview, summary, spec, build), `checked_by_a_gate`, `stage_reached`; `intervals.<field>` = `{k, n, wilson95}`; `standard_stopped_runs` = the stage-0 stop, counted apart.

## Diagnoses (one line each, by cause)

- **Summary-stage changes (9 statements)**: the answer is written into `resolved_questions` shortened or re-worded (for example p1 "documented asynchronous crossing" and p2 A1, A3); the agent summarises an oracle answer that is itself long; probable cause: the Clarifier restates, it does not copy.
- **Spec-stage losses (2)**: a clock-relation answer (p1 A6, A7) is not in the spec body, only in the Q&A record: probably because the answer says what does not apply.
- **Build-stage changes and losses (45)**: (a) names written in lower case in RTL (`busy_cycles` for BUSY_CYCLES): a convention, counted paraphrased; (b) a register named differently (p2 `MARCH_FIRST` for `MARCH_FIRST_ERR`, p4 `OUT_POP`): a real renaming, dropped by the rule; (c) a constant written in another form (CRC polynomial reflected, 1,000 messages in a test loop): the matcher cannot see equivalence; (d) behaviour statements without a named item (p1 R6, R7) where the RTL implements them under other words: the matcher's best line is wrong or missing, so some of the 45 are matcher misses, not agent losses. The judged column (prompt in `tools/requirement_trace/judge_prompt.md`) was **not run**; so the split between true loss and matcher miss is not measured.
- **Not elicited**: the interview asks at most twelve questions, and register maps and reset, clock and profile questions take most of them; reset values, simultaneous-access rules and file and module names stay unasked.

## Known gaps and limits

- n = 5, one run each, simulated customer, stage 2 only (constraints, timing and the board are not reached; a requirement that can only live there is not measured).
- Deterministic string matching: over-counts changed or lost where words differ and under-counts where a word is present but its meaning is not kept (a name found in a comment counts as kept). Statements without named items are matched by shared words with the best line. The model-judged column was not run.
- Request context sentences and the oracle's commentary are counted as statements.
- Amendment 2 (bit widths) was made after reading p1 and p2; all traces were recomputed with it.
- Vivado ran inside each stage 2 (elaboration and synthesis, 2.5 to 4.3 GB peak, 1 to 7 minutes) and for p1 to p4 no heavy slot was held (Amendment 3); p5 held one. p1 started at load 11.4 before the load check existed.
- Weekly usage 63 % to 65 % over the five loose runs and the stopped run (whole percent, shared with other sessions). Plan cost estimates (Claude Code's own figure, not a bill): 3.67, 3.56, 2.16, 3.99, 4.48 USD.
- `apiKeySource` was `none` on every call; CLI 2.1.321 pinned.

## Reproduce

From the worktree root with the venv: `results/327_requirement_trace/run_one.sh <id> loose` (or `run_one_slot.sh`) for a run, `python results/327_requirement_trace/record_run.py <run dir> <id> <id>_loose` to keep it and trace it, `PYTHONPATH=. python results/327_requirement_trace/make_counts.py` and `make_atoms_md.py`. A trace alone: `python -m tools.requirement_trace.trace --run <dir> --request pilots/209/<id>/spec.md --hidden results/227_requirements_readiness/pilot_hidden_specs/<id>.md --out <dir>`.
