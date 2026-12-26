# 338: p6 r7 (glitch-free clock mux) run again after fixes 334 and 336

Question: p6 passed stages 0 to 8 in 331 and stopped at stage 9 (no turn reserve, `create_generated_clock` refused, stale simulation evidence); in 335 it stopped at stage 3 on a transceiver reference clock the board data could not place. Briefs 334 and 336 fixed those causes. Does p6 now reach the stage 9 programming-approval pause?

## Headline

- **No: the run did not reach the stage 9 pause (0 of 1; 310, 324, 326, 331 and 335 were 0 of 5 for this slot). It stopped earlier than any p6 run since 324, at stage 2 (RTL design), after the stage 2 visit limit.** Stages 3 to 9 were not reached, so 334's stage 9 reserve and the stage 9 `STALE-EVID-01` case are still untested live.
- **The cause is new** (not 310 groups A to D, 324, 326, 331's three or 335's reference clock), and it has two parts:
  1. **The customer-requirements gate (332) counts a later-stage gate that has not run as a failed analysis.** The last stage 2 exit failed on `customer requirement ... analysis did not pass (fail)`. In the saved requirements report the failing evidence for REQ-01, REQ-03 and REQ-32 is `post_route:setup`, a gate that is `None` at stage 2 (nothing has been implemented). The gate defers a method whose evidence a later stage makes only when its status is `pending`; this evidence arrives as `fail`. Nine requirements were named in the gate's last list (REQ-01, 02, 03, 21, 29, 30, 31, 32, 38); the saved report, written after the stop, still shows three failing, so the list is not the same moment as the report (not reconciled).
  2. **Two simulations each hung for the 1800 s tool idle limit.** The first design visit of the RTL role recorded 0 turns and 3447 s; visit 4 took 1987 s. The agent's own account of the last one: the cocotb bench drove the 156.25 MHz transceiver clock from a coroutine that wakes every 1 ps (about 6,400 events per period). About 90 minutes of the 225-minute run went there.
- **Also open at the end of stage 2:** the report gate `RPT-LL-02` (setup path from the select synchroniser to the `BUFGCTRL` select pin on `gt_refclk`, slack -0.592 ns, 0.304 ns of it net delay), an `STD-CLK-01` finding on the `BUFGCTRL` instance that the agent could not explain, and `STD-CDC-01` findings that led it to rewrite `architecture.yaml` (it noted the file is frozen and the edit may need sign-off).
- **336 worked as far as the run got:** the reference-clock port was placed on Y6 (P) and Y5 (N) from the board data, with `create_clock -name gt_refclk -period 6.400` on the port `gt_refclk_p`, and the Architect declared `gt_refclk: true`. 336's stage 1 check did not fire (no finding in the run); the board data had the pins, so it had nothing to refuse.
- No implementation, no bitstream, so **no approval file**; nothing programmed (no board).
- n = 1: this shows one stop at a new place, not a rate.
- Usage 72 % before and 75 % after (shared, whole percent). Claude Code plan-cost estimate 5.14 USD (not a bill). Agent wall time 224.9 min (13,493 s); the slot was held 232 min (declared about 220).

## Records

Pre-registration, pushed before the run: [PREREG.md](PREREG.md) (commit `fb2dbe86e`, 2026-12-19 08:48:06 UTC; the slot was taken at 08:48:21). Agent: main at `d4c0326ba` (includes 332, 334 and 336). Prompts: private repository checkout whose prompts equal the pin `8210e93`; manifest SHA-256 `f5c0fb672ea3819e96b2cffd46c9ee64fb5fd4634a189cb9aecc83d39d492d77`, equal to `agent/core/prompts_pin.json`. Settings as 331 and 335 (`--harness claude_code --cc-model claude-sonnet-5-5 --oracle claude_code --verif-level V2 --budget-scale 3.5 --board kr260 --review off --interview off`); pinned CLI 2.1.321 (checked before launch).

