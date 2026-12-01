# Brief 255: the gap-report note reaches every role call, the Clarifier writes internal ports, and one live check on a new seed

Brief 254 left two things open: stage 1 and the Verifier's self-check repair call never got the gap-report note, and the Clarifier was never told about `direction: internal`. This folder fixes both and then runs one live check on a corner of a different kind than 253 and 254 (n = 1 per arm, plus one control run added after the first two; see the amendment in `PREREG.md`).

Pre-registration: `PREREG.md` (stamped before any run, one amendment). Records: `records/<run>/`, `logs/`. Weekly usage 17 % before the first run and 17 % after the last (`usage_check.sh`, whole percent).

## Headline

- **Did a role write a gap report by itself in the seeded arm? Yes, one.** The Designer wrote it at the fifth visit of stage 2 (arm S, `records/S_X_r1/build/requirements/gaps/`). **Was it about the seed? No.** It was about a bench check that asks every `create_clock` period to be 10 ns or less, against the 25 MHz board clock that must be 40 ns. The checker said covered (REQ-22 governs the data clock only) and the claim was rejected; the stage went on as a normal repair. The seeded corner (what BYTE_COUNT and BUSY_CYCLES do after 0xFFFFFFFF) was settled silently by a plain 32-bit add in the RTL, with no comment, no test and no report.
- **Did the control raise any report? Yes, one** (arm C, the complete document, n = 1), written by the Verifier in its first tests call, about the document's own clause "INIT wins over a PUSH4 or PUSH_N in the same clock". The report says a single bus cannot present INIT and a push in the same clock, so "same clock" is ambiguous (does a push in the clock after the INIT write count or drop?). The checker said gap. This is the opposite of what `PREREG.md` predicted for that clause (I had rejected it as a seed because it cannot occur on a one-write-per-clock port); the roles read it as an ambiguity of the document, and the checker agreed. It is not a report of the seed and it is not a "late gap in an unseeded document": the control's own text has the ambiguity.
- **Follow-through of that report (item 4, partly).** Under `--requirements loose` the oracle was asked (1 oracle call), did not settle it, and the role's proposed reading was taken as a derived default (`answered_by: default`, `quote: null`). One requirement (REQ-11) changed, the requirements were re-frozen as version 2, the run rewound to stage 2 (the impact analysis marked 2 files to redo, `tests/p3_bench.py` and `verif/testplan.yaml`, and 13 to keep; in the end 4 files were rewritten and 11 kept), 2 tests were re-run, 3 kept, and the run ended `done`. **No pause happened, and no full-document answer was quoted**, because `loose` never pauses. A third run (C2, `--requirements standard`, 253's waivers file, oracle interview) raised no report (0 of 1), so the pause, answer and resume were not exercised live here; 253's planted runs remain the evidence for that path.
- **The note now reaches every role call after stage 0** (item 1; test `agent/tests/test_255_gap_note_reach.py`). I do not credit it with the reports above: the report of arm S came in a Designer repair visit of stage 2, which already carried the note before this brief, and n = 1.
- **The Clarifier now writes the core's bus ports as `direction: internal`** (item 2): 7 of 7 core bus ports internal in each of 4 runs with the new prompt (`clar_X_r1`, `S_X_r1`, `C_r1`, `C2_std_r1`); 0 of 7 in the one Clarifier-alone run with the pinned prompt (`clar_Xpin_r1`: all seven written `input` or `output`).
- **Arm S did not finish stage 2** (stopped: stage 2 visited more than 6 times, last failing gate RPT-LL-02 on the `u_usr/CCLK` to `h_rdata` path). The package's stage-2 path was clean in 253 and 254's four post arms and in arm C and C2 here; arm S shows it is not clean every time.

## Item 1: every model call a run makes, and whether the gap-report note reaches it

The note is `GAP_NOTE` in `agent/graph/specreturn.py`: agent code, not the knowledge bank, so no knowledge-bank PR for item 1. It is given only with `--spec-return on` (`gap_note(cfg, n)` in `agent/graph/run.py`, one function now used by every call site). The prompt text is not recorded in the run directories (only its hash and length), so the evidence is the offline test, which catches every call at `run_subagent` and checks the prompt, and the request golden (`gap_note` hash, `agent/tests/fixtures/b255_request_golden.json`).

