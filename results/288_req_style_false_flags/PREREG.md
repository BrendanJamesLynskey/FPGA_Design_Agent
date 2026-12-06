# Brief 288: pre-registration (written 2026-12-06, before any change to `flow/req_style.py` or `flow/req_style_rules.yaml`)

Code under test (old): `origin/main` 4b91b79f1, rules version 1.2. Rules stay advisory. Code and no-model tests only: no Vivado, no board, no live model run. Nothing from `_private/`.

## The cases to fix (the run-order backlog)

Seen in `results/281_req_style_rework/` (rows of sample60.json, flagged by the old code, not marked by the pass-1 labeller):

| Row | Old flag | Statement part | Why it is wrong |
|---|---|---|---|
| B119-F-CKSUM-MODEL | 01 "fast" | "the fast path's template-plus-fields form" | "fast path" is a fixed technical term (packet processing: fast path against slow path), not a speed claim |
| B110-F-NOTIONAL | 01 "would" | "never admits an order the multiply would refuse" | "would" sits in a relative clause that describes a case; it does not leave the requirement optional |
| B110-F-ORDER-BYTES | 01 "good" | "Each order frame with a good FCS" | "good FCS" names a state of a frame (IEEE 802.3: good and bad frame check sequence), which a check can decide |
| FXR-F-LINT | 05 "2" | "(S = 0, 1, W_IN - 1; W_OUT 2, narrower ...)" | `W_OUT 2` is a parameter name and its value, not a quantity missing a unit |

## The rules to add (general, not three phrases)

1. **01, a vague word inside a known compound term.** A closed, cited list of compounds in which the word is part of the name: "fast path" and "slow path" (packet processing, the fast-path/slow-path split), "fast Fourier transform", "fast convolution" (FFT-based convolution), "fast retransmit" (RFC 5681), and a state word before a check object: good or bad + FCS, CRC, checksum, parity, frame, packet (IEEE 802.3 clause 3 "good frame"; the same sense in RFC 1071 usage). The word is not read inside the term; anywhere else it still flags.
2. **01, a hypothetical modal in a contact relative clause.** "would", "could" and "might" are not read when the clause before them has the shape determiner + noun + determiner + noun ("an order the multiply would refuse", "a frame the sink could drop"): the modal describes a case. As a main verb ("The device would drop a frame") it still flags.
3. **05, an identifier followed by a number is a parameter value.** A name with an underscore, or a one- or two-letter all-caps name (W, N, NB, W_OUT), directly before a number is a parameter and its value, not a quantity. A lowercase word before a number ("delay 2") still needs a unit.

## Scoring

- Tool: `tools/req_style/score_labels.py`, old code (a worktree of 4b91b79f1) and new code, on the same rows, per rule, TP/FP/FN/TN, precision and recall, for **rules 01 and 05 only**.
- **Development sets** (rows I have read while choosing the rules; reported as development, not evidence): the seed-277 sample with the first labeller and with the second reader (`results/277_req_style_recall/labels60.json`, `.../second_reader/labels60_second_reader.json`), and the seed-281 sample with the first labeller (`results/281_req_style_rework/labels60.json`).
- **Held-out**: the seed-281 second reader's labels (`results/281_req_style_rework/second_reader/labels60_second_reader.json`) over `sample60.json`. I will not open those labels until the code and tests are final; they are scored **once**, at the end, and the figures are reported whatever they are. Limit stated in advance: the statements of that sample are not unseen (I read them to find the backlog cases); only the second reader's labels are unread. It is a held-out label set, not a held-out statement set.
- The seed-269 labels are private and are not used.
- Also reported (not scored): the whole-corpus change in flag counts per rule (`python -m flow.req_style --corpus`), old against new, with every row that gains or loses a flag read once and sorted as right or wrong.

## Success

Fewer wrong flags (FP) on rules 01 and 05 with recall not lower by more than one true positive per rule, on the development sets together and on the held-out labels. Anything else is reported as not met, first, in plain words. A rule with fewer than 5 labelled positives gets counts only, no rate claim. Nothing is tuned after the held-out score is seen.

## Threats, stated in advance

- Both label sets on the 281 sample come from models (Sonnet 5.5, Haiku 5.5), not a human.
- Few positives (rule 05: 1 to 3). Rule 05's gain is a count of wrong flags, not a rate.
- The cited compound list is closed and short; a compound outside it will still flag.
