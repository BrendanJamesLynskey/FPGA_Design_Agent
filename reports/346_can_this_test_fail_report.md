# Brief 346: can this test fail

**Verdict: BLOCKED. Every bar was missed. The customer gate is unchanged; the check is a command, `python3 -m flow.can_fail`, that no gate reads.**

| Measure | Before | After | Bar | Met |
|---|---|---|---|---|
| Planted drops caught (P01 to P10) | 8 of 10 | 8 of 10 | 10 of 10 | no |
| Unexplained `cannot_fail` on the 12 runs without a plant | not asked | 13 (in 4 runs) | 0 | no |
| Undecided, of 451 checked requirements | not asked | 195 (43.2 %) | at most 10 % | no |
| Gate replay: lines changed against the baseline | 0 | 0 | 0 unpredicted | yes |
| Wall time added to the customer gate | 0 | 0 (not wired) | - | - |
| Wall time of the check on one design | - | 128.7 to 694.4 s | - | - |

P11, reported separately: `undecided`, "no mutant touches what the requirement names", which DESIGN.md had stated before the build.

## Done

- `results/346_can_fail/DESIGN.md`, then `expect.yaml`, then the fixtures and failing tests, each committed before the check.
- `flow/can_fail.py` (check and command line), `flow/can_fail_plugin.py`, an opt-in dropped-action mutant in `flow/mutation_blind.py` (default mutants unchanged),
  tests `flow/tests/test_346_can_fail.py` and `test_346_can_fail_rtl.py`, a CI step for the second.
- Fixtures for P03, P08 and P11 under `results/343_customer_gate_letthrough/fixtures/designs/`.
- Records of 15 designs, `summary.json`, the results README, short sections in `docs/mutation_score.md` and `docs/traceability.md`, a status row, a What's new entry.

## Why each bar was missed

- **P03: the plant is not a drop.** It moved the `# req:` tag, but the testplan's `proof` list still names `test_init` for REQ-02 and that test checks it. The
  check's `can_fail` is right; so was the gate's pass in brief 343. My expect file predicted `cannot_fail` and missed the proof entry. The plant's statement that
  `test_unmapped` never reads the CRC is wrong too. A variant with the proof entry also moved (made after the first run, outside the bar) is a test in the file.
  The 343 record of 8 of 10 therefore counts one miss that was not a miss; I did not restate the 343 or 344 figures.
- **P08:** caught with `--only REQ-56`; `undecided` in the full run, because the time budget ended first.
- **Undecided:** 128 budget, 45 no mutant touches what is named, 19 a missed dropped action whose equivalence was not decided, 3 no kill and none shown to differ.
- **False alarms:** `333a2_p2` REQ-19, 24, 51; `333a2_p5` REQ-29, 32, 45; `333a3_p2` REQ-12, 12b, 19, 34; `333a3_p5` REQ-05, 14, 57. Read from the records, not
  judged one by one against the benches. Several look like name matching picking an action the requirement does not ask about (REQ-24, the register port's signal
  list, was failed on an address increment; REQ-51 likewise). Some may be real weak links (a stall snapshot no linked test notices). All count against the bar.
- `333a3_p5` is the base of plant P08 and is not in the replay corpus. Without it: 407 checked, 10 `cannot_fail`, 156 undecided (38.3 %). Both bars still missed.

The bars were not changed, and the check was not tuned after the sweep.

## How verified

