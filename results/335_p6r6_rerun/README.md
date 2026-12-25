# 335: p6 r6 (glitch-free clock mux) run again after fixes 334

Question: in 331, p6 r5 passed stages 0 to 8 and stopped at stage 9 (no turn reserve, `create_generated_clock` refused by a check that read `-source` as a Tcl command, stale simulation evidence after a constraints edit). Brief 334 fixed those three. Does p6 now reach the stage 9 programming-approval pause?

## Headline

- **No: the run did not reach the stage 9 pause (0 of 1; 310, 324, 326 and 331 were 0 of 4 for this slot). It stopped earlier than 331, at stage 3 (constraints), after the stage 3 visit limit, on the post-synthesis gates.** 334's three fixes were therefore not tested at stage 9: the run never got there.
- **The cause is new** (not 310 groups A to D, 324, 326 or 331's three). The Architect put the 156.25 MHz transceiver reference clock on the `gt_refclk_p` port. The board's resource list has no MGTREFCLK entry, so the port gets no pin, no I/O standard and no LOC for the `IBUFDS_GTE4`, and `check_constraints` refuses `create_clock` on that port (FDA-CON-1). The agent put the clock on the buffer's input pin instead, which Vivado flags as an invalid primary clock on a clock-modifying block (TIMING-3). Missing LOC and pin findings (AVAL-324, AVAL-326, NSTD-1, UCIO-1) stayed open for all four visits that had turns. The agent said so in its last message each time and asked for the board resource or owner-supplied pins.
- **334's XDC fix worked in this run.** The Constraints role wrote the UG949 generated-clock template (`create_generated_clock ... -source ...` on both mux inputs, the second with `-add -master_clock`, then `set_clock_groups -physically_exclusive`) and `check_constraints` accepted it. With those names the flow skipped its own mux lines, and the earlier `post_synth_exceptions_clean` failure cleared on visit 4. `CLKMUX-SRC-GROUPED` and `CLKMUX-NO-GROUPS` did not appear in the trace at all (no hit), so they were never raised at stage 3; they may still be raised later (not tested).
- Also open at the end: a CDC-13 critical (`req_q_reg` drives the BUFGCTRL select directly), which the agent attributed to the RTL and the frozen architecture, not the XDC.
- Not exercised, because stage 9 was never reached: the 30-turn stage 9 reserve and the stage 9 `STALE-EVID-01` case (it did not fire at any stage).
- Timing numbers exist only for the post-synthesis report (WNS +7.329 ns, WHS -0.033 ns, synthesis-stage figures, not a closed design). No implementation, no bitstream, so **no approval file** and nothing programmed (no board).
- n = 1: this shows one stop at a new place, not a rate.
- Usage 71 % before and 71 % after (shared, whole percent). Claude Code plan-cost estimate 6.13 USD (not a bill). Agent wall time 34.8 min (2087.7 s); the slot was held 47.6 min.

## Records

Pre-registration, pushed before the run: [PREREG.md](PREREG.md) (commit `aef60be2e`, 2026-12-19 05:26:29 UTC; the slot was taken at 05:26:46). Agent: main at `10a83485c` (includes 332 and 334). Prompts: private repository checkout whose prompts equal the pin `8210e93`; manifest SHA-256 `f5c0fb672ea3819e96b2cffd46c9ee64fb5fd4634a189cb9aecc83d39d492d77`, equal to `agent/core/prompts_pin.json`. Settings as 331 (`--harness claude_code --cc-model claude-sonnet-5-5 --oracle claude_code --verif-level V2 --budget-scale 3.5 --board kr260 --review off --interview off`); pinned CLI 2.1.321 (checked before launch).

`p6_glitchfree_mux/run6/` holds `run_record.json`, `stage_visits.json`, `summary.json`, `model_calls.jsonl`, `claude_code_calls.jsonl`, `role_usage.jsonl`, `config.json`, `agent_stdout.log`, the trace and the verification gates. [stage_outcomes.json](stage_outcomes.json) is the per-stage outcome file in [326's format](../326_p5r4_p6r4_rerun/README.md#stage-outcomes-for-the-partner-project) with 310, 324, 326, 331 and 335 (a new file; 331's own file is unchanged). No bitstreams, checkpoints or design sources are committed.

| Design | Run | Outcome | Stage visits | Wall min | Refusals | Plan USD | Weekly usage % | Key source | 310 | 324 | 326 | 331 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| p6_glitchfree_mux | 6 | stopped at stage 3 (visit limit; post-synthesis methodology, DRC and CDC gates) | 10 (0:2, 1:2, 2:1, 3:5) | 34.8 | 0 | 6.1279 | 71 to 71 | none | stopped, stage 2 and 3 limits | stopped, stage 2 limit | stopped, stage 3 | stopped, stage 9 (turn budget) |

Slot: `heavy_slot.lock`, text "335: p6_glitchfree_mux agent run 6 (Claude Code arm), 05:26, expected end +240min, peak 5.5G, Vivado impl", taken 2026-12-19 05:26:46 and released at 06:14:22 (exit 0). Declared peak 5.5G (`vivado_peak.py p6_glitchfree_mux`), scope `MemoryMax=7G`. Measured: largest Vivado scope memory peak 3861 MiB (`run.json` of the last build), largest call-hint actual 3491 MB; the 20 s sampler on the whole scope read 1.26 GiB. The run took about a fifth of the 240 minutes written in the slot text.

## Secondary outcomes

| Question | What the records show |
|---|---|
| UG949 generated-clock template written, `CLKMUX-SRC-GROUPED` and `CLKMUX-NO-GROUPS` | Template written in `design.xdc` (visit 4) and accepted by `check_constraints`. The two clock_mux findings were never raised in this run (0 hits in the trace), so they were neither failed nor shown passing. |
| `STALE-EVID-01` | Did not fire at any stage (0 hits). |
| Turns per stage | clarify 7, board and device planning 17, design 73, constraints 105 (visits used 23, 20, 25 and 37 of 40). Run total 202 of a cap of 360 (6 blocks). Stage 9 not reached, so 0 of its 30-turn reserve. |
| Visits and first failing gate | 0:2, 1:2, 2:1, 3:5 (fifth entry had no turns left). Stage 3 visit 1: the report gate `RPT-LL-02` blocked (four asynchronous-assert paths into the reset synchroniser); the last failing gate was `post_synth_methodology_no_critical` (also failing: `post_synth_drc_clean`, `post_synth_cdc_no_critical`). |
| WNS and WHS | Post-synthesis only: WNS +7.329 ns, WHS -0.033 ns (synthesis estimate). No implementation. |
| Customer-requirements gate (332) | Applied even with `--interview off`: `customer_gate.json` has `applies: true, ok: true`, no problems; 35 ledger entries; three requirements listed as hardware-only (REQ-14, REQ-17, REQ-25). Stage 2 passed on its first visit. The gate added no visits. |
| `apiKeySource` | `none` on every init event; every `model_calls.jsonl` endpoint `claude_code`; text-call login `oauth_token`, `firstParty`, logged in; CLI 2.1.321 (a few calls record no version). |
| Call hints | `_handoff/fpga_agent/resources/call_hints.jsonl` gained 26 lines, 13 hint and actuals pairs (6 Vivado: 1 `rtl`, 5 `synth`; 5 Verilator and 2 Icarus simulations), every actuals line with `release` (agent SHA `aef60be2e`, tool string set). **`slot_wait_s` is set (0.0) on all 13 actuals lines**, including the model-started Vivado synthesis calls (331: 4 of 28 Vivado lines). This is consistent with 334's explanation (prefix forwarded to the tool server); it is one run. |
| Refused builds | 0 (`vivado_busy` zero). |

## Stop cause

Class: **new**. 331's three causes (the XDC check, the stale evidence rule, the missing stage 9 reserve) were not met; the run stopped at a different place for a different reason.

1. **Architecture put the reference clock on a port the board data cannot place.** `architecture.yaml` declares `clk_b_ref` with `clock: gt_refclk_p` and `gt_refclk: true`. The board resource list has no MGTREFCLK entry.
2. **The two rules conflict.** `check_constraints` accepts `create_clock` only on a board clock input (FDA-CON-1). The agent moved the clock to the `IBUFDS_GTE4` input pin, which Vivado reports as an invalid primary clock on a clock-modifying block (TIMING-3). The ports `gt_refclk_p` and `gt_refclk_n` have no pin or I/O standard (NSTD-1, UCIO-1), and the buffer has no LOC (AVAL-324, AVAL-326). The agent cannot write pin numbers (it may not) and the board pack has none for this pair.
3. **What the agent fixed along the way** (visits 1 to 4): zero-delay input delays on the two ports; the unrelated-clock warnings TIMING-6 and TIMING-7 by an asynchronous clock group on named clocks only; `post_synth_exceptions_clean` via the generated-clock template.
4. **What stayed open**: TIMING-3, AVAL-324, AVAL-326, NSTD-1, UCIO-1, and CDC-13 (an RTL select driven straight into a clock mux).

Evidence: `p6_glitchfree_mux/run6/summary.json` (`stop_detail`, `turn_trace`, `routing_events`), `run_record.json`, `stage_visits.json`, and the agent's last message of each constraints visit (in the trace and `agent_stdout.log`). The Architect's declaration is from the run directory (`architecture.yaml`), which the record script does not copy.

Why r5 was different is not known from the committed records: r5's constraints stage passed with the same board pack and a clock declared at a clock-buffer output (`clk_b` had `clock_pin: u_core/u_bufg_gt/O`); r5's `architecture.yaml` was not saved. One draw each.

## Recommendations (no agent change in this brief)

1. Give the board pack (or the spec data) the MGTREFCLK pair for the SFP+ cage on the KR260, with pins and a LOC for the transceiver buffer, or let the Constraints role write package pins and LOC for a port named in the declared `gt_refclk` clock when the board data has them.
2. Reconcile FDA-CON-1 with `gt_refclk: true`: a `create_clock` on the port that feeds an `IBUFDS_GTE*` should be allowed for a declared transceiver reference clock, because the other placement (the buffer's input pin) is the one Vivado calls invalid.
3. Make the Architect's declaration depend on what the board pack can place: a transceiver reference clock that the board has no resource for should be raised at stage 1 (board planning), not found after four constraints visits.
4. Re-run p6 after 1 or 2 to test 334's stage 9 reserve and the stage 9 `STALE-EVID-01` case, which this run could not reach.

## Known gaps and limits

- n = 1: no rate. The stop is at stage 3, so the stage 9 reserve (334) and `STALE-EVID-01` are still untested live.
- `CLKMUX-SRC-GROUPED` and `CLKMUX-NO-GROUPS` were never raised, so this run does not show them passing.
- The reading that r5 differed in how the reference clock was declared is from r5's gate output, not its architecture file (not saved).
- Post-synthesis timing only; no WNS or WHS from implementation.
- The slot text predicted 240 minutes; the run took 48. The 331 figure of 213 minutes was a run that reached stage 9.
- `~/.claude/settings.json` has no `env.DISABLE_AUTOUPDATER`; the pinned copy and the arm's per-turn setting cover it (as at 331).
- Leak scan (`tools/prompts/leak_scan.py`, 12 consecutive words) over every tracked file: 0 hits, run before the first push of records.

## Reproduce

From a worktree of main at `10a83485c` with the private prompts (`FDA_KNOWLEDGE`, `FDA_PROMPTS_DIR` set) and the venv `_worktrees/88-venv`:

```
results/335_p6r6_rerun/run_one.sh p6_glitchfree_mux 6
python3 results/335_p6r6_rerun/record_run.py <run dir> p6_glitchfree_mux 6
python3 results/335_p6r6_rerun/extract_visits.py <run dir> p6_glitchfree_mux 6
python3 results/335_p6r6_rerun/stage_outcomes.py
```

It needs the access key file in the worktree. Model sampling differs between runs; expect other trajectories.
