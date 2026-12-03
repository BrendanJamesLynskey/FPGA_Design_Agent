# Brief 272: the agent changes its own LayerNorm block to specification v2.3 (clock enables only)

Status 2026-12-03: two live runs (run 1 the agent alone; run 2 a conditional run that landed a planner suggestion through the change path), both scored on the hidden side, then the whole engine timed with each block in place. Numbers only; the design is described in the agent's own words as "a LayerNorm unit from a partner lane's private specification".
Pre-registration: [PREREG.md](PREREG.md) (committed and pushed before run 1, with two amendments for run 2). Records: [records/ln_v23_numbers.json](records/ln_v23_numbers.json).

## Headline

- **Did the agent alone produce a v2.3 block that passes every hidden check at both EPS_SHIFT values, has no clock primitives, and lets the engine meet 50 MHz setup and hold? Partly.** Run 1 (the agent alone, no hand edit, no planner input): 0 mismatches on 2,026 of 2,026 vectors and 10,000 of 10,000 unit-script vectors at each value, latency 247 clocks, valid pulse one clock wide; the netlist has no clock primitive (zero clock buffers, zero clock-gating cells, 2,370 sequential cells all on `clk` in the block alone). **The whole engine misses 50 MHz setup: WNS -0.357 ns, TNS -12.968 ns, 71 failing endpoints; hold is met (WHS +0.052 ns, 0 failing).** The pre-registered engine criterion is **not met**.
- **The miss is not on the block.** The worst setup path runs from a loop counter register of the engine to the top-k selector's register enable, 17 logic levels, clock skew -0.358 ns: the same path family as in brief 271 (where the hand-made clock-enable variant had +0.202 ns and the agent's v2.2 block -0.030 ns). The same engine with different block RTL text and the same function moves by a few tenths of a nanosecond; one placement per build, so this is placement variation on a path that is not the block's, not a measured defect of the block. It is not claimed to be fixed.
- **Power: below the fallback in the same flow, both scenarios.** Default value: active 2.53 mW, idle 2.36 mW (fallback 3.02 and 2.87 mW), SAIF annotation coverage 100 percent, confidence High at both; second value 2.53 and 2.36 mW. Clock row 2.37 mW active and 2.36 mW idle, so most of the block's power is the clock tree, which clock enables do not remove (the owner's v2.3 text says the same). Size: 1,174 LUT, 2,365 FF, 5 DSP, 0 BRAM; block-alone WNS +10.605 ns (default value).
- **Run 2 is labelled "landing a known-good planner suggestion through the change path", not the agent solving the change unaided.** It reached the same netlist as run 1 and the same engine miss, so it adds no engine result of its own.
- **Agent runs:** Claude Code, `claude-sonnet-5-5`, effort medium. Run 1: 52 turns, 832 s, 1.83 USD plan-cost estimate (subscription, not a bill), stage-2 gates passed. Run 2: 54 turns, 579 s, 1.79 USD. The Verifier added a clocking test of its own in each run.

## What was done

- **Path.** `python -m agent resume <design> "<change request>"` as in briefs [270](../270_layer_norm_v21/README.md) and [271](../271_layer_norm_v22/README.md), starting from the agent's own brief 271 output (its handover re-rendered; one reference-number line in the handover text removed by hand so that the handover check passes; no RTL touched). The change request states the v2.3 clocking rule and says nothing about how to build the block. Agent code: the head of the brief 271 pull request (c891bec7), which is what became main after that pull request merged; prompts pinned at the same commit as main.
- **Specification given to the agent:** the partner lane's v2.3 text with repository file references, the list of traps, the hidden-acceptance wording and the measured columns removed.
- **Hidden scoring:** bench of brief 266 at both values (2,026 vectors each), the partner lane's unit script (10,000 vectors) at both values, latency, a diff against the brief 271 block, netlist inspection of the routed block and the routed engine, the whole engine out of context (Vivado 2026.1, 20 ns, clock source property `BUFGCTRL_X0Y16`, the block in place of the fallback), and the same-flow block figures (SAIF from the routed netlist, normalised names, coverage printed).

## Records

| Item | Run 1 (agent alone) | Run 2 (suggestion landed) |
|---|---|---|
| Vectors, both values | 2,026 / 2,026 and 10,000 / 10,000, 0 mismatches | same |
| Latency, valid width | 247 clocks, 1 clock | same |
| RTL diff against the brief 271 block | 66 lines added, 57 removed, in 3 of 4 files (top 7 and 8, clock control 4 and 4, core 55 and 45); reset synchroniser identical | same counts |
| Engine, setup | WNS -0.357 ns, TNS -12.968 ns, 71 failing endpoints | identical |
| Engine, hold | WHS +0.052 ns, THS 0.000 ns, 0 failing | identical |
| Worst setup path | engine loop counter register to top-k selector register enable, 17 levels, skew -0.358 ns | identical |
| Worst hold path | attention-block register to register, +0.052 ns, skew +0.261 ns (not in the block) | identical |
| Engine size | 26,770 LUT, 60,402 FF | identical |
| Block alone, default value | 1,174 LUT, 2,365 FF, 5 DSP, 0 BRAM, WNS +10.605 ns, WHS +0.100 ns | identical |
| Block alone, second value | 1,174 LUT, 2,365 FF, 5 DSP, WNS +11.274 ns, WHS +0.100 ns | identical |
| Power, default value | active 2.528 mW, idle 2.357 mW; coverage 100 and 100 percent; clock row 2.371 and 2.357 mW | identical |
| Power, second value | active 2.527 mW, idle 2.357 mW; coverage 100 and 100 percent; clock row 2.371 and 2.357 mW | identical |
| Netlist, block alone (routed) | 0 clock-group cells, 0 BUFGCE, BUFHCE, BUFGCTRL, BUFR, BUFH, BUFIO, BUFMR, BUFG, MMCM, PLL; 2,370 sequential cells, 1 distinct clock net (`clk`) | identical |
| Netlist, whole engine (routed) | 0 clock-group cells and 0 clock buffers; 60,521 sequential cells on `clk`; 14 further clock-pin nets are constant-tied pins on memories outside the block | identical |

