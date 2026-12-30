# Short questions with choices: `--ask-form choices`

How the interview asks what the request leaves open. `--ask-form proposed` (the default) is the form there was: one question at a time, each with one
proposed answer, up to a dozen or more. `--ask-form choices` puts **at most eight short questions with choices**, then **at most three** that an answer
opened, and settles the rest itself. The command line's default does not change; the Navigator ticks the new form for a design started there.

Code: [agent/graph/ask_form.py](../agent/graph/ask_form.py). Tests: [agent/tests/test_487_ask_form.py](../agent/tests/test_487_ask_form.py),
[navigator/tests/test_487_round.py](../navigator/tests/test_487_round.py). A dress run of the asking stage is all that has been run with a model; whether designs come
out better has not been measured.

## What a question looks like

- One point, one short sentence (25 words at most is asked for; over 32, or two points, and it is not put).
- As many choices as there are real answers, two to six, each with what you would see with it; or none, and you write the answer.
- At most one choice marked "most likely", with its reason, and only where there is one. Two marks are none.
- The words of your request that raise it, copied exactly. Words that are not in the request are not shown.
- "None of these: write your own" and "Don't care" are always there.

A model writes the questions (the purpose `asker` in the [model table](model_config.md)). Code checks each one, sends the faulty ones back once, and leaves out
one that still cannot be put. The questions our code adds (registers, reset, clocks, crossings, protocol, DMA) have their own short form and choices in the code
and count towards the eight. When there are more than eight the riskiest go first, the writer's and the code's turn about.

## The second round

One more call reads the answers. It may ask three questions at most, each tied to the answer that opened it (code drops one that is not). It also gives the
value to use for a remaining point where the proposed one no longer fits what was answered. Everything not asked is recorded as the agent's own choice, as
before. A later visit of the same run asks nothing more.

## Who answers

| Answerer | What happens |
|---|---|
| A person at the Navigator | One question a screen on the Live page, the request beside it, back, own words, a look over all answers, then one Send. A reload keeps the answers |
| A person at a terminal | The run prints the round and stops; answer in one go: `python -m agent resume <run> --reply '{"answers": {"1": 2, "2": "your own words", "3": "don'\''t care"}}'`. What is left out is asked again |
| The [simulated customer](simulated_customer.md) | Sees the question and its choices, not our mark or our own choice. It still answers only from its file, and a pick needs a quotation like any answer |
| Nobody (`--interview off`) | Today's route; no extra model call |

An answer is stored as the text of the choice with what it said you would see, or as your own words, unchanged.

## What a user could guess wrong

| Guess | What happens |
|---|---|
| "Don't care" means "use your proposal" | It is an answer: any behaviour will do. A requirement that rests on that point alone, and is not linked to your words, leaves `requirements` for `free_choices` in `spec.yaml`, the writing roles are told, and it is never asked again. Nothing in code stops a test from checking that point by accident. **Except a point that can damage the board** (the voltage on a connector): the design goes on and nobody is asked again, but the point stays open in `open_safety_points` of `spec.yaml`, first among the hand-over's open questions and first in the bring-up guide ([flow/safety_points.py](../flow/safety_points.py)) |
| "Accept default", typed as an answer | Waives the question, as before |
| A choice number that does not exist, or a choice that needs words without them | That question alone is put again, with the reason; the other answers are kept |
| An unanswered risky point stops the run | Not when it was never put, unless you gave `--requirements standard` or `strict`: then it counts as unanswered |
| Yes to an asynchronous reset inside the design is enough | No: that choice still needs the written confirmation with the registers and the reason |
| The run fails when the question writer does | After two unreadable replies the interview goes on in the old form |
| Settings to confirm (`--settings`) are in the round | No: they are asked one at a time, after it |

## Records and prompts

`runs/<id>/ask_form.json` holds the questions as written, what code found wrong with them and what was not put. A paused run starts its stage again when it is
answered, and reads the questions from there, so they stay the same. The prompts are private (`graph/ask_form/*`): with a knowledge checkout that
does not hold them, a run with this form is refused at the start with that reason and the Navigator's box is greyed.
