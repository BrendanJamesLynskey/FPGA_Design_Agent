# The kind of failure of a run (brief 394)

Every run record (`summary.json`) carries a `failure` block, set by code (`flow/failure_kind.py`) from the run's own evidence. No model is used
and nothing is guessed: what no rule can read is `unknown`. `FDA_FAILURE_KIND=off` leaves the block out.

```json
{"schema": "fpga-design-agent/failure-kind/v1", "kind": "our_flow", "rule": "flow_xdc_no_path", "also": ["design"],
 "evidence": ["flow_xdc_no_path: stage 3 visit 4: post_synth:post_synth_exceptions_clean EXC-IGNORED known_post.xdc:6"],
 "flow_faults": ["flow_xdc_no_path: stage 3 visit 4: post_synth:post_synth_exceptions_clean EXC-IGNORED known_post.xdc:6"]}
```

| Field | Meaning |
|---|---|
| `kind` | One of the kinds below, or `null`: the run did not fail, or has not ended (a run paused for approval with every gate passing) |
| `rule` | The rule that set it (`null` with `kind`) |
| `also` | Other kinds seen on the deciding visits; `unknown` when some line there could not be read |
| `evidence` | Up to 6 entries: rule, stage, visit and identifiers. Never the gate's wording, which can quote private prompt text |
| `flow_faults` | Faults of the flow seen on **any** visit, also in a run that passed: report them apart from the pass rate |
| `unnamed_false_gates` | Of a run that failed: gates that are false in its last gates record (`build/base/gates.json`) and that no line of the deciding (last failed) visit names |

**`our_flow` does not say the run would have passed without the flow's fault.** The same run can carry a fault of the design's own, in `also`
or only in `unnamed_false_gates`: `p3_crc_engine` round 2 stopped on the flow's false path, and its gates record also has the CDC gate false. A gate
can also be false there only because a step did not ask for it (`bitstream_present` after a build that stops before the bitstream).

| Kind | Set when |
|---|---|
| `our_flow` | A failed visit of the stage the run stopped on has a line the flow itself is at fault for: a command of the flow's `known_post.xdc` rejected by the tool, or its false path on ports with no timing path. It outranks the line rules below, because that fault used up visits |
| `tool_infrastructure` | **No usable output**: harness fault, the Claude Code arm blocked, a tool crash, an unreadable gates record, no traceability record |
| `safe_stop` | The run stopped to wait for a person: permission, plan only, requirements open or in conflict, board not ready |
| `missing_evidence` | **The tool ran and its output does not support the conclusion**: a requirement with no result (`pending`), a cross-check cut by its time limit |
| `design` | A tool judged the design and failed it: timing, DRC, CDC, resets, resources, report gates |
| `agent_bench` | The golden model breaks its contract, or the bench lacks a required test while nothing fails |
| `instructions` | Only in `also`, on a stop where a fix conflicts with a stated requirement. The code cannot tell a defective prompt or skill from a role that did not follow it |
| `unknown` | Everything else, for example a failing simulation (the design, the model or the bench may be wrong), and a visit with mixed kinds |

**The precedence of `our_flow` holds for a run (`of_run`), not for one visit (`of_visit`).** `of_visit` is given no stop and no stage, so a visit
that holds both a fault of the flow and a fault of the design is `unknown`, rule `mixed`, with both kinds in `also`. The flow's fault is still in
`flow_faults`: a caller that decides what a visit costs should read that first. A visit whose lines are all the flow's is `our_flow`.

**The second read (`--judge on`, [judge.md](judge.md)) comes out as `unknown`.** It adds no stop and no failing line of its own: a test of one of its
findings fails the simulation gate in the ordinary words, so the sorter cannot tell a fault of the design from a wrong test of the judge's, or either
from any other failed simulation. A budget stop that the judge's calls helped to reach is `unknown` too. A finding left open in a run that passed
gives no failure kind: read the summary's `judge` entry for it.

A line that only restates another (a customer requirement that "did not pass (fail)", the list of failing tests) never decides the kind.

## Interface

```python
from flow import failure_kind as FK
FK.of_visit(fails, reasons=())        # one failed visit: the same block, for a caller that decides what the visit costs
FK.of_run(summary, history=rows)      # a run: what summary() attaches
FK.KINDS                              # the eight kinds
```

A typed reason `{"kind": <one of KINDS>, "message": str, "place": str, "details": dict}`, set where a stop happens (a list `reasons` on the history row
of a visit, or `stop_detail["reason"]`), is read before any wording; a reason with no valid kind is `unknown`. Only `kind` and `place` reach the
record. The stage-2 simulation sets them (brief 395); under `--judge on` two cases are named more closely (brief 396, below). A role that cannot be
started sets `stop_detail["reason"]` (brief 400, below). Every other gate is read from its lines.

## What a failed visit costs (brief 395)

The failure is sorted before the visit is charged (`agent/graph/visit_cost.py`). A visit is found by its place in the run's history, never by
(stage, visit number): numbers repeat.

| The visit's kind | What happens | Switch (on by default) |
|---|---|---|
| `our_flow` or `tool_infrastructure`, nothing else seen | Not charged. At most two such visits in a row on one stage, counted across a route back; the third stops the run with a harness fault | `FDA_VISIT_COST` |
| `missing_evidence`, nothing else seen | Charged. One visit may supply it; the same gap on the stage's next visit stops the run safely (`safe_stop`) | `FDA_MISSING_EVIDENCE_STOP` |
| A gate that says only `did not run`, with no step that failed before it | Evaluated once more, uncharged; then charged as `unknown` | `FDA_RERUN_NOT_RUN` |
| Anything else, mixed or unknown | Charged, as before | |

