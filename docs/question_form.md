# A shorter form for an interview question

`--question-form on` puts each question of the interview (`--interview on` or `oracle`) in a form that is meant to be quicker to answer. It is
**off** by default; off, no call is made and every question, prompt and record is as before. Code: `agent/graph/question_form.py` and
`agent/graph/question_drawing.py`. Whether a person finds the form easier has not been measured.

## What changes

```text
The button is pressed again while the bell rings. What should happen?
  Taken as given: it rings while the button is held (you said: "for as long as the button is held")
  A. Nothing changes. You would see: LED0 stays lit. (our guess: the ring follows the button)
  B. The bell starts again. You would see: LED0 goes dark for a moment.
  C. none of these: write what you want
```

One model call a question (the `interpret` purpose, the prompt `graph/interview/question_form`, private) proposes the form. Code checks it:

| Rule | What code does |
|---|---|
| One point, one sentence, at most 25 words. | A question that holds two points becomes two. A point left out is named, shown as not asked and recorded as an assumption. |
| Two to four choices, each with what is seen, at most one suggested, with its reason. | A suggestion is marked "our guess", or carries its source by the rules below. With no reason but that the request is silent, nothing is suggested. "none of these: write what you want" is added by code as the last line. |
| No choices can be listed. | An open question; the form says why. |
| Every stated fact has a source. | "you said" stands only on three or more words that are in the request and that hold the fact's numbers and names. A standard is named and marked "not looked up". Anything else, and any number or signal name in the question or the reason that is neither in the request nor in a choice, is "our guess". The choices are proposals and carry no source. |
| A drawing only for time, order or position. | Drawn by code from a small description (waves of `0`, `1`, `x`, or a row of cells). A description that cannot be drawn is dropped. |

A form that breaks a rule is not repaired: the question is put as the Clarifier wrote it.

## What a user could guess wrong

- **The question of record is the Clarifier's text.** `spec.yaml` keeps it with the answer in full words, never a letter. The form shown is in the
  run summary (`interview.questions[].form`) and in `<run>/question_forms.json`, with the reason when a question was put as written.
- **A letter counts only alone or before a mark** (`B`, `(b)`, `B: ...`). "A write is ignored" is an answer in words.
- **Where nothing is suggested, nothing can be accepted.** "accept default" then counts as no answer, and the Clarifier's default is recorded as the
  agent's assumption (or stops the run, at the stricter requirements levels).
- **Otherwise the default is the suggested choice.** "accept default", or no answer, records the default that was shown, not the Clarifier's longer wording.
- **"None of these" without words is recorded as that**, not as the default. The customer has refused the choices; nobody may build one of them on it. The verification
  profile and the production-build question must have a value: there the agent's proposal still applies, and the refusal is in the record.
- **Of two points, one may stay open.** The answer then says so, and the question has the `unsettled` field (as with `--customer partial`).
- **Not rewritten:** the register map (a table), and questions whose answer the harness reads by its words: resets, clock relations, failure rates,
  pulse spacing, the target, protocols, data movement, the lab, the shell's own parameters, rates, proof methods and settings.
- The verification profile and the production-build question have a fixed short form in code, with no model call.
- A failed call leaves the question as written. A prompt that the pin does not hold stops the run with `PromptUnavailable`.
- With a person, the pause carries `form` (the point) and, where there is one, `drawing` (an SVG). The form on file is shown again when the interview
  is replayed. The Navigator shows the text only, and cuts it at 400 characters.

Tests: `agent/tests/test_464_question_form.py` (made-up requests, stubs for the models).
