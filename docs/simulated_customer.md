# The simulated customer: what it answers, and the two mends

In a run with `--interview oracle` a second model stands in for the user. It holds the task's full specification, answers only from it, and every
answer must rest on a quote that code finds in that file; otherwise the reply becomes "not specified" and the agent's own default is taken
(`agent/graph/interview.py`, `SpecOracle`). The model is `--oracle-cc-model` (Claude Code) or `--model` (OpenRouter).

## Switches

Both are **off** unless named, so a run without them asks and accepts as the recorded success-rate rounds did and stays comparable with them.
`--customer NAME` may be repeated; the run's `config.json` and summary record the names.

| Name | What changes |
|---|---|
| `quote_mend` | The quote check also takes: a quote given as a list of strings; places joined by a slash with a space each side; a part under four words that is a whole line of the file (with or without its list dash or trailing comment), when another part of the same quote has four words or more. |
| `partial` | The customer may answer the part of a question its file settles and name the part it does not. The answer then reads "... Not settled by the specification: ... The specification gives no answer for that part: it is still an assumption." and the question keeps an `unsettled` field. |

`partial` adds the prompt `graph/interview/oracle_partial` (private). Until the prompt pin holds it, a run with `--customer partial` stops at the
first question with `PromptUnavailable`.

What a user could guess wrong:

- A part under four words that is only a fragment of a line is refused, and so is a quote made of short parts only. A single short quote that
  stands in the file was accepted before this change and still is.
- Without `quote_mend`, a quote of blank characters only is accepted (blank text is "in" every file). It is left so, to keep the default unchanged.
- The quote check says that the quoted text is in the file. It does not say that the answer follows from the quote; that was so before.
- With `partial`, a question answered in part counts as `answered`. The harness reads some answers by their words (the reset model, the target,
  the verification profile): the "Not settled" sentence is part of the answer text it reads.
- Neither mend splits a question that asks several things.

## High-risk assumptions

On every run, whatever the switches: each high-risk question whose value nobody gave (the default was taken, or `partial` left a part open) is
listed and counted, in the run summary (`open_assumptions`) and in the requirements record (`<run>/requirements/record.json` and `.html`, see
[independent_check.md](independent_check.md)). It passes and fails nothing. The record is not written with `--switch-off record`; the summary's
count is. The harness's own standing questions (a production build, a synchroniser's failure rate) are high risk and are counted like any other.
