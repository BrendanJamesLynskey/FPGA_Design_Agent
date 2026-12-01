# Brief 256: kept files stay kept, the checker rejects unobservable corners, and a live pause on a role-raised gap

Brief 255 left three things open: two kept files were edited after a rewind (qq), a clause the pre-registration judged unobservable was reported by a role and confirmed as a gap by the checker (pp), and no pause on a gap a role raised had been seen live (rr). Pre-registration: `PREREG.md` (before any run). Records: `records/`, `logs/`. Weekly usage 18 % before the first run and 18 % after the last (`usage_check.sh`).

## Headline

- **(pp) Who was right: the pre-registration, about the clause; the checker could not know.** On p3_crc_engine's port (one write strobe `h_we`; every write takes effect the clock after `h_we`, `timing.latency.write_effect`) an INIT and a push cannot take effect in the same clock. The Verifier and the checker saw only the requirement rows, and the bus rule is not a row. The checker now has a deterministic rule that refuses such a report without a model call (`unobservable_coincidence`, `agent/graph/specreturn.py`; test `agent/tests/test_256_unobservable_coincidence.py`). Live: run Y1 raised the same INIT clause again (the Designer, stage 2, worded as the adjacent clock) and the rule rejected it with verdict `impossible`, 0 model calls (`records/Y1/build/requirements/spec_returns.json`).
- **(qq) Are kept files now protected? Yes, in the write tool.** A role write to a file in `build/requirements/locked_files.json` is refused by the role jail with a message that says to write a gap report; each rewind replaces the lock, so a file a later rewind lists as redone is writable. Refuse, not fail the step: a failure after the work costs a visit and the file would already be changed. Test: `agent/tests/test_256_kept_files_stay_kept.py` replays 255 arm C's rewind (13 kept, 2 redone) with no model and shows `model.py` and `rtl/p3_crc_engine_top.sv` refused. **Not exercised live:** the one live rewind (X1) went back to stage 1 with 0 files rewritten, so no role tried to write a kept file; `locked_edits_flagged` is empty in both runs, which is not evidence for the refusal.
- **(rr) Did a role-raised gap pause and resume live? Yes (n = 1).** Run X1 (seed X) paused at stage 1 on a report written by the Designer (not planted), and `python -m agent resume` took it to `done`. The report was not about the seed: it was a real conflict in the specification (see below).

## Item 1: who was right (pp)

Evidence from 255 arm C (`../255_gap_report_reach/records/C_r1/spec.yaml`): ports have one `h_we`, `h_addr`, `h_wdata`; `behaviour.bus` says "A write takes effect the clock after h_we"; REQ-10 "INIT takes effect 1 clock after the write". Two writes in one clock need two strobes; with one latency for every write, two writes cannot take effect together. The report's Reading B (INIT as a pending flag that drops a push in the next clock) needs INIT to be slower than a push, which the bus rule excludes. The checker's verdict "gap" followed from its input (rows only), so the fix is a rule on the port facts, not a change to the checker prompt.

The rule fires only when all hold: a cited requirement says "same clock" (or cycle, or "at the same time"); it names two writable registers or fields at different offsets (from `registers.map`, access not RO); the port list has exactly one write strobe; and `timing.latency.write_effect` is stated. Two fields of one register, two strobes, a read-only register, or the amended wording ("a push in the clock immediately after the INIT write is counted") are not refused (tests). It does not decide whether the adjacent-clock case is open when write latencies differ; it only applies when they are the same.

## Item 2: kept files (qq)

`RoleJail.locked()` in `agent/graph/roles.py` reads `build/requirements/locked_files.json` on every write. Cost: a later non-spec failure (for example a latency report) that needs a kept RTL file can no longer be fixed by a plain repair; the role must write a gap report, and a return that lists the file as redone frees it. 255's arm C edited the kept top file during exactly such a repair, so this can make a run stop where it passed before; no live run here shows it either way.

## Item 3: the live runs (rr)

Configuration: `PREREG.md` (`run256.sh`): `--requirements standard --interview oracle`, 253's waivers file, Claude Code 2.1.321, Sonnet 5.5 medium, simulation only, plan-billed, `--stop-after 2`, prompts from KB dc55feb. The oracle's hidden document is the visible spec, so it could not settle a corner the spec omits. No report planted.

| Run | Seed | Result | Role reports | Plan cost (USD) | Wall (s) | Visits (stages) |
|---|---|---|---|---|---|---|
| `records/Y1` | Y: the push-after-TAIL_LEN clause removed | `done`, no pause | 1 (stage 2, INIT clause), rejected `impossible`, 0 model calls | 3.23 | 996 | 0,0,0,1,1,2,2,2,2 |
| `records/X1` | X: "and wraps" removed | paused at stage 1, resumed, `done` | 1 (stage 1, Designer, kind conflict), confirmed gap | 1.98 (0.54 to the pause) | 605 | 0,0,1,1,1,2,2 |

