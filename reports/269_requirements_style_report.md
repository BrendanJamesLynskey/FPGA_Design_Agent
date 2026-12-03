# Brief 269 report: requirement-writing rules (REQ-STYLE) and EARS patterns

Executor: Sonnet 5.5. Agent PR #398 (branch b269-req-style), KB PR #124 (branch b269-req-style). Stamped 2026-12-03.

## Headline

343 of 397 frozen requirements (38 committed designs) break at least one of ten advisory rules. By rule (requirements affected): compound statement 311, cross-reference in place of content 212, pronoun 201, negative 125, vague word 72, number with no unit 65, measured quantity with no tolerance 6, escape clause 3, and/or 0, no verification method 0. The corpus is mostly the agent's own long test-plan statements; the counts say how many statements break a rule as written, not that a design is wrong.

Accuracy of the code check against 40 hand-labelled statements (labels by the executor model, not a human, not independent of the code's author; pass 1 pre-registered before the findings were printed, pass 2 an adjudication after):

| Rule | corpus rows | labelled positives | precision (pass 1) | recall (pass 1) | precision (pass 2) |
|---|---|---|---|---|---|
| REQ-STYLE-01 | 72 | 9 | 0.43 | 0.33 | 0.57 |
| REQ-STYLE-02 | 3 | 1 | 1.00 | n/a | 1.00 |
| REQ-STYLE-03 | 0 | 0 | n/a | n/a | n/a |
| REQ-STYLE-04 | 311 | 32 | 1.00 | 0.97 | 1.00 |
| REQ-STYLE-05 | 65 | 2 | 0.33 | n/a | 0.33 |
| REQ-STYLE-06 | 6 | 0 | n/a | n/a | n/a |
| REQ-STYLE-07 | 201 | 11 | 0.52 | 1.00 | 0.95 |
| REQ-STYLE-08 | 125 | 23 | 1.00 | 0.52 | 1.00 |
| REQ-STYLE-09 | 212 | 24 | 1.00 | 0.96 | 1.00 |

Nulls and weak spots first: the negatives rule finds only about half the labelled negatives (recall 0.52: it does not match "no", "nothing", "not proved"); vague-word recall is 0.33 (context-dependent words such as "small", "large" are left to the model judge, which was not scored); pronoun precision is 0.52 on pass 1, almost all of it the labeller's own misses (pass 2: 0.95), the one true false alarm being a parameter spelled IT. REQ-STYLE-03 and 06 have no positive in the sample and 02 has one, so no recall claim for them; REQ-STYLE-10 is read from records. EARS pattern: 39 of 40 agree (all read as ubiquitous); the corpus has 27 requirements with a condition after the response and 0 rewrite offers (the safety test for an offer is strict; offers are exercised by tests and the live run).

## What was built

- `flow/req_style.py`, `flow/req_style_rules.yaml` (rule, rationale, ask, fix, KB skill), `docs/requirements_style.md`, pointer in `docs/hdl_coding_standard.md`, section in `docs/agent.md`. Advisory only. Fixture tests, one per rule plus a clean example (`flow/tests/test_269_req_style.py`).
- Stage 0 (`agent/graph/readiness.py`): round 1 advisory style pass. Each finding is a non-blocking question (at most 3 per requirement, 8 per run) put to the answerer; unanswered ones are listed in `REQUIREMENTS_NEEDED.md` and answerable in `requirements_answers.yaml` (S1, S2 ...). An EARS rewrite is offered for one trailing condition in one sentence; a yes applies exactly the offered text (code, no model) and records `style_rewrite`; a no is remembered and not asked again; anything else goes to the amender. Nothing changes without an answer. Tests: `agent/tests/test_269_style_step.py`.
- Model judgement only where code cannot decide: doubtful words (support, valid, high, ...) go with their sentence to the reviewer's model in one call (private prompts `graph/readiness/style_judge_system` and `_user`, in the KB PR). The call is made only when `LLMs.style` is set and the prompt is at the pinned KB commit; otherwise the round record says so and no call is spent. Existing stage-0 tests and goldens are unchanged.
- Generated `REQUIREMENTS.md` (brief 267) now has EARS and Acceptance columns beside Method (acceptance is the row's `acceptance` field, "not stated" otherwise: none of the committed designs carries one). The two committed documents were regenerated; the doc gate passes.
- Results: `results/269_requirements_style/` (PREREG with one dated amendment, corpus.json, summary.json, scores, live before/after, README with Records, Known gaps and limits, Reproduce). README row, Why-page drawer `reqstyle` (all numbers read from summary.json), changes.yaml entry and merged_prs line for #398.

## Live runs (2 of 3 used, usage 47 to 48%)

One before/after stage-0 pair on a deliberately vague four-row request (nobody answering, 1 round): the gate's blocking questions were of the same kind in both (it already asked three generic "restate" questions through the old vague-word check); the after run added 8 specific advisory questions (named 'quickly', 'appropriately', 'where possible', 'and/or', 'shall not', an EARS offer, and a reviewer-model question about 'handle' that names what is missing). One run each, nothing scored. The after run pre-dates listing the advisory questions in the stop file; they were in readiness.json only (stated in the README).

## For the planner

- KB PR #124: after merge re-pin (`tools/build_prompt_manifest.py --hash`; branch-head manifest sha256 b5dd42af...). Pending golden: none; no request golden changes (test_08f passes with the KB branch as the prompts dir). The judge only takes effect after the re-pin.
- Procedures skill-byte budget in the KB raised 72,000 to 78,000 (`tools/hash_layers.py`); the new skill is 5,948 bytes (cap 6,000). Your call if you want it smaller or in another section.
- Site: the Why page drawer cap was 8 to 11; adding the required drawer made it 12, so `site/why.py` and `site/tests/test_why.py` now allow 8 to 12. The site's lead sentence did not change. Nothing was labelled after the fact.
- The hand labels are private (KB `benchmark_private/269_req_style_labels.json`, seed 269 sample, pass 1 and pass 2) for your blind re-label; the public repo holds only counts.
- INCOSE guide: not reached (members only); not claimed anywhere. UNSW and EARS used from the brief's description; the Coursera and alistairmavin.com pages were not fetched (the brief's summary was enough), so the rule names are those given in the brief.
- Local runs: the full pytest run stopped on `test_125_lean_tier` (no `lake` on this machine) and a later full run hung in `test_stage_dry_run_smoke` (a local xsim, killed after 11 minutes); both are environment issues unrelated to this brief. CI found one real failure, `test_267_documents` (it read the Method column by position; fixed in 03d8ca8). Brief 266 (PR #397) merged during the work; its changes were merged into the branch (no force-push) and the site data regenerated. The CI result at the final head is in the hand-back message.
