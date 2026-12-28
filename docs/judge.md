# A second read of the request (`--judge on`, brief 390; off by default)

The agent's own tests are written from its own reading of the request, so they can pass on a design built wrongly. `--judge on` adds two reads by a model context that
starts from nothing. **They pass and fail nothing.** A finding counts only through a test, or goes to the person who asked. It has been on in a few trial runs, with no effect measured:
everything below that concerns behaviour was proved with scripted stand-ins for every model and real Icarus simulations (`agent/tests/test_390_judge.py`,
`agent/tests/test_390_judge_rtl.py`). The idea was tried first in an offline trial.

```
python -m agent run spec.md --judge on
```

It needs all three services, `--concurrency off`, and the judge's prompts. The prompts are private; until the pinned knowledge commit holds them, a run with the switch is
refused at the start with that reason.

## The two reads

Both happen inside the stage-2 gate. Each is one tool-less call over a folder written for it (`<run>/judge/design_rN/`, `<run>/judge/bench_rN/`); the message is made from
the folder alone, so listing the folder lists what was sent.

| | Design read | Bench read |
|---|---|---|
| When | the design's tests and hard checks pass, before the synthesis | the bench has run, pass or fail |
| Given | `spec.md`, the customer's numbered statements (request and answers), `rtl/`, `design.xdc` / `design.sdc`, the `data/` files the request names, the board's master XDC when the request names it, `fw/` of a supplied processor | `spec.md`, the statements, the questions that were put (a default is marked as the agent's own), `tests/`, `verif/`, `model.py` |
| Never given | the specification, the architecture, the model, the tests, any gate result, any comment in the RTL or constraints | the RTL, the constraints |
| Asks | for every statement: followed, not followed, cannot tell, or asks nothing | which checks demand more than the words say; which unsettled points were decided without a question |

## What happens to a finding

**A statement read as not followed** goes to the Verifier with the customer's words for that statement and nothing of the read's (its reason quotes RTL, which the Verifier
never sees). The Verifier writes `tests/test_judge_<id>_rN_rtl.py`, or says why no simulation can check it. Anything else it changes in that turn is undone. The harness
runs the new file alone:

| Result | Then |
|---|---|
| passes | "its test passes; the case named was not shown to be covered": the test stays as the record, and you check that it drives the case (below) |
| fails on an assertion | the simulation gate fails in the ordinary way and the Designer repairs; the test stays in the gate unless it is set aside (below) |
| does not run (build or Python error, no assertion, unbounded wait) | one repair of the test; then it is moved to `<run>/judge/rejected/` and the statement goes to you |
| is refused by the source scan (it reaches outside the simulator) | the write is refused with the lines (brief 420) and it is not run; the same one repair, then the statement goes to you, marked refused; a file that reached the bench another way goes to `<run>/judge/rejected/`. A test already in the bench that becomes refused leaves it the same way |
| no test possible | goes to you with file and line |

**A judge's test never loses a run** (brief 396, switch `set_aside`, on by default). When the only failures left in the simulation are tests written for judge
findings, and either one repair has not made such a test pass or no stage-2 visit is left, the test is moved to `<run>/judge/open/`, the finding is marked
"open: its test still fails, for you to decide" with the statement, the test and the failure, the simulation is run again, and the run goes on. The run summary and
the pages then say "N finding(s) open", the sign-off state is not "signed-off", and a results record does not count such a run as a plain pass.
Two limits: a Designer who breaks one of the bench's own tests while trying to satisfy a wrong judge test is an ordinary failure, and a judge test that fails only in
the coverage run is not seen by this rule.

**A limit the bench invented does not reach the Designer first** (switch `bench_first`, on by default). When the failing check is in the same file and test as a
finding the bench read marked "demands more than the words say", that visit goes to the Verifier alone, who removes or loosens the check, or keeps it and cites
the customer statement or requirement that asks for it. Only if it still fails, cited, or after two such visits, does ordinary routing take it. The visit is charged.

**A limit the bench invented** ("stated nowhere") joins the Verifier's repair list when a stage-2 visit fails, never the Designer's prompt. On a visit that passes it is
listed for you, and delivered at a later repair if there is one: a bench that passes is not edited for it. **An unsettled point** is listed as a question.

Each of these is its own entry in the Verifier's list, and counts as sent only when it was in the message the Verifier was given
([agent.md](agent.md#what-a-role-is-told-brief-411)).

**A finding whose test passes at once is not a finding answered** (brief 411). The Verifier may write a test that never drives the case the read named, and the
harness cannot tell. Such findings are listed for you with their count, on the review page and in the summary (`judge.findings_not_shown_covered`). They stop
nothing. A finding whose test failed and passes after a repair is "repaired" and is not in that list.

## Limits

- At most two reads of each kind a run, one per stage visit, and only when what is read has changed.
- At most five findings of one read are tested; the rest are listed.
- With no stage-2 visit left for a repair, new findings are listed untested. That is settled after the visit is charged: if it is given back (a
  fault of our flow or the machine), they are tested at the next stage-2 gate.
- The answer has a fixed form (in the read's prompt) and code checks it: for the design, exactly one known verdict for every statement; for the bench, a list of
  findings of a known kind. A reply that cannot be read is asked for once more. After that, or after a call that fails or takes too long (not asked again), the read
  is **not judged**: "the reader did not answer", with the reason. A run limit reached is "not judged" too. The run goes on, and no page shows such a read as
  having found nothing.
- A finding on the design is matched to an earlier one by the customer's statement and the file (its name), never by the reader's numbering, order, wording or line. One
  that has a test gets no second test and is not counted twice, so a second fault on the same statement and file is not tested: it is marked "raised again".
- A finding on the bench is also matched by kind and by the check it points at: the test function and the line of code there, so lines that moved do not matter.
  Another test or another line of code is a new finding. The same check raised again after it was sent is sent once more, marked as a repeat, and after that stays
  open for you. When the reader points at a neighbouring line for the same check, it is sent as a new finding.

## What it records

`<run>/judge/` (outside the design, where no role can read): the folders, the raw replies, `reads.jsonl` (model, seconds, turns, tokens, cost estimate), `state.json` and
`findings.html`. The review pages show what is open from the design read, every read that was not judged, and where the full page is; the run summary has a `judge` entry.
No count of statements "followed" is shown anywhere: a read that found nothing has checked nothing.

The read is the `judge` purpose of the model table (default `claude-sonnet-5-6`, high effort, on the Claude Code subscription), so its model can be changed alone:

```yaml
purposes:
  judge: {model: claude-sonnet-5-5}
```

Its turns, tokens and time count in the run's limits, as does the Verifier's turn for a test.

A finding against one of your statements that no test judged (refused, broken, not expressible as a test, or never written because the Verifier
was given no turn or ran out) counts as open: `summary.json` gives `findings_untested` beside `findings_open`, and the statement's line in
`REQUIREMENTS_REPORT.md` and the handover's known gaps say that an independent reader doubted it and that it was not tested. A finding whose test still
fails is marked in the same two places as far as they are not already. Neither fails a gate.

## What it does not do

- It is not evidence. A reader can read a line wrongly and be sure of it.
- A wrong test written for a wrong finding can still cost a right design one repair visit before it is set aside.
- The design is read as it passed stage 2. A change made by a later stage (timing closure, for example) is checked by the tests again, not read again.
- `build.yaml` (generics) is not part of the design read.
- The Navigator does not offer the switch yet: its prompts are not pinned and no live run has been made.
- The comments are blanked by pattern: `//` inside an RTL string is blanked too.
