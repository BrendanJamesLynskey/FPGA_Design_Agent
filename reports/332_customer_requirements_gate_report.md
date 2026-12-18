# Brief 332 report: every customer requirement reaches the spec and a test, or the run says so

Plain headline: **the agent now keeps a numbered list of what the customer said, and a run cannot pass the design stage or the final stage while a customer requirement is neither in the spec nor declined with a reason, has no test or proof, or has a test that did not pass.** Replayed offline on brief 327's five runs, the link check alone would have stopped three of the five runs, on 4 statements; the other 36 statements 327 saw lost or changed after the spec are for the test and pass checks, which cannot be replayed from the kept records. No agent run, no Vivado, no board.

Executor: Sonnet 5.5, 2026-12-18 (stamps from `date`). Branch `b332-reqgate` from main `ea09043bf`; knowledge branch `b332-kb`. Usage 67 % at start (weekly, all models), 68 % before the one model call, stop rules 79 % (executors) and 77 % (item 4), raised by the planner during the run.

## Done

- **Customer ledger** (`flow/customer_ledger.py`). The harness writes `build/trace/customer_ledger.json` at run start from the request; the stage-2 gate appends the interview answers the customer gave. Ids `CUST-nn`, source (`request` or `answer <question id>`), kind `requirement`, `context` or `question`. Request ids never move. 327's `split_atoms` is the only splitter. Kinds come from fixed rules, not a model.
- **Link to the spec.** A spec requirement may carry `from: [CUST-nn]`; `declined_customer_requirements: [{id, reason}]` clears an entry; a `from` naming an unknown id is a problem. The Clarifier may read the ledger (`agent/graph/roles.py`).
- **Stage-exit gate `customer_reqs`** at stage 2 and stage 9 (`agent/graph/stages.py`, `agent/graph/run.py`). Fails on an unlinked requirement-kind entry (routed to the spec, stage 0), a spec requirement with no test, proof or analysis (hardware-only requirements are listed for the owner, not failed), and a linked method that did not pass (a method whose evidence a later stage makes is not a failure before it). Each line names the ids. No new budget: the existing visit limits bound the loop. It passes with `applies: false` when there is no ledger.
- **Tests first:** `flow/tests/test_332_customer_gate.py`, committed failing at `a1c780ae7`; code in `b581622f0`. 18 tests.
- **Judged column** (item 4). Run once, Sonnet, over 327's 52 non-carried statements: see below.
- **Prompt change** through knowledge PR #133 (head `8210e93debd5e43bfe4e7b5caa3a591f058c9017`): the Clarifier prompt asks for `from`, declined requirements, names exactly as written, register map and reset and module and file names first, and never re-wording `resolved_questions`. Pin moved to that commit, `b332_request_golden.json` added (only `prompts`, the two formatted-prompt hashes and `roles_rules` differ from the b330 golden), b99 hash fixture updated, `test_99` run before every push.
- **Replay** (item 6): `results/332_requirements_gate/replay.py`, output `replay.json`.

## Replay on 327's five runs

327's runs predate the `from` field, so run literally the link check stops every run on every requirement entry (167 of them): true, and uninformative. The informative replay treats a ledger entry as linked when 327's matcher found it at the spec stage, and unlinked when it found it lost there (a proxy; the matcher is coarse).

| Run | Ledger entries | Requirement entries | Link check would stop on | Lost or changed after the spec (test and pass checks) |
|---|---|---|---|---|
| p1 clkmeter | 45 | 36 | CUST-44 | 5 |
| p2 bram_rom | 47 | 35 | none | 11 |
| p3 crc_engine | 36 | 28 | none | 8 |
| p4 fir_dsp | 34 | 28 | CUST-34 | 7 |
| p5 async_fifo | 48 | 40 | CUST-44, CUST-46 | 5 |

The four ids are all answers: a documented asynchronous crossing (p1), "SAMPLES_DONE counts only the samples processed, and nothing is dropped" (p4), an over-read bound the oracle said it could not confirm (p5, commentary, arguably context) and a reset model (p5). The 36 statements that reached the spec but were lost or changed in the build are what the test and pass checks must catch; their results are not in the kept records, so this brief cannot show that they would. That is the gap a live run measures.

