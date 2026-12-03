# Brief 269: pre-registration (written 2026-12-03, before the hand labels were made and before any live run)

Code under test: `flow/req_style.py` and `flow/req_style_rules.yaml` at commit `2455b8e6` (the code freeze). The rules are advisory (a finding is a question, never a refusal).
No threshold is tuned after the labels are read: a rule that scores badly is reported as it is, and its fix is a later brief.

## What is measured, and what is not

1. **Counts over the corpus (code only).** `python -m flow.req_style --corpus` over the frozen requirements of every committed design that carries them (`designs/*`, `arith/*`, `showcase/*`,
   `ip_lib/*` where a `spec.yaml` or `verif/testplan.yaml` lists requirements). The requirements are read the way the generated `REQUIREMENTS.md` reads them (`agent.graph.gendocs.facts_requirements`).
   Reported: requirements, rows with at least one finding, rows and findings per rule, the EARS pattern of each requirement, the number of rewrite offers. These are counts, not scores: a count says how
   many statements break a rule as the rule is written, not that the design is wrong.
2. **Precision and recall per rule against hand labels.** A sample of 40 statements, drawn once, uniformly at random without replacement from the corpus rows of (1), `random.Random(269).sample(rows, 40)`
   after sorting rows by (design, id). Each statement is labelled for REQ-STYLE-01 to REQ-STYLE-09 (yes/no: does the statement break the rule as `docs/requirements_style.md` states it) by reading the
   statement and the rule text only, **before** the code's findings for that sample are printed. REQ-STYLE-10 (a method is stated) is read from the records and is not hand-labelled.
   Scoring: per rule, true positives, false positives, false negatives, precision = TP/(TP+FP), recall = TP/(TP+FN), with a Wilson 95% interval; a rule with fewer than 5 labelled positives gets no recall
   claim, only the raw counts. REQ-STYLE-03 has no corpus hits, so it is covered by its fixture only.
3. **EARS pattern.** The code's pattern is read for the 40 sampled statements against the labeller's reading (ubiquitous, state, event, option, unwanted, complex), reported as agreement counts.
4. **Not measured:** the model judgement of doubtful words (`style_judge`) has fixture tests with a recorded reply and is not scored; a live interview before and after is described, not scored. Nothing here is an
   A/B score of FPGA Force, and no CVDP material is used.

## Who labels

The labeller is the executor model (Sonnet 5.5), not a human, and not the author of the code's list of words in any sense that matters: it reads the rule text and the statement. It is **not independent**
of the code's author (the same session wrote both), so the figures are an agreement with one reader's reading, with all the weakness that implies. The labels are kept in the private knowledge repository
(`benchmark_private/269_req_style_labels.json`), not in this repository, so that the planner check can re-label blind; only counts are published here.

## Live runs (at most 3)

At most one before/after pair of stage-0 readiness runs on a deliberately vague request (nobody answering, so the run stops with the questions): the questions asked by the unchanged reviewer (the code at
`origin/main`) and by the changed one. Reported as the two sets of questions side by side, never as a score. Stop rule: usage 65% weekly before a live run starts.

## Known threats, stated in advance

- 40 statements and nine rules: most rules have few positives; intervals are wide; rules that never fire in the sample cannot be assessed.
- The corpus is mostly agent-written test-plan statements (arithmetic block library), which are long and dense with parameter lists; a user's own short requirement may behave differently.
- The labeller reads "breaks the rule" generously for long statements that hold several clauses.
