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
record. A third sets `stop_detail["reason"]`: a role that cannot be started (below). The other two places set one (brief 396, `--judge on`, `agent/graph/judge_settle.py`), only on a stage-2 visit where nothing but the simulation failed: a judge's
test still failing after its repair (`missing_evidence`: the run does not say whether the test or the design is wrong) and a failing check the bench
read found no customer statement for (`agent_bench`, on that read's word). Every other gate is read from its lines.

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

- A run that dies before writing `summary.json` has no block.
- A run stopped on the turn budget takes its kind from its last failed visit.
- `did not run` is `unknown`: the line does not say whether a tool failed or the step was never started for a reason of the design's.
