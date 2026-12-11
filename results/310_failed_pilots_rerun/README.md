# 310: the three failed pilot designs again, after the 308 and 309 fixes

Question: brief 307 put 5 of 9 runs on the three pilot specs (FIR on DSP slices, async FIFO, glitch-free clock mux) at the stage 9 pause, but none was clean: briefs 308 and 309 fixed the gate faults and the four flow faults behind the stops. What do the same nine runs give on main after both fixes?

## Headline

- **No improvement in the count: 4 of 9 runs reached the stage 9 pause (307: 5 of 9)**: p4_fir_dsp 2 of 3, p5_async_fifo 2 of 3, p6_glitchfree_mux 0 of 3 (307: 2, 2, 1). With three runs per design and model sampling noise (single draws, the agent being the only thing changed), **no difference between 4 and 5 of 9 can be claimed**.
- **The gate record is now clean where it counts: all 4 runs at the pause have a final `gates.json` with `pass: true`** (307: 0 of 5; every one of them failed `post_route_bus_skew_met` on a parsing fault that brief 308 fixed). Read as pre-registered (reached the pause, `gates.json` passes, and every entry of the run summary's last stage-gate record is true) **2 of 9 are clean** (p5 r1 and r2). The other two (p4 r1 and r2) carry one stale entry: the stage 2 gate was recorded false at its first visit (a report-gate finding, RPT-LL-02, on a reset path) and the run moved on to the constraints stage, whose later gates passed; the entry was never refreshed. By the 4-of-4 `gates.json` measure they are clean, by the registered 3-part measure they are not; both are shown.
- **5 runs stopped before a bitstream**: p6 r1 (stage 3 visit limit, an ignored `set_clock_groups`), p6 r2 (stage 1 visit limit, after an architecture change request and a port-name problem), p6 r3 (stage 2 limit; its builds were refused), p5 r3 (stage 3 limit; its builds were refused), p4 r3 (stage 2 limit, gate "rtl: did not run" six times).
- **Two of the five stops (p5 r3, p6 r3) are infrastructure candidates and were not re-run** (owner wind-down, 11 Dec): the flow's machine-wide Vivado limit (`FDA_VIVADO_MAX=1`) refused 15 and 6 builds in their traces while other jobs held Vivado, and the agent's last messages say its rebuilds returned the previous result within seconds. The pre-registered rule says re-run an infrastructure failure once; that was not done, so both stay in the counts as stops. p5 r3 stopped on the same ignored-exception finding as 307's p5 r3, so the refusals are not the only cause there.
- **309 paths that fired:** an architecture change request in 2 runs (p6 r2, p6 r3); report-gate findings blocked at stage 2 and the run moved to the constraints stage in 4 runs (p4 r1, p4 r2, p6 r1, p6 r3). The block-RAM FIFO line from the CDC constraint step was printed in 3 runs, always with 0 block-RAM FIFO memories (no run exercised the fix); the port-name mapping fired in 0 runs (and p6 r2 met a port-name case it does not cover). Section "309 paths" below.
- Subscription only: `apiKeySource: none` on every init event of every run, every text call (doc writer, oracle) reports login `oauth_token` / `firstParty` / logged in through the CLI's own `auth status`, no call without login information, and every `model_calls.jsonl` row has endpoint `claude_code`: 0 infrastructure stops on login.
- Usage: the weekly reading went from 53 % before run 1 to 69 % after run 9 (shared with the owner's other sessions, whole-percent readings: coarse). Claude Code's own cost estimate summed over the nine runs is 56.65 USD at list prices (not a bill; 307: 90.35).

## Records

Agent: main at commit `da750a399` (merge of #440). Pre-registration, committed before the first run: [PREREG.md](PREREG.md) (commit 6a20cea4f, 2026-12-11 08:29 UTC), with **amendment 1** (the owner asked for two runs at a time from run 4; model, flags, CLI and specs unchanged). Settings identical to 307: `--harness claude_code --cc-model claude-sonnet-5-5 --oracle claude_code --verif-level V2 --budget-scale 3.5 --board kr260 --review off --interview off`; pinned CLI 2.1.321 (SHA-256 `426c3381...bf61f`), Vivado 2026.1, knowledge bank pin `57dc8ca04c16`. The settings file `~/.claude/settings.json` had no `DISABLE_AUTOUPDATER` entry (307's PREREG said it had); it was not edited, the pinned copy and the arm's own turn environment cover it.

Per run: `<design>/run<k>/` holds `run_record.json` (from `record_run.py`), `summary.json`, `model_calls.jsonl`, `claude_code_calls.jsonl`, `role_usage.jsonl`, `config.json`, `agent_stdout.log`, the trace, the verification gates and, for runs that built, the timing and utilisation reports. `make_summary.py` writes [summary.json](summary.json) and the table below. No bitstreams, checkpoints or design directories are committed.

**Which runs overlapped.** Runs 1 to 3 (p4 r1, p5 r1, p6 r1) and run 4 (p4 r2 until 12:43 UTC) ran alone. From run 4 on, two at a time was allowed; the agent runs overlapped as follows (agent start to end, UTC, 11 Dec): p4 r2 and p5 r2 from 12:38 to 12:43; p5 r2 and p6 r2 from 13:13 to 13:34. p5 r3 (13:42 to 14:20), p4 r3 (14:21 to 18:05) and p6 r3 (18:16 to 19:23) did not overlap another run of this brief, because each waited for a heavy slot (the other FPGA lane's briefs held them); other lanes' Vivado jobs did run beside them. **Wall time of runs 4 to 9 is therefore not comparable with 307 or runs 1 to 3** (it includes slot and Vivado waits: p4 r3 took 216 min).

Columns: WNS is the worst setup slack after routing; stage visits are `stage:count`; "Final gates.json" is the flow's own gate record of the last build; "Stage-gate entries false" lists the false entries of the summary's last stage-gate record; "Vivado busy refusals" counts the trace lines "N Vivado job(s) running, limit FDA_VIVADO_MAX=1" (a build the flow refused because another Vivado was running on the PC); plan USD is Claude Code's estimate summed over every call; usage is the weekly percentage before and after the run.

| Design | Run | Outcome | Final gates.json | Stage-gate entries false | WNS ns | LUT / FF / BRAM / DSP | Stop class | Stage visits | Wall min | Vivado busy refusals | Plan USD | Weekly usage % | Key source | 307 outcome (same slot) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| p4_fir_dsp | 1 | reached stage 9 pause | pass | rtl-design-creation | 0.966 | 738 / 1966 / 2 / 17 | - | 11 (0:2, 1:2, 2:1, 3:1, 4:1, 5:1, 6:1, 7:1, 8:1) | 55 | 0 | 5.5132 | 53 to 54 | none | reached pause (gates.json fail) |
| p4_fir_dsp | 2 | reached stage 9 pause | pass | rtl-design-creation | 1.384 | 1153 / 2521 / 2 / 13 | - | 12 (0:2, 1:2, 2:2, 3:1, 4:1, 5:1, 6:1, 7:1, 8:1) | 53 | 0 | 5.9191 | 56 to 57 | none | stopped (other (frozen-architecture resource prediction; stopped by the stage 2 visit limit)) |
| p4_fir_dsp | 3 | stopped: stage 2 visited more than 6 times; last failing gate: other  | fail | rtl-design-creation | - | - / - / - / - | other (stage 2 gate 'rtl: did not run', 6 visits) | 11 (0:2, 1:2, 2:7) | 216 | 0 | 6.8647 | 61 to 67 | none | reached pause (gates.json fail) |
| p5_async_fifo | 1 | reached stage 9 pause | pass | - | 3.769 | 330 / 1286 / 0.5 / 0 | - | 13 (0:3, 1:2, 2:2, 3:1, 4:1, 5:1, 6:1, 7:1, 8:1) | 46 | 0 | 6.3406 | 54 to 55 | none | reached pause (gates.json fail) |
| p5_async_fifo | 2 | reached stage 9 pause | pass | - | 2.966 | 418 / 1517 / 0.5 / 0 | - | 12 (0:2, 1:2, 2:1, 3:2, 4:1, 5:1, 6:1, 7:1, 8:1) | 50 | 7 | 6.9803 | 57 to 59 | none | reached pause (gates.json fail) |
| p5_async_fifo | 3 | stopped: stage 3 visited more than 4 times; last failing gate: post_s | fail | constraints | - | - / - / - / - | constraints (infrastructure candidate: Vivado refusals) | 10 (0:2, 1:2, 2:1, 3:5) | 33 | 15 | 6.635 | 59 to 61 | none | stopped (constraints) |
| p6_glitchfree_mux | 1 | stopped: stage 3 visited more than 4 times; last failing gate: post_s | fail | constraints | - | - / - / - / - | constraints (stage 3 EXC-IGNORED) | 14 (0:3, 1:2, 2:4, 3:5) | 64 | 0 | 7.0153 | 55 to 56 | none | stopped (design standards) |
| p6_glitchfree_mux | 2 | stopped: stage 1 visited more than 4 times; last failing gate: simula | none | board-and-device-planning, rtl-design-creation | - | - / - / - / - | design standards / architecture (stage 1 limit after a change request) | 9 (0:2, 1:5, 2:2) | 24 | 0 | 5.3273 | 58 to 59 | none | reached pause (gates.json fail) |
| p6_glitchfree_mux | 3 | stopped: stage 2 visited more than 6 times; last failing gate: report | fail | rtl-design-creation, constraints | - | - / - / - / - | constraints (builds refused; infrastructure candidate) | 15 (0:2, 1:4, 2:7, 3:2) | 64 | 6 | 6.0555 | 67 to 69 | none | stopped (constraints (gate owned by stage 2 though the fix is in the XDC)) |

Set beside the earlier measurements (reached the stage 9 pause or a bitstream):

| Measurement | p4_fir_dsp | p5_async_fifo | p6_glitchfree_mux | All |
|---|---|---|---|---|
| 209 (API, 16,000-token output limit) | 0 of 3 | 0 of 3 | 0 of 3 | 0 of 9 |
| 224 arm 2 (API, 32,000 tokens, file-by-file) | 1 of 3 | 0 of 3 | 0 of 2 | 1 of 8 |
| 307 (Claude Code arm, main `3646fbb39`) | 2 of 3 | 2 of 3 | 1 of 3 | 5 of 9 |
| 310 (same arm, main `da750a399`) | 2 of 3 | 2 of 3 | 0 of 3 | 4 of 9 |

Clean (every gate): 307 5 of 9 after brief 308's recompute of its records (strictly 0 of 9 in its own gate record); 310: `gates.json` passing 4 of 9, registered 3-part criterion 2 of 9 (p5 r1, p5 r2).

## 309 paths (per run, from the run's records)

| Path | Fired | Evidence |
|---|---|---|
| Architecture change request (and its approval record) | p6 r2, p6 r3 (one request each, `STD-CLK-01`: the BUFGCTRL clock mux not declared in `clock_muxes`) | `routing_events` in each `summary.json` (`arch_change_requested`, stage 2 to stage 1); the approval records (`approvals`, `by: auto`, review off) follow at stage 1. Both runs then stopped for other reasons (below) |
| Block-RAM FIFO line from `xpm_cdc` | Printed in p6 r1, p5 r3, p6 r3, each time with 0 block-RAM FIFO memories (and 0 FIFO memories) | `run_record.json` (`block_ram_fifo_line_xpm_cdc` is empty because the count was 0); the other six runs' Vivado logs do not carry the line. No run had a block-RAM FIFO that the step had to skip, so the fix was not exercised |
| Report-gate finding routed on from stage 2 | p4 r1, p4 r2 (one RPT-LL-02 block each at stage 2, then one stage 3 visit, then on to stage 4); p6 r1 and p6 r3 (several blocks) | `report_gates_checked` events with `blocked: true` in `summary.json`, and the stage visits above |
| Port-name mapping | None (`constraints_port_map.json` in no run) | In p6 r2 the agent hit FDA-CON-7 on a spec port `clk` against the board's single clock resource `clk_25`; the mapping matches only the same name once case and underscores are ignored, so `clk` to `clk_25` is not covered |
| Login on every text call | All runs: `oauth_token`, `firstParty`, logged in; `apiKeySource: none` on every init event | `text_call_logins` and `api_key_source` in each `run_record.json` |

## Stop causes (runs that did not reach stage 9)

Classes as pre-registered: output limit 0; constraints 3 (p6 r1, p5 r3, p6 r3, the last two infrastructure candidates); design standards / architecture 1 (p6 r2); verification 0; run limit 0 as a cause (every stop was a visit limit, the mechanism, not the cause); infrastructure 0 confirmed, 2 candidates; other 1 (p4 r3). No run was re-run.

### p6 r1 (constraints, stage 3; no Vivado refusals)
At stage 2 the report gate RPT-LL-02 (a 0 ns requirement on the reset path into the mux domain, because both source clocks reach the mux output) blocked three times and once more at stage 3. The agent fixed it in the RTL (launching the reset source on the falling edge, its message says it did not run the checks afterwards) and used five stage 3 visits on `post_synth_exceptions_clean`: `design.xdc:28 set_clock_groups -physically_exclusive` between the mux's clocks was reported ignored (EXC-IGNORED), and `post_synth_cdc_structure_clean` also failed. It did not converge on a constraint the tool would not take, and the stage 3 limit (4 visits) ended the run. Evidence: `p6_glitchfree_mux/run1/summary.json` (`stop`, `last_rtl_message`, `routing_events`).

### p6 r2 (design standards / architecture, stage 1; 24 min)
`STD-CLK-01` (undeclared clock mux) was now raised as an architecture change request (309 path 1: this is what 307's p6 r1 could not do), and the run went back to stage 1. It then spent stage 1 visits (5 against a limit of 4; the stage 1 re-entries made by the change request and its approval step appear to count against the limit, which is inferred from the visit counts, not read from the flow) on constraints it could not complete: FDA-CON-7 on port `clk` (spec) against the board's `clk_25`, no `create_clock` for `clk_b` after FDA-CON-1 removed it, and no `clock_object` for the mux output, so the flow could not write the asynchronous clock groups. The agent's last message asks the owner to amend `architecture.yaml` and pick the port name, and records a simulation failure in `test_random_switches` (the failing assertion is in `stop_detail`). Evidence: `p6_glitchfree_mux/run2/summary.json`.

### p6 r3 (constraints, stage 2 limit; 6 Vivado refusals)
`STD-CLK-01` raised an architecture change request, as in r2. The run then went through stages 2 and 3 on RPT-LL-02 and `EXC-IGNORED` (`set_clock_groups -physically_exclusive` and `-asynchronous` on the same pair), and ended on the stage 2 limit with "report gates". The agent's last message says both rebuilds returned in about 4 s with the previous build stamp (`79ee7668`) and the same Vivado wall time, that `gates` reported the result as stale, and that the build printed `returncode:1`: it never saw a fresh report for its fix. The trace shows 6 busy refusals from 2 other Vivado processes. Infrastructure candidate; not re-run. Evidence: `p6_glitchfree_mux/run3/summary.json`, `run_record.json` (`vivado_busy_refusals`).

### p5 r3 (constraints, stage 3; 15 Vivado refusals)
The stage 3 limit ended the run on `post_synth_methodology_no_critical` (TIMING-6/7, `usr_cclk` and the 25 MHz clock timed together) and `post_synth_exceptions_clean` (EXC-IGNORED, positions 9 and 10: the flow's own `set_max_delay -datapath_only` lines between the 25 MHz clock and `gt_refclk` are overridden by the narrower constraints of the XPM CDC macros, positions 11 to 20). The same ignored exception stopped 307's p5 r3. The agent also reports three rebuilds that returned the previous result within about 2 s while "1 Vivado job(s) running" (the trace has 15 such refusals from 3 other Vivado processes). So one cause the agent could not remove (the flow-written exception the macros override) and one that hid its fix from it (busy refusals). Infrastructure candidate; not re-run. Evidence: `p5_async_fifo/run3/summary.json`, `run_record.json`.

### p4 r3 (other, stage 2; 216 min, 0 refusals)
The stage 2 gate failed the same way on 6 consecutive visits ("rtl: did not run": the flow's gate record for stage 2 did not exist). The agent's last message says the gate failed because the flow could not name the Vivado clock for the MMCM output `clk_dp`, which it needs to write the asynchronous clock group between `clk_25` and `clk_dp`; the agent added a `create_generated_clock` line and says it did not rerun the build or the checks. The trace holds no build call in stage 2; the checks it ran report the synthesis-dependent checks "not run". Why the run took 216 min is not established from the records (no refusals). Uncertain: the link between "did not run" and the clock-naming message is the agent's reading, not a flow message. Evidence: `p4_fir_dsp/run3/summary.json`.

## Known gaps and limits

- Nine runs, one draw each: a spread, not a rate. 4 of 9 against 5 of 9 is no evidence of a difference either way.
- The comparison with 307 changes only the agent, but runs 4 to 9 ran in a different machine state: two at a time was allowed, other lanes' Vivado jobs ran beside them, and wall times are not comparable. Two stops (p5 r3, p6 r3) are infrastructure candidates and were **not re-run** (owner wind-down, 11 Dec), so they stay in the counts.
- The stage 9 pause is a software state: nothing was programmed and no board was used, so none of the four designs has a hardware result. V2 verification only.
- The primary measure has two readings (the registered 3-part criterion: 2 of 9; `gates.json` only: 4 of 9) because the run summary's last stage-gate record keeps a stage 2 entry that was never refreshed after the run moved on. The registered one is stated first.
- The 309 path evidence is by search of the run records (`record_run.py`); "fired" for report-gate routing means a blocked report gate at stage 2 followed by a stage 3 visit, not a read of the routing target.
- `settings.json` had no `DISABLE_AUTOUPDATER`; the CLI copy is pinned and the arm sets it per turn, so no update could reach the runs (all calls report 2.1.321).
- The Vivado peak is the scope's peak memory (a lower bound, in each `run_record.json`); the slots were taken with a declared peak of 6G, and no run used more than about 1.3 GiB in its own scope.
- Claude Code's cost figure is its own estimate; weekly usage is a whole-percent reading shared with other sessions.
- The run directories (designs, bitstreams, checkpoints) were kept out of the repository.

## Reproduce

```
# worktree of main (da750a399) with the pinned prompts checked out (FDA_KNOWLEDGE), the access key in .env, the pinned CLI 2.1.321 first on PATH,
# CLAUDE_CODE_OAUTH_TOKEN in ~/.config/fpga_design_agent/claude_code_oauth.env, a heavy slot (the scripts take one):
results/310_failed_pilots_rerun/run_one.sh p4_fir_dsp 1      # one run (run_all.sh: the nine in order; run_one_par.sh and run_parallel.sh: runs 5-9 two at a time)
python3 results/310_failed_pilots_rerun/record_run.py runs/<run id> p4_fir_dsp 1     # derive the record
python3 results/310_failed_pilots_rerun/make_summary.py                              # summary.json and the table
```

Pre-registered criteria: [PREREG.md](PREREG.md).