## Judged column (item 4)

One Sonnet call per run (the CLI's own model reading of 327's evidence lines; a separate column, no count uses it). Of the 25 statements 327's matcher called lost and the 27 it called changed:

| 327 matcher said | judged lost | judged changed | judged carried (a matcher miss) |
|---|---|---|---|
| lost (25) | 4 | 5 | 16 |
| changed (27) | 4 | 12 | 11 |
| Total (52) | 8 | 17 | 27 |

So about half of 327's non-carried statements (27 of 52) were matcher misses; 8 are true losses and 17 true changes. 13 of the 52 are context or question sentences by this brief's rules (8 lost, 5 changed), which the new ledger no longer counts as lost. Cost from the CLI's own report: $1.40 for the first call (it loads a 343,000-token cached context) and $0.27 for the other four, $1.74 in total plan-equivalent, model `claude-sonnet-5-5` (`judged_calls.json`). Verdicts and one-sentence reasons: `results/332_requirements_gate/judged.json`; the column is merged into each run's `trace.json` and the totals are in `counts.json` (`totals.judged`). 327's own counts did not change (asserted).

## How it was verified

- `pytest flow/tests/test_332_customer_gate.py` : 18 passed (ledger ids, kinds, extension, link problems, the gate's three failures, deferred methods, no-ledger, stage membership, routing).
- With the 88-venv, `FDA_PROMPTS_DIR` at the knowledge branch: `agent/tests/test_08f_golden_requests.py`, `test_99_prompts.py` (pinned, no unpinned switch), `test_episode.py` all pass. `test_episode` first failed because the scripted Clarifier links nothing and the replaced one-line request made a requirement entry; its stub request is now marked context in the test.
- Wider suite and CI: see the hand-back line.

## What is illustrative

The replay's proxy for "linked" (327's spec-stage match); the judged verdicts (a model's reading); the kind rules (fixed patterns).

## Known gaps

- No live run: whether the Clarifier fills `from` as asked, and how many visits the gate costs, are unmeasured. The first live run is the test.
- Answers reach the ledger only at the stage-2 gate; a requirement stated only in an answer is first named to the Clarifier when the gate sends the run back to stage 0. Answers given later (spec return) are added on the next gate.
- The gate links text to text and to the matrix; it does not judge paraphrase (327's judged column does, offline).
- `classify_statement` is rules, so a context statement worded like a requirement is gated (decline it with a reason) and a requirement worded like context escapes.
- A stage-9 failure with a spec-routed line sends the whole stage-9 failure group to the spec (stage 9 groups its lines).
- The `from` field is documented in `docs/traceability.md` only; the interface profile text and the requirements report (`REQUIREMENTS_REPORT.md`) do not print it yet.
- Checked once, by the executor; no second review (house rule).

## Gotchas

- Any test that runs a real episode with a scripted Clarifier needs a ledger it can satisfy; `agent/tests/test_episode.py` shows how.
- The golden moves with the pin: a prompt change and the read list change both land in `b332_request_golden.json`.
- The CLI's headless call carries its own large cached context, so even a four-statement judge call costs cents.

## Course impact

None (nothing measured on a board or in a tool; no lesson changes).

## Follow-ups for the planner

- Run the first live pilots with the gate on and count the visits it adds and the ids it names; pre-register before.
- Decide whether answers should reach the Clarifier before the first gate (the ledger extension would move to the end of the interview; I put it at the gate because writing it inside the stage-0 branch coincided with the scripted episode re-asking, which turned out to be the new gate firing on that episode's replaced request, so the move is now possible).
- `declined_customer_requirements` is the new way to refuse a customer statement; consider showing it in the owner's requirements report.

## How to explain this in an interview

The gates checked the design against the spec the agent wrote; we found by measurement that a sixth of what the customer said never reached the build, so the agent now numbers the customer's statements and refuses to finish while any is neither in the spec, nor declined with a reason, nor tested. The honest limit: it checks that each statement is linked and tested and passing, not that the test means what the customer meant.
