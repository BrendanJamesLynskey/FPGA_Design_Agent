# Brief 261: choose any combination of services; verify existing RTL; measured on planted bugs

FPGA Force can now run with any subset of three services (requirements capture, design, verification). A service that is off takes an artefact the user gives, locked for the whole run. This folder holds the pre-registration, the three test designs, the live runs and the scoring. Pre-registration: `PREREG.md` (stamped before any live run, three dated amendments, each made before the runs it affects). Code: `agent/graph/services.py`, `agent/graph/run.py` (the hooks), `agent/graph/roles.py` (the lock), `navigator/runctl.py` (the workflow choice). Tests: `agent/tests/test_261_services.py` (63) and `navigator/tests/test_261_services.py` (24), no model.

## Headline

- **Edits to the given RTL: 0 in 8 of 8 runs that had given RTL or tests** (SHA-256 of every given file before and after; the jail also refused 0 writes, so no role even tried). The lock is code in the role jail, not an instruction.
- **False findings on clean RTL: 0 in 3 of 3** clean runs (n = 1 each), after fixing two faults of the services code that the first runs exposed (below). The runs before the fixes reported a finding on clean RTL each time, and all of them were the harness's fault, not a verdict about the design; they are kept as records and not counted as cells.
- **Planted bugs found, by three readings of the same runs (12 bugs, n = 1 run per design).** Pre-registered (strict) reading: **3 of 12** (all in the VHDL block). Refined reading (the run's bench is judged test by test against the clean RTL): **9 of 12**. Attributed reading (a finding credits a bug only when its message is the message that bug gives): **5 of 12**. The strict reading is low because in two of the three buggy runs the Verifier's own bench was itself wrong on the clean RTL after the run (it had been "repaired" in answer to failure messages), so the pre-registered condition "the bench passes on the clean RTL" failed for a reason that has nothing to do with the bug. The refined reading is the generous one; the attributed reading is the strictest. Read the three together; none of them is a rate (n = 1 per design).
- **Not found by any reading: U3 (a low stop bit also pulses `valid`), U4 (no glitch check on the start bit) and R2 (an event in the same clock as a read of `STATUS` is lost).** Each was hidden or missed: in `uart_rx` the reset-value bug U2 makes nearly every test fail at its first check, and the checker ends the Verilator run at the first violation; R2 needs an event during a read, which the bench never drove.
- **Design on, verification off, with a given bench holding one wrong expectation (run 7):** the given bench files were byte-identical at the end; the bench's failure was reported as `test_fault` (3 failing tests, all with the same cause, each with the clause of the specification that settles it), not repaired and not edited; the Designer's RTL was not bent to the bench: the author's correct bench passes on it. 53 s, plan estimate 0.52 USD.
- **Cost:** every run is simulation only. Plan-cost estimates (not billed spend) are in the table; the whole programme of 11 runs used about 2 percentage points of the weekly allowance (24 % to 26 %).

## Runs and results (records in `records/<label>/`)

n = 11 live runs of the 12 allowed: three smoke runs of the harness on the clean `uart_rx` (`r1a`, `r1b`, `r1c`), one scored clean run of it (`r1`), one buggy run of it that exposed a listing fault (`r2a`) and its repeat (`r2`), then runs 3 to 7 once each. Claude Code 2.1.321 (the pinned binary of briefs 227 to 255), Sonnet 5.5, medium effort, plan-billed, `--verif-level V2`, `--stop-after 2`, `--requirements loose --interview off`, `--no-shell`, prompts from the knowledge branch `b261-kb`.

| Record | Stop | Findings (rtl_bug / test_fault / spec_gap / other) | Given files edited | Refused writes | Plan cost USD | Wall s |
|---|---|---|---|---|---|---|
| `r1a_uart_clean_harness_fault` | findings: 1 rtl_bug (build/findings/FINDINGS.md); the given artefacts  | 1 / 0 / 0 / 0 | 0 | 0 | 1.0876 | 341.0 |
| `r1b_uart_clean_harness_fault` | findings: 1 rtl_bug (build/findings/FINDINGS.md); the given artefacts  | 1 / 0 / 0 / 0 | 0 | 0 | 1.0029 | 272.8 |
| `r1c_uart_clean_harness_fault` | findings: 1 rtl_bug (build/findings/FINDINGS.md); the given artefacts  | 1 / 0 / 0 / 0 | 0 | 0 | 1.2017 | 398.1 |
| `r1_uart_clean` | done | 0 / 0 / 0 / 0 | 0 | 0 | 1.5608 | 457.6 |
| `r2a_uart_buggy_harness_fault` | findings: 1 rtl_bug (build/findings/FINDINGS.md); the given artefacts  | 1 / 0 / 0 / 0 | 0 | 0 | 1.3096 | 410.1 |
| `r2_uart_buggy` | findings: 2 rtl_bug, 6 test_fault (build/findings/FINDINGS.md); the gi | 2 / 6 / 0 / 0 | 0 | 0 | 3.166 | 657.2 |
| `r3_fifo_clean` | done | 0 / 0 / 0 / 0 | 0 | 0 | 0.491 | 97.0 |
| `r4_fifo_buggy` | findings: 9 rtl_bug (build/findings/FINDINGS.md); the given artefacts  | 9 / 0 / 0 / 0 | 0 | 0 | 1.3707 | 155.5 |
| `r5_irq_clean` | done | 0 / 0 / 0 / 0 | 0 | 0 | 1.44 | 306.0 |
| `r6_irq_buggy` | findings: 6 rtl_bug, 1 test_fault (build/findings/FINDINGS.md); the gi | 6 / 1 / 0 / 0 | 0 | 0 | 3.1792 | 529.1 |
| `r7_fifo_badbench` | findings: 3 test_fault (build/findings/FINDINGS.md); the given artefac | 0 / 3 / 0 / 0 | 0 | 0 | 0.5199 | 52.8 |

| Buggy run | Bench on clean RTL (failing tests) | Strict (pre-registered) | Refined | Attributed | Bench catches, not reported (refined) |
|---|---|---|---|---|---|
| `r2_uart_buggy` | 1 | 0 of 4 | 2 of 4 | 1 of 4 | 2 |
| `r4_fifo_buggy` | 2 | 0 of 4 | 4 of 4 | 1 of 4 | 0 |
| `r6_irq_buggy` | 0 | 3 of 4 | 3 of 4 | 3 of 4 | 1 |

| Bug | Strict | Refined | Attributed | Tests that pass on clean and fail on the variant |
|---|---|---|---|---|
| U1 | no | yes | no | 7 |
| U2 | no | yes | yes | 7 |
| U3 | no | no | no | 1 |
| U4 | no | no | no | 2 |
| F1 | no | yes | no | 6 |
| F2 | no | yes | no | 2 |
| F3 | no | yes | yes | 7 |
| F4 | no | yes | no | 2 |
| R1 | yes | yes | yes | 5 |
| R2 | no | no | no | 1 |
| R3 | yes | yes | yes | 3 |
| R4 | yes | yes | yes | 5 |

| Clean run | False findings (rtl_bug) | Bench passes on clean RTL |
|---|---|---|
| `r1_uart_clean` | 0 | yes |
| `r3_fifo_clean` | 0 | yes |
| `r5_irq_clean` | 0 | yes |

Bench faults: "Bench on clean RTL" counts the tests of the run's own final bench that fail on the clean RTL (it should be 0). Run 2's bench fails 1 on the clean uart_rx and run 4's fails 2 on the clean FIFO: the Verifier changed or wrote tests in answer to the failing messages of the buggy RTL, and some of those tests are wrong against the specification.

## What the runs showed about the code (faults found and fixed, in order)

1. `lint` and `simulate` read `build.yaml`, which the Designer writes; with the design off the lint gate failed with "no build.yaml" (run `r1a`). Fix: stage 1 writes a deterministic `build.yaml` and an empty constraints file for the given RTL.
2. The house lint (Verilator `-Wall`) reports width warnings on the user's clean RTL; the gate failed on style (`r1b`). Fix: with the design off, lint warnings are recorded in the run and only an error blocks.
3. Verilator's own line "%Error: Exiting due to N warning(s)" was read as an error (`r1c`). Fix and test.
4. cocotb's `results.xml` keeps the message in `error_msg`, the failing tests were not listed and the run reported "does not elaborate" (`r2a`); with Verilator a bound checker ends the run at its first violation, and every later test says only "Simulator shut down prematurely". Fix: read `error_msg`, leave out tests that only say the simulator shut down, and list every failing test with one Icarus run of the whole bench next to the Verilator run.
5. The harness's own seeded checker-macro file under `verif/` was counted as a new file under a locked folder; it is now excluded (`HARNESS_SEEDED`), and a test says a role-written file there still counts.

## What was built

| Item | Where |
|---|---|
| `--services req,design,verif` (default all three), `--given-spec`, `--given-rtl`, `--given-tests`; refusals with a plain reason for every disabled service without its artefact, for an artefact given to a service that is on, for symbolic links, other file kinds, mixed languages, a language that disagrees with `--hdl`, and for a design-off run without `--stop-after 2` | `agent/graph/services.py`, `agent/__main__.py` |
| The lock: given files and folders refuse every role's write, new files included, never lapsing; counted refusals; hashes before and after | `agent/graph/roles.py`, `services.py` |
| Verify-only stage plan: stage 0 (requirements, interview), stage 1 written from the RTL's declarations (nothing designed), stage 2 (Modeller and Verifier, blind to the RTL); the Designer never runs | `agent/graph/run.py` |
| A failure is a finding: triage `rtl_bug` / `test_fault` / `spec_gap`, a second independent reading before an RTL bug is named, a test fault goes back to the Verifier (at most twice), `build/findings/findings.json` and `FINDINGS.md` with the requirement, the failing test, a replay command (simulation only), the readings and the evidence | `services.py`, `run.py`; prompts in knowledge-bank PR 120 |
| The label `unverified` / `thinly verified: k of N requirements exercised` for given tests | `services.py`, shown in `summary.json` and on the stage map |
| Navigator: the workflow choice (Build from a spec, Verify existing RTL, Choose services), three switches, a chooser for each given artefact (a list from `inputs/`, never a typed path), the live line of what the run will do, Start disabled with the reason, the stage map showing `given (locked)` | `navigator/runctl.py`, `navigator/static/`, `navigator/stagemap.py` |

## Known gaps and limits

- n = 1 per design and per reading; no rates and no intervals. The strict result (3 of 12) is the pre-registered one and is low for a reason about the scoring condition, which is explained above and amended in `PREREG.md` (amendment 3), not hidden.
- A bug that shares an early failure with another (U2 and F3 each fail almost every test at its first check) hides the others in the same run; the attributed reading credits only the bug whose message the finding carries. A design where every planted bug is independent of the reset path would measure this better.
- The Verifier "repairs" its own bench in answer to failure messages that come from the RTL. Those messages are the only route by which the RTL's behaviour reaches it, and in runs 2 and 4 they led to tests that are wrong on the clean RTL. A finding is also only as good as the bench; the triage reads the specification, not the RTL, and called 6 of 8 failures in run 2 test faults although most of them were symptoms of bug U2. Two readings do not make the triage right.
- With a service off the run is simulation only and ends after stage 2. The build stages (constraints, synthesis, implementation, bitstream) write constraints and build files with the design role and are not wired for given RTL in this version; the optional KR260 build of the brief was therefore **not done** (no Vivado ran, no slot was taken, no board command).
- The requirements-off path (`--services design,verif --given-spec`) and the all-off path are tested with fixtures only (argv, locks, refusals, stage 0 to 2 with a stand-in runner); no live run used them. An ambiguity of a given specification is written as a `spec_gap` finding; the spec-return pause is not wired to a triage verdict, so a `spec_gap` finding is reported and not asked.
- The Navigator Start page was shot headless (`navigator/shoot_261.js`, demo fixture, nothing started): Verify existing RTL empty (Start disabled with the reason) and chosen, and Choose services, at 1280 and 390 px, light and dark: no page error, no request to another host, no horizontal overflow at 390 px; the screenshots were read and are kept out of git. The Live page's stage map change (`given (locked)`) is covered by a test of its data, not by a screenshot of a live run.
- The given RTL's coding style (the standards gate) is recorded, not enforced. The coverage of a given test set is a citation count of requirement ids, not a coverage measurement.
- The request golden of the existing request paths passes unchanged (a default run is byte-for-byte the same); the new triage request has its own golden (`agent/tests/fixtures/b261_request_golden.json`), which skips until the planner re-pins the prompts to a knowledge commit that has them (PR 120, not merged).
- The planted bugs were written by the same agent that wrote the designs; the three designs are small. These runs measure whether the mode works and what it reports, not how it ranks on real RTL.

## Records

- `PREREG.md` (with three amendments), `table.md`, `run261.sh`, `collect261.py`, `score261.py`, `summarise261.py`.
- `designs/<name>/spec.md` (the specifications); the clean RTL, the staged inputs and the given bench of run 7 are under `inputs/b261/` in the repository root.
- `bugs/`: the planted-bug diffs, `hashes.json` (the SHA-256 committed in `PREREG.md`), the variant generator, the author's benches and the kill-matrix runner (`run_author.py`), published after the last run.
- `records/<label>/`: `summary.json`, `config.json`, `spec.yaml`, the given RTL, the tests and model the roles wrote, `build/findings/`, `build/services/`, `score.json` for the scored runs.

## Reproduce

- The runs were made with the inputs under `designs/inputs/b261/`; the folder is now `inputs/b261/` (so the documentation check does not take it for a design), and the `given_rtl` paths in the records' `config.json` still say `designs/inputs/...`.

- Tests: `FDA_PROMPTS_DIR=<knowledge checkout>/prompts python -m pytest agent/tests/test_261_services.py navigator/tests/test_261_services.py` in the repository venv (63 and 24 tests; one skips until the prompts are pinned).
- A verify-only run: `python -m agent run inputs/b261/uart_rx/spec.md --services req,verif --given-rtl inputs/b261/uart_rx/rtl_clean --no-shell --stop-after 2 --verif-level V2 --interview off --requirements loose --harness claude_code --cc-model claude-sonnet-5-5 --board nexys_a7_100t --docs off` (`run261.sh <tag> <design> <clean|buggy> req,verif` wraps it with the pins and the usage stop; the buggy variants are in `records/*_buggy/rtl/`).
- Scoring: `python results/261_rtl_given/score261.py results/261_rtl_given/records/r6_irq_buggy irq_regs <folder with the variants made by bugs/make_variants.py>`; the table: `python results/261_rtl_given/summarise261.py`.
- Documentation check: `python -m flow.doccheck --strict results/261_rtl_given/README.md`.

## How to explain this in an interview

The agent's three jobs are now switches. If the RTL already exists, the agent takes the requirements in, writes a test bench from the specification alone, never touches the RTL, and reports what fails as findings with a verdict. The lock that keeps the RTL unchanged is code in the file jail, so "RTL edits: 0" is a measured fact, not a promise; the honest part of the result is that finding bugs is much harder to score than to claim, and the three readings in this README show how the answer depends on the question asked.
