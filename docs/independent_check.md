# Checking a design against the request, not against the agent's own reading (brief 396)

The agent writes the design, the reference model and the tests. A misreading that all three share passes every gate. These parts narrow that gap. Each has a
switch, on by default, taken out with `--switch-off NAME` (the run's `config.json` and summary record it). It has been on in a few trial runs with a live model, with no effect measured: the
behaviour below was proved with scripted stand-ins, real Icarus simulations and replays of saved runs.

| Switch | What it does |
|---|---|
| `set_aside`, `bench_first` | the two rules on the judge's findings: [judge.md](judge.md) (they act only with `--judge on`) |
| `omission` | what a must-have statement names has to exist |
| `vacuous_bench` | a bench that cannot fail stops stage 2 |
| `answers_free` | a stage-0 visit that only waits for answers is not charged |
| `record` | the requirements record: nice-to-have, exclusions, and what nobody has accepted yet |
| `answers_kept` | the customer's answers are kept by the harness, put back into `spec.yaml` after every write by the Clarifier and not asked twice (brief 440: [agent.md](agent.md), Interview; sending them to the roles is a separate setting, `--answers-note on`, off by default) |

## What a must-have statement names has to exist (`omission`)

A test can only count for a thing that is in the design. Two places:

- **Stage 0**: a register that a statement names with an offset ("STATUS: offset 0x04, RO ...", or a table row "0x018 STATUS RO") must be in `registers.map` of
  `spec.yaml`, by name or offset. If the specification says for any requirement what it creates (`creates: [{port: led}, {register: STATUS}]`), every must-have
  requirement has to.
  What fails here is in the Clarifier's next message, the requirements that lack `creates` as one line with their ids. Until brief 406 it was not: the
  first live run failed four visits on these lines and was never told, and stopped with no RTL. Brief 411 made that a rule for every gate: a failing line that
  no role is given is a `not_told` event, counted in the run's summary ([agent.md](agent.md#what-a-role-is-told-brief-411)).
- **Stage 2**: a board signal that a statement names as a signal (in code marks, or written with an index or underscore), and every port or signal that a
  requirement says it creates, must be in the design as Icarus elaborates it, or constrained to a board pin.
  The names of the top module, its ports and its parameters are kept with a hash of the RTL (`build/requirements/names.json`). They are the evidence of a
  requirement that only names these ([agent.md](agent.md), "not shown").

What it does not do: a register is not looked for in the RTL (a design that decodes by address holds no register's name), a name in plain prose is not taken as a
signal, VHDL and designs Icarus cannot elaborate are "not judged" and logged, and existing is not working.

**A created name has to do something (brief 467, `agent/graph/created.py`).** A port or signal in a requirement's `creates` counts only if something other than a constant drives it,
read from the simulator's own elaboration. A name that is tied to a constant is

- **right** when the requirement's words ask for a constant ("tied to 0", "always 1", "reads", a version);
- **an omission** when they describe something that changes ("goes high when", "counts", "pulses") and the design has no program;
- **not checked** otherwise, and whenever what drives the name cannot be read. The requirements report lists these names; no gate fails and nobody is told to mend them.

In a design with a program the name is also looked for in the program and in the supplied block, where it counts. The hardware's writer is never asked to add a wire for it.

## A bench that cannot fail (`vacuous_bench`)

Stage 2 fails when **no** test module of the bench can fail: no `assert` with a condition, no `raise` or cocotb failure in the modules or the design's own helpers
they import, and no `$error`, `$fatal` or assertion beside them. `assert True` counts as none. A test that imports something the check cannot read is left alone.
It does not say that a bench that can fail checks the right thing.

## Waiting for answers (`answers_free`)

The interview runs at the end of a clarify visit, so its answers become customer statements after the Clarifier's last word. A visit whose only failing lines are
about those statements is not charged, at most two in a row. A run that stops because a question must be answered first (`--requirements standard` or `strict`) is
not charged either and its summary says `waiting_for_answers`. It does not promise that the next visit passes.

## The requirements record (`record`)

`<run>/requirements/record.html` (and `.json`), outside the design. It lists the customer's statements as must-have, nice-to-have (hedged words: "ideally",
"if possible") or excluded ("not required", "out of scope"), and what is **open until a person accepts it**:

- a default the interview proposed that nobody answered or waived (`invented: true` in `spec.yaml`);
- a tolerance or margin held as a constant in the bench whose number the request does not give;
- every place where a role wrote that it chose a reading of the request ("our reading", "assumption", "as model.py does" and the like). It is settled only when
  the customer's own words use the term chosen (signed or unsigned, rising or falling, and so on). The RTL and the model agreeing settles nothing. With
  `--judge on` the open ones are given to the judge's read of the design.

The review pages give the counts and the path. The list is found by wording: a reading nobody wrote down is not in it, and a comment that only mentions an
assumption is. Nothing here passes or fails a run.

## A different model for the check (a profile, not a default)

`--profile` sets who writes what. The judge is already a different model from the Designer by default (`claude-sonnet-5-6` against `claude-sonnet-5-5`), and can
be set alone through the model table (purpose `judge`, [model_config.md](model_config.md)). The writer of the reference model and the tests:

| Profile | Model and tests | Price per million tokens, input / output, on 25 December 2026 |
|---|---|---|
| `single` (default) | the run's model, the same as the Designer | |
| `crosscheck` | `claude-sonnet-5-6` on Claude Code | on the plan; the API list price is $2 / $10, as for 5.5 |
| `crosscheck-other-maker` | `openai/gpt-6.1-sol` through OpenRouter (and the Deep Agents harness) | $2 / $10 ([OpenRouter's list](https://openrouter.ai/api/v1/models)): paid for in money |

A different maker's model is less likely to share a misreading than a newer version of the same one; that has not been measured here. Another OpenRouter model can
be named with `--roles`. Anthropic models are never used through OpenRouter.

## Tests

`agent/tests/test_396_independent.py` (no simulator beyond one Icarus case) and `agent/tests/test_396_judge_rtl.py` (scripted graph runs). Offline replays:
`python -m tools.omission_replay results/<round> <run folders> <scratch>` and `python -m tools.stage0_replay <run folders> <scratch>`.
