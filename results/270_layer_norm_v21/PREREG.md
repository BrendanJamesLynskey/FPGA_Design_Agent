# Brief 270: pre-registration, the agent changes its own LayerNorm block to specification v2.1

Written 2026-12-03 08:12:42 (machine clock) before any live run of this brief. Nothing of the partner lane's specification, code, vectors or results is in this
public folder (their repository is private); the private records are kept outside the public repository and only the figures named below come here.

## What is tested

Brief 266 produced a LayerNorm unit (fixed vector length, exact integer arithmetic, one allowed clock-gating primitive) with the agent, from a partner lane's
private specification, targeted at xc7a100tcsg324-1 at 50 MHz out of context. The partner lane adopted that block (run A3 of brief 266) and issued a
specification version 2.1 with three changes: (a) a vector-length parameter of which only one value is legal, (b) a second parameter with two legal values that
changes one constant of the arithmetic, (c) a statement that the block accepts its first start from the 10th clock after reset release (A3 already met this).
The question: can the agent, not a hand edit, move its own block to the new version, with both values of the second parameter bit-exact, and what does the
change cost against A3 in size, latency and power?

## Path (chosen before the run)

The agent's modify path: `python -m agent resume <design-dir> "<change request>"` (`agent/graph/pickup.py`), which copies a design into a new run, enters the graph at
the stage the change names (a behaviour or interface change enters at stage 0), hands the change to the owning roles (Modeller, Verifier, Designer) as the owner's
note, and re-runs every later stage. It needs a handover; a stage-2 run writes none, so one was written by hand for the starting design (A3's files, no measurements,
a gap for each missing category). Rejected: the given-RTL mode of brief 261 (it locks the RTL, so the Designer cannot change it), and a fresh run from the new
specification (it would not start from A3, and the block would no longer be a modification).

## Arm and runs

One arm, n = 1: the agent (Claude Code, `claude-sonnet-5-5`, effort medium, verification level V2, harness arm H1, stop after stage 2) with the new specification as
`spec.md` and the change request above. At most 2 live runs in total; the second only if the first stops on a harness fault (tool or infrastructure error, not a failed gate).
Both would be reported. The Verifier writes or extends its own bench from the new specification and never sees the hidden side. The specification given to the agent
is the partner lane's version 2.1 text with repository file references, the list of traps, the hidden-acceptance wording and the measured column of A3 removed
(the fallback's figures stay).

## Scoring (hidden side, never by the agent or a model)

1. Both values of the second parameter against the partner lane's 2,026-vector file for each value, bit-exact (mismatches 0).
2. The partner lane's 10,000-vector unit script (seed 1) at both values, run in a private copy of their repository at the version-2.1 commit with the block swapped in
   (falling-edge start, 10 clocks after reset, as in brief 266).
3. Latency from a bench with start on the falling edge, in clocks, at both values.
4. A diff of the new RTL against A3, as lines changed and the reason for each.
5. Same-flow measurement (Vivado 2026.1, out of context, xc7a100tcsg324-1, 20 ns): LUT, FF, DSP, BRAM, WNS; active and idle dynamic power by SAIF from the routed
   funcsim netlist with normalised net names (`flow/power_saif.py`), with annotation coverage; coverage under 90 percent is reported and not used to pass.
   Measured at the default parameter values and, for the resource and power figures, also at the second parameter value if the netlist differs.

## Pass criteria

- Pass on function: items 1 to 3 all zero mismatches, latency at most 256 clocks at both values.
- Pass on targets: WNS at least 0 at 20 ns, at most 2,500 LUT, 3,000 FF, 8 DSP, 0 BRAM, and active and idle power each below the partner lane's fallback measured in the same
  flow (3.02 mW and 2.87 mW), with coverage at least 90 percent.
- Comparison with A3 (1,167 LUT, 2,365 FF, 5 DSP, 247 clocks, 2.50 mW active, 2.34 mW idle): reported as differences; no threshold.

## Stopping rules

- No new live run once the weekly usage reading is 65 percent or more; all work stops at 70 percent (`BLOCKED:`). The reading is taken at the start and about every 20 minutes.
- No Vivado outside heavy slot 2. Nulls and failures first: a run that fails a check is reported as it stands, with its figures.