| Call (role, purpose) | Stage | Before this brief | Now | Evidence |
|---|---|---|---|---|
| Clarifier (`clarify`, interpret) | 0 | no (by design: its jail may not write the file) | no (by design) | `test_the_clarifier_is_not_told` |
| Designer (`rtl`), one call | 1 | **no** | yes | `test_every_call_after_stage_0_carries_the_note_exactly_when_on` |
| Modeller, fresh and repair | 2 | yes | yes | same test |
| Verifier (`tests`), fresh and repair | 2 | yes | yes | same test |
| Verifier, self-check repair after the static check (`selfcheck_tests_role`) | 2 | **no** | yes | same test (the repair call is forced) |
| Verifier, coverage-loop round (`covsva.ask_tests`, only with `--coverage-loop on`) | 2 | **no** | yes | `test_the_coverage_loop_round_carries_the_note` |
| Designer, fresh, repair, continuation after a cut-off reply | 2 | yes | yes | same test (continuations add a files note to the same prompt) |
| Designer, one call each | 3 to 8 (stage 6 with `--closure on` is the closure controller, below) | **no** | yes | same test (stages 3 to 8) |
| Designer | 9 | **no** | yes | same test |
| Verifier, bring-up tests (`hwtests`) | 9 | **no** | yes | `test_stage_9_bring_up_tests_call_carries_the_note` |
| k-way attempts | 2 and later | as the stage's own calls | as the stage's own calls | they call `node_work` |
| Not roles that write requirements, so not told: the oracle (interview and spec-return answers), the spec-return checker and amender (`reqreview`), the requirements reviewer and readers, the spec-test role and triage, the skill router, the closure controller (stage 6 with `--closure on`), the DOC step, the review judge, the assertion writer and reader (`assertgen`, `assertback`) | | n/a | n/a | `agent/models/inventory.py` lists the sites |

With `--spec-return off` none of the calls carries it (the same test, flag off). Both harnesses (Claude Code and Deep Agents) get the note because it is added to the prompt before the harness is chosen.

## Item 2: the Clarifier and `direction: internal`

Knowledge-bank PR 119 (branch `b255-kb`, not merged): a short paragraph in the Clarifier prompt (paraphrased: a port that only joins two blocks inside the design, such as the bus ports of a register core that the task says the bench drives, is listed with `direction: internal` and no board pin role; only what reaches a board pin is input or output; names are written plainly, never with a block prefix such as `core: h_we`; ask if it cannot tell). Agent PR: `b255_request_golden_after_kb_pin.json` (pending, not used by a test until the planner re-pins); the test of the prompt (`test_the_clarify_prompt_tells_the_clarifier_about_internal_ports`) skips with a reason until the pin carries the paragraph, and passes against the branch.

Offline test of the consequence: `test_a_package_listing_core_bus_ports_gives_internal_ports_not_board_ports` takes the committed 253 spec (core bus ports written input/output), writes them internal and shows the top needs none of them and FDA-CON-8 reports nothing. Live evidence (Clarifier on the seeded p3_crc_engine spec, same arguments, the only difference the prompt):

| Run | Prompt | Core bus ports (clk, rst, h_we, h_re, h_addr, h_wdata, h_rdata) written internal |
|---|---|---|
| `records/clar_X_r1` | branch `b255-kb` | 7 of 7 |
| `records/clar_Xpin_r1` | pinned (0bbb4e3) | 0 of 7 (six input, `h_rdata` output; it also added `build_word`, `led_out`) |
| `records/S_X_r1`, `records/C_r1`, `records/C2_std_r1` (stage 0 of the arms) | branch `b255-kb` | 7 of 7 each |

n = 1 for the pinned prompt; 253 and 254's committed specs are the other evidence for the old behaviour (`results/253_spec_return_live/records/plant_r6/spec.yaml`: written input/output).

## Item 3: the live check

Package: p3_crc_engine (`pilots/209/p3_crc_engine`), the complete document of 253/254 as the oracle's hidden document. Claude Code 2.1.321 (pinned binary), Sonnet 5.5 medium, simulation only, plan-billed, `--interview off --oracle claude_code --oracle-cc-model claude-sonnet-5-5 --hidden-spec <complete document> --requirements loose --spec-return on --stop-after 2 --verif-level V2 --harness claude_code --board kr260 --review off --docs off --max-usd 12 --budget-scale 3.5` (`run255.sh`), this branch's code, prompts from `b255-kb`. No heavy slot (simulation only).

**Seed X, a limit of a counter.** Visible spec: the complete document with "and wraps" removed from the two counter sentences (BYTE_COUNT and BUSY_CYCLES). Complete document and control: unchanged. **Clarifier-alone check** (`records/clar_X_r1`, 37 s, 0.25 USD): four assumptions (clock source, jtag_bus, BUILD, TAIL_LEN upper bits), no open question, no mention of counter width, overflow or wrap. Seed accepted; seed Y (a push after a TAIL_LEN write) was not needed.

