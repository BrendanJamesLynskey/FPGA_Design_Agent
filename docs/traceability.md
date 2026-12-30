# Traceability: requirements to tests to coverage

Traceability answers one question for every requirement in a design: which test or proof shows it is met, did that
evidence pass, and what did it cover? `flow/traceability.py` builds that table (the *matrix*) from `spec.yaml`, tags in
the tests, and the run records, and runs a set of gates that name any requirement, test or coverage hole left without
evidence.

The output is DO-254-style evidence. DO-254 (in Europe ED-80) is the design-assurance guidance for airborne electronic
hardware; much of its verification evidence is exactly this kind of table. What this flow produces is a record of what
was verified and how. It is **not** a claim of compliance with DO-254 or any other standard: only an assessor can
decide that, for a whole programme.

## Terms

| Term | Meaning here |
|---|---|
| requirement | one checkable statement in `spec.yaml` `requirements: [{id, text, proof}]`, with the methods that prove it |
| proof method | `simulation` (a cocotb test against the reference model), `formal` (a SymbiYosys job), `analysis` (a flow gate on the Vivado reports), `hardware` (a step of the board bring-up) |
| blind golden model, V0-V3, mutation testing | see [verification.md](verification.md) |
| tag | a comment or decorator in the source naming the requirement ids a test or property verifies |
| artefact | anything that can carry a tag: a cocotb test, an assertion or cover property (SVA), a formal job |
| coverage hole | a line, branch or signal bit (toggle) never exercised, a functional-coverage bin never hit, or a cover property never reached |
| justification | a written reason, with an owner and a date, that a hole is acceptable |
| baseline | an earlier `trace.json` that a new one is compared with |

## The matrix

```
python3 flow/traceability.py designs/t1_dimmer_counter --runs build/verif/verilator --also build/verif/icarus \
    --formal build/verif/formal --gates designs/t1_dimmer_counter/build/base/gates.json \
    --hw results/f0b_2026_1/t1_dimmer_counter_bringup.json --json build/trace/t1.json --md build/trace/t1.md
```

