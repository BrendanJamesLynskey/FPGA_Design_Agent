# Brief 271: pre-registration, the agent changes its own LayerNorm block to specification v2.2 (outputs on the free-running clock)

Written 2026-12-03 13:27:36 (machine clock) before any live run of this brief. Nothing of the partner lane's specification, code, vectors or results is in this
public folder (their repository is private); the private records are kept outside the public repository and only the figures named below come here.

## What is tested

Brief 270 moved the agent's LayerNorm unit (fixed vector length, exact integer arithmetic, one allowed clock-gating primitive) to the partner lane's version 2.1. The
partner lane then took that block back out of its engine: alone it passes, but inside the engine with the clock buffer modelled it misses 50 MHz on Vivado 2026.1,
because the block's output and valid registers sit on the gated clock, which is about 2 ns later than the free-running clock at the point where the engine captures
them. Their version 2.2 requires the output and valid signals to come straight from flip-flops on the free-running clock (a clock enable allowed, no logic between those
flip-flops and the ports), counted in the budget and the latency, and adds the whole engine's timing to acceptance. The questions: (1) can the agent, not a hand edit,
make this change with both values of the second parameter bit-exact; (2) does the engine with the new block meet 50 MHz, setup and hold, in the partner lane's flow;
(3) what does the change cost against brief 270 in size, latency and power; (4) what general lesson does the agent keep.

## Path (chosen before the run)

As brief 270: `python -m agent resume <design-dir> "<change request>"` (modify path, behaviour change enters at stage 0), with a hand-written handover for the starting design
(the brief 270 output, no measurements). The change request states the output rule in the owner's words and nothing about how to build it.

## Arm and runs

One arm, n = 1: the agent (Claude Code, `claude-sonnet-5-5`, effort medium, verification level V2, harness arm H1, stop after stage 2). At most 2 live runs; the second only
if the first stops on a harness fault (tool or infrastructure error, not a failed gate). Both would be reported. The Verifier extends its own bench and never sees the
hidden side. The specification given to the agent is the partner lane's version 2.2 text with repository file references, the list of traps, the hidden-acceptance wording
and the measured columns removed (the fallback's figures stay). The agent code used for the live run is the unchanged main branch (the new check and flow default of this
brief are added after the run, so they cannot influence it).

## Scoring (hidden side, never by the agent or a model)

1. Both values of the second parameter against the partner lane's 2,026-vector file for each value, bit-exact.
2. The partner lane's 10,000-vector unit script at both values (private copy of their repository, falling-edge start, 10 clocks after reset).
3. Latency in clocks and valid-pulse width at both values.
4. A diff of the new RTL against the brief 270 block (lines and reason).
5. Engine timing check: a private copy of the partner lane's engine at the version 2.2 commit with the block in place of the fallback, out of context in Vivado 2026.1 with the
   clock source property set to a global-buffer site (as their acceptance says), 20 ns: setup WNS/TNS, hold WHS/THS, failing endpoint count, worst path start and end; hold on
   paths entering the gated domain is inspected specifically.
6. Same-flow block figures as brief 270 (out of context, xc7a100tcsg324-1, 20 ns; LUT, FF, DSP, BRAM, WNS; SAIF power with normalised names and coverage; under 90 percent
   coverage never passes a goal).

## Pass criteria

- Function: items 1 to 3 zero mismatches, latency at most 256 clocks at both values, valid one clock wide.
- Engine: setup WNS at least 0 and hold WHS at least 0 at 20 ns with zero failing endpoints.
- Targets: block-alone WNS at least 0, at most 2,500 LUT, 3,000 FF, 8 DSP, 0 BRAM, active and idle power below the fallback in the same flow (3.02 mW and 2.87 mW), coverage at least 90 percent.
- Comparison with brief 270 (1,167 LUT, 2,365 FF, 5 DSP, 247 clocks, 2.50 mW active, 2.34 mW idle): reported as differences; no threshold.

## Generic lesson (public)

An advisory standards check for a module output port driven by a register on a gated or derived clock and consumed in the parent clock domain, with two fixture tests (one hit,
one clean); the agent's out-of-context flow setting the clock source property by default, with the before and after slack of the brief 270 block recorded; a journal line and a backlog line.

## Stopping rules

- No new live run once the weekly usage reading is 65 percent or more; all work stops at 70 percent (`BLOCKED:`). The reading was 51 percent at the start.
- No Vivado outside heavy slot 2. Nulls and failures first: a run that fails a check is reported as it stands, with its figures.