- **RTL diff, reason for each change (run 1):** the clock buffer is removed and the datapath takes `clk` plus an enable port (top level 7 added, 8 removed); the clock control block keeps its logic, only comments and the enable's description change (4 and 4); every register of the core now loads under `if (en)` (the old gated-clock enable), which accounts for the 55 and 45 (mostly re-indentation). Datapath arithmetic, schedule, output registers and reset synchroniser unchanged. The agent kept the file and module names.
- **Reference figures from brief 271 (same flow), for comparison only:** agent's v2.2 block 3.46 / 3.30 mW and engine -0.030 ns; brief 270 block 2.50 / 2.34 mW; fallback 3.02 / 2.87 mW; the planner's hand-made clock-enable variant 2.53 / 2.36 mW (clock row 2.37 / 2.36 mW) and engine +0.202 ns. The agent's v2.3 block matches that variant in size and power to the rounding shown (1,174 against 1,173 LUT) but not in the engine's worst slack, which depends on placement.
- **Clocking test written by the Verifier (run 1):** a source scan that fails if any clock buffer, MMCM or PLL name appears in the RTL, and a check that no net used as a clock edge is assigned inside the RTL; an idle-hold test replaces the gated-clock test. It cannot see a clock driven through a sub-module output (stated by the Verifier in its reply); the hidden netlist inspection covers that.

## Run 2: landing a known-good planner suggestion through the change path

Conditional run, pre-registered in amendments 1 and 2 of [PREREG.md](PREREG.md) (written after run 1 had started and before any run 1 result was read). Taken because run 1 failed the engine criterion. The change request was run 1's plus a plain-words description of a planner clock-enable-only candidate from brief 271, with that candidate's diff against the brief 271 block attached as `docs/notes/planner_suggestion.diff`; no candidate RTL was copied into the design or run folders. The candidate had already been scored on the hidden checks in brief 271, so this run shows that the suggestion can be landed through the Designer's own path, not that the agent found the change unaided (run 1 did that).

- **Was adoption substantive?** In part. The run record shows the Designer's own model, tests and repair loop running on the change (54 turns, 4 loops, stage-2 gates passed, Verilator simulation of 6 tests, lint and standards checks passing). The clarify, model and tests roles reported that they could not read the diff file (their stage's read access to that folder is refused) and adopted the suggestion from the plain-words description; the RTL role read the diff, adopted it with a small adaptation (the `gclk = clk` alias and the stale waiver comments removed, a comment-only simulation stub) and kept the 1,024-bit result staging register instead of removing it (the output register must change only on the valid edge). A hidden-side count of the final RTL against the candidate: clock control identical; top level 6 added, 8 removed; core 50 added, 51 removed (clock port renamed `clk`, enable port named `en`, register blocks re-indented). Against run 1's RTL: 4 and 4, 3 and 3, 9 and 9 lines (names and comments).
- **Result:** every check and figure equals run 1's. The planner's suggestion and the agent's own unaided result are the same architecture.

## Known gaps and limits

- n = 1 per arm, one block. The engine miss (-0.357 ns) is on a path outside the block and moves with placement; one placement per build, so the sign of that slack is not a property of the block.
- Engine benches (`golden_vs_rtl.py`, `engine_vs_rtl.py`) were not run on the block here; acceptance item 4 is not scored.
- Board not measured; the tool estimate credits no gating, and the block's power is mostly the clock row.
- Netlist inspection of the whole engine reports the per-design counts above; a per-instance scan of the three LayerNorm instances was written but matched no cell by name (instance-name pattern), so the claim for the engine rests on the zero clock-group cells design-wide and on the block-alone netlist.
- The run summary labels both runs harness arm `A0`; the pre-registration said H1 (the default). Both are recorded as the summary states.
- Run 2 is not an independent second sample of the agent: it had a planner suggestion, and two of its roles could not read it.
- The pre-registered engine, and therefore the overall acceptance, is not met in either run.

## Reproduce

Agent side: from the head of the brief 271 pull request (or main after it), a design folder holding the brief 271 output with the v2.3 specification text, then `python -m agent resume <design> "<change request>" --harness claude_code --cc-model claude-sonnet-5-5 --cc-effort medium --verif-level V2 --stop-after 2` with `FDA_PROMPTS_DIR` set to the pinned prompts. The hidden side (partner lane's vectors, unit script, engine) is private and not reproducible from this repository. Block figures: Vivado 2026.1, `xc7a100tcsg324-1`, 20 ns, out of context, `flow.power_saif` plan, SAIF from `xsim` of the routed netlist (scenarios: one vector every 20,000 clocks; 10,000 idle clocks), `flow.power_saif normalise`, then `report_power`.
