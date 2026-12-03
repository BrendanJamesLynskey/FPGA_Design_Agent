# Brief 272: pre-registration, the agent changes its own LayerNorm block to specification v2.3 (clock enables only)

Written 2026-12-03 20:17:53 (machine clock) before any live run of this brief, and committed and pushed before it. Nothing of the partner lane's specification, code, vectors or results is in
this public folder (their repository is private); the private records are kept outside the public repository and only the figures named below come here.

## What is tested

Brief 271 had the agent move its LayerNorm unit to version 2.2 (output and valid registers on the free-running clock) and measured four clockings of the block in the whole
engine. The partner lane did not accept a hand-made clock-enable variant, because their requirement claims the design agent's own output. Their version 2.3 asks for clock
enables only: one clock drives every flip-flop, no clock buffers or other clock primitives, and power figures are printed with their annotation coverage (at least 90 percent).
The questions: (1) can the agent alone, with no hand edit to its RTL, make this change with both values of the second parameter bit-exact; (2) is the netlist free of clock
primitives; (3) does the whole engine with the new block meet 50 MHz, setup and hold, in the partner lane's flow; (4) what are the block's size, latency and power, with coverage,
against the fallback and against brief 271's block.

## Path (chosen before the run)

As briefs 270 and 271: `python -m agent resume <design-dir> "<change request>"` (modify path, behaviour change enters at stage 0). The starting design is the agent's own brief 271
output (its handover is the agent-written one from that run). The change request is in my own words from version 2.3 and says nothing about how to build the block. The
variants of brief 271 (hand-made) are not inputs. No hand edit to the agent's RTL at any point.

## Arm and runs

One arm, n = 1: the agent (Claude Code, `claude-sonnet-5-5`, effort medium, verification level V2, harness arm H1, stop after stage 2). At most 2 live runs; the second only if the first
stops on a harness fault (tool or infrastructure error, not a failed gate). Both would be reported. The Verifier extends its own tests (both values of the second parameter, and a
test or check that no clock primitive remains) and never sees the hidden side. The specification given to the agent is the version 2.3 text with repository file references, the list
of traps, the hidden-acceptance wording and the measured columns removed (the fallback's figures stay). The agent code used for the live run is the head of the brief 271 pull request
(#400, not yet merged: it adds the advisory standards check for gated-clock outputs and the out-of-context clock-source default), prompts pinned as on that commit.

## Scoring (hidden side, never by the agent or a model)

1. Both values of the second parameter against the partner lane's 2,026-vector file for each value, bit-exact.
2. The partner lane's 10,000-vector unit script at both values.
3. Latency in clocks (at most 256) and valid-pulse width at both values.
4. A diff of the new RTL against the brief 271 block (lines and reason).
5. Netlist inspection on the routed block: the clocking section of the utilization report and a listing of clock-group primitive cells inside the block; pass is zero clock buffers
   (BUFGCE, BUFHCE, BUFGCTRL, BUFR, BUFH, BUFIO) and zero clock-gating cells in the block, every flip-flop clock pin on the block's clock input net.
6. Engine timing check: a private copy of the partner lane's engine at the version 2.3 commit with the block in place of the fallback, out of context in Vivado 2026.1 with the clock
   source property set to a global-buffer site, 20 ns: setup WNS/TNS, hold WHS/THS, failing endpoint count, worst paths.
7. Same-flow block figures as brief 271 (out of context, xc7a100tcsg324-1, 20 ns; LUT, FF, DSP, BRAM, WNS; SAIF power active and idle with annotation coverage beside each figure, and the
   report_power clock row separately). A figure under 90 percent coverage does not count.

## Pass criteria

- Function: items 1 to 3 zero mismatches, latency at most 256 clocks at both values, valid one clock wide.
- Clocking: item 5 passes.
- Engine: setup WNS at least 0 and hold WHS at least 0 at 20 ns with zero failing endpoints.
- Targets: block-alone WNS at least 0, at most 2,500 LUT, 3,000 FF, 8 DSP, 0 BRAM, active and idle power below the fallback in the same flow (3.02 mW and 2.87 mW), coverage at least 90 percent.
- Reference only, no threshold: brief 271's block (3.46 / 3.30 mW), brief 270's (2.50 / 2.34 mW), and a hand-made clock-enable variant from brief 271 (2.53 / 2.36 mW, clock row 2.37 / 2.36 mW).

## Stopping rules

- No new live run once the weekly usage reading is 65 percent or more; all work stops at 70 percent (`BLOCKED:`). The reading was 54 percent at the start.
- No Vivado outside heavy slot 2. Nulls and failures first: a run that fails a check is reported as it stands, with its figures.
- No generic-lesson pull request unless the run shows a new general lesson.

## Amendment 1 (planner, owner direction of 2026-12-03; written 2026-12-03 20:23:27, after run 1 had started at 20:19:52 and before any result of run 1 was read)

Run 1 is unchanged: the agent alone, no planner input, as registered above. Honest note on timing: the amendment reached the executor while run 1 was already running, so it is registered after run 1 started, not before.

Conditional run 2, labelled **Designer adopting a planner suggestion**, scored separately from run 1. It happens only if run 1's block fails any hidden check, the engine timing, the clocking inspection, or power below the fallback (still at most 2 live runs in total). In it the change
request names, in plain words, the approach of the planner's clock-enable-only candidate from brief 271 (every register on clk with enables; no clock primitive), with that candidate's diff against the brief 271 v2.2 block attached as a notes file in the design folder. The candidate's RTL is never copied into
the design or the run folder; the Designer must review the suggestion and adopt or reject it in its own run, so the run record shows which. Same hidden scoring and pass criteria as run 1; reported next to run 1, never merged with it.

## Amendment 2 (planner, 2026-12-03 20:24:39; before any result of run 1 was read)

Conditional run 2 is labelled **landing a known-good planner suggestion through the change path**, never as the agent solving the change unaided: the planner's candidate was already scored on the hidden checks in brief 271. Adoption must be substantive: the run record must show the Designer's own model, tests and repair loop running on the adopted change, plus any changes it made to the candidate. A verbatim copy marked adopted is not enough; the report gives the Designer's diff against the candidate. This wording is used in the PREREG, the public README and the report. Run 1 is unchanged.
