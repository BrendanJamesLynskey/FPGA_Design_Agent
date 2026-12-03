# Brief 270: the agent changes its own LayerNorm block to specification v2.1

Status 2026-12-03: one live run, scored on the hidden side and measured in the same flow as brief 266. Numbers only; the design is described in the
agent's own words as "a LayerNorm unit from a partner lane's private specification". Pre-registration: [PREREG.md](PREREG.md) (written before the run).

## Headline

- **Did both values of the new parameter pass every hidden check? Yes.** The agent (Claude Code, `claude-sonnet-5-5`, effort medium) changed its own block, from run A3 of
  [brief 266](../266_low_power/README.md), to the partner lane's specification v2.1 in **one live run, 20 minutes, 1.91 USD plan-cost estimate**
  (subscription, not a bill). At both values: 0 mismatches on the partner lane's 2,026 vectors, 0 mismatches on the 10,000 vectors of its unit script
  (falling-edge start, first start at the 10th clock after reset release), latency 247 clocks, the valid pulse one clock wide.
- **What did the change cost against A3? Nothing measurable.** 1,167 LUT and 2,365 FF (A3: 1,167 and 2,365), 5 DSP, 0 BRAM, latency 247 clocks (A3: 247). The second parameter value costs one LUT more (1,168).
  WNS +9.493 ns (second value +9.568 ns; A3 +9.493 ns).
- **Power, same flow, SAIF at 100 percent of nets annotated, confidence High:** active 2.50 mW and idle 2.34 mW at the default value (A3: 2.50 and 2.34), 2.52 and 2.35 mW at the second value. The fallback block
  in the same flow draws 3.02 mW active and 2.87 mW idle, so both are below it. The clock row is 2.34 mW of it, as in brief 266: the estimate gives no credit for the gated clock (see that README).
- **How the agent changed it:** 27 changed lines in 2 of 4 RTL files; the other two (clock gate, reset synchroniser) are byte-identical. See Records.

## What was done

- **Path.** The agent's modify path, `python -m agent resume <design> "<change request>"` (`agent/graph/pickup.py`). The change was a behaviour/interface change, so the run entered at stage 0: the Clarifier restructured the
  specification, and the Modeller, Verifier and Designer each received the change request as the owner's note. The starting design was A3's files. A stage-2 run writes no handover, which `resume` needs, so one was written by hand for it
  (no measurements, a gap for each missing category). The given-RTL mode of brief 261 was not usable: it locks the RTL.
- **Specification given to the agent:** the partner lane's v2.1 text with repository file references, the list of traps, the hidden-acceptance wording and A3's measured column removed. The Verifier extended its own bench and model to both
  values of the second parameter and never saw the hidden side.
- **Hidden scoring:** a bench written for brief 266, extended for both values (2,026 vectors each; vector 0 starts at the earliest legal clock after reset); the partner lane's own unit script at both values in a private copy of their
  repository; latency from the bench; a diff against A3.
- **Measurement:** Vivado 2026.1, out of context, xc7a100tcsg324-1, 20 ns, heavy slot 2; SAIF from the xsim run of the routed funcsim netlist, net names normalised by `flow/power_saif.py` (brief 266), scenarios as in brief 266
  (one vector every 20,000 clocks; 10,000 clocks idle).

## Records

- [records/ln_v21_numbers.json](records/ln_v21_numbers.json): every figure above.
- **RTL diff against A3, with the reason for each change (27 lines):**
  - top level, 10 lines: declare the two parameters (vector length, only 64 legal; epsilon shift, 26 default, 30 legal), and pass both to the core. Reason: the specification v2.1 interface.
  - core, 17 lines: declare the same parameters; an elaboration error for an illegal value of either (so a wrong instantiation fails loudly); the epsilon constant that was the literal for shift 26 becomes the parameter-derived
    constant added to the variance before the square root; one comment follows. Reason: step 4 of the arithmetic uses 2 to the power of the shift. Nothing else in the datapath, control, clock gate or reset path changed.
- Agent run: plan-cost estimate 1.91 USD, 20 minutes, three stages entered (requirements, planning, RTL); the first visit of each failed its gate and the second passed (the same repair loop as in brief 266).

## Known gaps and limits

- n = 1 run, one block: this shows the path works once, not how often. Success here may owe much to A3 already being parameter-friendly (a single constant changed).
- The specification text the agent saw was edited by hand to remove file references and hidden-acceptance wording; the edit is recorded privately, not here.
- The agent's own verification at stage 2 is not a pass criterion; the hidden checks are. No engine-level benches of the partner lane were run with the block swapped in.
- Power by SAIF gives no credit for the BUFGCE held off (brief 266): the board measurement, not done here, is where the gating saving shows. The result is below the fallback in the same flow, not below the later board goals.
- Resource and power figures at the second parameter value come from a separate implementation of that value; the two parameter values are different netlists.
- The partner lane's own power scripts were not run on these netlists.
- The skill-routing option of the earlier runs is not available on `resume`, so this run used the default (off). The power skills were therefore not routed to the Designer; the change did not touch the power structure.
- The starting design carried a hand-written handover; a stage-2 run could write one itself (follow-up).

## Reproduce

- The agent step needs the partner lane's private specification and the A3 design, which are not in this repository. With a design directory `designs/<d>` in the agent's layout, a handover (`python -m flow.handover write`), and the changed `spec.md`:
  `python -m agent resume designs/<d> "<change request>" --harness claude_code --cc-model claude-sonnet-5-5 --cc-effort medium --verif-level V2 --stop-after 2 --budget-scale 2.0`
  (`--dry-run` first shows the entry stage).
- The SAIF flow: `python -m flow.power_saif plan <dir> --dcp <post_route.dcp> --top <top> --bench <tb> --dut-path <dut> --clock-mhz 50 --scenario active:<clk per op>:<warm-up ns>:<words> --scenario idle:::<words>`, then the steps in
  `<dir>/manifest.json`, `python -m flow.power_saif normalise`, `collect` and `evaluate` (see the 266 README).
