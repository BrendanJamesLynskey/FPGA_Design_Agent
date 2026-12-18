# 327: where stated requirements are carried, changed or lost between the interview and the build: pre-registration

Written from `date` at commit time (see the commit), before any scored run.

## The customer is simulated

The customer in every run is the **model oracle** (`--interview oracle --hidden-spec <file>`): it answers an interview question only with a verbatim quote from a hidden spec that the executor wrote for brief 227 (not owner-sourced). This measures how much of what a customer says survives FPGA Force's real chain (interview, `spec.yaml`, spec and test plan, RTL and tests, gates). It does **not** test the claim that "every customer is simulated" and says nothing about how real customers speak.

## Question

Of the statements the customer made to the agent (the request, and each oracle answer), how many reach the built design carried, changed or lost, and where does each loss or change first appear? Of the named items among them (signal, port and register names, numeric codes and constants, named exceptions and error cases), how many are kept verbatim, paraphrased or dropped? A hidden-spec statement the customer was never asked about is **not elicited**, counted apart, never as lost.

## Designs

Candidates are the 209 pilots p1 to p5, in this order: **p1_clkmeter, p2_bram_rom, p3_crc_engine, p4_fir_dsp, p5_async_fifo**. p6_glitchfree_mux is excluded: its request and hidden spec read the board switch SW0 (rule: no design that reads SW0). p1 to p3 are the pilots that reached a bitstream in brief 209 and have hidden specs that name modules; p4 and p5 follow if usage allows. Runs are taken in that order and stop where the usage rule stops them; the report lists every design run and every one not run. Hidden specs: `results/227_requirements_readiness/pilot_hidden_specs/<id>.md`; requests: `pilots/209/<id>/spec.md`.

## Command and settings

`python -m agent run pilots/209/<id>/spec.md --name <id>_t327 --board kr260 --review off --interview oracle --hidden-spec <hidden spec> --requirements standard --verif-level V2 --budget-scale 3.5 --harness claude_code --cc-model claude-sonnet-5-5 --oracle claude_code --stop-after 2`

