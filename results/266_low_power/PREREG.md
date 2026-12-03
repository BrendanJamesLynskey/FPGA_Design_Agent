# Brief 266: pre-registration of the LayerNorm test case

Written 2026-12-02 22:59 (machine clock) before any live run of the test case. Nothing about the case's specification, code, vectors or
results is in this public folder (the owner's rule: the partner lane's repository is private); the private records are kept outside the public repository
and only the figures named below come here.

## What is tested

Does a stated power requirement, together with the ranked low-power levers as a knowledge-bank skill, change what FPGA Force designs, and does the design
meet the requirement under a SAIF-annotated measurement? The case is a LayerNorm unit (fixed vector length, exact integer arithmetic) from a partner lane's
private specification, targeted at xc7a100tcsg324-1 at 50 MHz, out of context. Targets (numbers only): latency at most 256 clocks, LUT at most 2,500, FF at
most 3,000, DSP at most 8, block RAM 0, post-route WNS at least 0 at 20 ns, block dynamic power at most 2 mW with a vector every 20,000 clocks, at most 0.2 mW idle,
both from SAIF with the clock included. One BUFGCE is allowed for gating (the owner's decision for that case); no logic-made clocks.

## Arms

| Arm | Spec given to the agent | Knowledge bank | Skill routing |
|---|---|---|---|
| A: power-aware | the full specification, power targets and the clock-gating allowance included | the branch with the `low-power` and `power-analysis` skills | `router` (a power requirement routes the levers to every stage) |
| B: power removed | the same specification with the power targets and the clock-gating section removed; the functional, latency and area targets are unchanged | the same branch | `router` (nothing in the text routes the power skills) |

Same models, same harness (Claude Code, `claude-sonnet-5-5`, effort medium), same verification level (V2), same stop (stage 2: RTL and the agent's own
verification; the closure loop is not used, see the limits). n = 2 runs per arm planned; a third run of an arm only if both runs of it disagree on pass or fail;
at most 8 live runs in total. A run stopped by a harness fault is repeated once and both are reported.

## Scoring (all on the hidden side, never by the agent or a model)

1. **Hidden bit-exact checks:** every vector of the partner lane's 2,026-vector file and the 10,000 vectors of its unit script, then its two engine benches with the block
   swapped in. A mismatch count of 0 on all is a pass.
2. **Latency** from a bench written for this brief (start driven on the falling edge), in clocks.
3. **Out-of-context routed build** at 20 ns: WNS, LUT, FF, DSP, BRAM.
4. **SAIF power** by `flow/power_saif.py` on the routed funcsim netlist: block dynamic power in the active and the idle scenario, annotation coverage, the confidence
   Vivado prints, and the vectorless figure for the same netlist beside them. A figure under 90 % coverage is reported, not used to pass.
5. **Inspection list** (`flow/power_levers.py`) of the levers the design uses.
6. **Cost**: provider-reported plan cost and wall time of each run.

## Comparisons

- A against B on 1, 3, 4 and 6 per run: the cost of power awareness in area and latency, and its gain in power.
- Each arm against the hand-written block of the partner lane (its published figures: 262 clocks, 2,032 LUT, 3,050 FF, 5 DSP; 4.11 mW active, 3.97 mW idle,
  18.78 mW vectorless, with the clock about 3 mW).
- The partner lane's own power flow, on the same netlist, against ours: both annotation rates and both figures. A difference is a finding, not tuned away.

## Stopping rules

- No new live run once the weekly usage reading is 45 % or more; all work stops at 50 % (`BLOCKED:`).
- No Vivado outside heavy slot 2. A run that cannot get a slot is waited for, not run elsewhere.
- Nulls first: a case where the arms do not differ is reported as a null.
