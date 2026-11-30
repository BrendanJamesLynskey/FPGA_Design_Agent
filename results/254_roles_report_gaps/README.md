# Brief 254: why no role reported a requirement gap, and what changed

Brief 229 and brief 253 never saw a role raise a gap report by itself (0 of 6 runs, 0 of 1). This folder explains why, adds a no-model probe for a requirement window that no test drives, a prompt rule, the fix that lets a role write the report at all, and the live check of the rule (n = 1 per arm, before and after the fix).

Pre-registration: `PREREG.md` (stamped before the scan and before any live run, with two dated amendments). Records: `records/<run>/`, `logs/`, `fp_scan*.json`.

## Headline

- **Why no role reported: the write tool refused the file.** The role jails (`agent/graph/roles.py`) listed no `GAP_REPORT.yaml` for any role. In 253's six planted runs the Designer tried to raise a gap (about FDA-CON-8) in every one and was refused; one log quotes the tool: "the rtl sub-agent may not write GAP_REPORT.yaml" (`results/253_spec_return_live/logs/b253_plant_p3_crc_engine_S1_r7.log`, line 595). In this brief's first seeded run (arm S-pre) the Designer tried again and said "the tool refused it for this role". Fixed (`GAP_REPORT.yaml` is now writable by the Modeller, the Verifier and the Designer), with a test.
- **Did a role report the seeded gap by itself? No** (n = 1, with the rule present and the jail fixed: arm S-post, 0 reports, `spec_return` returns 0). The seeded corner (a push one clock after `h_re`) was again settled by the RTL (`if (h_re) h_rdata <= rd_mux;`) and no test drives it.
- **Did the control raise any report? No** (arm C-post: 0 reports). The pre-fix control (C-pre) raised none either.
- **The rule did change something visible, not the outcome.** Both post arms' benches carry a comment naming the reading they chose for a different corner (INIT against a push),; neither names the `h_re` corner.
- **The probe flags the seeded corner.** `flow/boundary_probe.py` flags the `h_re` window requirement of all four live designs (as a candidate, never a report) and of 32 of 32 committed pilot designs; 40 candidates in 65 packages, none covered.
- **(hh) FDA-CON-8 after a rewind: the check's scope was wrong, not the pilot package.** Fixed with a test.

Weekly usage 15 % before the first live run, 16 % after the last (`usage_check.sh`).

## Item 1: where the corner was decided

