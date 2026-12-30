# Short questions with choices: `--ask-form choices`

How the interview asks what the request leaves open. `--ask-form proposed` (the default) is the form there was: one question at a time, each with one
proposed answer, up to a dozen or more. `--ask-form choices` puts **at most eight short questions with choices**, then **at most three** after
reading the answers, and settles the rest itself. The command line's default does not change; the Navigator ticks the new form for a design started there.

Code: [agent/graph/ask_form.py](../agent/graph/ask_form.py). Tests: [agent/tests/test_487_ask_form.py](../agent/tests/test_487_ask_form.py),
[agent/tests/test_499_ask_form.py](../agent/tests/test_499_ask_form.py), [agent/tests/test_501_points_kept.py](../agent/tests/test_501_points_kept.py),
[navigator/tests/test_487_round.py](../navigator/tests/test_487_round.py). It has been run with a model, in the asking
stage and in a few whole runs, and no design has yet reached a bitstream from it in a run of the agent; whether designs come out better has not been measured.

## What a question looks like

- One point, one short sentence (25 words at most is asked for; over 32, or two points, and it is not put).
- As many choices as there are real answers, two to six, each with what you would see with it; or none, and you write the answer.
- At most one choice marked "most likely", with its reason, and only where there is one. Two marks are none.
- The words of your request that raise it, copied exactly. Words that are not in the request are not shown.
- "None of these: write your own" and "Don't care" are always there.

A model writes the questions (the purpose `asker` in the [model table](model_config.md)). Code checks each one, sends the faulty ones back once, and leaves out
one that still cannot be put. The questions our code adds (registers, reset, clocks, crossings, protocol, DMA) have their own short form and choices in the code
and count towards the eight. When there are more than eight the riskiest go first, the writer's and the code's turn about.

A question of our code takes one of the eight places only if your request leaves its own subject open:

| Question of our code | Put when |
|---|---|
| Register addresses | The request has registers and gives no addresses. A question on anything else about the registers, such as their values after reset, is never replaced by it: the writer sees it as one of the open points |
| How the clocks relate | The request suggests that they are related (one source, a PLL, derived, switched). Otherwise they are treated as unrelated, which is always safe, and nobody is asked |
| Protocol and DMA | The request does not speak of that subject. If it does, the writer judges whether anything of it is still open |
| Reset, asynchronous reset, portable target, its reset style | The request does not settle it. An asynchronous reset that only our own specification mentions is not asked about |
| Failure rate of a crossing, spacing of events | A place is free after every other question, since the default is the safe one. A failure rate that the request states is used and not asked |

## The second round

One more call reads the answers. It may ask three questions at most. What an answer opened comes first; a free place may go to a decision that is still open and
would change what you get. Code leaves out a question that names an answer you did not give, and one that puts again what was asked: a point with "don't care" or
no answer is never put a second time. Among the decisions still open, the one you would notice first goes in front. The call also gives the
value to use for a remaining point where the proposed one no longer fits what was answered. Everything not asked is recorded as the agent's own choice, as
before. A later visit of the same run asks nothing more.

## What a short question leaves out

A short question often takes up half of a long one: it asks which pin a sensor is on, and the long question also asked which level is active. Before the second
round one more call takes every long question that a short one replaced, and every question that was written and not put, apart into its separate decisions. Each
ends in one of three states, stored in `ledger` of `ask_form.json`:

| State | What it needs |
|---|---|
| Answered by you | Words that stand in your answer or your request and that speak of this decision. Code checks both; without them "answered" is refused. A short question on this very decision that you left open is on the list with the value taken ("listed") |
| The agent's own choice | A line on the list: the decision and the value that will be built |
| Open | With `--requirements standard` or `strict`: it stays in `open_questions` |

A decision that the call leaves out is put back by code, and without a usable reply every long question is listed whole. What is still open may be asked in the
second round, within its three questions. The list has one line for each long question, with only the decisions that are left; values after power-up or reset share
one line. A later write of `spec.yaml` that loses one of these lines gets it back.

The check compares words, not meaning. An answer in other words than the question can be refused: the decision is then listed as ours with the value read from that
answer, and the reason names the answer. An answer close to the decision can pass although it does not quite settle it.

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
