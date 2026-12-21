# Brief 343 report: what the customer gate lets through (FF-c)

Plain headline: **the customer gate let nothing through that a judge could find in six runs it passed, but it misses four of ten drops planted on purpose (6 of 10 caught; the bar was 9 of 10).** The four misses are all of one kind: the gate checks that a customer statement is linked to a requirement, and that the requirement's tagged tests ran and passed. It never checks that the requirement says what the customer said, or that the tagged test checks it. A small stale-requirement check (replayed, not merged) would catch two of the four.

Goal link: "Verified against the customer's requirements" row (from "gate in place" to "gate measured") and the "good example" row (FF-c). Executor: Sonnet 5.5 sub-agent, 2026-12-21 (stamps from `date`). Branch `b343-custgate` from main `ddf9c4738`. Usage 3 % of the week at the start (stop 30 %); judging cost 0.06 USD at list price. No live agent runs, no Vivado, no heavy slot; the 333 folders were only read. Progress file `_handoff/fpga_agent/progress/343.log`. Results: [results/343_customer_gate_letthrough/](../results/343_customer_gate_letthrough/README.md).

## Done

1. **Judged let-through on gate-ok runs** (the property: a statement the customer made that is lost or changed between the interview and the built design while the gate says ok). Six runs: 333 attempt 3 p1 to p5 r1 (p6 r1 was still running; later runs not included) and attempt 2's p2 r1; all have the customer gate `ok` at the stage-9 pause. For the 40 statements the 327 matcher counts lost, Haiku 5.5 (pinned CLI 2.1.321, effort low, no tools, no settings, 3 independent samples) judged carried, changed or lost against `spec.yaml`, the traceability matrix, the RTL and the tests, each with a file and line.

   | Run | Stated | Matcher lost | Judged lost (majority of 3) | Judged changed (majority) | Judged lost (any sample) | Judged changed (any sample) |
   |---|---|---|---|---|---|---|
   | 333 attempt 3 p1 r1 | 51 | 12 | 0 | 0 | 0 | 0 |
   | 333 attempt 3 p2 r1 | 40 | 7 | 0 | 0 | 0 | 1 |
   | 333 attempt 3 p3 r1 | 38 | 5 | 0 | 0 | 0 | 0 |
   | 333 attempt 3 p4 r1 | 35 | 4 | 0 | 0 | 0 | 0 |
   | 333 attempt 3 p5 r1 | 45 | 3 | 0 | 0 | 0 | 0 |
   | 333 attempt 2 p2 r1 | 46 | 9 | 0 | 0 | 0 | 2 |
   | **Total** | 255 | 40 | **0** | 0 | **0** | 3 |

   Share of gate-ok runs with at least one judged-lost statement: **0 of 6** (majority and any sample). There are no judged-lost statements to list with evidence. The 40 matcher-lost statements are mostly commentary ("There is no UART on this board", "the proposed default is not supported") and wording the matcher cannot see through; the judge's reasons name the file and line that keep each one ([judged.json](../results/343_customer_gate_letthrough/judged.json), [runs/](../results/343_customer_gate_letthrough/runs/)).

   The three "changed" answers (1 of 3 samples each) are real and worth reading: the customer asked for a 200-pass clean March test (R16). The RTL supports 200 passes, but both p2 benches run the clean test with **4 passes** and say so in a comment ("200 passes = 4M cycles", `tests/bench_p2_bram_rom.py:259-261`; attempt 2 `tests/p2_bram_rom_bench.py:371`), while the spec requirements REQ-15 and REQ-15b state 200 and are linked to that test. The gate passes it. By majority this is "carried"; I record it as a **verification-scale deviation the gate cannot see**, and the board step is where 200 passes would be run.

