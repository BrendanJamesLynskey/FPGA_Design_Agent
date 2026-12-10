# 307: the three failed pilot designs, re-run through the Claude Code arm

Question: where does the agent stand now on the three pilot specs that failed every run in brief 209 (FIR on DSP slices, async FIFO, glitch-free clock mux), run through the Claude Code arm on a Claude subscription?

## Headline

- **5 of 9 runs reached the stage 9 pause** (a bitstream, then the pause for the programming approval; nothing was programmed, no board): p4_fir_dsp 2 of 3, p5_async_fifo 2 of 3, p6_glitchfree_mux 1 of 3. Brief 209 had 0 of 9 on these designs; brief 224's second arm had 1 of 8.
- **This is now against then, not a controlled A/B.** The harness (Claude Code arm on the subscription, not the API), the agent (main after briefs 224 to 306) and the knowledge bank all changed between the two measurements, so the difference cannot be put down to any one of them. Nine runs, one draw each.
- **No cut-off replies in any run** (0 of 9; 209 had 6 or 7 per run). Every one of the 9 runs wrote RTL.
- **Strictly, 0 of the 5 pass every flow gate.** The flow's own gate record for the final build (`gates.json`) fails the same single gate, `post_route_bus_skew_met`, in all 5, and in every case the only finding behind it is the report text "> 1.8e+308 years" (a cap on a very long mean time between failures) read as too low: a parsing fault, not a design fault (item A below). The stage machine moved on past that failure and no later stage checks that gate (item B). Whether the five designs would pass with the parser fixed was not measured, because the agent was not changed in this brief.
- **4 runs stopped before a bitstream**: 2 at the constraints stage's gates (p5 run 3, p6 run 3, the second owned by the wrong stage), 1 at a design standard that needed a change to a frozen architecture file (p6 run 1), 1 at a plan-against-build resource gate that also needed a frozen file changed (p4 run 2).
- Subscription only: `apiKeySource: none` (the OAuth login) in every Claude Code call of every run, and every model call of every run has endpoint `claude_code`; no API key and no OpenRouter.
- Usage: the weekly reading went from 32 % before run 1 to 46 % after run 9 (14 points; shared with the owner's other sessions, whole-percent readings, so a per-run figure is coarse). Claude Code's own cost estimate summed over the nine runs is 90.35 USD at list prices (not a bill: the plan has no per-call cost).

## Records

Agent: main at commit `3646fbb39` (merge of #437). Settings, identical for every run: `--harness claude_code --cc-model claude-sonnet-5-5 --oracle claude_code --verif-level V2 --budget-scale 3.5 --board kr260 --review off --interview off`. Not carried over from 209: `--max-usd 12` and the API model config (the arm reports no per-call cost). Pinned CLI 2.1.321 (SHA-256 `426c3381...bf61f`), Vivado 2026.1, knowledge bank pin `57dc8ca04c16`. Pre-registration, committed before the first run: [PREREG.md](PREREG.md) (commit fa6ac00d6, 2026-12-09 22:47 UTC), with one amendment about the usage limit.

Per run: `<design>/run<k>/` holds `run_record.json` (derived by `record_run.py`), `summary.json`, `model_calls.jsonl`, `claude_code_calls.jsonl` (the init event with `apiKeySource`), `role_usage.jsonl`, `config.json`, `agent_stdout.log`, the trace (`trace__trace.md`, `trace__trace.json`), the verification gates, and for runs that built, the timing and utilisation reports. No bitstreams, checkpoints or design directories are committed. [summary.json](summary.json) holds the counts used above.

Columns: WNS is the worst setup slack after routing at the spec's clocks; resources are LUT / FF / BRAM tiles / DSP; stage visits are `stage:count` (a count above the limit means the extra entry was refused); trunc is replies cut at the output limit; wall is the agent's wall time in minutes (slot wait excluded); Vivado peak is the anonymous memory peak in MiB of the last recorded Vivado build of the run (earlier builds in a run are overwritten in its `run.json`; the run's scope was capped at 6 GB); plan USD is Claude Code's estimate summed over every call (clarify, the roles, the oracle and the documents step); usage is the weekly percentage before and after the run; key source is `apiKeySource`.

| Design | Run | Outcome | Bitstream | WNS ns | LUT / FF / BRAM / DSP | Stop class | Stage visits | Trunc | Wall min | Vivado peak MiB | Plan USD | Weekly usage % | Key source |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| p4_fir_dsp | 1 | reached stage 9 pause | yes | 0.893 | 2659 / 3245 / 0 / 13 | - | 19 (0:2, 1:3, 2:5, 3:3, 4:2, 5:1, 6:1, 7:1, 8:1) | 0 | 134 | 2455 | 10.44 | 32 to 35 | none |
| p4_fir_dsp | 2 | stopped: stage 2 visited more than 6 times; last failing gate: post_synth:post_ | no | - | - / - / - / - | other (frozen-architecture resource prediction; stopped by the stage 2 visit limit) | 18 (0:2, 1:2, 2:7, 3:4, 4:3) | 0 | 128 | 3540 | 10.46 | 36 to 37 | none |
| p4_fir_dsp | 3 | reached stage 9 pause | yes | 0.515 | 2167 / 2047 / 0 / 17 | - | 21 (0:2, 1:4, 2:5, 3:3, 4:3, 5:1, 6:1, 7:1, 8:1) | 0 | 136 | 3490 | 13.21 | 40 to 42 | none |
| p5_async_fifo | 1 | reached stage 9 pause | yes | 2.88 | 475 / 1624 / 0.5 / 0 | - | 11 (0:2, 1:2, 2:1, 3:1, 4:1, 5:1, 6:1, 7:1, 8:1) | 0 | 91 | 3541 | 10.39 | 35 to 36 | none |
| p5_async_fifo | 2 | reached stage 9 pause | yes | 2.7 | 820 / 2029 / 0 / 0 | - | 19 (0:3, 1:4, 2:4, 3:2, 4:2, 5:1, 6:1, 7:1, 8:1) | 0 | 102 | 2421 | 12.46 | 37 to 39 | none |
| p5_async_fifo | 3 | stopped: stage 3 visited more than 4 times; last failing gate: post_synth:post_ | no | - | - / - / - / - | constraints | 11 (0:2, 1:2, 2:2, 3:5) | 0 | 72 | 3484 | 7.44 | 42 to 44 | none |
| p6_glitchfree_mux | 1 | stopped: stage 2 visited more than 6 times; last failing gate: other gates; own | no | - | - / - / - / - | design standards | 11 (0:2, 1:2, 2:7) | 0 | 42 | - | 6.58 | 36 to 36 | none |
| p6_glitchfree_mux | 2 | reached stage 9 pause | yes | 3.72 | 521 / 1608 / 0 / 0 | - | 16 (0:2, 1:2, 2:4, 3:3, 4:1, 5:1, 6:1, 7:1, 8:1) | 0 | 109 | 3497 | 12.13 | 39 to 40 | none |
| p6_glitchfree_mux | 3 | stopped: stage 2 visited more than 6 times; last failing gate: report gates; ow | no | - | - / - / - / - | constraints (gate owned by stage 2 though the fix is in the XDC) | 15 (0:2, 1:2, 2:7, 3:1, 4:1, 5:1, 6:1) | 0 | 96 | 3515 | 7.24 | 44 to 46 | none |

Set beside the earlier measurements (reached the stage 9 pause or a bitstream):

| Measurement | p4_fir_dsp | p5_async_fifo | p6_glitchfree_mux | All |
|---|---|---|---|---|
| 209 (API, 16,000-token output limit) | 0 of 3 | 0 of 3 | 0 of 3 | 0 of 9 |
| 224 arm 2 (API, 32,000 tokens, file-by-file) | 1 of 3 | 0 of 3 | 0 of 2 | 1 of 8 |
| 307 (Claude Code arm, current main) | 2 of 3 | 2 of 3 | 1 of 3 | 5 of 9 |

## Stop causes (runs that did not reach stage 9)

Classes as pre-registered: output limit 0; constraints 2 (p5 run 3, p6 run 3); design standards 1 (p6 run 1); verification 0; run limit 0 as a cause (every stop was a visit limit, which is the mechanism, not the cause); infrastructure 0; other 1 (p4 run 2). No run needed the infrastructure re-run.

### p6 run 1 (design standards, stage 2)
The clock mux (a BUFGCTRL fed by a transceiver reference clock through a BUFG_GT) failed STD-CLK-01 ("no derived or gated clocks": a mux is allowed only when `architecture.yaml` declares it in `clock_muxes`). The agent could not declare it because `architecture.yaml` is approved and frozen and its write was refused; it tried moving the BUFG_GT into another module, then ended with two `std-waive` comments and said so. The failing gate was reported as "rtl: did not run" and the stage 2 visit limit (6) ended the run. Evidence: `p6_glitchfree_mux/run1/summary.json` (`last_rtl_message`, `stop_detail`); the standard is at `flow/standards_check.py:86` and `:152`.

### p6 run 3 (constraints, owned by stage 2)
Synthesis passed and the run went through stages 3 to 6, then a report gate (RPT-LL-02: setup paths with a 0 ns requirement from `rst_reg` to the mux-domain reset flops, because the source clocks also propagate through the mux output) sent the run back to stage 2 four times. The gate's owner is always the RTL (`agent/graph/stages.py:388`), but the agent's last message shows the fix was an XDC change (`set_clock_sense -stop_propagation`), a constraints matter; the run ended on the stage 2 limit with "the same failure on 3 consecutive visits". Evidence: `p6_glitchfree_mux/run3/summary.json`.

### p5 run 3 (constraints, stage 3)
The constraints stage used its four visits on `post_synth_exceptions_clean`: its `set_max_delay -datapath_only` between the 25 MHz and the transceiver reference clock was ignored (EXC-IGNORED). The agent named two causes it could not remove from that stage: the flow's XPM CDC constraint step failing on a block-RAM asynchronous FIFO ("xpm_cdc: FIFO ...: no RAM clock or output pins found", `flow/xpm_cdc.tcl:119`; the FIFO did map to one RAMB18), and a port-name clash between the spec's `clk25` and the board file's `clk_25` (checks FDA-CON-7 and FDA-CON-8 refused either name). Evidence: `p5_async_fifo/run3/summary.json`.

### p4 run 2 (other: plan against build, stage 4 sent back to stage 2)
Synthesis gave 2922 LUTs and 0 BRAM against the architecture's predicted 400 to 1300 LUTs and 2 to 4 BRAM tiles (allowed 200 to 2600 and 1 to 8), so `post_synth_resources_in_range` failed three times. The agent's two FIFOs were distributed-RAM; it tried block RAM, found the flow's XPM CDC step could not constrain it (the same message as p5 run 3), and the build was invalid with the FIFO logic optimised away, so it reverted. It could not change the predicted ranges (frozen architecture) and the route-back went to stage 2, whose visit limit then ended the run. Evidence: `p4_fir_dsp/run2/summary.json`.

## Runs that reached stage 9: the gate record is not clean

All 5 have a final `build/base/gates.json` with `pass: false`, `first_failed_stage: post_route` and one failed gate, `post_route_bus_skew_met` (`final_gates_json` in each `run_record.json`; 90 to 138 gate-level findings each, all "CDCM-MTBF-LOW" with the mean time between failures text "> 1.8e+308 years"). The stage machine's gate for implementation was recorded as not passed in all 5 (`gates_last.implementation = false`) and the run still continued. See the diagnosis in the report (items A and B).

## Known gaps and limits

- Nine runs, one draw each: a spread, not a rate. 5 of 9 has a wide interval; no claim that one design is easier than another.
- Now against then: harness, agent and knowledge bank all changed since 209 and 224 (see Headline).
- The stage 9 pause is a software state: nothing was programmed and no board was used, so none of the 5 designs has a hardware result. The agent's V2 verification level was used (V3 untested, as in 209).
- The five stage-9 runs fail one flow gate each (see above), so "reached stage 9" is the pre-registered 209 criterion, not "passed every gate".
- Claude Code's cost figure is its own estimate; the plan has no per-call cost. Weekly usage is a whole-percent reading shared with other sessions.
- The Vivado peak is the last recorded build per run (see Records); the heavy slot was taken with a declared peak of 6G, and no run came near the cap (largest 4,182 MiB resident).
- The run directories (with designs, bitstreams and checkpoints) were kept out of the repository.

## Reproduce

```
# worktree of main with the pinned prompts checked out (FDA_KNOWLEDGE), the access key in .env, CLI 2.1.321 first on PATH,
# CLAUDE_CODE_OAUTH_TOKEN in ~/.config/fpga_design_agent/claude_code_oauth.env, a heavy slot (the script takes one):
results/307_failed_pilots_cc/run_one.sh p4_fir_dsp 1          # one run; run_all.sh runs the nine in the pre-registered order
python3 results/307_failed_pilots_cc/record_run.py runs/<run id> p4_fir_dsp 1      # derive the record
python3 -c "from flow.cdc_margin import _years; print(_years('> 1.8e+308 years'))"    # item A: prints None
```

Pre-registered criteria: [PREREG.md](PREREG.md).
