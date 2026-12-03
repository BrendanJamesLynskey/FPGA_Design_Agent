# Brief 271: the agent changes its own LayerNorm block to specification v2.2 (outputs on the free-running clock)

Status 2026-12-03: one live run, scored on the hidden side, then the whole engine timed with the block in place. Numbers only; the design is described in the agent's own words as "a LayerNorm unit from a partner lane's private specification".
Pre-registration: [PREREG.md](PREREG.md) (written before the run). Records: [records/ln_v22_numbers.json](records/ln_v22_numbers.json).

## Headline

- **Does the engine with the v2.2 block meet 50 MHz, setup and hold, in the partner lane's flow? No, by a hair.** Setup WNS -0.030 ns, TNS -0.119 ns, 4 failing endpoints; hold WHS +0.013 ns, 0 failing. The
  v2.1 block in the same flow had -0.125 ns and 73 failing endpoints (partner lane's figure). The worst path no longer starts at the gated domain: it runs from the final LayerNorm's output register on `clk` to the top-k selector's register enable (18 logic levels, clock skew -0.311 ns), the same path family as the hand-written block's worst path (+0.067 ns in that flow, partner lane's figure). The output-register fix removed the 1.8 to 2.1 ns skew
  from the block's outputs; what is left is placement variation of about 0.1 to 0.3 ns on a path that is not the block's (hand-made variants below: +0.202, +0.103 and 0.000 ns on the same path).
- **Both EPS_SHIFT values pass every hidden check: yes.** 0 mismatches on 2,026 of 2,026 vectors and 10,000 of 10,000 unit-script vectors at each value, latency 247 clocks, valid pulse one clock wide.
- **What did the change cost against brief 270?** Size and latency nothing: 1,166 LUT and 2,365 FF at the default value (270: 1,167 and 2,365), 5 DSP, 0 BRAM, 247 clocks (270: 247). **Power: more, and above the fallback in this tool flow.**
  Active 3.46 mW and idle 3.30 mW at the default value (270: 2.50 and 2.34; fallback 3.02 and 2.87), 3.84 and 3.67 mW at the second value, SAIF at 100 percent of nets, confidence High. The pre-registered power target (below the fallback) is **not met**.
  The likely cause is the 1,024 output flip-flops now on the free-running clock, which the tool estimate never credits as gated (it credits no gating at all); the board may show part of it back. The cause was not isolated and the board was not measured.
- **Agent run:** Claude Code, `claude-sonnet-5-5`, effort medium; one live run, 14 minutes, 1.79 USD plan-cost estimate (subscription, not a bill); stage-2 gates passed (each stage was entered twice). The Verifier added a new test of its own for the registered outputs.

## What was done

- **Path.** `python -m agent resume <design> "<change request>"` as in [brief 270](../270_layer_norm_v21/README.md), starting from the brief 270 output with a hand-written handover. The change request states the output rule in the owner's
  words (outputs and valid driven straight from flip-flops on the free-running clock, clock enable allowed, counted in budget and latency) and says nothing about how to build it. One earlier start of the command stopped before any model call
  (missing environment for the private prompts); it is not counted as a live run.
- **Specification given to the agent:** the partner lane's v2.2 text with repository file references, the list of traps, the hidden-acceptance wording and the measured columns removed.
- **Hidden scoring:** bench of brief 266 at both values, the partner lane's unit script at both values (private copy of the repository at the v2.2 commit, falling-edge start), latency, a diff against the brief 270 block, the whole engine
  out of context (Vivado 2026.1, 20 ns, clock source property `BUFGCTRL_X0Y16`, the block in place of the fallback), setup and hold, plus the same two checks restricted to paths entering and leaving the gated domain.
- **Measurement:** block figures as brief 270 (same flow, SAIF from the routed netlist, normalised names, coverage 100 percent).

## Records

| Item | Value |
|---|---|
| Engine, v2.2 block, setup | WNS -0.030 ns, TNS -0.119 ns, 4 failing endpoints |
| Engine, v2.2 block, hold | WHS +0.013 ns, THS 0.000 ns, 0 failing |
| Worst setup path | final LayerNorm output register (on `clk`) to the top-k selector's register enable, 18 levels, skew -0.311 ns |
| Worst hold path | attention-block register to register, +0.013 ns, skew +0.261 ns (not in the block) |
| Hold on paths into the gated domain, worst | +0.017 ns (inside a block, gated register to gated register, skew +0.273 ns); 4,026 gated registers |
| Setup, into gated domain / out of it | +3.875 ns / +4.536 ns (the latter ends at the output register's enable) |
| Engine size | 26,765 LUT, 60,402 FF |
| RTL diff against brief 270 | 27 lines added and 15 removed in 3 of 4 files: top 21 and 8, clock control 2 and 0, core 4 and 7; reset synchroniser identical |
| Block alone, default value | 1,166 LUT, 2,365 FF, 5 DSP, 0 BRAM, WNS +9.038 ns, WHS +0.044 ns |
| Block alone, second value | 1,165 LUT, 2,365 FF, 5 DSP, WNS +8.847 ns, WHS +0.024 ns |
| Power, default / second value | active 3.46 / 3.84 mW, idle 3.30 / 3.67 mW (clock row 3.31 and 3.30 mW at the default value) |

- **RTL diff, reason for each change:** the top level declares `y_out` as a register and loads it on `clk` at the edge that raises valid (21 added, 8 removed, with a registered reset so a reset does not change it in the clock after valid);
  the clock control block exports the load enable (2 added); the core hands its result out as a plain signal instead of holding it in a gated-clock register (4 added, 7 removed). Datapath, clock gate and reset synchroniser unchanged.

## Block alone, with and without the clock source property (brief 270 block)

| Run | WNS | WHS |
|---|---|---|
| Brief 270 block, clock unbuffered (default of the old flow) | +9.493 ns | +0.037 ns |
| Brief 270 block, `HD.CLK_SRC = BUFGCTRL_X0Y16` | +9.766 ns | +0.011 ns |
| v2.2 block, `HD.CLK_SRC = BUFGCTRL_X0Y16` | +8.754 ns | +0.011 ns |

**The block-alone run barely moved.** The output ports carry no output delay in that flow, so the path from the gated output register to the port is never timed, with or without the buffer. What changed is the hold slack (down by 0.026 ns).
The generic default therefore makes the buffer visible to every register-to-register path, but a block-alone run only exposes a gated-output problem when its outputs are constrained. The standards check (below) finds the problem from the source instead.

## Generic lesson: what the agent keeps

- **Standards check `STD-CLK-04`, advisory** (rule HDL-CLK-05; [design standards](../../docs/design_standards.md), [coding standard](../../docs/hdl_coding_standard.md)): a module output port driven by a register on a gated clock (clock-buffer gate output,
  gate cell, or a clock made in logic). Two no-model fixtures: one hit, one clean (the output re-registered on the free-running clock); also tested through a child module and with a waiver. Run on the two real blocks:
  the brief 270 block gives one finding (`y_out`), the v2.2 block none.
- **Out-of-context flows model the clock buffer by default** for Artix-7 and Zynq-7000 parts ([docs/ooc_clock_source.md](../../docs/ooc_clock_source.md), `flow/ooc_clock_src.py`); `FDA_OOC_CLK_SRC=none` restores the old behaviour.
- Knowledge-bank skill `gated-clock-output-registers` (separate pull request in the private knowledge repository), a line in the engineering journal and in the lane-lessons backlog.

## Hand-made planner-side variants (not agent output)

Three hand-made variants of the block, built by the executor at the planner's request, to see what else would have closed the engine. They are not the agent's work, were not run through the agent, and their sources are private. Engine flow and block flow
as above; block figures at the default value only.

| Variant | Engine setup WNS / TNS / failing | Engine hold WHS / THS / failing | Worst setup path (start to end, skew) | Block alone LUT / FF, WNS | Block power active / idle |
|---|---|---|---|---|---|
| (b) CE-only v2.2 block: no clock gating, the same enable applied as flip-flop clock enables | +0.202 / 0.000 / 0 ns | +0.014 / 0.000 / 0 ns | a loop counter to the top-k selector's enable, 17 levels, -0.036 ns | 1,173 / 2,365, +10.691 ns | 2.53 / 2.36 mW |
| (a) brief 270 block with the BUFGCE replaced by a BUFHCE (CE_TYPE SYNC) and one pblock per LayerNorm instance | 0.000 / 0.000 / 0 ns | +0.019 / 0.000 / 0 ns | final LayerNorm output register to the top-k selector's enable, 18 levels, -1.505 ns | 1,167 / 2,365, +10.292 ns | 2.21 / 2.04 mW |
| (d) variant (b) with `power_opt_design` after `opt_design` | +0.103 / 0.000 / 0 ns | +0.012 / 0.000 / 0 ns | a loop counter to the top-k selector's enable, 17 levels, -0.123 ns | 1,176 / 2,365, +10.832 ns | 2.53 / 2.36 mW |

- Pblock regions for (a) were chosen by the executor, not the placer (a pblock needs a stated region): first LayerNorm instance X1Y1, second X1Y2, final one X0Y2. Placement succeeded on the first try.
- Latency 247 clocks and zero mismatches at both values in simulation for (a) and (b) (a behavioural BUFHCE model for (a)); (d) has the same RTL as (b).
- **Does `report_power` credit a held-off BUFHCE? No.** Variant (a): active clock row 2.05 mW, idle 2.04 mW; held off or running, the clock row is the same, as with the BUFGCE.
- **Does gating pay in the estimate? No: the CE-only block has the same clock row (2.37 and 2.36 mW) as the gated brief 270 block (2.34 mW idle), and is far below the gated v2.2 block (3.30 mW idle).**
- **`power_opt_design`:** its report lists 7 of the block's 2,365 registers as tool-gated (2,352 are already gated by the user's enables) and, in the engine, 22 of 60,402 registers and 17 of 85 BRAMs, with 170 BRAM write-mode changes. Block power is unchanged to 0.1 uW; the block costs 3 LUT more.
- Hold on paths entering the gated domain for (a): worst hold +0.118 ns (inside a block, gated register to gated register, skew +0.013 ns), worst setup into it +6.080 ns; the engine's worst setup path leaves the gated domain (a LayerNorm output register to the top-k selector's enable) at 0.000 ns with clock skew -1.505 ns, so BUFHCE with pblocks cut the skew from about 2 ns to about 1.5 ns but did not remove it. 3 BUFHCE, 7,110 gated registers.

## Known gaps and limits

- n = 1 run, one block. The miss of 0.030 ns is within the run-to-run placement variation seen here (+0.202 and +0.103 ns for variants of the same engine); one placement per RTL, no repeated seeds, so the engine verdict for the v2.2 block is "misses by 0.030 ns in one run", not a rate.
- The partner lane's own scripts for the engine benches (`golden_vs_rtl.py`, `engine_vs_rtl.py`) were not run on this block; the engine timing check was.
- Power by SAIF gives no credit for any gating (BUFGCE or BUFHCE), so the power comparison with the fallback is a tool-estimate comparison; the board result may differ and was not measured.
- Block-alone timing with the clock source property does not time output ports (no output delay), see above.
- The specification text the agent saw was edited by hand to remove file references and hidden-acceptance wording; the edit is recorded privately.
- The Verifier's own tests are not a pass criterion; the hidden checks are. The knowledge bank was not present as a sibling checkout for the live run (the pinned prompts were read from a separate checkout), as in brief 270.
- The variants are hand-made; they say what would have happened, not what the agent does.
- The partner lane's v2.1 and fallback engine figures quoted above are theirs, taken from the brief, and were not re-run here.

## Reproduce

- The agent step needs the partner lane's private specification and the brief 270 block, which are not in this repository. With a design directory `designs/<d>` in the agent's layout, a handover (`python -m flow.handover write`), and the changed `spec.md`:
  `python -m agent resume designs/<d> "<change request>" --harness claude_code --cc-model claude-sonnet-5-5 --cc-effort medium --verif-level V2 --stop-after 2 --budget-scale 2.0` (`--dry-run` first shows the entry stage).
- The SAIF flow: see the brief 266 and 270 READMEs. The engine timing check needs the partner lane's repository: `OOC_CLK_SRC=BUFGCTRL_X0Y16 vivado -mode batch -source scripts/synth_impl_ooc_top.tcl -tclargs 20.0 2`.
- The new check: `python3 flow/standards_check.py designs/<name>`; tests `flow/tests/test_standards_check.py` (`test_clk_04_*`) and `flow/tests/test_271_ooc_clock_src.py`.