Costs are the run record's plan estimate, not billed spend. Run X1 was run only because Y1 had no pause (pre-registered). Neither report was about the seed; the seeded corners were settled silently (no seed report in 2 runs, n = 1 each).

**The pause (X1).** The Designer's report (`records/X1/build/requirements/gaps/`): the spec's `resources_expected` says "ff under 400", but the mandated `jtag_bus.sv` alone is about 413 flip-flops and the core adds about 200. The checker said gap (no requirement states a resource budget). The oracle's answer was "not specified" (hidden document silent), so the run stopped (`requirements: spec return G1 needs an answer`, exit status 3, `REQUIREMENTS_NEEDED.md`).

**Answer documents (full text, `records/X1/`).** My first answer was refused (`the answer changed no requirement (the amender returned no usable change)`; the run paused again, no new run): it described a fact but added no requirement. The second, accepted:

```yaml
G1:
  answer: >-
    Add one new requirement: "The flip-flop and LUT figures in resources_expected (ff under 400, lut under 400) are estimates, not limits: the design may use up to
    800 flip-flops and 520 LUTs, because the mandated data/jtag_bus.sv alone uses about 413 flip-flops." The architecture's predicted figures are FF 560 to 800 and
    LUT 250 to 520. data/jtag_bus.sv stays unchanged.
  who: owner stand-in (executor of brief 256)
```

The answer is mine as a stand-in for the owner, not the owner's. The amender added REQ-34 (version 2); the impact rewound to stage 1 (the changed requirement is cited by no artefact), kept 4 files (`ARCHITECTURE.md`, `architecture.yaml`, `data/jtag_bus.sv`, `verif/checkers/v_macros.svh`), rewrote 0, re-ran 0 tests, 1 kept; model calls 1; `kept_files_edited_anyway` 0; `locked_edits_flagged` empty. The run ended `done` at stage 2.

## Known gaps and limits

- Planner, 2026-12-01: `summary.json` counted only `covered` and `unreadable` as rejected claims, so `records/Y1/summary.json` shows `claims_rejected: 0` although `spec_returns.json` records the `impossible` rejection. Fixed in `agent/graph/specreturn.py` (`impossible` now counts) with a test; the committed record predates the fix. `paused` in `summary.json` is the state at the end of the run, so X1's shows `false` after its resume; the pause is in `logs/b256_X1.log`.

- Brief 257 (2026-12-01) changed the four points above: a no-change answer is now accepted (`answered_no_change`), the kept-file lock lapses once the rewound stage passes its gate again, `summary()` counts pauses (`pauses`; X1's committed record reads 2), and the waivers file used here (253's, whose reasons say "the planted run checks ...") has a neutral copy for unplanted runs, `results/257_spec_return_tidy/package_requirements_waivers_unplanted.yaml`. The runs here (and 255's) used the 253 file, so their records carry that wording; they were unplanted.
- n = 1 per seed; no rate. Two role reports in two runs, neither about its seed.
- The kept-file refusal was only exercised offline: the live rewind was at stage 1 with nothing rewritten, so no live role tried a kept file.
- The impossible-corner rule is narrow (one strobe, one latency, "same clock" naming two registers). Other unobservable shapes still reach the model checker.
- My first answer to the pause was refused by the amender; the answer must add or change a requirement. This is a usability point, not changed here.
- Item 1's rule treats a report as impossible from the cited rows; a report citing ids that do not include the "same clock" row is not refused.
- The pause in X1 is a real specification conflict, not an unobservable corner, so it shows the pause path but says nothing about the checker's rule.
- The run directories are git-ignored; `records/` holds the copies, no model transcripts.

## Records

- `PREREG.md`, `run256.sh`, `collect256.py`, `logs/` (`b256_Y1.log`, `b256_X1.log`, `b256_X1_resume.log` (the refused answer), `b256_X1_resume2.log`), `records/Y1`, `records/X1` (summary, config, spec, rtl, tests, `build/requirements/`, both answer files).
- Tests: `agent/tests/test_256_unobservable_coincidence.py` (7), `agent/tests/test_256_kept_files_stay_kept.py` (7). Full `pytest agent/tests`: 1923 passed, 9 skipped.

## Reproduce

- Tests: `FDA_PROMPTS_DIR=<KB checkout at dc55feb>/prompts <repo venv>/bin/python -m pytest agent/tests/test_256_unobservable_coincidence.py agent/tests/test_256_kept_files_stay_kept.py`.
- Live: `results/256_kept_files_live_pause/run256.sh <pilot dir> <tag> 2` (pilot dirs: the p3_crc_engine spec with the seed edit above, the waivers file beside it; paths are this machine's); on a pause write `requirements_answers.yaml` in the design directory and `python -m agent resume <run-id> --stop-after 2`; records: `python results/256_kept_files_live_pause/collect256.py runs/<run_id>:<label>`.