It writes `trace.json` (schema `fpga-design-agent/trace/v1`) and a Markdown table. The agent writes both to
`build/trace/` at stage 2 and at every later review, and the review index (`build/review/review_index.html`) shows the
matrix with its gates. In the agent the matrix itself is **recorded, not a stage-exit gate**: a run can finish with failing
traceability gates, and the index shows them. Since brief 332 one gate built on it does stop a run, the customer requirements gate
(see [Customer requirements](#customer-requirements-brief-332)).

| Column | Where it comes from |
|---|---|
| requirement | `spec.yaml` |
| design elements | `// req: REQ-01` in an RTL module's header or body; modules a tagged checker is bound into (`bind <module> <checker>`) |
| method | the requirement's `proof` list |
| verification | tests, formal jobs and testplan `proof:` entries that cite the requirement, and how each is linked (tag, testplan proof, re-plan) |
| result | every seed's `results.xml` (with `--also` simulators as a cross-check), SymbiYosys `status` files, `gates.json`, the bring-up JSON |
| supporting | assertions and cover properties that cite it; an assertion alone never proves `simulation`, which needs a test that drives the design |
| coverage | line, branch and toggle points of the design RTL, planned functional bins, cover properties; every hole with its justification |

A method passes when at least one cited verification passes and none fails: one failing requirements-based test fails
the method and the requirement, whatever the others did.

## Tags

The link from a test to a requirement lives in the test's own source, so it is checked every run and cannot drift
from a separate list.

| Artefact | Tag |
|---|---|
| cocotb test | `@req("REQ-01", "REQ-02")` from `flow/req.py`, **above** `@cocotb.test()`, or a `# req: REQ-01, REQ-02` comment directly above |
| SVA: `` `V_SAME/V_NEXT/V_RST/V_COVER`` macros and raw `assert/cover/assume property` | `// req: REQ-01` on its first line or the comment lines directly above it |
| SymbiYosys job | a `# req: REQ-01` line in the `.sby` file |
| RTL module | `// req: REQ-01` in its header comment (design-element column) |

A comment line holding only ids (`// REQ-01`) also counts; prose that mentions an id does not. A test or property
that verifies no requirement is marked `robustness: <reason>` (behaviour outside the spec: bad inputs, stress) or
`structural: <reason>` (it exists to reach code or export coverage). `python3 flow/trace_tag.py <design> [--write]`
migrates an existing design: it inserts `# req: ... (from testplan)` tags from what the testplan already says and
lists anything it cannot map.

## Gates

Each gate fails with the ids it is missing.

| Gate | Passes when |
|---|---|
| `requirements_verified` | every requirement has a passing, and no failing, verification of each stated method (a method listed in `--defer` may be pending: its evidence comes from a later stage) |
| `artefacts_cite_requirements` | the bench has tests, every bench module could be read, and every test, assertion, cover and formal job cites a known requirement or is marked robustness/structural with a reason |
| `coverage_holes_justified` | every hole is closed or matches a justification in the testplan waivers or `verif/justifications.yaml` (`item` is a glob in which square brackets match literally, or `re:<regex>`) |
| `waivers_complete` | every waiver, justification, lint waiver and inline `std-waive` comment has an owner, a reason and a date |
| `changed_requirements_reverified` | with `--baseline`: no requirement whose text changed while its evidence did not, unless re-confirmed (`reconfirmed:` in `verif/justifications.yaml`, with owner, reason and date) |

## What a passed test is called

A requirement passes the gates when a passing test carries its number in a tag. That does not say that the test looks at the requirement, so the pages for people
(`REQUIREMENTS_REPORT.md`, the generated README, `handover.yaml`, page 2 of the [customer pages](customer_pages.md)) use these words for a simulation that passed
(`flow/requirement_words.py`, brief 467):

| Word | Means |
|---|---|
| shown | the requirement was broken on purpose and a test that names it failed. Only a run with `--customer-pages on` can say this; the option is off by default because it takes from most of an hour to several hours a design, and [not every design can have it](customer_pages.md#what-it-does-not-do). The line and the requirement are matched by the customer's statement both are linked to, never by likeness of words (brief 485). Where several requirements rest on that statement, the output that was broken must belong to one alone; else none of them is shown, and the reason says so |
| test passed, not shown to fail | there is a tag and a pass, and no record that the test fails when just this is broken; the reason stands beside it |
| partly checked | the bench was changed after it had run, and now checks this requirement less, or that cannot be told; both passages are quoted |
| not checked | the bench itself says that it cannot test this requirement |

A requirement with several tests or methods reads as its weakest simulation evidence. Formal proofs, analyses and board results keep their own words.

**Where a requirement came from** is the customer's statement it is linked to (`from`). "A default (nobody answered)" is said only where there is no link, or where the linked
answers say no more than that the point is open. A figure that stands in a default and nowhere in the customer's words is named beside the link, and counts as unconfirmed.

**In the files that programs read nothing has moved.** `result: pass` in `build/requirements/report.json`, `trace.json`, the stage gates, `VERIFIED.md` and the project
site still means a passing test with the tag. The new fields are `word` and `word_why` for each requirement and method, and `words` (the counts).

**A bench that is changed after it has run** (`agent/graph/bench_change.py`, switch `bench_change`, on by default). A failure can also be mended by checking less. The
harness keeps each bench that the gate has simulated, outside the design. When a later visit changes the tests of a requirement, code lists what changed (tests and
tags gone, loops, counts, tolerances, waits) and one model call reads both versions beside the requirement's text: as strong, narrower with a quote from each, or
cannot tell. A quote that is not in the file voids the answer. The Verifier is told once which checks it narrowed and may put them back; the run goes on either way. A requirement
is held against the last version that was not narrower, so two small steps down count as one. The reader is on by default
(`--switch-off bench_change` takes it out) and its prompt is in the pinned knowledge commit since brief 473: a bench that changes after it has run costs one reading call,
and one message to the Verifier if a check got narrower. Runs from before that pin asked neither, so the two are not comparable where a bench changed after it had run.
When the prompt cannot be read, or a call fails, the report says "not checked for narrowing". The reader can be wrong in both directions: "partly checked" is a reason to look, not a verdict.

## Requirement quality (the clarify stage)

The clarify gate checks each requirement of the agent's `spec.yaml` with `requirement_quality_errors`
(`agent/graph/spec_schema.py`). It sits beside `validate`, not inside it, because `validate` also checks the
benchmark's frozen hidden specs. A requirement is rejected when it:

- joins two statements: a semicolon, a second sentence (a trailing "See ..." reference is allowed), "as well as",
  "and also", or "and"/"but" followed by a clause with its own verb (the last item of a list, "R, G, and B are driven",
  is allowed);
- uses a word in the `VAGUE` list of `spec_schema.py` (for example should, fast, robust, appropriate, support,
  approximately; "may not" is allowed);
- has fewer than three words.

It is a word-and-punctuation check: it catches the common forms, not every bad requirement. Ids are never reused:
when T1's REQ-01, REQ-02 and REQ-08 were split, the new halves took REQ-09, REQ-10 and REQ-11.

## Customer requirements (brief 332)

The gates above check a design against the `spec.yaml` the agent wrote. Brief 327 measured that a run can pass every gate and still drop a
sixth of what the customer asked for (25 of 182 statements lost, 27 changed, in five simulated-customer runs). The customer requirements gate
checks the spec against **what the customer said**. Code: `flow/customer_ledger.py`; the gate is `customer_reqs` in stages 2 and 9
(`agent/graph/stages.py`).

**The ledger.** When a run starts, the harness writes `build/trace/customer_ledger.json` from the request (`spec.md`); since brief 339 it appends the
answers the customer gave in the interview as soon as the interview ends, at the stage-0 exit (earlier, it did so only at the stage-2 gate) (a question answered by the oracle or a person; a defaulted question is the agent's own
default and is not added). Each statement gets an id `CUST-nn`, its text, its source (`request` or `answer <question id>`) and a kind:

| Kind | Meaning | Counted as lost? |
|---|---|---|
| `requirement` | behaviour, a value or a name the design must show | yes, unless linked or declined |
| `convention` | a naming or language statement about the top module, a core, a file or the language ("The top module is named `x` in `rtl/x.sv`", "Files are SystemVerilog") | no: checked against the spec's naming fields, never given a test (brief 339) |
| `context` | a fact about the board or the situation ("There is no UART on this board"), or the oracle's own commentary ("the specification does not say") | no |
| `question` | a sentence ending in `?` | no |

The kind is decided by fixed rules (`classify_statement`), not by a model, so it can be wrong in both directions; a wrongly marked `context`
statement escapes the gate, and a wrongly marked `requirement` is cleared by declining it with a reason. Statements are split by the splitter of
brief 327 (`tools/requirement_trace/trace.py`, `split_atoms`). The request's ids never move: answers are appended after them, and a later change to
`spec.md` does not renumber the ledger. Since brief 339 an answer keeps its id when the ledger is refreshed, and a later answer takes the next free id.
With `--claims split` (brief 492, off by default) a sentence with several claims also has pieces (`CUST-07a`, `CUST-07b`, under `cuts`); a link to a piece accounts for its sentence.

**The link.** Each requirement in `spec.yaml` may carry `from: [CUST-nn, ...]`. Every `requirement`-kind entry must be named by one, or listed with a
reason in `declined_customer_requirements: [{id, reason}]`. The Clarifier reads the ledger (it is in its read list) and its prompt says so.

**The gate.** It fails when:

1. a `requirement`-kind entry is neither named by a spec requirement nor declined (or is declined without a reason, or a `from` names an id the
   ledger does not have). This line starts `customer requirement CUST-nn has no spec requirement`; it is routed back to the spec (stage 0);
2. a spec requirement has no test, proof or analysis (`customer requirement REQ-nn has no test, proof or analysis for <method>`). A requirement whose
   proof is only `hardware` is not failed: it is listed in `build/trace/customer_gate.json` (`hardware`) for the owner, as board bring-up evidence;
3. a method of a requirement that names a customer id did not pass (`customer requirement CUST-nn (REQ-nn): <method> did not pass`). A method whose evidence a later stage makes
   (the matrix's `defer` list: `analysis` before the flow gates exist, `hardware`) is not a failure before that stage.

Since brief 340 a method whose only missing evidence is a gate a later stage makes is also not a failure before stage 9. A testplan `analysis` entry names a flow gate
(`post_route:setup`); while the gate's stage has not run (`ran: false` in `build/base/gates.json`, value absent) the verification is `pending` with `awaiting: true`, the
method carries `awaiting`, and `trace_record(design, root, stage)` adds the token `awaiting` to the matrix's `defer` list when the stage is before 9. A gate that ran and is
false, a stage that ran without the named gate, and a method with no artefact at all still fail, and at stage 9 (or with no stage given) nothing awaiting is deferred.
The Tests role may cite `post_route:*` gates at stage 2. `customer_gate.json` carries the `stage` it was evaluated at and is rewritten when the review step re-records the
trace, so the saved gate, the trace and the requirements report show one moment.

Since brief 344 two more things fail the gate (found by brief 343's planted drops): 4. a requirement that names a customer id and that the matrix lists as stale
(`change.stale`: its text or its proof list changed since the baseline while its evidence did not) fails with `customer requirement CUST-nn (REQ-nn): the requirement changed
since the baseline but its tests and proofs did not; re-run the evidence for REQ-nn, or restore the text the customer agreed`; 5. at stage 9, with a ledger and no
traceability record (the recorder failed), the gate fails with `no traceability record at stage 9, so the test and pass checks did not run`; before stage 9 a missing record
is still only a note. Still not caught: a tag on a test that does not check the requirement, and a test whose assertions were removed (planted drops P03 and P08, the two
`xfail` tests in `flow/tests/test_343_customer_gate_plants.py`); that needs a per-requirement check that a test can fail.

Lines 2 and 3 are the stage's own repair; the visit limits of the stage machine bound the loop and the gate adds no budget. The gate does not apply
(it passes, `applies: false`) when there is no ledger, for example with a given specification and no interview (`--services` without `req`), or
with given tests. The record of each evaluation is `build/trace/customer_gate.json`.

**What it cannot do.** It links text to text and to the matrix: it does not judge whether a requirement is worded as the customer meant or whether a
test checks the right thing (the blind-model checks and the formal proofs do that). A requirement can be linked and tested yet be a paraphrase that
changed a value; 327's trace and its judged column look for that, offline.

### When the answers reach the ledger (brief 339)

The interview runs at the stage-0 gate, after the Clarifier's first visit (its questions come from that visit's `open_questions`, plus the harness's own). Brief
333's first three pilot runs (p1 clkmeter, p2 bram_rom, p4 fir_dsp) all had the answers in `spec.yaml`'s `resolved_questions` after visit 1, but the ledger gained
them only at the stage-2 gate; the Clarifier's visits 2 and 3 went on its own spec checks (compound requirements), and when stage 2 then named the unlinked answers
the stage had no visit left. Now:

- **At the end of the interview** (stage-0 exit) the answers join the ledger, and the exit adds the link problems to its own: a customer statement the spec does
  not account for fails stage 0 with its id, so the Clarifier's next visit is shown it. The stage-2 refresh stays and changes nothing when nothing new arrived.
  With the tests given (no `verif` service) the ledger and its checks do not apply, as before.
- **The Clarifier is shown what is owed**, not a cut-off gate message: every customer statement the spec does not account for, one line each with its id, its source
  (`request` or `answer qN`), its kind and its text, up to 9,000 characters (the message it also gets is cut at 3,000, and in 333's p2 run the customer lines sat
  behind the simulation failure text).
- **Conventions.** A `convention` entry is accounted for by a link or a decline like any other, or by the spec itself: every name it quotes appears in the spec,
  the statement about the top module names the spec's `top`, and a language statement matches the spec's `language` (absent: SystemVerilog). It needs no test. A
  behavioural answer (a fault at an address, a count, a register value) is never a convention: it needs a link. The rule is fixed patterns (`classify_statement`),
  so it can be wrong; a wrongly marked convention that the spec does not carry is reported as `customer convention CUST-nn ... is not in the spec`, which is
  routed to the spec like the other customer lines.
- **A reserved visit.** Stage 0 has five visits in all and its own loop four; the fifth is only for a cause another stage sends back (the same rule as stage 2's
  reserved visit, brief 329). If that visit also fails, the stop line names the gate and the ids: `gate customer_reqs: N customer statements still not in the
  spec after the reserved clarify visit (CUST-nn, ...)`.

**What the gate does not see.** It does not ask whether a linked test can fail when the design is wrong: a vacuous test with its tag kept passes. A command that
tries to answer that, `python3 -m flow.can_fail`, was measured in brief 346 and is not reliable enough to gate on
([results](../results/346_can_fail/README.md)).

## Configuration and change record

`flow/change_record.py` records what the evidence was made from: input file hashes, tool versions, the knowledge-bank
pin and the flow commit.

- **Source.** A build manifest (`manifest.json` in `build/base/`, `build/` or the design folder, written by the
  reproducible-build work) is read when present; only its `inputs`, `tools`, `kb_pin` and `flow` keys are used. Without
  one, the same four groups are computed and the record says `"source": "computed"`.
- **Fingerprints.** Each requirement carries a hash of its text and proof methods, and a hash of its evidence: the
  source of every artefact that cites it plus their results. Any edit to a citing test, a comment included, counts as
  changed evidence.
- **Baseline diff.** `--baseline <old trace.json>` lists added, removed, text-changed and evidence-changed
  requirements, and marks *stale* any requirement whose text changed while its evidence did not. In the agent the
  baseline is fixed (the last record with nothing stale), so a stale requirement stays stale on every later record
  until its evidence changes or a person re-confirms it.

## From the matrix to the customer's own lines

The matrix says which tests are linked to a requirement and that they pass. It does not say that they would fail if the requirement were not met. `--customer-pages on` tries that, line by
line of the customer's own words: [customer_pages.md](customer_pages.md).

## Using it on a new design

1. Write one checkable statement per requirement, each with its proof methods.
2. Tag every test, property and formal job with the ids it verifies (`flow/trace_tag.py --write` migrates an existing
   testplan's mapping).
3. Run `flow/traceability.py` and fix what each gate names: a missing test, an untagged check, an unjustified hole.

Worked example: the T1 matrix, [results/53_traceability/t1_dimmer_counter_trace.md](../results/53_traceability/t1_dimmer_counter_trace.md).
The HDL coding standard that goes with it is [hdl_coding_standard.md](hdl_coding_standard.md); the tool-assessment
notes are in [tool_assessment/](tool_assessment/README.md).