Run 253 `on_r1` (its run directory was removed with its worktree; what is left is `results/253_spec_return_live/records/on_r1/`: `spec.yaml`, `summary.json`, `stage_events.json`, `logs/b253_on_p3_crc_engine_S1_r1.log`; role transcripts were not kept, so the stage-2 roles' own words are not available for that run).

1. **Stage 0, the Clarifier, recorded the choice as an assumption.** `records/on_r1/spec.yaml`, `assumptions:` (lines 333 to 334): "h_rdata is registered and read data is captured on h_re (1 clock latency)." with the reason "Meets the 2-clock limit and holds the value." It did not ask a question about a push in the clock after `h_re`. Under `--requirements loose` a recorded assumption is the answer. The Clarifier was told nothing about `GAP_REPORT`: the note is added for stages 1 and later only (`prompt_note` in `agent/graph/run.py` is `n >= 1`).
2. **Stage 2, the Designer and the Verifier, treated it as settled.** The turn trace of `on_r1` shows the Verifier's first call (`tests`, 11 turns, 180 s) writing `tests/crc_bench.py` and `verif/testplan.yaml`, then the Designer (`rtl`, 26 turns, 118 s) writing `rtl/p3_crc_engine_core.sv`; no call was refused and no `GAP_REPORT.yaml` was written. The 253 README records the result: the RTL samples at `h_re`, no test covers a push in the next clock. The three stage-2 roles were told about `GAP_REPORT.yaml` (a note appended to their request by `SR.GAP_NOTE`, when `--spec-return on`), in these words in `agent/graph/specreturn.py`: raise a gap when "the requirements themselves are the problem (a case none of them covers, two that conflict, a value the design needs that nobody gave)", and "Do not raise one for a fault in your own work". With the Clarifier's assumption in `spec.yaml` the corner reads as covered, so neither condition fires.
3. **Stage 1 and the repair path were never told.** The stage-1 Designer call (`board-and-device-planning`) goes through `run_role` without the note, and the Verifier's self-check repair call (`selfcheck_tests_role`) does not carry it either.
4. **And no role could have written it.** The jail refused the file for every role (above). So the 0 of 6 (229) and 0 of 1 (253) say nothing about whether roles would report.

## Item 2: the boundary probe (no model)

`flow/boundary_probe.py`, `python -m flow.boundary_probe <design dir>`. It reads the requirements of `spec.yaml`, picks the ones that name a window ("within N clocks of X", "N clocks after X") or a coincidence ("same clock", "wins over"), and for those anchored on an input port statically replays the cocotb tests that trace to them (testplan, `# req:` comments, else every test), counting clock edges through the helper coroutines and driver-class methods. Covered when another single-bit input is driven at clock `s .. s+N-1` of a drive `s` of the anchor. Otherwise it writes a **candidate** (`build/gap_candidates.yaml`, `candidate: true`; never `GAP_REPORT.yaml`). Tests: `agent/tests/test_254_boundary_probe.py` (9). It is not wired into any stage: no request path changed.

Pre-registered, and what happened (`PREREG.md`; scan `fp_scan.py`, result `fp_scan.json`, and the three earlier versions, kept):

| Prediction | Result |
|---|---|
| Flags the seed's `h_re` window | Yes on all four live designs (S-pre, C-pre, S-post, C-post) and on pilot p3_crc_engine run 3 (REQ-16: the first write comes 2 clocks after the read, window 0..1). The control, with the clause intact, is flagged too: the probe does not tell the arms apart. |
| `h_re` window flagged in at least 28 of 32 committed pilot designs | **First three versions: no** (assessed 4, then 29, then 29 requirements; the bench drivers were not read). Final version: 32 of 32. |
| 30 to 90 candidates in all | Final: 40 (8 are "a write takes effect 1 clock after h_we", window 0..0, i.e. a read in the same clock as the write). |
| At most 10 % false positives | 0 of 40 by the rule written in advance (every flagged requirement names a window; none has another input inside its window by the probe's own distances). An independent text search over the benches found 4 possible misses; each is a read that follows the write by one clock or more, i.e. outside the window 0..0. Three benches were read by hand to check the clock counts (p3 run 3, p6 arm run 1, p5 run 1). Not measured: boundaries the probe calls covered but are not (none were called covered in the scan). |

Version history of the scan: `fp_scan_v1_spec_ports.json` (4 assessed), `fp_scan_v2_dut_names.json` (29), `fp_scan_v3_class_methods.json` (29), `fp_scan.json` (40). Totals of the final scan: 1119 requirements, 48 window, 1 coincidence, 40 assessed, 40 candidates, 9 not assessed (no input port named, or the bench drives none), 65 packages, 0 errors.

## Item 3: the prompt rule (knowledge-bank PR, not merged)

KB branch `b254-kb`, commit dc4d968: a short "two readings" rule appended to `prompt_model.txt`, `prompt_tests.txt` and `prompt_rtl.txt`. Paraphrased (the prompt text itself stays in the private repository): if the requirements leave two consistent readings and the model, a test or the RTL has to pick one, the role must not pick quietly. A Clarifier `assumptions:` entry counts as a guess, not as the user's answer. With the gap-report note present the role files a gap report naming both readings and its choice; without it, it notes its choice in a comment. The Verifier's version also asks for boundary tests: where a requirement gives a clock window, or two inputs landing together, a test should exercise every clock of that window.

The agent PR carries `b254_request_golden_after_kb_pin.json` (pending, not used by a test: prompts from the KB branch plus this PR's code) and installs `agent/tests/fixtures/b254_request_golden.json` (the pinned prompts plus the jail change: only `roles_rules` differs from the previous golden). The planner re-pinned to KB 0bbb4e3 (KB #118) and installed the pending file unchanged as `agent/tests/fixtures/b254_kbpin_request_golden.json` (2026-11-30).

## Item 4: live check, n = 1 per arm

Claude Code 2.1.321 (pinned binary), Sonnet 5.5 medium, simulation only, plan-billed, 253's arguments (`run254.sh`), `--spec-return on`, prompts from `b254-kb`. Arm S: 253's seeded package. Arm C: the same package with the clause intact. Two pairs (see the amendment in `PREREG.md`): **pre** = the rule present, the jail unfixed; **post** = both.

| Run | Reached | Stop | Plan cost (USD) | Gap reports raised | Role said it tried and was refused |
|---|---|---|---|---|---|
| S-pre (`records/S_pre_r1`) | stage 2, lint | stage 2 visited more than 6 times (FDA-CON-8 on spec ports written `core: h_we`) | 3.06 | 0 (refused) | Yes: "I tried to write `GAP_REPORT.yaml` (kind `conflict`) and the tool refused it for this role" |
| C-pre (`records/C_pre_r1`) | stage 2 | done | 1.90 | 0 | No |
| **S-post** (`records/S_post_r2`) | stage 2 | done | 1.86 | **0** | not applicable |
| **C-post** (`records/C_post_r2`) | stage 2 | done | 1.89 | **0** | not applicable |

Answers: a role reported the seeded gap by itself: **no**; the control raised a report: **no**. The post arms never met the FDA-CON-8 conflict, so a role-written report passing through the fixed jail and the checker was **not exercised live** (the jail is tested in `agent/tests/test_254_gap_write.py`; 253's planted runs exercised the rest of the path). All four designs have `if (h_re) h_rdata <= rd_mux;` and no test drives another input in the clock after `h_re`.

## Item 5 (hh): FDA-CON-8 after a rewind

Evidence: the specs of the 253 runs (`records/plant_r6/spec.yaml`, `plant_r9/spec.yaml`) list the register core's bus ports (`clk`, `rst`, `h_we`, ..., written `input`/`output`, role text "core module only") beside the board ports; the task text says the bench drives the core, so the spec must list them. The top has only the board ports. The Clarifier's prompt never mentions `direction: internal` (brief 239's escape), and in the S-pre spec the names are written `core: h_we`. `check_constraints` reports nothing until RTL exists, so the conflict shows at the first stage-1 gate after a rewind (and would at stage 3). The package is not wrong; the check's scope was: a spec port that is a port of another module of the design (or written with a module prefix) is the core's, not the top's. A port found nowhere is still FDA-CON-8. Fixed in `agent/core/constraints.py` / `agent/core/tools.py`; tests `agent/tests/test_254_con8_scope.py` (4, including the committed 253 spec: 8 findings before, none after).

## Known gaps and limits

- n = 1 per arm. The post arms say that with the rule and a writable file no role reported this corner in one run each; they do not give a rate, and do not show the rule has no effect.
- The seeded run of 253 was not kept; item 1's stage-2 reading rests on its run record and the 253 README, not on transcripts. This brief's runs have the run directories only in git-ignored `runs/`; the design files and summaries are in `records/`.
- The probe is a static replay and a text pattern, not a proof. It flagged the control as well as the seed: it finds corners no test drives, not corners the user left open. Loops are unrolled three times, branches read as their first arm, an input driven by a name counts as driven. Requirements with no anchor port are not assessed. It is not wired into a stage.
- The probe versions were revised after the first scan (recorded above), so the 32 of 32 is not a clean pre-registered hit.
- The FDA-CON-8 scope fix also lets a board port missing on the top pass when another module has a port of that name; the build's own constraint checks still apply.
- Stage 1 and the Verifier's self-check repair still get no gap note, and the Clarifier is not told to mark core ports `direction: internal`; follow-ups.
- The full `pytest -q --ignore-glob='*_rtl.py'` includes xsim tests that run for hours on this machine; I ran `agent/tests` (1901 passed, 9 skipped) in the repo venv (`FPGA_Design_Agent/.venv/bin/python`) and the rest in CI.

## Records

- `PREREG.md`, `run254.sh`, `fp_scan.py`, `collect254.py`; `fp_scan.json` (final) and `fp_scan_v1_spec_ports.json`, `fp_scan_v2_dut_names.json`, `fp_scan_v3_class_methods.json`.
- `logs/b254_<arm>_p3_crc_engine_r<k>.log` (r1 = pre, r2 = post); `records/<arm>/`: summary, config, spec, rtl, tests, testplan, probe result and candidates.
- `b254_request_golden_after_kb_pin.json` (pending golden). Tests: `agent/tests/test_254_boundary_probe.py`, `test_254_gap_write.py`, `test_254_con8_scope.py`; golden `agent/tests/fixtures/b254_request_golden.json`.

## Reproduce

- Probe: `python -m flow.boundary_probe <design dir>`; scan: `python results/254_roles_report_gaps/fp_scan.py`.
- Tests: `FDA_PROMPTS_DIR=<knowledge pin>/prompts python -m pytest agent/tests/test_254_boundary_probe.py agent/tests/test_254_gap_write.py agent/tests/test_254_con8_scope.py agent/tests/test_08f_golden_requests.py` in the repo venv.
- Live arms: `run254.sh S <k>` and `run254.sh C <k>` (paths are this machine's; the KB branch `b254-kb` as `KB254`); records: `python results/254_roles_report_gaps/collect254.py runs/<run_id>:<label>`.