The history row records `cost` (`kind`, `charged`).

Beside a failed simulation, a failing line is left out of the sort only when code can show that it follows from that simulation and cites nothing
else: the simulation gate's own line, a `failing_tests` list naming only tests the simulation recorded as failed, and the check that only points to
that list. Requirement lines and every other gate line stay, so the visit is mixed and charged. Nothing is shown to follow from a crashed simulator.

Typed reasons of the simulation (`FDA_SIM_REASONS`): a bench that passes a parameter the top does not have (and that neither `spec.md` nor
`architecture.yaml` names) is `agent_bench` and goes to the bench's writer, not to the firmware role; a simulation cut at its time limit with no
test failed is `missing_evidence` for the bench's writer; a cut after failures tells the bench's writer the limit and the failed tests as well
as whoever owns the failure; a simulator crash with no test named is `tool_infrastructure`.

**A simulator crash alone is not left uncharged in practice.** A real pytest log names the wrapper test as the first failure, so a real crash is
not recognised: it is `unknown` and charged. The rule acts only on a record that names no test. A crash named by the line rules (for example a
build tool's abnormal termination) is not affected.

A stop on the visit limit no longer names a gate that has passed since (`FDA_STOP_OPEN_ONLY`).

**Under `--judge on` (brief 396, `agent/graph/judge_settle.py`).** A judge test still failing after its repair is `missing_evidence` (the run does
not say whether the test or the design is wrong), and a failing check the bench read found no customer statement for is `agent_bench`, on that
read's word. Either replaces only the simulation's own reason: every other failing line keeps its kind. A judge test is never a flow fault and never
ends a run through the missing-evidence stop: with `set_aside` on it leaves the gate, with it off the visit is charged.

A simulation cut at its limit stops no run when a judge test was part of it and the record does not name a test that is not the judge's: the cut
may be the judge's test hanging. A finding with no stage-2 visit left is marked so only after that visit is charged; if the visit is given back,
the finding is tested at the next stage-2 gate.

A stage-0 visit is freed by one rule only. One that waits on answers (brief 396) is not refunded again, and it neither counts towards nor breaks
the two uncharged visits in a row.

## A role that cannot be started (brief 400)

An exception raised in a role call before the model call is launched (building the request, or starting the CLI) ends the run with a
`summary.json`: `stop` begins `harness fault:` (so the exit status is that of a harness fault), `stop_detail.cause` is `role_start`, and the kind is
`our_flow` (`agent/graph/role_start.py`). Only the exception's type is recorded, with the system's wording for an `OSError`; the traceback goes to
standard error. If the full summary cannot be built, a short one is written and names that in `summary_incomplete`. No documents are generated.

**Not covered:** an exception raised after the call was launched, or outside a role call (a gate, a tool, run set-up), still ends the process
without a summary. Stops made on purpose (the Claude Code arm blocked, a budget, a pause) are as before.

**Long requests.** A user message over 100,000 bytes goes to the CLI on standard input. The system prompt stays a command-line argument, which the
kernel limits to under 131,072 bytes. The dry-check failures of the stage 9 hardware-tests call are cut at 20,000 characters there: the first
ones whole, then the number left out and the run folder's `hwtests_fails_visit<N>.txt`, which holds them all. A role cannot read the run folder.

## Kept runs, labelled afterwards

[results/394_failure_kinds/](../results/394_failure_kinds/) holds the two rounds of the success-rate set labelled by
[relabel.py](../results/394_failure_kinds/relabel.py): [round 1](../results/394_failure_kinds/round1.md),
[round 2](../results/394_failure_kinds/round2.md). The records themselves are not changed. The script reads every failed visit from a copy of
each run's checkpoint and re-checks each refusal of the stage-0 spec gate with today's code (rule `recheck_refuted`: today's check no longer
makes it, so it is counted as the flow's). That is hindsight: a live run labels such a refusal `unknown`. A check relaxed on purpose would be
read the same way. A benchmark run that passed its own gates and failed hidden tests is `unknown` (rule `hidden_tests_failed`), which only the
re-label can set. Round 1 is labelled from its records as published, not as scored again.

## Limits

- A gate that said only `did not run` is evaluated twice. Under `--judge on` the second evaluation can make one extra model read (a design read,
  and one of its rounds).
- The judge's closer name for a failing simulation also takes the place of a time-limit, bench-build or crash reason when the judge test's name
  appears in the simulation's text. The visit is charged either way.
- The judge's steps do not skip a bench that did not build (`bench_build`): its tests are run, and moved out and back. Time is lost, nothing else.
- A run that dies before writing `summary.json` has no block.
- A run stopped on the turn budget takes its kind from its last failed visit.
- `did not run` is `unknown`: the line does not say whether a tool failed or the step was never started for a reason of the design's.
- Which role repairs a failure is still chosen from the wording of the gate lines (`agent/graph/stages.py`); typed reasons decide only the kind
  and the charge.
- Under `--judge on`, on a last stage-2 visit that is later given back, a failing judge test that had no repair can be set aside although a repair
  visit remains. It ends as an open finding, never as a pass.
- With a judge test in the run, repeated cuts that name no test do not stop the run early: it goes on to the visit limit.
