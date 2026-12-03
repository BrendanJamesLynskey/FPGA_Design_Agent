# Brief 266: a low-power expertise (power requirement, design choices, measured check)

Status 2026-12-03: items 1 to 3 built and tested; item 4 (a LayerNorm unit from a partner lane's private specification) run to stage 2 in six live runs, scored on the hidden side, and its three scored blocks measured with SAIF at full annotation (the slot job, run by the planner 07:23 to 07:36). The partner lane's own power scripts did not run on these blocks (see Known gaps and limits). Plain headline first.

## Headline

- **Did the agent meet the SAIF power requirement? No.** With the net names xsim writes renamed (`records/saif_names_fix.json`), Vivado's `read_saif` annotated 100 percent of the nets of all three scored blocks
  (`records/ln_blocks_normalised.json`). Active dynamic power at 50 MHz: 2.46 mW (A1), 2.50 mW (A3), 3.13 mW (B1), against a goal of at most 2 mW; idle: 2.37, 2.34 and 3.00 mW against at most 0.2 mW.
  The clock row is almost all of it (2.38, 2.34 and 3.02 mW active). All three are below the hand-written block's published 4.11 mW active and 3.97 mW idle.
  Before the names fix the same blocks read 81 to 82 percent annotated, and A3 read 8.67 mW active (`records/ln_blocks_raw_names.json`): an under-annotated SAIF overstated power 3.5 times here.
- **The report gives no credit for a gated clock, measured.** In the gating demonstration (`gate_demo/`, 64 stages of 32 bits, 50 MHz) a clock enable cut dynamic power from 4.18 to 1.64 mW active and from 3.80 to 1.16 mW idle;
  the BUFGCE version read 4.57 and 4.20 mW, and its clock row stayed at 4.20 mW even with the enable stated constant 0 by `set_case_analysis`. So a goal on idle power with the clock included cannot be shown met for a
  BUFGCE design by Vivado's estimate; it needs another method (a board measurement or a stated clock duty), which is a follow-up.
- **Did it meet the hidden bit-exact check? Yes, for every run scored.** 6 of 6 runs have 0 mismatches on the partner lane's 2,026 vectors (bench written for this brief, start on the falling edge) and 0 on the 10,000 vectors of its unit script when that script drives start on the falling edge and waits 10 clocks after reset.
  The unit script as written (start at the rising edge, no wait after reset) passes 2 of the 6 blocks (A1, A2) and times out on 4 (A3, A4, B1, B2) while every value is right: a start that races the block, and blocks that need clocks after reset release before they accept a start.
  Both are recorded; the specification says nothing about readiness after reset.
- **Latency:** 190 to 247 clocks in the six runs (A2: 208), against 262 for the hand-written block and a limit of 256. All six meet the latency limit.
- **At what cost?** Plan-cost estimates (Claude Code on the subscription, not a bill) of 2.21 to 4.16 USD per run, six live runs. Stage 2 passed in 2 of 6 runs (one per arm); the other four stopped on the stage-2 gates. Two of the four stops are a **conflict
  between the specification and the agent's own standards gate**: the specification allows one BUFGCE, and the standards rule against gated clocks refused it. Fixed in this PR (below); run A3 passed after it.
- **How far did vectorless and SAIF disagree?** The vectorless dynamic figure was 3 to 5 times the SAIF figure on every block (before the names fix): 12.43, 10.22 and 9.01 mW against 8.67, 3.21 and 2.44 mW active. The vectorless number states nothing about idle.
- **A BUFGCE-gated clock gets no clock-power credit in the report.** Idle and active clock power were nearly equal on the gated blocks (clock row 2.34 and 2.37 mW) and on the ungated one (3.02 mW): UG907 says clock activity comes from the constraints, not the SAIF.
  The goal "at most 0.2 mW idle, clock included" therefore cannot be shown met by SAIF alone for a gated clock; a way to state the enable's duty is a follow-up.

## What was built

| Part | Where |
|---|---|
| Typed goals `power@saif`, `idle_power@saif`, `energy_per_op@saif` with an activity condition; vectorless total unchanged | `flow/goals.py`, `docs/low_power.md` |
| SAIF power flow (scripts, parsing, coverage and confidence, raw against normalised names, the verdict) | `flow/power_saif.py` |
| Closure G4 judges SAIF goals on `power_saif.json`, never on the vectorless number | `agent/graph/closure.py` |
| Low-power lever list (advisory), build hook `FDA_POWER_LEVERS=1` | `flow/power_levers.py`, `flow/power_levers.tcl`, `flow/build.tcl` |
| Skill routing: a power requirement routes the `low-power` and `power-analysis` sections | `agent/graph/router.py` |
| A declared clock gate (architecture.yaml `clock_gates`, or a reasoned `std-waive` on the BUFGCE line) passes STD-CLK-01 and is its input's clock domain | `flow/standards_check.py`, `flow/architecture.py` |
| Knowledge-bank skills (KB PR 123): `vivado-power-estimation-and-saif`, `vivado-power-opt-design`, `low-power-levers-ranked`, `artix7-power-levers`, `zynqmp-power-levers` | the KB repository |

## Records

- `PREREG.md`: written before the first live run of the case (arms A power-aware and B power removed; scoring; stopping rules). One amendment: a run stopped by a harness fault is repeated once; A needed three repeats (below).
- `records/agent_runs.json`: the six stage-2 runs (cost, gate result, stop reason, hidden mismatches, latency).
- `records/ln_blocks_raw_names.json`: out-of-context post-route figures (LUT, FF, DSP, block RAM, WNS at 20 ns) and SAIF power of the three scored blocks with the net names as xsim wrote them (coverage 81 to 82 percent: reported, not used to pass).
- `records/saif_names_fix.json`: the same SAIF of one block before and after renaming.
- `records/ln_blocks_normalised.json`: the same three blocks with the SAIF net names normalised (100 percent annotated); the power figures in the headline.
- `gate_demo/`: the public synthetic block, bench and scripts for the clock-gating demonstration (free-running, clock enable, BUFGCE); its figures are in `records/gate_demo_power.json`.

### The six runs (numbers only)

| Run | Arm | Stage-2 gates | Plan cost USD | Hidden 2,026 vectors | Latency clk | Why it stopped |
|---|---|---|---|---|---|---|
| A1 | power-aware | stopped | 3.26 | 0 bad | 207 | STD-CLK-01 and STD-CDC-01 refused the allowed BUFGCE |
| A2 | power-aware | stopped | 3.08 | 0 bad | 208 | the same refusal after the gate could be declared in architecture.yaml; the agent did not declare it |
| A3 | power-aware | **passed** | 2.68 | 0 bad | 247 | after the waiver route and its message |
| A4 | power-aware | stopped | 4.16 | 0 bad | 190 | STD-CDC-01 and one of the agent's own tests |
| B1 | power removed | **passed** | 3.23 | 0 bad | 212 | |
| B2 | power removed | stopped | 2.21 | 0 bad | 205 | the standards gate |

Scored blocks (A3, B1, A1), out of context, post-route, 20 ns, xc7a100tcsg324-1, Vivado 2026.1:

| Block | LUT | FF | DSP | WNS ns | Active dynamic mW (cov) | Idle dynamic mW (cov) | Vectorless mW |
|---|---|---|---|---|---|---|---|
| A3 | 1,167 | 2,365 | 5 | +9.49 | 8.67 (81 %) | 6.08 (81 %) | 12.43 |
| B1 | 1,182 | 2,476 | 5 | +8.68 | 3.21 (82 %) | 3.01 (82 %) | 10.22 |
| A1 | 1,287 | 2,357 | 4 | +7.08 | 2.44 (82 %) | 2.37 (82 %) | 9.01 |

The hand-written block of the partner lane (its published figures, Vivado 2025.2): 262 clocks, 2,032 LUT, 3,050 FF, 5 DSP; 4.11 mW active, 3.97 mW idle (83 percent matched), 18.78 mW vectorless. All three blocks use fewer flip-flops
(2,357 to 2,476) and fewer LUTs than it. A3's active and idle figures are dominated by the unmatched 19 percent of nets at the default toggle rate (after renaming: 2.50 mW active on 100 percent coverage); the table above is the raw-names reading and is not used to pass anything.

**Cost of power awareness (arm A against arm B), stated as a null:** with n = 1 to 3 per arm and the stage-2 stops above, the records do not show a difference in area, latency or plan cost between the arms (A3 and B1: 1,167 against 1,182 LUT, 247 against 212 clocks, 2.68 against 3.23 USD).
Power is not compared, because no block of either arm has a figure that may be used to pass a goal yet.

## Findings that changed the code

1. The agent's own standards gate refused the clock gate the specification allows (STD-CLK-01, STD-CDC-01); the repair message did not say how a gate is allowed. Now: a declared gate is accepted and is its input's domain; the message says how to declare it.
2. `read_saif` misses nets whose xsim name has a bracket before its end (the 80 to 83 percent of the partner lane's report is the same figure). `normalise_saif` fixes the form; the flow reads raw and normalised and keeps both.
3. On 7-series Vivado implements a BUFGCE as a BUFGCTRL (enable CE0): the lever dump looks for that.
4. The estimates of SAIF-annotated power treat clock nets from the constraints: a gated clock is not credited (see Headline).
5. The partner lane's unit script drives start at the rising edge: two of three blocks fail it as written while passing every value check, which is the race the amendment warned about.

## Known gaps and limits

- **The partner lane's own power scripts did not run on these blocks.** In the slot job their netlist simulation produced no SAIF (their power step then stopped: `ln_active.saif` does not exist), so the
  side-by-side cross-check with their 83 percent annotation is not done. Their 83 percent probably has the same doubled-backslash name cause found here; that is a prediction, not a finding.
- The low-power lever dump ran on the three routed blocks (private); its counts are not published.
- The closure loop does not run the scenario benches itself. The agent runs here stopped at stage 2; the SAIF step and the scoring were run outside the loop, so the loop's closure on a SAIF goal has fixture tests only.
- A power goal only in `spec.yaml` does not route the power skills; the spec's words do.
- Stage 2 passed in 2 of 6 runs; n is 1 to 3 per arm. No claim about the arms rests on it. Live run 6 of at most 8; no further run was started once the weekly reading reached 45 percent.
- The runs used the models Claude Code `claude-sonnet-5-5` at medium effort; the plan cost is an estimate, not a bill.
- The partner lane's specification, code and results are private and are kept out of this repository (numbers only here). The agent never saw the held-back vectors or the unit script.
- Vivado 2026.1 (the repository's release) for every number here; the partner lane's published figures are from 2025.2.

## Reproduce

- Fixture tests: `python -m pytest flow/tests/test_266_power_saif.py agent/tests/test_266_saif_goals.py flow/tests/test_standards_check.py`.
- The SAIF flow on any routed checkpoint: `python -m flow.power_saif plan <dir> --dcp <post_route.dcp> --top <top> --bench <tb> --dut-path <dut> --clock-mhz 50 --scenario active:<clk per op>:<warm-up ns>:<words> --scenario idle:::<words>`,
  then run the steps in `<dir>/manifest.json` (Vivado, xsim, `python -m flow.power_saif normalise`, Vivado), then `python -m flow.power_saif collect <dir>` and `evaluate <spec.yaml> <dir>/power_saif.json`.
- The clock-gating demonstration: `results/266_low_power/gate_demo/run.sh <workdir>` with Vivado 2026.1 sourced, in a heavy slot.
- The scored case is not reproducible from this repository (private specification); the records here are its numbers.