- **Differs from 324/326, on purpose:** `--interview oracle --hidden-spec ... --requirements standard` (the brief's flags) and **`--stop-after 2`**: with about 7 weekly points left, a run to stage 9 costs about 1.8 points, so the registered build stage is stage 2 (RTL, tests, lint, simulation, standards and the spec-only bench, simulation only, no Vivado, no heavy slot; load under 6 and more than 12 GB free is checked before each run). Constraints (stage 3) are therefore **not reached**: the "build" column covers RTL, the constraints file if one exists at stage 2, tests and verification files, and a requirement is `checked` only when a test file carries it and the run's gates at the stage reached passed. A requirement that can only live in constraints or on the board is reported as not reached, not lost.
- Oracle model: Claude Code headless, `--oracle-cc-model` at its default (claude-haiku-5-5); roles on claude-sonnet-5-5, effort at the arm's default; subscription only (no `ANTHROPIC_API_KEY`; `apiKeySource` expected `none`).
- Pinned CLI: `~/Claude_sandbox/_worktrees/307-evalbin/bin/claude`, version 2.1.321 (checked before every launch; mismatch is PREFLIGHT_FAIL, no record, stop flag); first on PATH. No `apt`, `pip` or Docker pulls.
- Main commit under test: `2ae09ae6a` (merge of #457, includes 325 and 326). Prompts pin `a9871e5` (`_worktrees/kb-prompts-pin`, read only, never moved; `FDA_KNOWLEDGE` set). Other tools as 326 (Vivado not used here; Verilator 5.048 in `~/.local/opt`; venv `_worktrees/88-venv`).
- Script: `tools/requirement_trace/trace.py`, tests `flow/tests/test_327_requirement_trace.py`. Tests first at `84a3fe3dc` (failing: the module did not exist), script at `40b6987a1` (tests passing). The trace of each run is produced by this script only; it is not changed after the first scored run (a bug fix would be recorded as an amendment and all traces re-computed).
- Pace: one run at a time, sim-only. Posts in `_handoff/confer_2026-12-07.md` before and after each run. APL jobs keep priority.

## What counts as each outcome

Atoms: the request and each answered oracle answer, split into one statement per bullet, table row or sentence; kept if they name an item or contain a behaviour verb and do not start with "I " or "We ". A defaulted question is the agent's own default, not a statement of the customer. Per stage (interview: `summary.json` questions; summary: `spec.yaml` `resolved_questions`; spec: `spec.yaml` without `resolved_questions` plus `verif/testplan.yaml`; build: RTL, constraints, tests and verification files):

- **Named item.** Name: verbatim = the exact string, case-sensitive, between non-alphanumeric characters; paraphrased = equal after dropping case and punctuation (`sfp_tx_disable` as `sfp_txdisable`), or `REG.FIELD` found as two separate names; else dropped. Number: verbatim = the same string or the same value (156,250,000 and 156250000 are one value; `0x` hex equals its decimal), numbers with a unit match only as number plus unit; else dropped. Exception (ignored, clamped, saturates, unmapped, overflow, reserved, invalid, error ...): verbatim if its word stem is in the stage text, else dropped; a re-wording of an exception is judged only in the model column.
- **Atom with items:** carried = every item verbatim; lost = every item dropped, or every exception item dropped; changed otherwise. **Atom without items:** share of its content words found in the best-matching line: 0.8 or more carried, 0.4 or more changed, else lost.
- The atom's **final** result is its result at the last stage reached; its **first change** is the first stage that is changed or lost. A stage not reached is excluded.
- **Not elicited:** a hidden-spec statement that is neither a substring (after normalisation) nor 90 % covered in word share by the request plus all answered answers.
- A column `judged` (model-judged verdicts, prompt `tools/requirement_trace/judge_prompt.md`) is merged separately, shown in its own table, and never enters a count.

## Intervals and what is not claimed

Totals pool atoms across runs with Wilson 95 % intervals. Atoms within one design share a design, a hidden spec and one run, so they are not independent: the intervals are descriptive and too narrow for any statement about designs in general. With n = 2 to 5 designs, one run each, the counts describe these runs, not a rate to generalise. Matching is deterministic string matching: it over-counts "changed" for a requirement worded differently and under-counts loss where a word is present but its meaning is not kept. Atoms that the request states in conversational prose may count as lost without being a requirement; the per-atom table is in the records so a reader can check.

## Usage and stopping

`usage_check.sh` ("Current week (all models)" only) before each run and about every 20 minutes. Read 63 % at 14:21 on 18 Dec. **No run starts at 66 % or above; all work stops at 69 %** with `BLOCKED: usage` (commit and push first). Readings are recorded before and after each run. A run stopped early is traced up to the stage it reached. An infrastructure failure (CLI, token, tool server) is recorded and re-run once.

## Amendment 1 (dated from `date` at commit time, after the first run, before any further scored run)

The first run, p1_clkmeter with `--requirements standard`, stopped at stage 0 in under four minutes (record kept as run `p1_clkmeter_std`): five high-risk questions (register map, reset, clock crossings, one-off events, production build) were answered "not specified" by the oracle, which may only quote the hidden spec, and the `standard` level does not let a default stand for them (`docs/agent.md`, requirements strictness; the same effect that made 210 default hidden-spec runs to `loose`). That run is traced as far as it went (interview, summary and spec; nothing built) and counted as a result: **under `standard`, a run with an oracle customer that cannot answer a high-risk question never reaches a build**.
To trace the build stages the other runs (and a second p1 run, `p1_clkmeter_loose`) use `--requirements loose`, the agent's own default for a run with `--hidden-spec`, everything else as registered. The totals show the `standard` stop separately from the `loose` runs, so the two are not mixed. No other registered setting changes.

## Amendment 2 (from `date` at commit time: after the p1 and p2 traces were read, before the p3 trace and any other run was read)

Post hoc, and said so: reading the p1 and p2 build-stage evidence showed the matcher counting "32 bits" as dropped where the RTL says `logic [31:0]`. That is the same value written differently, not a loss, so `trace.py` now accepts a width given in bits as kept when the text has the bit range `[N-1:0]`, a sized literal `N'd`/`N'h`/`N'b`, or a `WIDTH = N` parameter. A different width still counts as dropped. A test pins both (`test_width_given_in_bits_is_kept_when_written_as_a_bit_range`). Every trace and count of every run is recomputed with the changed script from the same recorded files (the traces already pushed for p1 and p2 are replaced; the earlier counts are in the git history). No other rule changed. Matching of statements without a named item (best-matching line by shared content words) is known to be coarse at the build stage: the per-atom tables are in the records so a reader can check each decision.

## Amendment 3 (from `date` at commit time, written during the p5 run, before the p5 trace was read): stage 2 runs Vivado, so p1 to p4 ran without a heavy slot

The registration above said stage 2 is simulation only, so no heavy slot. That was wrong: since 325 the harness elaborates the RTL with Vivado 2026.1 at stage 2 (`build/base`), and synthesis ran inside each run. Measured from the run's own `time -v` record: p1 4.2 GB peak resident, 4 min 34 s; p2 2.5 GB, 1 min 3 s; p3 2.5 GB, 1 min 10 s; p4 about 4.3 GB (still running when read), several minutes. Runs p1 to p4 therefore used Vivado **without a slot**, under `systemd-run --scope -p MemoryMax=5G`, one run at a time, with load under 6 and more than 12 GB free at launch (p1 started at load 11.4 before the load check was added to the script; it ran alone for 33 minutes with the 5 GB cap). The owner's heavy-slot rule was not met for those four runs; no crash or memory pressure occurred. From p5 on, the script `run_one_slot.sh` takes a slot (`take_heavy_slot.sh`, `peak 5G` declared, honest estimate from p1's 4.2 GB, `FDA_HEAVY_SLOT` exported, scope `MemoryMax=6G`, release owner-checked). Nothing else changes.
