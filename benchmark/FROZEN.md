# Benchmark v1: frozen 2026-11-03

Written by brief 06a before any agent tuning on these tasks, by a session that did not read the agent's prompts or
run records. Nothing in `benchmark/tasks`, `benchmark/pool`, `benchmark/lib` or the scoring tools may change after
this point without a new version and a new freeze; a change found necessary is recorded in the scoring report.

| What | Value |
|---|---|
| Tasks | 24: T1 12, T2 12. Held out 8 (T1: breathe_rgb, combo_lock, reaction_timer, stopwatch_lap; T2: adxl362_fifo, ascii_console, uart_regs, vga_800x600), development 16 |
| Split | `split.yaml`, seed 20261103, `random.Random(seed).sample(sorted(ids), round(n/3))` per tier; SHA-256 `1cf56ebdef900f5397f132ec3c7f9ea173a146b0cda6b3b0cc0eb1af01f68bcc` |
| Manifest | `MANIFEST.json` (86 units: 24 tasks, 40 pool specs, 18 probe tasks, 4 shared bench units; per unit the SHA-256 of its sorted `sha256  path` lines; held-out and probe units by digest only) |
| Private manifest | `benchmark_private/MANIFEST_full.json` in the private repository (every file of every unit) |
| Tools | Python 3.12.3, cocotb 2.0.1, Icarus 12.0, Verilator 5.048, Vivado 2025.2, PyYAML 6.0.1 |

## How to verify

```bash
python3 benchmark/tools/freeze.py verify                              # public units, from a fresh clone
python3 benchmark/tools/freeze.py verify --private <private>/benchmark_private   # every unit
python3 benchmark/tools/split.py show benchmark/split.yaml
```

`benchmark/tests/test_bench_static.py` (CI) re-runs the draw from the recorded seed and verifies the manifest.

## Rules from here

- Held-out tasks are never used while tuning the agent; scoring of the held-out set waits for the owner's sign-off
  in [OWNER_REVIEW.md](OWNER_REVIEW.md) (none signed at freeze).
- A held-out `spec.md` is published here only after scoring.
- The knowledge bank must stay free of every spec's distinctive phrases (`tools/bank_grep.py`; 0 hits at freeze).

## v1.1 (2026-11-03, after the first board run)

Two units changed after the 22/24 bring-up of the references; nothing else did. Each change is a bench or self-check
fix, recorded here and in [OWNER_REVIEW.md](OWNER_REVIEW.md):

- `t2_vga_sprite`: the self-check's bounce rule brackets the frame count (the v1 window was too narrow, a board
  measurement error), and `hidden/acceptance.py` gains three directed tests for the four recorded survivors.
- One held-out task: its on-board self-check changed (the board flow's identify step; detail in the private repository). Public: digest only.

Also in v1.1: `flow/board_check.py` reads a self-check module's `NO_SHELL` flag. Re-frozen: `MANIFEST.json` (the two
unit digests and the shared-unit digests only).

## v1.1 re-freeze (2026-11-04): t2_vga_sprite mutants

The four recorded survivors of `t2_vga_sprite` were run as mutants against the v1.1 `acceptance.py` (Icarus) and all
were killed, so they moved from `known_survivors` into `mutants` (now 9/9 killed; `known_survivors: []`). Re-frozen:
that unit's digest only (`hidden/mutants.yaml`, `hidden/NOTES.md`); `results/reference/t2_vga_sprite__icarus.json` regenerated. No spec,
reference RTL, test or held-out file changed. `freeze.py verify`: 86 units, 0 mismatches.

## v1.2 (2026-11-04, brief 06a4): the second-model review's blockers and cheap minors

