# The simulated customer: what it answers, and its switches

In a run with `--interview oracle` a second model stands in for the user. It holds the task's full specification, answers only from it, and every
answer must rest on a quote that code finds in that file (`agent/graph/interview.py`, `SpecOracle`). The model is `--oracle-cc-model` (Claude Code)
or `--model` (OpenRouter).

## A refused quote

Since brief 472 an answer whose quote is not found is not dropped in silence:

1. The customer is asked **once** more, the same model with the same instructions and file, shown its first answer and quote: copy the exact words
   of one line that settles this, or say not specified, with the answer copied unchanged.
2. The second quote passes the same check, unchanged. The first answer is taken only if the second is the same answer (compared by code: the same
   words, numbers and marks, whatever the case, white space or a closing full stop). A changed answer means neither is taken.
3. Otherwise the point is recorded as **customer answered, quote refused** (`quote_refused: true`): in the run summary (`quote_refused` and the
   question's row), in `spec.yaml`, in the requirements record, in the handover's assumptions and, where the requirements level stops the run, in
   the list of what is needed. The proposed default is used so that the run can go on. It is marked as the agent's own, never as the customer's
   answer. The refused answer itself goes into no file a role reads; the customer's replies are in the run's `oracle_calls.jsonl` (Claude Code).

A quote of blank characters only is refused, whatever the switches.

**Runs from before brief 472 are not comparable with later ones at the interview:** more answers are taken, and a refused one is recorded
differently. A later run's summary holds `customer_check: "asks twice"`. A run resumed with this code uses the new behaviour.

## A question with choices

With `--ask-form choices` ([ask_form.md](ask_form.md)) the customer sees the question and its numbered choices, without the agent's mark or own choice. It picks one
only if its file says what the choice says; else it answers in the file's words, or says not specified. A pick needs its quote like any answer, and a second
pick that differs from the first counts as a changed answer.

## Switches

`--customer NAME` may be repeated; the run's `config.json` and summary record the names.

| Name | Default | What it does |
|---|---|---|
| `as_before` | off | One asking, no `quote_mend` (unless it is named too), and a refused answer recorded like "not specified". For repeating a run from before brief 472. |
| `quote_mend` | **on** (naming it changes nothing, except beside `as_before`) | The quote check also takes: a quote given as a list of strings; places joined by a slash with a space each side; a part under four words that is a whole line of the file (with or without its list dash or trailing comment), when another part of the same quote has four words or more. |
| `partial` | off | The customer may answer the part of a question its file settles and name the part it does not. The answer then reads "... Not settled by the specification: ... The specification gives no answer for that part: it is still an assumption." and the question keeps an `unsettled` field. |

`partial` adds the prompt `graph/interview/oracle_partial` (private). Until the prompt pin holds it, a run with `--customer partial` stops at the
first question with `PromptUnavailable`.

What a user could guess wrong:

- A part under four words that is only a fragment of a line is refused, and so is a quote made of short parts only. A single short quote that
  stands in the file is accepted, at either asking.
- The quote check says that the quoted text is in the file. It does not say that the answer follows from the quote. The second asking does not
  change that: a customer told that its quote is missing may answer with a real line that does not settle the point.
- A reworded second answer is refused even when it means the same.
- With `partial`, a question answered in part counts as `answered`. The harness reads some answers by their words (the reset model, the target,
  the verification profile): the "Not settled" sentence is part of the answer text it reads.
- Neither switch splits a question that asks several things.

## High-risk assumptions

On every run, whatever the switches: each high-risk question whose value nobody gave (the default was taken, or `partial` left a part open) is
listed and counted, in the run summary (`open_assumptions`) and in the requirements record (`<run>/requirements/record.json` and `.html`, see
[independent_check.md](independent_check.md)). It passes and fails nothing. The record is not written with `--switch-off record`; the summary's
count is. The harness's own standing questions (a production build, a synchroniser's failure rate) are high risk and are counted like any other.