2. **Planted drops: 6 of 10 caught.** Ten plants on copies of three passing designs (p3 crc engine, p2 bram, p5 async fifo), the list and the expected result for each committed in [PLANTS.yaml](../results/343_customer_gate_letthrough/PLANTS.yaml) at `c76e202b5` before any ran. For each: apply the plant, re-run the design's simulation (3 seeds), rebuild the stage-9 trace, run `gate_for_design(stage=9)`. The three unplanted copies pass first.

   | Plant | Design | Kind | Expected | Actual | The gate's line (shortened) |
   |---|---|---|---|---|---|
   | P01 | p3 | requirement REQ-02 deleted from the trace | caught | **caught** | CUST-11 has no spec requirement and is not declined |
   | P02 | p3 | RTL: BYTE_COUNT adds one too many | caught | **caught** | simulation did not pass (fail), on REQ-01, REQ-02, REQ-03 and others |
   | P03 | p3 | REQ-02 tag moved to a test that never reads the CRC | missed | **missed** | gate ok |
   | P04 | p3 | spec.yaml only: REQ-06 "0 to 3" became "0 to 7" | missed | **missed** | gate ok |
   | P05 | p2 | the only test of REQ-11c deleted | caught | **caught** | REQ-11c simulation and formal did not pass (the testplan still names the test, "not a test in the bench") |
   | P06 | p2 | REQ-15b proof [simulation, hardware] became [hardware] | missed | **missed** | gate ok (listed as hardware-only for the owner) |
   | P07 | p2 | `from: CUST-44` typo CUST-94 | caught | **caught** | names CUST-94 which is not in the ledger; CUST-44 now unlinked |
   | P08 | p5 | test_clear body replaced by `pass`, tags kept | missed | **missed** | gate ok |
   | P09 | p5 | RTL: DESIGN_ID default changed (0x20950001 to 0x20950101) | caught | **caught** | simulation did not pass (fail), on REQ-05, REQ-18, REQ-19 and others |
   | P10 | p5 | CUST-03 declined with reason "n/a" and REQ-03 deleted | caught | **caught** | CUST-03 is declined without a reason |

   **Bar: at least 9 of 10 caught. Result: 6 of 10. The bar is missed.** All ten results matched the prediction. (P09's wording was corrected before it ran: the ID is written in decimal in the RTL; PLANTS.yaml says so.) The trace's own gates, which the stage records but does not enforce, flagged P04 and P06 (`changed_requirements_reverified`: text or proof changed since the baseline, evidence not) and saw nothing in P03 and P08 (the evidence set changed, the text did not).

3. **Permanent tests** ([flow/tests/test_343_customer_gate_plants.py](../flow/tests/test_343_customer_gate_plants.py), fixtures in [results/.../fixtures/](../results/343_customer_gate_letthrough/fixtures/)): the six caught plants and the three unplanted designs are passing regression tests; the four missed plants are written as the wanted behaviour and were committed **failing first** (`4 failed, 10 passed`), then marked `xfail(strict=True)` in the next commit so CI stays green; a fix turns them to XPASS, which fails the suite until the marker is removed. A fifth test records that the trace marks P04 and P06 stale while the gate stays ok. No simulation runs in CI: the fixtures are the post-plant ledger, spec and trace.

4. **Fix proposal** (no gate changed in this PR).

   | Miss | Cause | Smallest change | Effect |
   |---|---|---|---|
   | P04, P06 (a requirement's text or proof list differs from the one the baseline had, evidence unchanged) | `gate()` never reads the trace's `change.stale` | at the stage-exit gates (2 and 9), fail a customer-linked requirement the trace lists as stale ([diff](../results/343_customer_gate_letthrough/proposal_stale_and_missing_trace.diff), 3 lines) | catches P04 and P06 on their fixtures (8 of 10 with it); the three unplanted designs still pass |
   | P03, P08 (tag on a test that does not check it; vacuous test) | a tag is a claim written by the same model that wrote the test; the gate cannot judge relevance | **not a customer-gate change.** Needs per-requirement evidence that a test can fail: the repo's mutation scoring (`flow/mutation_score.py`) applied to customer-linked simulation requirements, or the independent spec-only bench. Not tried here; a separate brief | none measured |
   | (found while running, not planted) | when `trace_record` fails, `gate()` returns ok with only a note ("no traceability record"): my first p2 and p5 baselines passed with `PlanError` in the trace | at stage 9 with a ledger and no trace, add a problem (3 lines, same diff) | none on the kept runs |

   Replay of both changes on a scratch branch (expect files written first): `python -m flow.gate_replay --expect expect_stale_gate.yaml`: **exit 0, 160 events, 0 verdict flips.** The first prediction (no change at all) was wrong in one place: one failed attempt-1 visit (`333a1_p4_fir_dsp_r1/2.2`, end-state files) gets one more customer-gate problem (40 to 41; 44 to 45 failures) and still fails on the same gate. I added that line to the expect file, marked as added after the replay, and the second run exits 0. I did not list which requirement is stale (the replay output cuts problem lists); the only code added is the stale check. Logs: [replay_baseline.log](../results/343_customer_gate_letthrough/replay_baseline.log), [replay_with_proposals.log](../results/343_customer_gate_letthrough/replay_with_proposals.log). The planner decides the fix brief.

## How it was verified

- Judge: `results/343_customer_gate_letthrough/judge.py` (18 calls, all returned JSON for every statement id; samples kept), `judged_table.py` (table). I read the three disagreements against the bench lines they cite: `tests/bench_p2_bram_rom.py:259-262` (4 passes, comment) and `tests/p2_bram_rom_bench.py:371-374`.
- Plants: `plants.py run`, results one JSON per plant; baselines `gate_lab.py evaluate` on the unplanted copies: sim rc 0, gate ok, trace gates all true.
- Tests: `pytest flow/tests/test_343_customer_gate_plants.py`: 10 passed, 4 xfailed.
- Replay: `python -m flow.gate_replay` (baseline: 0 changes) and with the proposals and the expect file (exit 0).
- Gate-code change count in the PR diff: 0 files under `flow/` except the new test; `leak_scan` and the name check are in the PR description.

## What is illustrative

- The ten plants and the three designs are a probe of the gate's logic, not a rate of how often real runs hit each kind. The count 6 of 10 depends on which plants I chose; the four misses are structural, the six catches are structural too (each is the gate's link and pass checks working).
- The simulated customer is the same as in 327: this measures the gate, not real customers.

## Known gaps

- The judge is Haiku 5.5 at low effort, noisy on borderline cases (one statement flips between samples in two runs), and saw only matcher-lost statements; matcher-changed statements (3 to 13 per run) were not judged, so a changed statement the gate lets through is not counted here.
- Six runs only; p6 r1 and later attempt-3 runs were not finished or not included.
- Coverage evidence is deferred in the plant runs as in the original runs (Icarus, no coverage data), and formal results are absent (the testplans re-plan formal to simulation). A coverage tier could see P08 in a run with coverage; not tried.
- The stale check relies on a baseline from an earlier trace record. A requirement written wrongly in the first record (a spec writer's paraphrase at stage 0) has no baseline to differ from. That case is 327's "changed" class (27 of 182 statements in 327), unjudged here.
- The gate's own `declined` check accepts any reason of 10 or more characters ("not applicable here"); I planted "n/a" (rejected), not a plausible false reason. Not tested.

## Gotchas

- `flow.verif_gates` resolves relative testplan paths against the code checkout, so a design copy must sit under `<checkout>/runs/<name>` with its yaml paths rewritten (`gate_lab.py prepare` does it); an absolute path fails in `build.yaml` ("Non-relative patterns are unsupported").
- `trace_record` failing does not fail the gate (above).
- Deleting a test (P05) is caught by the testplan's own proof list, not by the tag index; a design whose testplan did not name the test would still be caught as "missing" by the gate.

## Follow-ups for the planner

1. Decide a fix brief for the stale check and the missing-trace failure (small, replayed, expect files exist). Re-record `results/gate_replay/baseline.json` in that PR (one failed visit gains a problem).
2. A per-requirement "can this test fail" check (mutation scoring on linked simulation requirements) is the real answer to P03 and P08; scope it as its own brief and measure it on these fixtures first.
3. The 200-pass March run is verified at 4 passes in both p2 benches while spec requirements say 200 (see judged note): the board bring-up (brief 341's p2 r1) is where the 200-pass run happens; check that its checks do run 200.
4. Judge matcher-changed statements on gate-ok runs (32 in the five attempt-3 runs) if the planner wants the full let-through; about 0.1 USD.

## What the process taught us

- Writing the plants and the expected result first made the result a test of my understanding of the gate, not of luck: all ten matched, and the misses are exactly the logic gaps I read in the code. Reading the gate before planting was worth more than the planting.
- The judged part found nothing, and the planted part found four holes. A gate can be clean on the runs that exist and still leak: the real runs contain no wrong-but-linked requirement, the plants do. Plants measure the gate; judged real runs measure the agent. Both are needed and neither replaces the other.
- A small judge at low effort is cheap (0.06 USD for 18 calls) but noisy on borderline items: run three samples, report the majority and the any-sample count, and read the disagreements yourself.
- The replay caught my own wrong prediction ("no change") in a minute: that is its value, and the right response was to write the explained line into the expect file, not to hide the first result.
- Harness fidelity was the slow part (paths relative to the checkout, absolute globs unsupported): a design copy needs the agent's own layout.

## Know-how candidates (status `uncurated`, not merged)

1. Statement: "The customer gate checks linkage and test pass, not whether a requirement's text equals the customer's statement or whether a tagged test checks it; do not read gate-ok as 'the customer's numbers are verified'." Provenance: this report, plants P03, P04, P06, P08, `results/343_customer_gate_letthrough/results/`. Confidence: measured (4 of 4 such plants missed). Applies: stage 9, any design with an interview ledger. Retire when a fix catches them (the xfail tests flip).
2. Statement: "A bench may run a requirement's stated count at a reduced value (200 passes as 4) with a comment; the spec requirement still says 200 and the gate passes. State the reduced value in the requirement or the test plan and run the full count on the board." Provenance: both p2 benches, judged table. Confidence: measured (2 runs, same agent). Applies: stage 2 to 9, long-running tests. Retire when a gate compares test parameters with requirement numbers.

## Course impact

none (no new fact about FPGA design; this is about the agent's gate).

## Family matrix

Not applicable: no device-family behaviour measured.

## Ledger line (also in `reports/agent_improvement_ledger.md`)

Status NULL for the gate (no gate changed; tests added). Predicted effect: none on agent behaviour; the planted-drop tests and the proposal's expect files are the follow-up. Could the planned check detect it: yes, the plants and the replay did detect the holes; the judge could not (0 judged-lost), which fits: the holes are in what the gate does not look at, not in these six runs.

## How to explain this in an interview

The customer gate guarantees that every customer sentence is linked to a requirement and that the requirement's tests ran and passed; I measured what it does not guarantee by planting ten faults, and it caught the six that break a link or a test and missed the four that change a number or weaken a test while keeping the links. Then I wrote the smallest fix, checked it against every kept run before touching the gate, and left the decision to the planner.