The review of brief 06a3 (a second model, on the owner's instruction; see [OWNER_REVIEW.md](OWNER_REVIEW.md)) found five
blockers: three public, two held out. All five are fixed, each proven with the reviewer's alternative-but-correct design
(it failed on v1.1 and passes on v1.2), with the reference passing and every listed mutant and the trap checked again on
Icarus (Python 3.12.3, cocotb 2.0.1, Icarus 12.0). No held-out detail is published: the two held-out tasks are named in the
private repository only; here they appear as digests in `MANIFEST.json`.

| Blocker | Fix | Proof (v1.1 -> v1.2) |
|---|---|---|
| `scan_display` (`lib/bench.py`) rejected a dark digit whose anode is low; shared by `t1_bcd_updown`, `t1_lfsr_dice` and held-out tasks | a digit with every segment and DP off is dark, anode high or low; a digit that lights any segment still fails | tests passed, bcd_updown copy 5/9 -> 9/9 (the trap still fires); lfsr_dice copy 6/11 -> 11/11; the held-out users were checked privately |
| `t2_qspi_sfdp` required DQ0 = 0 in the dummy and read bytes, which spec.md never states | compare the opcode and address bytes and the byte count (4, 21); spec.yaml says DQ0 is a don't-care there (the flash ignores it, a MISO-echoing shift register is correct) | tests passed, MOSI-echo copy 3/5 -> 5/5; reference 5/5; mutants 9/9 |
| two held-out tasks (one display, one SPI transaction) | one through the shared helper plus a spec.yaml sentence; one by comparing fewer bytes | fixed, proven (detail in the private repository) |

Also in v1.2 (each recorded in its OWNER_REVIEW block):

- Tolerances widened: SCL high time 2Q to 2Q + 8 clocks (was + 4) in `t2_i2c_scanner`, `t2_i2c_cmd_master`, `t2_adt7420_alarm`
  (two-flop synchroniser plus 1-3 clocks of state and output latency); `t1_debounce_bank` settle latency n + 1 to n + 8
  (was n + 5).
- Wording and `assumptions` (what the task asks is unchanged): `t1_elevator_fsm` and `t1_press_classifier` and
  `t2_i2c_cmd_master` gain one sentence each in spec.md (LED[14] while moving; the status word; equal SCL halves);
  `t1_lfsr_dice`, `t1_pattern_sequencer`, `t2_sevenseg_marquee` gain `assumptions` entries; `t2_pdm_vu` NOTES corrected.
- Directed tests for stated-but-untested clauses: `t1_gray_stepper` `test_press_during_auto` (and mutant
  `press_restarts_prescaler`, killed); `t2_vga_sprite` `test_bounce_plain_step_and_bounce_off` (+1/-1 step, BOUNCE = 0
  holds still).
- Mutants re-written because the fix made them equivalent to the reference (a lit digit with a blank glyph is dark):
  `dark_digit_shows_zero` (`t1_lfsr_dice`), and two probe tasks' `upper_digits_lit` (private repository).
- Deferred to v2 (one line each in the OWNER_REVIEW blocks): reset after activity (bcd_updown); STEP write during a burst
  (lfsr_dice); zero-clock elevator transitions; SCL low-time duty (i2c_scanner); pdm_vu padding and CTRL race;
  spi_master_modes DIV wording and TXDATA width; vga_sprite (0,0)-after-reset bound; formal halves unscored.

Re-frozen: `lib/bench.py` and the shared-unit digests; the digests of the 14 public tasks listed above (all of
`t1_bcd_updown`, `t1_debounce_bank`, `t1_elevator_fsm`, `t1_gray_stepper`, `t1_lfsr_dice`, `t1_pattern_sequencer`,
`t1_press_classifier`, `t2_adt7420_alarm`, `t2_i2c_cmd_master`, `t2_i2c_scanner`, `t2_pdm_vu`, `t2_qspi_sfdp`,
`t2_sevenseg_marquee`, `t2_vga_sprite`), the two held-out tasks and two probe tasks; `benchmark/results/reference/<task>__icarus.json`
regenerated for the tasks whose tests changed. `freeze.py verify --private`: 86 units, 0 mismatches. Pool specs have no
reference RTL and are not run; their `scan_display` users (`p_bin2bcd`, `p_digital_clock`, `p_tennis_score`) are spec
units only.

## Shell fingerprint and amendments (2026-11-10, brief 15; before any scored run)

The test shell is a scoring dependency: every task build compiles `shell/rtl/*.sv` (`tools/run_task.py`) and every bench imports
`shell.host.protocol` and `shell.tests.uart_bfm` (`lib/bench.py`). It is also the agent's own working copy, so it can move on. Until now it
was outside the freeze (quality review 12, R2). Now:

- `GRADER_DEPS.json` records one SHA-256 over the eleven files a grader reads from `shell/` (the three packages' `__init__.py`,
  `host/protocol.py`, `tests/uart_bfm.py`, `rtl/*.sv`), the file list with each file's hash, and the newest commit that touched them.
  `freeze.py verify` fails if the shell it finds differs. The course tier has its own copy (`course/GRADER_DEPS.json`) and the v2 ledger a
  `shell_freeze` entry, all with the same value today.
- The agent may keep editing its own `shell/`. A scored run uses the frozen one: check out the commit named in `GRADER_DEPS.json` as a second work
  tree and point the grader at it,

  ```bash
  git worktree add /tmp/frozen_shell <last_changed_in_commit from GRADER_DEPS.json>
  FDA_GRADER_SHELL=/tmp/frozen_shell python3 benchmark/tools/run_task.py <task> --rtl <rtl dir>     # compiles and imports that copy's shell
  python3 benchmark/tools/freeze.py verify --grader-shell /tmp/frozen_shell                          # the copy is the recorded one
  python3 benchmark/tools/split.py verify --grader-shell /tmp/frozen_shell                           # same check against the v2 ledger
  ```

  `--grader-shell` and `FDA_GRADER_SHELL` take a repository root that holds `shell/` (or a `shell/` directory itself).
- A deliberate shell change is a new record: re-run `shell_freeze.py make` for v1 and course (a dated amendment in [AMENDMENTS.md](AMENDMENTS.md)) and
  `split.py shell-freeze --reason ...` for v2 (a new ledger entry; the old one stays in the chain).
- `run_task` compiles the shell's version of any module that both the shell and the design define, and names it in the result (brief 356, 2026-12-22; from
  2026-11-10 until then a design file named like a shell file was an error, and before that it was dropped silently).
  Its digest, `shared:tools/run_task.py`, is re-recorded in the manifest with the amendment.

