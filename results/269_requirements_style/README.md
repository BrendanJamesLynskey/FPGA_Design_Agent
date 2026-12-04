# Brief 269: requirement-writing rules (REQ-STYLE) and EARS patterns

Result first. 343 of 397 frozen requirements in 38 committed designs break at least one of the ten advisory rules; the commonest are a compound statement (311 requirements), a cross-reference in place of the content (212), a pronoun (201) and a negative (125). 0 lack a verification method. Against a hand-labelled sample of 40 statements the code's precision is 1.00 for the compound, negative and cross-reference rules (and for the escape rule, which has one positive) and 0.52 for pronouns (0.95 after the labeller's own misses are corrected), and its recall is 0.97 for compound, 0.96 for cross-reference, 1.00 for pronouns, 0.52 for negatives and 0.33 for vague words. The labeller is the executor model, not a human, and read the code's findings before the second pass: treat the figures as agreement with one reader.

Counts are counts of statements that break a rule as written; they do not say a design is wrong. 54 requirements pass all ten rules. The corpus is mostly the agent's own long test-plan statements of the arithmetic library, which are dense with parameter lists and file names; a user's short requirement may fare differently.

Pre-registration: [PREREG.md](PREREG.md) (with one dated amendment). Code: [flow/req_style.py](../../flow/req_style.py), rules [flow/req_style_rules.yaml](../../flow/req_style_rules.yaml), text [docs/requirements_style.md](../../docs/requirements_style.md). Nothing touched a board. No CVDP material was used.

## Records

- [corpus.json](corpus.json): the findings and the EARS pattern of every requirement of every committed design (`python -m flow.req_style --corpus`); [summary.json](summary.json): the counts the site and this page read, rebuilt by [collect269.py](collect269.py).
- [scores.json](scores.json) and [scores_pass2.json](scores_pass2.json): precision and recall per rule against the hand labels, pass 1 (pre-registered) and pass 2 (after the labeller saw the findings). The labels are private (the planner check can re-label blind from the same seed); [tools/req_style/score_labels.py](../../tools/req_style/score_labels.py) draws the sample and scores it.
- [live/](live/): one before/after pair of stage-0 readiness runs on a deliberately vague four-row request ([live/vague_blinker](live/vague_blinker/)): the unchanged code (`before`) and this branch (`after`), each with its stop file, readiness report, readiness record and log.

## Counts over the corpus (code only)

| Rule | Requirements that break it |
|---|---|
| REQ-STYLE-01 vague or superfluous word | 72 |
| REQ-STYLE-02 escape clause or unbounded list | 3 |
| REQ-STYLE-03 and/or | 0 |
| REQ-STYLE-04 compound statement | 311 |
| REQ-STYLE-05 number with no unit | 65 |
| REQ-STYLE-06 measured quantity with no range or tolerance | 6 |
| REQ-STYLE-07 pronoun | 201 |
| REQ-STYLE-08 negative requirement | 125 |
| REQ-STYLE-09 cross-reference in place of content | 212 |
| REQ-STYLE-10 no verification method stated | 0 |

EARS pattern of the 397 requirements: not in ears form 27, state 1, ubiquitous 369. A rewrite is offered only for one trailing condition in one sentence with balanced brackets: 0 offers over the corpus (the long statements fail the test), so the offer is exercised by the fixture tests and the live run, not by a corpus count. 74 requirements carry a word that is exact in some sentences and vague in others, which the reviewer's model judges in context.

## Against hand labels (40 statements, seed 269)

Per rule: statements the code flags that the labeller also flags (TP), flags the labeller does not (FP), and statements the labeller flags that the code misses (FN). Precision and recall are given for pass 1 (the pre-registered labels, made before the findings were printed) and pass 2 (the same labeller, after reading the findings; it adds pronouns and one weak modal it had missed). A rule with fewer than 5 labelled positives gets no recall.

| Rule | corpus rows | labelled positives (pass 1) | TP/FP/FN (pass 1) | precision (pass 1) | recall (pass 1) | precision (pass 2) | recall (pass 2) |
|---|---|---|---|---|---|---|---|
| REQ-STYLE-01 vague or superfluous word | 72 | 9 | 3/4/6 | 0.43 | 0.33 | 0.57 | 0.40 |
| REQ-STYLE-02 escape clause or unbounded list | 3 | 1 | 1/0/0 | 1.00 | n/a (under 5 positives) | 1.00 | n/a |
| REQ-STYLE-03 and/or | 0 | 0 | 0/0/0 | - | n/a (under 5 positives) | - | n/a |
| REQ-STYLE-04 compound statement | 311 | 32 | 31/0/1 | 1.00 | 0.97 | 1.00 | 0.97 |
| REQ-STYLE-05 number with no unit | 65 | 2 | 1/2/1 | 0.33 | n/a (under 5 positives) | 0.33 | n/a |
| REQ-STYLE-06 measured quantity with no range or tolerance | 6 | 0 | 0/0/0 | - | n/a (under 5 positives) | - | n/a |
| REQ-STYLE-07 pronoun | 201 | 11 | 11/10/0 | 0.52 | 1.00 | 0.95 | 1.00 |
| REQ-STYLE-08 negative requirement | 125 | 23 | 12/0/11 | 1.00 | 0.52 | 1.00 | 0.52 |
| REQ-STYLE-09 cross-reference in place of content | 212 | 24 | 23/0/1 | 1.00 | 0.96 | 1.00 | 0.96 |

