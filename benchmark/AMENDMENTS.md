# Amendments to frozen benchmark content

Dated entries. Each follows the eval-1 pre-registration style: "Amended <date> (planner, before any scored run)": the task, the reason (a quoted review
finding), the change and the new hash. Only **development** tasks are amended; no held-out unit, draw or split file is touched, and the v2 draw is not redone.
v1 and course units are re-recorded with `freeze.py refreeze`; v2 development tasks through a hash-chained `amend` entry in `v2/ledger.jsonl`.
Reviews: `reports/12_quality_review_area2.md` (planner repository), items R2, R5-R9, B2, Q2.

## 2026-12-26: p2_bram_rom (pilot), the order of the two backgrounds (brief 419)

**Amended 2026-12-26 (planner brief 419, under "Benchmarks do not block improvements").** Why: the request says the RAM must hold all zeros after the March test. The hidden spec (`results/227_requirements_readiness/pilot_hidden_specs/p2_bram_rom.md`,
which answers the agent's questions) ran the all-zero background and then the all-one background, which leaves the RAM all ones, while its own line before
says the RAM ends all zero. **The simulated customer's answer changes:** all-one background first, then all-zero. Both lines of the file are now true
together. The request and the board host check are unchanged. In one round-1 run the customer's answer led to a design that ends all ones.

What no earlier score includes: earlier pilot runs were answered from the old line. No published figure is rescored and no record is changed. This file is in no manifest, so there is no digest.

## 2026-12-26: t1_lfsr_dice, a press during a step burst (brief 419)

**Amended 2026-12-26 (planner brief 419, under "Benchmarks do not block improvements").** Why: the request says that each press of BTNC steps the LFSR and rolls. The hidden spec, reference and test threw away a press made during a STEP burst.
**The simulated customer's answer changes:** the press is held and rolls once, on the first clock after the burst. The hidden test accepts that and also a
design that rolls at once in mid-burst: the request says each press steps once and rolls, not when, and a burst lasts under 0.7 ms. It requires all
20,001 steps, one roll, and HISTORY, ROLLS and the display agreeing with ROLL. Changed: `ref/rtl/lfsr_dice.sv`; `hidden/acceptance.py`
(`test_press_lost_during_burst` is now `test_press_held_during_burst`, 11 tests as before); `hidden/mutants.yaml` (`press_in_burst_lost`,
`held_press_no_step`, 9 mutants to 11); `hidden/spec.yaml` (the roll rule and its assumption); `hidden/NOTES.md`. `spec.md` and `model.py` are unchanged.
Untested: a second press inside one burst (the reference holds one roll), a press on the clock of a SEED write (rolls on the next clock), and which state
a mid-burst roll is taken from (every face occurs inside a burst).

Checked under Icarus: the new test fails on the old reference; the reference passes 11/11; 11/11 mutants killed; a variant that rolls at once passes 11/11.

What no earlier score includes: any result on this task recorded before this date was graded on the old files. No published figure is rescored and no record is changed. The private manifest is not reachable from this session: the owner should run `freeze.py refreeze t1_lfsr_dice --private-manifest <private>/benchmark_private/MANIFEST_full.json` (dry run first). Digest re-recorded with `freeze.py refreeze t1_lfsr_dice`.

| Unit | Old digest | New digest |
|---|---|---|
| `t1_lfsr_dice` | `3092ca0935fdde6074f9a70f633d7fa8b1c058a1c6b6d2c2232219125dc680a9` | `d2f3f8d6ebaf16bc0c49ac13194fe32efd3c87c949a13d4d2a0f01098233807d` |

## 2026-12-26: t1_pattern_sequencer, reset of the entries and a pause's tick (brief 419)

**Amended 2026-12-26 (planner brief 419, under "Benchmarks do not block improvements").** Why: the request says CPU_RESETN resets everything; the hidden spec and reference kept the sixteen entries through reset. **The simulated customer's answer
changes:** reset clears them. And `test_pause_button` held the paused entry to the exact clock, which fails a design whose millisecond tick runs on while
paused, a difference no user can see; the request leaves it open. Changed: `ref/rtl/pattern_sequencer.sv`; `hidden/acceptance.py` (test
`test_reset_while_playing`, 11 tests to 12; the pause check allows one tick); `hidden/mutants.yaml` (`entries_kept_by_reset`, `pause_adds_two_ticks`,
10 mutants to 12); `hidden/spec.yaml` (reset effect, its assumption, expected resources); `hidden/NOTES.md`. `spec.md` and `model.py` are unchanged. The
customer's answer about the pause is unchanged.

Checked under Icarus: the reset test fails on the old reference; the reference passes 12/12; 12/12 mutants killed; a variant whose tick runs on while
paused passes 12/12.

What no earlier score includes: any result on this task recorded before this date was graded on the old files. No published figure is rescored and no record is changed. The private manifest is not reachable from this session: the owner should run `freeze.py refreeze t1_pattern_sequencer --private-manifest <private>/benchmark_private/MANIFEST_full.json` (dry run first). Digest re-recorded with `freeze.py refreeze t1_pattern_sequencer`.

| Unit | Old digest | New digest |
|---|---|---|
| `t1_pattern_sequencer` | `b3429f905b7c4d3c866766738be48ded8542980304288615a1015db9f7aa62ea` | `1fe1bd59b11e17aa0cb6282fd61c221d36efb52686a88ec0d76938c5e98025d4` |

## 2026-12-26: t1_elevator_fsm, a departure a few clocks after the door closes (brief 419)

**Amended 2026-12-26 (planner brief 419, under "Benchmarks do not block improvements").** Why: the hidden test required the car to leave on the very clock the door closes. The request does not say so and nobody at the board can see a few clocks,
so a state machine that passes through IDLE first failed 5 of 9 tests. Now a departure may follow the close by up to 4 clocks (40 ns; 1 % of the bench's
FLOOR_CYCLES); travel and door times stay exact. Changed: `hidden/acceptance.py`; `hidden/mutants.yaml` (`departs_late`, 16 clocks, 10 mutants to 11);
`hidden/NOTES.md`. Reference, `model.py`, `spec.yaml` and `spec.md` are unchanged, and so is the customer's answer.

Checked under Icarus: the reference passes 9/9; 11/11 mutants killed; a variant with one idle clock passes 9/9.

What it means for the two scored rounds: in each, the one run of this task passed its own gates and failed the hidden tests (4 of 9) on this clock alone; its kept design passes 9 of 9 now.
Without this fault of the test the count of runs that pass their own gates and every hidden test would read 8 and 7 of 16, not 7 and 6. That counts this mend alone: with all the corrected tests of 2026-12-26, run on the kept designs in one simulator, it would be 6 and 5 ([record](../results/419_hidden_specs/README.md)). The recorded counts stand.

What no earlier score includes: any result on this task recorded before this date was graded on the old files. No published figure is rescored and no record is changed. The private manifest is not reachable from this session: the owner should run `freeze.py refreeze t1_elevator_fsm --private-manifest <private>/benchmark_private/MANIFEST_full.json` (dry run first). Digest re-recorded with `freeze.py refreeze t1_elevator_fsm`.

| Unit | Old digest | New digest |
|---|---|---|
| `t1_elevator_fsm` | `8fd5552b40749003d0fd7b4812ca19c371f4b4f8b2cd92c7c72c291802806868` | `7614de52e832c5d4f65fd9233df2f8d5aaa1462a97695a0689d86fb7b7ed61eb` |

## 2026-12-26: t2_pdm_vu, a block exactly as loud as the peak (brief 419)

**Amended 2026-12-26 (planner brief 419, under "Benchmarks do not block improvements").** Why: "a peak value that holds for a while after a loud block" can be read as restarting the hold on an equally loud block or not. The hidden bench held
a design to the second, when it reached the case at all: in a full run the two loud blocks of its peak test differed by one sample and the case did not
arise (it did when the test ran alone). Both readings are now accepted, and the case is always reached. Changed: `hidden/model.py` (the reading is a
parameter); `hidden/acceptance.py` (a design must follow one reading in every check; the loud blocks are padded by 8 samples);
`hidden/mutants.yaml` (`equal_block_long_hold`, 9 mutants to 10); `hidden/NOTES.md`. Reference, `spec.yaml` and `spec.md` are unchanged, and so is the
customer's answer.

Checked under Icarus: the reference passes 6/6; 10/10 mutants and the trap killed; a variant that restarts the hold on an equal block passes 6/6. A limit
the bench had before and keeps: a register read may match the model one block either way, so a hold one block short can pass.

What no earlier score includes: any result on this task recorded before this date was graded on the old files. No published figure is rescored and no record is changed. The private manifest is not reachable from this session: the owner should run `freeze.py refreeze t2_pdm_vu --private-manifest <private>/benchmark_private/MANIFEST_full.json` (dry run first). Digest re-recorded with `freeze.py refreeze t2_pdm_vu`.

| Unit | Old digest | New digest |
|---|---|---|
| `t2_pdm_vu` | `66177476f88de6c6b0c44b7e89d50003b1a373c4f427f7a1bf907a87705c41ca` | `5f577c53eeb4c58074720d3201c4be1ce3633f03f3f85337e27e0849c6e2e3d8` |

## 2026-12-26: t1_gray_stepper, a press and an automatic step on one clock (brief 418)

**Amended 2026-12-26 (planner brief 418, under "Benchmarks do not block improvements").** Why: the request says that exactly one LED changes on
every step, that a press during automatic mode gives one step of its own, and that the automatic steps carry on exactly the set rate apart. When a
press and an automatic step fall on one clock only two separate steps meet all three. No hidden test made the two coincide, so a design that
changed two LEDs at once, or lost the press, passed every test; the reference itself lost the press (`step = press || astep`) and the hidden
`spec.yaml` said one step only. Changed:

- `hidden/acceptance.py`: test `test_press_on_automatic_step` added (9 tests to 10). It uses only the pins and the shell and accepts either order.
- `ref/rtl/gray_stepper.sv`: the press is held until the next clock without an automatic step or a BIN write.
- `hidden/mutants.yaml`: `coincident_press_lost` and `coincident_double_step` (9 mutants to 11).
- `hidden/spec.yaml` (which answers the agent's questions): two steps on that clock, not one; BIN write against a press's step left unsaid and untested.
- `hidden/NOTES.md`. `spec.md` is not changed: agents get the same request as before.

Checked under Icarus: the reference passes 10/10; 11/11 mutants killed (the two new ones by the new test alone);
`benchmark/results/reference/t1_gray_stepper__icarus.json` re-written. What no earlier score includes: any result on this task recorded before
this date was graded on 9 tests, none of which put a press on an automatic step, so a pass does not show the behaviour, and an agent that asked
about that clock was told one step only. No published figure is rescored and no record is changed. Digest re-recorded with `freeze.py refreeze
t1_gray_stepper`. The private manifest is not reachable from this session: the owner should run `freeze.py refreeze t1_gray_stepper
--private-manifest <private>/benchmark_private/MANIFEST_full.json` (dry run first).

| Unit | Old digest | New digest |
|---|---|---|
| `t1_gray_stepper` | `195a637fc30b76a940d830234ef860c380dc37c881c6087ae22da7578cf36038` | `8c1dfb6f36366f9776122e1a40195687b5ca8325488b0a3645f46050cecad50c` |

## 2026-12-19: SW0 remapped in three development tasks (brief 333 restart)

**Amended 2026-12-19 (owner decision "Remap to another switch", brief 333, before the success-rate set; no scored run of these tasks exists
since the 2026-11-10 amendment).** Why: the owner's rule is that no run may use SW0 (a board interlock of another lane), and three development
tasks read it: `t1_bcd_updown` (SW[1:0]), `t1_elevator_fsm` (SW[3:0]) and `t1_debounce_bank` (all sixteen switches). Remapped, behaviour unchanged:

- `t1_bcd_updown`: the step switches are SW[2:1] (SW[1] the low bit; same encoding 00 = 1, 01 = 2, 10 = 5, 11 = 10).
- `t1_elevator_fsm`: floor k is called by SW[k+1], so SW[4:1].
- `t1_debounce_bank`: the board has only sixteen switches, so the bank cannot keep sixteen switch inputs without SW0. Input 0 of the bank is now
  the centre button BTNC (pin N17, already in the master XDC), inputs 1 to 15 are SW[15:1]; widths, registers, counts, LED[15:0] and the debounce
  rule are unchanged. This goes one step beyond "another switch" and is flagged to the planner.

Changed in each: `spec.md` (what the agent sees), `hidden/spec.yaml` (ports, pins, behaviour text), `hidden/bench.yaml` phrase where it quoted the
old wording, `hidden/acceptance.py` (drives the new pins; the model is unchanged), `ref/rtl/*_top.sv`, and for the lift `hidden/selfcheck.py`'s
comment. No model, mutant, trap or grader changed. Checked: reference passes under Icarus (11/11, 9/9, 9/9 tests); every mutant killed (9/9, 8/8,
10/10) and the traps still fire (`check_task.py`; `benchmark/results/reference/*.json` re-written). Other development tasks: only
`t1_gray_stepper` reads a switch, SW[15]; no other development task and no pilot names SW0. The held-out tasks were not opened, so whether one
reads SW0 is not known (note only). The private manifest (`MANIFEST_full.json`) is not reachable from this session: the owner should run
`freeze.py refreeze t1_bcd_updown t1_debounce_bank t1_elevator_fsm --private-manifest <private>/benchmark_private/MANIFEST_full.json` (dry run first).

| Unit | Old digest | New digest |
|---|---|---|
| `t1_bcd_updown` | `826ae6443a7a0647936f53ca04a2ebd57429994ca846c5ad720be7505ac84dab` | `5bf30a099d6181618259b3e520f7931541b633e8e6be70f7d3f29cc8ff2bbc77` |
| `t1_debounce_bank` | `fd3232ff3a077bb8d4720b8e2ff534d05078c3fcd9503302989cc2dfca168450` | `630b8950dccac6ece67c41ea4be3fd46ad1e44bf0c23de337218f3fc62a2060a` |
| `t1_elevator_fsm` | `944a56ad22c0d171083e561b722e3042129d51574c6033d5517c2496c5ed5382` | `8fd5552b40749003d0fd7b4812ca19c371f4b4f8b2cd92c7c72c291802806868` |

## 2026-11-14: Claude Code 2.1.321 and the DOC step's wording (request golden re-pin, brief 80)

**Amended 2026-11-14 (planner brief 80 under "Benchmarks do not block improvements").** What: the agent's Claude Code arm accepts CLI
2.1.321 (`ACCEPTED_CLI`, hashed as `arm_constants`) after the tool-text check (89 successful tool results, none without text, 33 of them
read_file); and `agent/graph/document.py` DOC_SYSTEM says the specification and architecture were approved automatically with no human
review (no longer "by a model": the interview oracle only answered the questions) and describes two gaps the flow now finds
(`seg_bit_order`, `simulated_parameters`). Only `arm_constants` and `doc_system` changed; no role prompt, tool, task, grader, test or
split changed.

Re-recorded: the request golden `agent/tests/fixtures/b80_request_golden.json` (one deliberate re-pin; `b70_request_golden.json`
stays as history). Not comparable on request text: DOC steps recorded before this date (the three runs in `results/68_agent_docs/` were
documented again with the new prompt).

## 2026-11-13: the DOC step's prompt (request golden re-pin, brief 68F)

**Amended 2026-11-13 (planner brief 68F, after the independent re-review of the three agent-written handovers; eval-1 was
stopped with no score, so no comparison is lost).** What: `agent/graph/document.py` DOC_SYSTEM now tells the Designer to answer
from the files before it writes an open question (the build's full source list, shared shell files included, is in its prompt),
to count latencies and rates from the RTL, to state masking and priorities, to say when cover properties and functional bins
disagree, and to make re-measuring a required (not necessarily first) next step for a build from an earlier Vivado release, and to state automatic approval, a debug build never attempted, and seven-segment bit order. (Re-pinned a second time on the same date, brief 68F round two.) Only the DOC step's request
changed (`doc_system`); no role prompt, tool, task, grader, test or split changed, and no eval-1 request path differs.

Re-recorded: the request golden `agent/tests/fixtures/b68f_request_golden.json` (one deliberate re-pin; `b68_request_golden.json`
stays as history). Not comparable on request text: DOC steps recorded before this date (the three runs in
`results/68_agent_docs/` were documented again with the new prompt).

## 2026-11-14: the check suite tool offered to the Designer (request golden re-pin, brief 71)

**Amended 2026-11-14 (brief 71, under "Benchmarks do not block improvements").** What: the agent tool registry gained
`check` (the check suite, `flow/checks`; registry schema 1.12.0, `agent/tests/fixtures/tool_schemas.json` regenerated).
The Designer is offered `check` at stages 1 to 9 and the brief 56A `gt_plan` tool at stages 1 to 3
(`agent/graph/stages.py`, `FLOW_TOOLS` in `agent/graph/run.py`), and the rtl prompt has a few lines on `check`. Why: the
owner asked for checks behind one tool the Designer can call without spending its own context. No task spec, reference
RTL, test, mutant, grader or split changed; the Modeller's and the Verifier's requests are unchanged.

Also new for builds made after this change: `flow/build.tcl` writes the reset netlist scan and report_control_sets after
synthesis, and `flow/gates.py` adds the gate `post_synth_resets_clean` for such builds (FDA-HDL v1.1 HDL-RST-01..05).
A design with an asynchronous reset outside a synchroniser, a reset in two polarities, a reset crossing domains without
a synchroniser, or a LUT driving an asynchronous reset now fails the post-synthesis stage. Builds recorded before the
change have no scan and keep their gate outcomes (replayed: results/71_check_suite/replay.json).

Re-recorded: the request golden `agent/tests/fixtures/b71_request_golden.json` (one deliberate re-pin; earlier goldens stay
as history). Not comparable on request text: agent runs recorded before 2026-11-14.

## 2026-11-14: AXI4-Lite interface profiles in the text sent to models (request golden re-pin, brief 73)

**Amended 2026-11-14 (planner decision in brief 73 under "Benchmarks do not block improvements").** What: the Clarifier's
prompt has a paragraph on the AXI4-Lite interface profile, which spec.yaml `interfaces: {axi_lite_profile: house |
amd_compatible | strict}` chooses (when to pick each: `amd_compatible` when software already written for AMD IP will drive
the block, `strict` for bring-up, safety or verification-heavy work, `house` otherwise); the Designer's prompt has two
sentences on it and the new check name; the `check` tool's name list gained `axi_profile` (registry schema 1.12.1,
`agent/tests/fixtures/tool_schemas.json` regenerated). Changed: `agent/graph/run.py` PROMPTS, `agent/core/tools.py`
CHECK_NAMES and the tool description, `agent/core/registry.py` SCHEMA_VERSION. No task spec, reference RTL, test, mutant,
grader or split changed; the Modeller's and the Verifier's requests are unchanged.

Re-recorded: the request golden `agent/tests/fixtures/b73_request_golden.json` (one deliberate re-pin; earlier goldens stay
as history). Not comparable on request text: agent runs recorded before 2026-11-14 (brief 73).

## 2026-11-14: the Designer's reset rules in the text sent to models (request golden re-pin, brief 70)

**Amended 2026-11-14 (planner decision in brief 70 under "Benchmarks do not block improvements"; owner rule of 2026-11-13, "Follow
AMD's design recommendations; resets are synchronous").** What: the Designer's prompt states the reset rules: follow AMD's design
recommendations (UG949); resets are synchronous, an asynchronous reset only in a reset or CDC synchroniser or where an external
device's reset is asynchronous; reset only what needs it; one polarity per reset inside the design (`aresetn` at AXI ports, active high
inside, inverted once); the DSP and block-RAM registers take a synchronous reset or none and no asynchronous register or logic drives
their reset pins. Changed: `agent/graph/run.py` PROMPTS["rtl"] only. No task spec, reference RTL, test, mutant, grader or split changed;
the clarify, Modeller and Verifier requests and the tool registry are unchanged.

Re-recorded: the request golden `agent/tests/fixtures/b70_request_golden.json` (one deliberate re-pin; earlier goldens stay as history).
Not comparable on request text: agent runs recorded before 2026-11-14 (brief 70).

## 2026-11-13: role names in the text sent to models (request golden re-pin, brief 68 C)

**Amended 2026-11-13 (planner decision in brief 68 under "Benchmarks do not block improvements"; eval-1 was stopped with no
score, so no comparison is lost).** What: the text sent to models names the roles as the site and docs have since brief 67:
the Modeller, the Verifier, the Designer and the Clarifier, "reference model" for "blind model", and never "implementer".
Changed: `agent/graph/run.py` PROMPTS, CONVENTIONS ("Tests (Verifier)") and HW_FORMAT; `agent/graph/contract.py`
MODEL_CONTRACT; the `bringup` tool description in `agent/core/tools.py` (registry schema 1.11.1,
`agent/tests/fixtures/tool_schemas.json` regenerated); `agent/graph/spectest.py` ROLE_SYSTEM and TRIAGE_SYSTEM. New: the DOC
step's prompt (`agent/graph/document.py` DOC_SYSTEM, hashed as `doc_system`). No task spec, reference RTL, test, mutant,
grader or split changed.

Re-recorded: the request golden `agent/tests/fixtures/b68_request_golden.json` (one deliberate re-pin; the earlier goldens
stay as history). Not comparable on request text: agent runs recorded before 2026-11-13 (they belong to the earlier goldens).
Historical fixtures (`flow/tests/data/run_*`, `flow/tests/fixtures/trace53`) are unchanged.

## 2026-11-12: shell protocol 1.1, the BUILD_ID register

**Amended 2026-11-12 (owner: "don't be held back by benchmarks" at this stage; house rules, "Benchmarks do not block
improvements"), shell freeze.** What: the test shell gains a read-only register **BUILD_ID at 0x05**, the bitstream's
USR_ACCESS word read through the `USR_ACCESSE2` primitive (`SIM_BUILD_ID` in simulation, default 0); `SHELL_VERSION` becomes
`0x00010001`; 0x05 now answers OK on a read and READ_ONLY on a write (it was BAD_ADDRESS); 0x06-0x7F stay reserved. Why: the
board flow can then check, over the UART, that the bitstream on the board is the one its build manifest describes. Files:
`shell/rtl/fpga_shell.sv`, `shell/rtl/shell_core.sv`, `shell/host/protocol.py` (and, outside the fingerprint, the model, the
host driver, PROTOCOL.md and the shell tests). The window (0x80-0xFF), the frames and the timing are unchanged, so no task's
spec, reference RTL, test or mutant changed. The task specs still cite PROTOCOL.md 1.0 on purpose: 1.1 only adds 0x05,
outside the window, so they are unaffected.

Re-recorded with the repository's tools:
- `benchmark/GRADER_DEPS.json` and `benchmark/course/GRADER_DEPS.json` (`shell_freeze.py make`), and a new `shell_freeze`
  entry in `v2/ledger.jsonl` (`split.py shell-freeze`): shell fingerprint `80ef214e...` -> **`b70ca608e445f8d567e2fb45fd1911e89d06d67ee1702b0c1f728ebaabc21f87`**,
  last changed in commit `8e971392667615a662b48fb4c86e6bc60769faaf`. The splits themselves are unchanged (`split.py verify` passes).
- The request golden: `agent/tests/fixtures/b54b_request_golden.json`. The tests role reads the shell's PROTOCOL.md and
  host driver, so `plan_tests_*` and `cli_argv_tests_*` differ from the newest earlier golden (brief 59A); nothing else does.

Not comparable: results graded with the 1.0 shell (fingerprint `80ef214e...`; everything recorded before 2026-11-12,
including eval-1). They stay as recorded.
To re-grade one exactly as it was, check out the earlier commit as a frozen shell (`--grader-shell`, see FROZEN.md).

## 2026-11-10: shell fingerprint, spec gaps, mutants (brief 15)

**Amended 2026-11-10 (planner, before any scored run), shell freeze.** Reason (R2): "the shell is a scoring dependency that can [change]": `shell/rtl/*.sv`,
`shell/host/protocol.py` and `shell/tests/uart_bfm.py` were outside every freeze. Change: `GRADER_DEPS.json` (v1), `course/GRADER_DEPS.json`, and a
`shell_freeze` ledger entry (v2), all recording shell fingerprint **`80ef214ea18ffbc307d844fde59e2ae50fa835dfcb0d16f3262571278e941555`** over these 11 files:

```
e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855  shell/__init__.py
e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855  shell/host/__init__.py
e279ed19af201294ba75ab3e3c3c28e2c3809d0b93d9244075451765286f7e6f  shell/host/protocol.py
c1a5d9551c5c173b5dc65a1cc3c01a00b184d9d187e2a22e8c80b3a616b8bbb1  shell/rtl/fpga_shell.sv
1beca829ea724f3a4eb1e7cf3688d8e0f26706c8f89810730672306ba66e0815  shell/rtl/reset_sync.sv
4956b6380ebf052984d598942bea4e70c6c379b9683cae40f78076dd60093d39  shell/rtl/shell_core.sv
9103308bbb71cd224d958c434bddd7b3bd2647d49cc8e718df0c6acba49509ba  shell/rtl/sync2.sv
df36889737e1714453c29b4efb1134e3bed54be50be3f31b18d51e929711df49  shell/rtl/uart_rx.sv
ccc19a6bd09120d11b9258452eb93a9a0f8fd5852fd4badacce549ef6e38b358  shell/rtl/uart_tx.sv
e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855  shell/tests/__init__.py
ce027cf2652e5aa710bec9c43e3d112e79660279b9b8005b980a86ce9cc8faab  shell/tests/uart_bfm.py
```

`freeze.py verify` and `split.py verify` fail on a different shell unless `--grader-shell DIR` names a frozen copy; usage in [FROZEN.md](FROZEN.md). `run_task.sources()` now
raises on an agent file whose name equals a shell file. The shell hash is newest-changed in commit `1bb13681d6a89d77ce1451c0964bb42e96a239fd`.

**Amended 2026-11-10 (planner, before any scored run), spec clarifications.** Where a hidden test checks something the spec left open, the requirement is added to spec.md and the test stays.

| Task | Review finding | Added to spec.md |
|---|---|---|
| `v2_a_tick_gen` | R6: "hidden test requires reset DIV = 8 and a generator that runs from reset; spec.md never says so"; R7: LED[1] "flips on the same clock edge" | "CPU_RESETN resets everything: N goes back to 8 and the ticks run from then on ... and the tick count goes to zero"; LED[1] "changes on the same clock edge on which LED[0] goes high, not a clock earlier or later" |
| `v2_a_seq_detect` | R7: "requires LED[0] exactly two clocks behind the input ... no latency or synchroniser depth is stated" | "I expect it through two flip-flops first, and LED[0] to light two clocks after the edge that takes in the pattern's last bit" |
| `t1_gray_stepper` | R8: "enforces that a button press does not move the automatic step grid ... spec.md says only 'Buttons still work in automatic mode'" | "a press gives one step of its own and does not disturb the automatic ones, which carry on exactly the set rate apart" |
| `t1_bcd_updown` | Q2: WRAPS width "never tested" | "a single byte is plenty, so after 255 that count can go round to zero", with a test and a mutant |

**R9 (gray stepper "proved"), decision: the spec wording changed, no formal check was added.** The grader has no formal stage, and SymbiYosys/Yosys are not installed on the
planner machine, so a formal result could not be checked here. The simulation test `test_every_transition_one_bit` already drives all 1024 steps in each direction, so spec.md now asks for
exactly that ("checked on every step of the whole count, in both directions, not just on a few"); REQ-01/02 are `proof: [simulation]`. The reference's `ifdef FORMAL` assertions stay. A separate
formal result in CI is a possible follow-up.

**Not done, and why.** Q2 "clear wins over a match on the same clock" (`v2_a_seq_detect`): spec.md does not say it, and a test would need a UART write landing on a given clock of a
one-clock match, which the shell's timing does not let a bench aim; a mutant without a killing test would break the rule that every mutant is killed. Left as a deliberate gap.

**Amended 2026-11-10 (planner, before any scored run), mutants.** B2: `c16_ntt_engine` `forward_scaled` "does not compile" (dangling `else`); replaced by an edit of both lines, killed by
`test_forward_random` and `test_forward_edge_polynomials`; `KNOWN_BUILD_KILLS` is now empty. R5: every development task whose reset/ID test killed no mutant (21 tasks) gained one "this register is not reset" mutant
(listed below); each is killed by `test_identity_and_reset` (the `t1_bcd_updown` ones by the new `test_reset_after_activity`). Q2: `v2_a_sat_add` `led_wrapped_sum` (LED shows the wrapped sum). In Icarus an unreset
register starts as X and the test's read of it fails; the `t1_bcd_updown` mutants hold the old value, so they need the new reset-after-activity test.

## 2026-11-12: `c13_hough_lines` reference timing on Vivado 2026.1

**Amended 2026-11-12 (planner, owner approval 2026-11-12: "Approve the c13 benchmark amendment, apply the fix"; before any scored run), `c13_hough_lines` (course tier C13, development).**
Reason: on Vivado 2026.1 the whole-board reference misses 100 MHz (WNS -0.166 ns; +0.013 ns on the earlier release). The critical path runs from the angle counter `k` through the cosine/sine table into two 9 x 9 multiplies built from LUTs and carry chains, the add and the `>>> 7`, into `rho_r`: 10.17 ns, 13 logic levels, all in one stage.
Change: `ref/rtl/hough.sv` splits that stage in two registered stages (table entries, then the two products), so `busy` stays high two clocks longer; the arithmetic is unchanged. Acceptance still passes 5/5 unchanged and all 8 mutants are killed (run with `check_task.py`).
Affected: `ref/rtl/hough.sv`; `hidden/mutants.yaml` (`no_rounding` re-anchored on `px_r + py_r + 64) >>> 7)`, the same rounding term); the unit digest in `MANIFEST.json` (`df6e2378...` -> `28bd5a2de19c740868482995c1de7a67c6205994ee1577e01e70f073679801a9`); `hidden/reference_qor.md` (new 2026.1 numbers, [results/61_c13_amend_2026_1](../results/61_c13_amend_2026_1/)); the published copy `site/public/problems/c13_hough_lines/hough.sv`. `GRADER_DEPS.json` and `split.yaml` are unchanged. The private manifest entry is for the owner to re-record (`freeze.py refreeze c13_hough_lines --private-manifest ...`).
Comparability: no scored run of this task is recorded in the repository, so no earlier result is affected; a later scoring sees a reference that is two clocks slower per vote.

## 2026-11-14: `shared:lib` gains `audio_bench.py` (brief 78)

**Amended 2026-11-14 (planner-approved dated amendment of shared bench code; before any scored run of the new tasks), `shared:lib`.** Reason: the domain-O audio tasks (`v2_o_*`) import a shared helper for the I2S slot geometry, a register-window environment and a wrapper that holds several copies of a design with different parameters. Change: one new file, `benchmark/lib/audio_bench.py`; no existing file in `benchmark/lib` changed. Digest of the unit re-recorded in `MANIFEST.json` (`freeze.py refreeze shared:lib`) and in `course/MANIFEST.json` (`shared:benchmark/lib`). Comparability: no earlier task imports the new file, so no earlier result is affected. The private manifests list the same shared unit; their entry is for the owner to re-record. The static quality test also accepts a wrapper testbench as a task's toplevel (`bench.yaml` `wrapper:`).

## 2026-11-14: family re-draw of the domain-O audio tasks (brief 83)

**Amended 2026-11-14 (planner rule, agent_learning_strategy section 12: splits are drawn by task family; before any scored run).** The hardened leak guard
(`benchmark/tools/task_leak.py`, comment-, string- and identifier-insensitive) found that the six `v2_o_*` tasks share benches, tops, test
skeletons and spec text above its threshold (for example `v2_o_gain_ramp` and `v2_o_rms_meter`: a shared bench file at 0.50 and 366 shared
windows; the whole-path task `v2_o_audio_path` shares with every block task). They are one family, so the family is drawn as a unit. The
original draw had held out `v2_o_rms_meter` (cell O/T1) and `v2_o_i2s_rx` (O/T2); both moved to development through two `move` entries that
carry the held-out manifest hash the draw recorded (`split.py move-dev --manifest`), so all six are development tasks and domain O has no
held-out task. Files, hidden tests, manifests and check results of the two tasks are unchanged and now public. Not comparable: nothing
(no scored run of any domain-O task exists). The draw itself is not redone and no other task changes.

## 2026-11-15: domain E (UDP endpoint) drawn by task family (brief 82R, replaces the 2026-11-14 block draw of brief 82)

**Amended 2026-11-15 (planner-approved re-draw before any scored run).** Reason: brief 82 drew its six domain-E tasks by blocks of three under the old line-text leak guard, and reached "0 hits" partly by a unique trailing comment on every code line. The hardened guard (brief 83, `benchmark/tools/task_leak.py`) ignores comments and identifiers and found real overlap inside the project (`cmd_parser` ~ `udp_endpoint`, score 0.32, 246 shared windows), so rule 12 (splits are drawn by task family) applies. The earlier 82 branch (`b82-udp-endpoint`) was never merged and its ledger entries were never on main; this change is a fresh submit and draw on current main, not a move.

Changes: (1) the padding comments were removed from every reference RTL and hidden Python file, the per-line YAML comments and the nonsense words in task headers; the mutants' `find` strings were edited to match; (2) the `v2_e_tlm_pacer` wrapper testbench was restructured (a lane module, `logic` declarations, positional connections) after a 0.50 hit against the public task `v2_o_rms_meter`; (3) a review fix round added checks to `v2_e_cmd_exec` (a telemetry start with period 0 keeps a period set earlier) and `v2_e_tlm_pacer` (a request written while off leaves the period in force alone; a 1100-tick period) and one clause to `v2_e_udp_endpoint/spec.md` (the telemetry uptime includes the tick that made the frame due); (4) the six tasks were submitted with `split.py submit --defer-draw` in the order crc32_unit, cmd_parser, tlm_pacer, resp_builder, cmd_exec, udp_endpoint, all in cell E/T2 (a family cannot span two cells), and one `family_draw` entry was appended (group `ladder-3`). Families: `command_path` (cmd_parser, cmd_exec, udp_endpoint), `crc32_unit`, `tlm_pacer`, `resp_builder`, all eligible. `shared:lib` digests (both manifests) re-recorded for `net_bench.py`. `site/export.py` now counts `family_draw` entries in the catalogue cells (this also corrects the cell counts of the brief 79 family draws).

Comparability: no scored or agent run exists for any domain-E task, so no earlier result is affected.

## 2026-11-19: the `check` tool gains `constants` and `stale` (brief 106)

The Designer's `check` tool (offered at stages 1 to 9) lists two more checks, so `check names=["all"]` runs them: `constants` (the
shell design ID derived from the spec's quoted string, spec identity words, the board clock period) and `stale` (build and simulation
evidence whose inputs changed since it was made). The tool schema is 1.17.0 and `agent/tests/fixtures/b106_request_golden.json` is the new
golden (only `tool_registry` differs from the brief 104 golden). Agent runs before this change belong to the earlier golden and are not
comparable on the Designer's tool list. No benchmark task, reference or grader changed.

## 2026-12-22: a module the grader also supplies, and a bench that never ran (brief 356)

**Amended 2026-12-22 (planner brief 356, under "Benchmarks do not block improvements").** Reason: an agent's design for `t2_qspi_sfdp` was recorded as failed with no
test run. It carries its own simulation stand-in for `STARTUPE2`, the bench supplies one too (`lib/sim/STARTUPE2.v`), and Icarus refuses two modules of one name. With the
stand-in taken out of a copy, all 5 hidden tests pass.

Changes, all in `tools/run_task.py` unless named:

1. When a design defines a module that a grader file also defines (the test shell, a stand-in in `lib/sim`, the bench wrapper), the grader's is compiled and the design's is
   left out of a copy of its file; the other modules of that file are still compiled. `replaced_modules` in the result names each one. So a design's stand-in for a module the
   grader supplies can never make a test pass. This replaces the 2026-11-10 rule that refused a design file named like a shell file: the clash is now settled per module.
2. The result has a `grade`: `passed`, `failed` or `not graded` (exit code 0, 1 or 2). `not graded` means no test ran and the design was not shown to be at fault; `reason` says
   why. A design whose own RTL does not compile, or that lacks the top module or a port the task names, is still `failed`, with `design_fault`.
3. `tools/check_task.py`: a mutant whose bench never ran is not counted as killed.

No task, test, model, mutant, wrapper, stand-in or held-out file changed, and no split. No public reference design defines a module the grader supplies, so no reference or
mutant result changes. Re-recorded with `freeze.py refreeze` (v1 and course manifests list the same two files):

| Unit | Old digest | New digest |
|---|---|---|
| `run_task.py` (`shared:tools/run_task.py`, course `shared:benchmark/tools/run_task.py`) | `5647e625d764329530fc6a13acdd4619e9c5ad69b8aeaff2e9945fb32181cd9c` | `54205180a3751c5a622ab6810be3efba103471451713f4b0fb380650bd00f61e` |
| `check_task.py` (`shared:tools/check_task.py`, course `shared:benchmark/tools/check_task.py`) | `78615d0a8183cc18d89986c9f26885edea63a05881ce36aa3a841fe0a84bc7ee` | `3a73b843c039e9d0a1747f9ef30c1b8ae030175783ebf654c12e774dbe8b6704` |

The private manifests list these two shared files as well; their entries are for the owner to re-record (`refreeze --private-manifest`, see [FROZEN.md](FROZEN.md)). No
private file was read or written.

Comparability: a result with every test passed or some failed is unchanged. A result recorded with `built: false` before this date may be a clash and not a design fault; such
records stand as they were made and are not rescored.

## New hashes

v1 and course units (SHA-256 of the unit's sorted file lines, as in MANIFEST.json):

| Tier | Unit | Old digest | New digest | Change |
|---|---|---|---|---|
| v1 | `t1_bcd_updown` | `fa39506fb33cd5b0f0a89382760e58d9ca769d84b4bc34f6ff5af69028528238` | `826ae6443a7a0647936f53ca04a2ebd57429994ca846c5ad720be7505ac84dab` | spec.md: the wrap count is a single byte (goes round after 255); tests `test_wrap_count_is_a_byte`, `test_reset_after_activity`; mutants `wraps_nine_bits`, `count_survives_reset`, `wraps_survive_reset`; NOTES.md |
| v1 | `t1_elevator_fsm` | `c4a5e57dbcfb23f8c98b7b93547cfd6104677d8ade67365b7e1408b17446c204` | `944a56ad22c0d171083e561b722e3042129d51574c6033d5517c2496c5ed5382` | mutant `pend_not_reset` |
| v1 | `t1_gray_stepper` | `b496053e45b566c714bf895b229da7d0703cd33ba6eca40f5b15c7249ba06128` | `195a637fc30b76a940d830234ef860c380dc37c881c6087ae22da7578cf36038` | spec.md: press during automatic mode (R8) and `proved` replaced by `checked on every step of the whole count, in both directions` (R9); bench.yaml phrase; spec.yaml REQ-01/02 proof [simulation]; NOTES.md. Tests and mutants unchanged |
| v1 | `t1_pattern_sequencer` | `266152b0d23234f12a6e347ce5cbb4a79f1520dfd10893cac48902dc5b9eb540` | `b3429f905b7c4d3c866766738be48ded8542980304288615a1015db9f7aa62ea` | mutant `run_not_reset` |
| v1 | `t1_press_classifier` | `01c15aa8a917608a3e2f07da239b2a126495a609afbe7c271f120dc13d8fd8c0` | `dc297e5a0b6d1da2085876be45975122ae9ab537890526085eb65bb3ba5653d6` | mutant `short_cnt_not_reset` |
| v1 | `t2_i2c_cmd_master` | `f3cc809a068ff1e5b27210353a894d0e20c5a8e21b0dd9613789a59aaa0dd575` | `c8e112682bfe8ab33ad6e56c12ba8685d8459ef9fcade24137156f201de64a31` | mutant `scl_oe_not_reset` |
| v1 | `t2_pdm_vu` | `1d2521124ec66ae1bdfd1d9f6dcb9b9c12a7c0189933373bae5cfae7c4dc7f09` | `66177476f88de6c6b0c44b7e89d50003b1a373c4f427f7a1bf907a87705c41ca` | mutant `hold_set_not_reset` |
| v1 | `t2_spi_master_modes` | `909059ec82635e94860c72048d132b94d2ad891c52823a0455600a9151bf7c3c` | `b9c80d3e5c92b0906aba1c97ced96cd8fadb31fbf1bbd69711ec3ed47b4bd6d4` | mutant `rxd_not_reset` |
| v1 | `shared:tools/run_task.py` | `8872d7a1012ea2c225b296aa39f6fb914589fd6b9d148a7f755c84d64b7a438d` | `5647e625d764329530fc6a13acdd4619e9c5ad69b8aeaff2e9945fb32181cd9c` | a file named like a shell file is an error; `FDA_GRADER_SHELL` |
| course | `c10_dds_sine` | `047f07096adb3b38a3bc1e55fa34c2912549dec19d947c8ccb8b4e5440a2d6e4` | `cd7402ad4742d4a34d1637f42b6c9598d085987b006d904319a561f06566e927` | mutant `fw_r_not_reset` |
| course | `c11_nco_mixer` | `14b7d251f59af283f2f57fa252a49f88feeb246ef95c9dd39c497d6ecf63bf7a` | `e459be870952870d564b1fa392b5bbcaa2e4c3ac0a052ebbafefa594dfd47b4c` | mutant `fw_r_not_reset` |
| course | `c12_adsr_envelope` | `045da56b53f3aa8b7cd3ff500deb8c53a2406730153aad61259dc727e87306b8` | `c322652dd81000b67f79c6ee9cec3eae409ead148a221a85a4020e74edd12ab0` | mutant `level_not_reset` |
| course | `c12_nexys_pwm_audio` | `f30a4c50c2e8f5d696fd04aa5c70f4d5be6b47fbdb0c99e63d2a82bb9d2c1843` | `66a4f7731d4f491c29b9e768ced4bdd41ba86795818a1358b77f6fbd2fe3388a` | mutant `gain_not_reset` |
| course | `c13_hough_lines` | `1b132803ce98e1815cdd921498f9320d742cbaa24fc3d6be05a9b5f77c7b8dd4` | `df6e2378f80d9415173e487a342292367ade3d78d1ca87e2d6b0403c2c17ee93` | mutant `k_not_reset` |
| course | `c14_int8_dot_requant` | `1941c51ddb180c73d7966bb8f8402038402da5eb711820216359d42b8f7cff30` | `57b168bee67f3dfdf173530bd3aecfddbd0934189c2d48cac1ac44aaa9b435fc` | mutant `a_r_not_reset` |
| course | `c14_systolic_matmul` | `9444968e56183cfd5f2be2269273a7bb20fd3e77350f80cf49356e8c335e8b2c` | `18f54fc01a2d15f8e6faad5f7b38f0fe0d1e46c91de6afab2f8252250a658ff7` | mutant `lat_not_reset` |
| course | `c15_rmsnorm_unit` | `c5384267f803bd988f4dad00cb665be9159f600ca9e234155e28a4ab9370c167` | `4d7d93b80cab39bcb5eacf283f63e12b9bec763517e2c5cd43cc532084a8af46` | mutant `x_r_not_reset` |
| course | `c15_softmax_unit` | `d72376b25ea19c8f90c8cbd69acd922d146a457639889121d430c2240e199a6d` | `207c7f6e81a5ab06fb7b99592af6c7e79ed8e2ac5cf7119cbbe0eeac98a42835` | mutant `x_r_not_reset` |
| course | `c16_ntt_engine` | `ee8795e12b436d27602e1db7fce9b3abc6a4edb1597c4bfa02886cc2c3a513f3` | `5c0b0350f0a7ebfcbd6ccbc9e277dbbae7c6dd76076d65c112e78a2f8579045b` | mutant `forward_scaled` replaced by an edit that compiles (B2); mutant `ld_ptr_q_not_reset` |
| course | `c9_median3x3` | `b4182f3bc1adc1817db3315e2cc9dd027173aa55140259ee8e2ac7ba0bc8ab90` | `6bf70dd99fe8c637303f98348948e0eca6ae494d36200caff99d6cdbb4485adc` | mutant `vmask_not_reset` |
| course | `shared:benchmark/tools/run_task.py` | `8872d7a1012ea2c225b296aa39f6fb914589fd6b9d148a7f755c84d64b7a438d` | `5647e625d764329530fc6a13acdd4619e9c5ad69b8aeaff2e9945fb32181cd9c` | same file as the v1 shared unit |

v2 development tasks (ledger `amend` entries; manifest = SHA-256 of `v2/manifests/<task>.json`):

| Task | Old manifest hash | New manifest hash | New unit digest |
|---|---|---|---|
| `v2_a_tick_gen` | `9942a4c8ed284156205f5b653773af34c367676e1fa1f1b88eca13e0aa082d54` | `9d20c4feb21fc84bda37b03d0e1b97d5af5c43181428801fbbfffa46dc759f92` | `3efc7a3469d5b2cacb8141441ec52df95b749f6df680db26ae430c2e616cb225` |
| `v2_a_seq_detect` | `5fb1771f0e88f088691e0d8e5a9b20954bac61415e6faf518c97197c7b10264d` | `98ebd30e2d7fe15a8ab406fc01792754136535106948df66a0f70a73bdad833a` | `27f3f0778654c37ff4c977a5184e7145ed347648084d1df5044830c1ceb67527` |
| `v2_a_sat_add` | `10360507494f8105cdf6d904577843d2b826af33fd4c25764d8694226d3b9a53` | `db99b9f6a2485fc00fe9827bc0d354d86e59a3005bc934877b9e1678d12dcbec` | `7e60ad69f761aaf151ad5d16f4114bc0d72d79cebebe0f4d04ccca03f5925ec0` |
| `v2_a_shifter` | `8de2ba88d8fb4b49089a468caad661b8bbc8bca093acafce3a68c7f01462c6a4` | `504601c074e837109e73d6a77d57f920b5711bd5cbd6554b5247c525aebdc6f7` | `a5ec8ae71fe077e6c9c29e47a24945ce908f6095b4438289c02fe73063899f98` |
| `v2_a_prio_enc` | `49b64b1a00bcb95d3bc7ad56ab8444ba14b1db3130d3e11d1e252495be1f6890` | `16fedde3269cc3412e3862838a157a6ae64d6caa0be48532cfb9dd48491d3235` | `d7f00e8fcc2ac91787552d4ef8c2622e903fdd8c9e57e24977ac84459e4c30c0` |

The private manifests (`benchmark_private/MANIFEST_full.json`, `course/MANIFEST_full.json`) list the same public units and the two shared `run_task.py` units; their entries are for the owner to re-record
(no private file was read or written here).