Amendment of 2026-12-19 (SW0 remapped in three development tasks, brief 333): see [AMENDMENTS.md](AMENDMENTS.md); `freeze.py refreeze` re-recorded the three units.

Development-task amendments of the same date (spec clarifications, replacement and added mutants, added tests) are listed in
[AMENDMENTS.md](AMENDMENTS.md) with old and new unit digests; `freeze.py refreeze` re-recorded those units. No held-out unit was touched.

## Re-recording amended units in the private manifest (owner command)

`freeze.py make` regenerates every entry of the private manifest, held-out ones included, so it would accept a held-out change unseen. After a
dated amendment (the public manifests are updated with `refreeze`), use `refreeze --private-manifest` instead. It

- rewrites only the named public or `shared:` entries, with digests computed from the public files only (the same rule as the public `refreeze`);
- leaves every other entry byte for byte as it was (it refuses a manifest that is not in the form `make` writes, so a rewrite cannot change anything else);
- refuses any id that is not a public or shared unit of that manifest (held-out and probe ids, unknown ids), writing nothing;
- prints the old and new digest of each unit; `--dry-run` prints them and writes nothing.

The amendment of 2026-11-10 (brief 15; unit ids as in the "New hashes" table of [AMENDMENTS.md](AMENDMENTS.md)). Run from the repository root; dry run first:

```bash
V1="t1_bcd_updown t1_elevator_fsm t1_gray_stepper t1_pattern_sequencer t1_press_classifier t2_i2c_cmd_master t2_pdm_vu t2_spi_master_modes shared:tools/run_task.py"
python3 benchmark/tools/freeze.py refreeze $V1 --private-manifest <private>/benchmark_private/MANIFEST_full.json --dry-run
python3 benchmark/tools/freeze.py refreeze $V1 --private-manifest <private>/benchmark_private/MANIFEST_full.json

CO="c10_dds_sine c11_nco_mixer c12_adsr_envelope c12_nexys_pwm_audio c13_hough_lines c14_int8_dot_requant c14_systolic_matmul c15_rmsnorm_unit c15_softmax_unit c16_ntt_engine c9_median3x3 shared:benchmark/tools/run_task.py"
python3 benchmark/course/tools/freeze.py refreeze $CO --private-manifest <private>/benchmark_private/course/MANIFEST_full.json --dry-run
python3 benchmark/course/tools/freeze.py refreeze $CO --private-manifest <private>/benchmark_private/course/MANIFEST_full.json
```

Afterwards `freeze.py verify --private <private>/benchmark_private` (and the course one) should report 0 mismatches; the new digests printed must equal the ones in
AMENDMENTS.md. The v2 development tasks are not in these manifests (their record is the ledger).
