# Statements to confirm, in place of interview questions

`--question-form on` breaks each question of the interview (`--interview on` or `oracle`) into small, definite statements that a person confirms or
denies. It is **off** by default; off, no call is made and every question, prompt and record is as before. Code: `agent/graph/question_form.py` and
`agent/graph/question_drawing.py`. Whether a person finds it easier has not been measured.

## What changes

```text
LED0 goes dark as soon as BTNC is let go. (our guess)
  You wrote: "for as long as the button is held"
  Yes / No, instead: ... / Not sure: you decide
```

One model call for the whole interview (the `interpret` purpose, the prompt `graph/interview/question_form`, private) proposes the forms. Code checks them:

| Rule | What code does |
|---|---|
| Nothing asked may be lost. | The form lists the parts of the question. A form in which a part has no point, and is not named as left out, is refused. |
| One sentence, at most 22 words. | A statement with a word that leaves something to interpret ("suitable", "should", "unless") counts as demanding. |
| Each point says in one line what simple picture would show it, drawn or not. | One that has no such picture is demanding. At most two demanding points are put. |
| At most ten points in an interview, by harm if wrong and by how unsure the agent is. | The rest are recorded as the agent's assumptions; nobody is asked to read them. |
| Every statement says where it comes from. | "our guess", a named standard ("not looked up"), or "our reading of your words" with the words. The customer's words are shown only if they are in the request. A statement is never marked "you said". |
| Choices only where a yes or no would not find the answer; an open question last. | Two to four choices, each with what is seen, and the last line "none of these: write what you want". A suggestion is marked as a guess or names its source; with no reason but that the request is silent, nothing is suggested. |
| A drawing only for time, order, position, or before and after. | Drawn by code from a small description. One that cannot be drawn is dropped. |

A form that breaks a rule is not repaired: that question is put as the Clarifier wrote it. Only stray or missing brackets in the reply are put right.

## What a user could guess wrong

- **The question of record is the Clarifier's text.** `spec.yaml` keeps it with the answers in full words, never "yes" or a letter. The forms are in the
  run summary (`interview.questions[].form`) and in `<run>/question_forms.json`, with the reason when a question was put as written.
- **"Not sure: you decide" is not an answer.** The statement is recorded as the agent's assumption. So is one that was not put (`put: false`).
- **"No" without words is recorded as that**, and the statement does not stand. So is "none of these" without words. The verification profile and the
  production-build question must have a value: there the agent's proposal still applies, and the refusal is in the record.
- **A reply that is neither yes nor no is kept in the customer's words** beside the statement.
- **"accept default" accepts what was shown**, not the Clarifier's longer wording. Where nothing was suggested it counts as no answer.
- **The order changes.** The question that holds the most important point comes first; its points stay together, so in the sequential interview a
  second demanding point can come after simple ones. Question ids are unchanged.
- **The limit of ten counts the rewritten questions and the two fixed ones.** A question put as written is not counted.
- **Not rewritten:** the register map (a table), and questions whose answer the harness reads by its words: resets, clock relations, failure rates,
  pulse spacing, the target, protocols, data movement, the lab, the shell's own parameters, rates, proof methods and settings.
- The verification profile and the production-build question have a fixed short form in code, with no model call.
- A failed call leaves all questions as written. A prompt that the pin does not hold stops the run with `PromptUnavailable`.
- With a person, the pause carries `form` (the point) and, where there is one, `drawing` (an SVG). The forms on file are shown again when the interview
  is replayed. The Navigator shows the text only, and cuts it at 400 characters.

Tests: `agent/tests/test_464_question_form.py` (made-up requests, stubs for the models).