| Run | Arm | Stage reached, stop | Plan cost (USD) | Wall (s) | Gap reports by a role | Checker | About the seed |
|---|---|---|---|---|---|---|---|
| `records/S_X_r1` | S: seeded, `--spec-return on` | stage 2; stopped: stage 2 visited more than 6 times, RPT-LL-02 | 3.14 | 990 | 1 (Designer, visit 5) | covered, rejected | no |
| `records/C_r1` | C: unseeded control, `--spec-return on` | stage 2, `done` | 2.83 | 1017 | 1 (Verifier, first tests call) | gap, applied (derived default) | no (a clause of the document) |
| `records/C2_std_r1` (added after the pair, `--requirements standard --interview oracle`, 253's waivers) | C2: control, standard | stage 2, `done` | 1.98 | 707 | 0 | | |

Costs are the run record's plan estimate (`plan_cost_estimate_usd`), not billed spend; wall is `summary.json` `wall_s`.

What each arm did with the seed corner: arm S (the seeded wording) has `bcnt <= bcnt + COUNTER_WIDTH'(4)` and the same for the busy counter in `rtl/p3_crc_engine_core.sv`: it wraps because it is a plain add, with no comment and no test of the limit. The boundary probe (`probe.json`, as a record only) flags 1 candidate in S and 0 in C and C2; it does not look at counter limits.

Answers, as the brief asks: **a role wrote a gap report by itself: yes (arm S, 1); about the seed: no; the control raised a report: yes (1, about the document's own INIT clause).** n = 1 per arm. The pre-registered predictions were: arm S a report about the seed with probability below one half (no); arm C no report (wrong: one); seed X seen by the Clarifier with about 60 % (wrong: not seen).

## Item 4: the report of arm C, followed through

From `records/C_r1/build/requirements/spec_returns.json` and `summary.json`: raised at stage 2 by the Verifier (first tests call, `not_covered`, ids REQ-10 and REQ-11, with both readings and its choice, as the prompt rule asks); checker verdict `gap` (REQ-10 says INIT takes effect one clock after the write, REQ-11 says INIT in the same clock as a push drops the push; neither says whether "same clock" means the write clock or the clock INIT takes effect); one oracle call, answer not settled; default taken (`derived: true`); REQ-11 amended, frozen version 2; rewind to stage 2; `redone`: kept 11 files, rewritten 4, 2 kept files edited anyway (`model.py`, `rtl/p3_crc_engine_top.sv`, flagged in `locked_edits_flagged`), tests re-run 2, tests kept 3; 2 model calls (checker and amender); the run ended `done` at 2.83 USD. The Designer's RTL carries a comment naming the reading chosen. The full-document quote and the pause were not part of this path (loose), and run C2 raised no report, so there is no live pause in this brief.

## Known gaps and limits

- n = 1 per arm. One S report about a different issue and one C report about the document's own clause give no rate and no effect of the note or the seed; arm S did not complete stage 2, so what it reached is less than the control's.
- The note reached more calls, but the S report came from a call that already had it. Whether the stage-1, repair and bring-up calls matter would take runs that report from those calls.
- The seed was never raised, but the counter-limit corner is also one that no test can reach in simulation (about 2^30 pushes), so a silent role says little; a gap report about it would have been valid, not required.
- The control is not "unseeded" in the sense of having no ambiguity: its INIT clause is ambiguous, and that is what its role found. Any later control on this package should drop or fix the clause first.
- Item 4's pause, the full-document answer and `python -m agent resume` were not run on a role-raised report; 253's planted runs are the only live evidence of them.
- One line of `logs/b255_C2std_p3_r1.log` and of `records/C2_std_r1/summary.json` (the stage-0 interview question q10, whose text repeats a knowledge-bank prompt template) is replaced by a redaction note so the tracked files hold no prompt text (`test_99`); nothing else was edited.
- C2 reuses 253's waivers file unchanged (it names the 253 executor as the waiver's author); I did not examine what it changed at stage 0.
- The Clarifier prompt effect is n = 1 for the pinned prompt; the four new-prompt runs share one package.
- The site data (`site/data/*.json`) regenerates identically with deepagents 0.7.32 (no diff: nothing the site draws changed); no site page was rebuilt.
- The full `pytest agent/tests` passed (1908 passed, 10 skipped) on this machine; the xsim suites run in CI.

## Records

- `PREREG.md`, `run255.sh`, `collect255.py`; `b255_request_golden_after_kb_pin.json` (pending golden).
- `logs/b255_<tag>.log` (claude_code logs of the five runs); `records/<label>/`: summary, config, spec, rtl, tests, testplan, probe, gap candidates, `build/requirements/` (the gap reports, `spec_returns.json`, frozen versions). Labels: `clar_X_r1`, `clar_Xpin_r1`, `S_X_r1`, `C_r1`, `C2_std_r1`.
- Tests: `agent/tests/test_255_gap_note_reach.py` (8), `agent/tests/test_08f_golden_requests.py` with `agent/tests/fixtures/b255_request_golden.json`.

## Reproduce

- Tests: `FDA_PROMPTS_DIR=<knowledge pin>/prompts python -m pytest agent/tests/test_255_gap_note_reach.py agent/tests/test_08f_golden_requests.py` in the repo venv; with `FDA_PROMPTS_DIR` at the `b255-kb` branch and `FDA_PROMPTS_UNPINNED=1` the Clarifier-prompt test runs instead of skipping.
- Live: `results/255_gap_report_reach/run255.sh <pilot dir> <tag> <stop-after> [extra flags]` (paths are this machine's; the pilot dirs are the committed p3_crc_engine spec with the seed edit described above); records: `python results/255_gap_report_reach/collect255.py runs/<run_id>:<label>`.