EARS pattern against the labeller's reading: 39 of 40 statements agree (all 40 were read as ubiquitous). REQ-STYLE-03 (and/or) and REQ-STYLE-06 (range) have no positive in the sample, and REQ-STYLE-10 is read from the records, not labelled; they are covered by fixture tests only ([flow/tests/test_269_req_style.py](../../flow/tests/test_269_req_style.py)).

## Before and after on a vague request (one run each, not a score)

[live/vague_blinker](live/vague_blinker/) is a four-row requirements set written to be vague (a fast blinker, a button "handled appropriately and/or ... where possible", a count that "shall not overflow", a trailing "when" condition). Stage 0 ran once on the code before this brief
([live/before](live/before/)) and once on this branch ([live/after](live/after/)), with nobody answering, one round. The blocking questions the readiness gate already asked are of the same kind in both: the gate's own vague-word check asks to restate REQ-01, REQ-02 and REQ-05 in the same generic words, and the reviewer and readers ask for values (blink rate, debounce time, saturate or wrap). The difference is the advisory pass, which in the `after` run asked 8 specific questions at no cost to the freeze:
the word 'quickly' and the word 'appropriately' by name, 'where possible' (scope open), 'and/or' (which of three), 'shall not' (what must happen instead), an offer to rewrite "The LED shall toggle when the blink timer expires." as "When the blink timer expires, the LED shall toggle.", and one question from the reviewer's model about the doubtful word 'handle' that names what is missing
(the output or event of a press and the glitch width). The model calls were 5 before and 6 after (one for the style judge). The numbers of blocking questions (19 and 15) differ because two model runs differ, not because of this change.
The `after` run ran before the stop file listed advisory questions (they were in `readiness.json` only); the code now lists them in `REQUIREMENTS_NEEDED.md` and `readiness_open.yaml`, and the saved stop file is as the run wrote it.

## Known gaps and limits

- **Not a conformance claim.** The INCOSE Guide to Writing Requirements is members-only and was not read; ten rules from a public course are checked, with sources named. No other GtWR rule (acronyms, consistent terms, solution statements, one thought) is checked.
- **The labels are one model's reading, 40 statements, one pass before the findings and one after.** Most rules have few positives and wide intervals; REQ-STYLE-03, 06 and 10 cannot be assessed on this sample. The labeller is not independent of the code's author (same session). The planner's blind re-label is the check.
- **Known misses and false alarms.** Negatives recall is 0.52: "no", "nothing" and "not proved" are not matched. Vague-word recall is 0.33: words such as "small", "large" and "short" are left to the model judge, which was not scored. The pronoun rule reads a parameter spelled `IT` as a pronoun; "rather than" and "about" (a preposition) are read as vague words; numbers that are parameter values in a list can be read as quantities. Brief 277 ([../277_req_style_recall/README.md](../277_req_style_recall/README.md)) changed the rules for these and measured them on a fresh sample: negatives recall is 1.00 there, vague-word recall 0.20 (below its target); the figures on this page are the version-1.0 rules.
- **The model judgement was not scored.** The style judge ran once live (one reply) and in fixture tests with a stand-in prompt; its private prompt and the KB skill are in the knowledge repository's PR and take effect when the planner re-pins.
- **The corpus is not a sample of users' requirements.** It is the arithmetic library's test plan, three larger designs and two showcases; nearly every statement is long and describes evidence rather than behaviour, which is why compound and cross-reference counts are so high.
- **Advisory only.** A finding never blocks the freeze, and the interview never changes a requirement without an answer. The EARS offer covers one trailing condition in one sentence; other shapes are classified, not rewritten. The generated `REQUIREMENTS.md` shows the acceptance criterion only where a requirement row carries one (none of the committed designs does yet).
- **No existing frozen specification was rewritten.**

## Reproduce

Every step below runs without a model except the last one, which starts stage 0 on a design folder with the Claude Code command line tool and needs the access key. The hand labels are private: ask the planner for them, or label the same 40 statements again blind.

```
python -m flow.req_style --corpus --json results/269_requirements_style/corpus.json
python tools/req_style/score_labels.py --draw sample40.json            # the same 40 statements (seed 269)
python tools/req_style/score_labels.py <private labels.json> sample40.json --out results/269_requirements_style/scores.json
python tools/req_style/score_labels.py <private labels.json> sample40.json --key breaks_pass2 --out results/269_requirements_style/scores_pass2.json
python results/269_requirements_style/collect269.py
python -m pytest -q flow/tests/test_269_req_style.py agent/tests/test_269_style_step.py            # no model
python -m agent.graph.readiness <design> --max-rounds 1                                           # stage 0 only, Claude Code CLI (the live run)
```
