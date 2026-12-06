# Report, brief 288: requirement-style checker, fewer wrong flags (rule 01 fixed terms and modals, rule 05 parameter values)

Headline, plain: **the checker now raises fewer wrong questions and loses none of the right ones, on all four sets of labels it was scored on.** The wrong vague-word flags (rule 01) went from 6 to 3 on the seed-281 sample (first labeller) and from 5 to 2 on the held-out labels (the seed-281 second reader, scored once at the end; precision 0.64 to 0.82, recall 0.56 unchanged at 9 of 16); the wrong unit flag (rule 05) went from 1 to 0 on both; the seed-277 sample did not change. On the whole corpus (397 requirements) 6 flags disappear and none appears; all six were read and are wrong flags. The labels are models' (Sonnet 5.5, Haiku 5.5), not a human's, and the "held-out" labels belong to statements already read, so every figure is a count on a small set. Details: results/288_req_style_false_flags/README.md. Branch b288-reqstyle, no merge.

## Done
- PREREG committed and pushed before any change to the checker: the four cases ("fast path", "would refuse", "good FCS", `W_OUT 2`), the three general rules, the development sets, the held-out labels (scored once) and the success rule.
- Rules 1.3 in `flow/req_style.py` and `flow/req_style_rules.yaml`: (1) a vague word inside a closed, cited list of fixed terms (fast and slow path, fast Fourier transform, fast convolution, fast retransmit; good or bad before FCS, CRC, checksum, parity, frame, packet); (2) "would", "could", "might" not read in a contact relative clause (determiner, noun, determiner, noun, modal); (3) a number after a parameter name (underscore identifier or one- or two-letter all-caps name) is not a quantity.
- `flow/tests/test_288_req_style.py`: the backlog examples, and near-misses that must still flag ("fast enough", "a good margin", "a good frame rate", "The device would drop a frame", "delay 2", "The latency is within 1 clock of 12", "W_OUT of 2 mm" flags nothing for rule 05).
- Scored old (4b91b79f1) and new with `tools/req_style/score_labels.py` on the same rows; whole-corpus runs; every lost flag read.
- Docs (`docs/requirements_style.md` v1.3, `docs/agent.md`), README row, journal line, site entries.

## How verified
- `pytest flow/tests/test_288_req_style.py test_281 test_277 test_269 (req_style)`: 156 passed. `agent/tests/test_269_style_step.py` and `site/tests`: see the PR's CI and the notes in the final message.

## What is illustrative
- All rates: one label set per row, models not humans, at most 16 positives (rule 01) and 9 (rule 05, counts only). The held-out set is a held-out label set, not a held-out statement set.

## Known gaps
- Remaining wrong flags are listed in the results README (for example "wider", "several", "may" as permission, and a comparison bound read as a bare number in one 277 row). One post-score edit (a near-miss exclusion and a word boundary) changed no score; all scores and corpus runs were re-run and are identical.
- The term list is closed: a fixed term outside it flags again.

## Follow-ups for the planner
1. Rule 01's remaining wrong flags are mostly comparatives whose comparison is in the next clause ("wider points") and counts ("several rejects"): decide whether to leave them to the reviewer's model judgement.
2. Rule 05 reads "below 4 a quadrant" as a bare number (a comparison bound with the noun after it): a small next step if wrong flags matter.

## Course impact
None.