| Command | Result |
|---|---|
| `python -m flow.gate_replay`, at base 063411e21 and after the changes and the merge of main | 148 events, 9 differ from recorded (all explained), 0 changed against the baseline; exit 2 both times, only from the changed evidence of `333a2_p2_bram_rom_r1` |
| `pytest flow/tests/test_346_can_fail.py flow/tests/test_343_customer_gate_plants.py` | 23 passed |
| `flow/tests/test_346_can_fail_rtl.py` | 5 passed, 1 expected failure (the P03 case as the brief states it), 273 s |
| full non-simulator suite, `pytest --ignore-glob='*_rtl.py'`, private prompts set | three runs, after the merge of main: (1) all directories, interrupted after 62 min inside local xsim tests: 3831 passed, 44 skipped, 4 failed; (2) the designs not yet reached, without the xsim and UVM files, interrupted in a long formal proof: 195 passed, 2 skipped; (3) tools, agent, benchmark, project, network, hwsw, navigator and pilot tests: 3484 passed, 27 skipped, 0 failed |
| leak scan | `tools/prompts/leak_scan.py` itself needs the access key and was not run; `agent/tests/test_99_prompts.py`, which makes the same scan, 30 passed with the prompts at the pinned commit |
| `flow/doccheck.py --check --strict` | 0 problems, 0 stale claims |
| CI | on the pull request |

## Failures in the local suite, and what was not run

- Two tests of `test_342_gate_replay.py` fail; both fail the same way on the base commit 063411e21 (run in a fresh checkout).
- `test_b127_stages_sim.py::test_stage_dry_run[smoke]` and `[counters]` fail with `KeyError: 'itch.pkt'` under local xsim. Not run on the base commit; this
  branch changes nothing under `designs/`. CI has no Vivado.
- Not run locally: `test_b127_latency.py`, `test_b127_xsim.py`, `test_b188_staged_limits_sim.py`, `test_b96_uvm.py`, the rest of `test_b127_stages_sim.py`, and
  what remained of `designs/m141_ddr2_sched` and `designs/t1_dimmer_counter`.

## Not run, not proved

- No live agent run, no model call, no Vivado, no board. No held-out task was opened.
- P01, P02, P04 to P07, P09 and P10: the check was not run on the planted copies; their catch is the existing gate's (briefs 343, 344).
- Each design was measured once, on a shared and loaded machine.
- The sweep used the check as it stood before the P03 test edits; no code of the check changed after it.
- The test file of bfddc9023 failed at collection (no module), so "tests failing first" shows absence, not a wrong verdict.
- Nothing is claimed about the success rate.

## What is illustrative

The P11 fixture is a small hand-written design made for this brief; it is not the private case.

## Known gaps

The list in `results/346_can_fail/README.md`: crude name matching, two-letter names dropped, one simulator run per test and mutant with no build reuse, the
budget checked only between mutants.

## Gotchas

- A requirement can be verified through the testplan `proof` list as well as through a tag; a plant that moves only the tag changes nothing.
- A run record directory called `runs/` is ignored by git here; the records were added with `git add -f`.
- The gate replay exits 2 before any change on this machine (a kept run changed after it was recorded).

## Follow-ups for the planner

1. Correct the P03 plant (move the proof entry too) before anything else is scored against it, and reword brief 343's description of it.
2. If the idea is kept: reuse one build per mutant and run linked tests in one simulator call, which is where the 128 budget cases come from; and ask for the
   RTL names per requirement from the testplan rather than matching words. Either needs new bars fixed first.
3. A vacuous test is still not caught by any gate.

## What the process taught us

Verify a plant removes what it claims, with the gate's own trace, before writing an expected verdict on it. Matching a requirement's words to RTL names is not a
sound way to decide which fault a test should notice.

## Know-how candidates

- Statement: a mutation-based "can this test fail" verdict per requirement needs an explicit requirement-to-signal link; matching words gave 13 unpredicted
  `cannot_fail` and 45 requirements with no relevant mutant in 451. Provenance: `results/346_can_fail/`. Confidence: measured. Applies: cocotb benches with prose
  requirements. Retires: a testplan that names the signals per requirement. Status: uncurated.

## Course impact

None for the course: no new measured fact about FPGAs or their tools.

## Family matrix

Not applicable: simulation only, nothing depends on a device family.

## Ledger

NULL for the gate (not changed). The command is kept, outside the gate.