`p6_glitchfree_mux/run7/` holds `run_record.json`, `stage_visits.json`, `summary.json`, `model_calls.jsonl`, `claude_code_calls.jsonl`, `role_usage.jsonl`, `config.json`, `agent_stdout.log`, the trace, the verification gates and the run's `architecture.yaml` (so that runs can be compared; 335's was not kept). [stage_outcomes.json](stage_outcomes.json) is the per-stage outcome file in [326's format](../326_p5r4_p6r4_rerun/README.md#stage-outcomes-for-the-partner-project) with 310, 324, 326, 331, 335 and 338 (a new file; earlier files are unchanged). No bitstreams, checkpoints or design sources are committed.

| Design | Run | Outcome | Stage visits | Wall min | Refusals | Plan USD | Weekly usage % | Key source | 310 | 324 | 326 | 331 | 335 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| p6_glitchfree_mux | 7 | stopped at stage 2 (visit limit; customer-requirements gate and report gate) | 11 (0:2, 1:3, 2:6) | 224.9 | 0 | 5.1406 | 72 to 75 | none | stopped, stage 2 and 3 limits | stopped, stage 2 limit | stopped, stage 3 | stopped, stage 9 (turn budget) | stopped, stage 3 |

Slot: `heavy_slot.lock`, text "338: p6_glitchfree_mux agent run 7 (Claude Code arm), 08:48, expected end +220min, peak 5.5G, Vivado impl", taken 2026-12-19 08:48:21 and released at 12:40:33 (exit 0); slot 2 was in use by another brief during the run. Declared peak 5.5G (`vivado_peak.py p6_glitchfree_mux`), scope `MemoryMax=7G`. Measured: the 20 s sampler on the whole scope read a peak of 1.15 GiB; the largest call-hint actual is 3509 MB (a Vivado synthesis).

## Secondary outcomes

| Question | What the records show |
|---|---|
| UG949 generated-clock template; `CLKMUX-SRC-GROUPED`, `CLKMUX-NO-GROUPS` | Not reached: the constraints stage was never entered (0 hits for either finding in the trace and the record). Not shown passing or failing. |
| Reference-clock port on Y6/Y5, `create_clock` on the port, 336's stage 1 check | Port placed from board data: `PACKAGE_PIN Y6` on `gt_refclk_p`, `Y5` on `gt_refclk_n`, no I/O standard, and `create_clock -name gt_refclk -period 6.400 [get_ports { gt_refclk_p }]` in `design.xdc`. FDA-CON-1 did not appear. The stage 1 check did not fire (nothing to refuse). |
| `STALE-EVID-01` | Did not fire (0 hits); stage 9 not reached. |
| CDC-13 on the mux select | Recurred: the last synthesis report has CDC-13 (Critical) count 2, "1-bit CDC path on a non-FD primitive". The run also shows CDC-1 (196), CDC-4 (6), TIMING-6 and TIMING-7 (3 each) in the post-synthesis checks; the agent was at the RTL stage and had not written constraints. |
| Turns per stage | clarify 8, board and device planning 32, design 120; constraints 0. Total 160 of a cap of 420 (7 blocks). Stage 9 reserve: 0 of 30 (not reached). |
| Visits and first failing gate | 0:2, 1:3, 2:6. Stage 2 visit 1 failed after the RTL role's simulate call hit the 1800 s idle limit (no turns recorded for the visit); it routed back to stage 1 (visit 3: the role rewrote `architecture.yaml` and the core). The last failing gate was the customer-requirements gate (`report gates`), with `RPT-LL-02` blocked on the last visit. |
| WNS and WHS | Post-synthesis only: WNS -0.787 ns, WHS -0.321 ns (synthesis estimate, constraints not written by the agent yet). No implementation. |
| Customer-requirements gate (332) | Applied even with `--interview off`: `customer_gate.json` has `applies: true, ok: false`, nine problems, three requirements listed as hardware-only (REQ-19, REQ-20, REQ-27). It was the gate that stopped the run (see headline). |
| `apiKeySource` | `none` on every init event; every `model_calls.jsonl` endpoint `claude_code`. |
| Call hints | The run's Vivado calls wrote 2 hint and actuals pairs keyed to this run (`rtl` and `synth`), both with `release` (agent SHA `fb2dbe86e`) and `slot_wait_s` set (0.0). The journal also gained other lines in the same window from a concurrent brief (not counted). So `slot_wait_s` is set on every actuals line of this run's own Vivado calls: 2 of 2. |
| Refused builds | 0 (`vivado_busy` zero). |

## Stop cause

Class: **new**. Evidence: `p6_glitchfree_mux/run7/summary.json` (`stop_detail`, `turn_trace`, `routing_events`, `last_rtl_message`), `run_record.json`, `stage_visits.json`; the customer gate and the requirements report are in the run directory (`build/trace/customer_gate.json`, `build/requirements/report.json`), which the record script does not copy. Details and recommendations are in the [report](../../reports/338_p6r7_rerun_report.md).

## Known gaps and limits

- n = 1: no rate. Stage 2 stop; stages 3 to 9 not exercised, so 334's fixes and the stage 9 reserve are untested live.
- The customer gate's nine-item list and the saved report disagree (three failing in the report); the two were written at different moments and are not reconciled here.
- The reading that the 1 ps clock coroutine caused both hangs is the agent's own, for visit 5, from its last message; the visit 1 and visit 4 hangs were not independently traced.
- Post-synthesis timing only.
- `~/.claude/settings.json` has no `env.DISABLE_AUTOUPDATER`; the pinned copy and the arm's per-turn setting cover it (as at 331 and 335).
- Leak scan (`tools/prompts/leak_scan.py`, 12 consecutive words) over every tracked file and `agent/tests/test_99_prompts.py` with the pinned prompts, run before the first push of records.

## Reproduce

From a worktree of main at `d4c0326ba` with the private prompts (`FDA_KNOWLEDGE`, `FDA_PROMPTS_DIR` set) and the venv `_worktrees/88-venv`:

```
results/338_p6r7_rerun/run_one.sh p6_glitchfree_mux 7
python3 results/338_p6r7_rerun/record_run.py <run dir> p6_glitchfree_mux 7
python3 results/338_p6r7_rerun/extract_visits.py <run dir> p6_glitchfree_mux 7
python3 results/338_p6r7_rerun/stage_outcomes.py
```

It needs the access key file in the worktree. Model sampling differs between runs; expect other trajectories.
