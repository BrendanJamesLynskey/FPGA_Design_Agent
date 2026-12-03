# Low power: a requirement, the design choices it asks for, and a measured check (brief 266)

Status: advisory levers and an opt-in measurement step. The build's own `report_power` is still the vectorless total (gate G4). Nothing here changes a gate for
a design without a SAIF goal.

## What a power requirement can be

| Goal | Written | Judged on |
|---|---|---|
| plain power | `power<=0.5W` | the build's vectorless on-chip total (as before) |
| power for a stated activity | `power<=2mW@saif`, or in `spec.yaml goals:` `{metric: power_w, op: le, bound: 0.002, at: {activity: saif, clock_mhz: 50, scenario: "one vector every 20000 clk", scope: dynamic, hier: <block>}}` | a SAIF-annotated `report_power` of the routed design, never a vectorless number |
| idle power | `idle_power<=0.2mW@saif` | the same, for a scenario that starts nothing |
| energy per operation | `{metric: energy_per_op_j, op: le, bound: 5e-8, at: {activity: saif, clock_mhz: 50, clk_per_op: 20000}}` | `P * clk_per_op / clock_mhz` from the SAIF run; mapping form only |

`at` keys: `activity` (`saif`, `vectorless`), `clock_mhz`, `scenario` (words), `scope` (`dynamic`, the default, or `total` with device static power), `hier` (one hierarchy row:
the goal bounds that block alone), `clk_per_op`. A goal is a bound: `=` is refused. A power goal with `at` does not replace the vectorless limit of gate G4; the board
limit is still judged beside it. Why dynamic is the default scope: device static power does not depend on the RTL, and is larger than a milliwatt-class goal on most parts.

## Measuring: `python -m flow.power_saif`

`plan` writes the Vivado and xsim scripts for a routed checkpoint, `collect` parses the reports into `power_saif.json`, `evaluate` judges a spec's SAIF goals on it.
The steps: funcsim netlist and vectorless report from `post_route.dcp`; a bench runs each scenario against the **netlist** with `log_saif` on the block after a
warm-up; `read_saif -strip_path` into the routed design; `report_power` in uW, plain and by hierarchy. The rules, all in `flow/power_saif.py`:

- the verdict needs a SAIF read of the routed netlist that annotated **at least 90 %** of the nets (`Design Nets Matched`); a smaller figure is reported with its coverage and the
  confidence Vivado prints, and is not used to pass or fail a goal;
- an RTL-simulation SAIF is recorded as `basis: rtl` and never used; the bench clock must equal the goal's `clock_mhz`; the scenario's clocks per operation must equal the goal's;
- the vectorless figure of the same netlist is carried beside every verdict; a SAIF goal is never passed on it;
- **net names**: xsim writes some net names (those with a bracket before the end, such as a LUT output named after the register it feeds) as `(\\br\[0\]_i_29_n_0\  (T0 ...`, which `read_saif` does not match (81 to 83 percent coverage on every block measured; 1,521 unmatched design nets on one block, all
  with a bracket in the name). `python -m flow.power_saif normalise <saif>...` rewrites them (the original is kept as `<name>.orig.saif`); `power.tcl` reads the original (`power_<scenario>_rawnames.rpt`) and then the
  normalised file (the report that decides), and `collect` records both coverages. On the one block measured the rewrite gave 100 percent and changed the active dynamic figure from 8.67 to 2.50 mW (`results/266_low_power/records/saif_names_fix.json`);
- **a gated clock is not credited**: clock-net activity comes from the constraints (UG907), so a clock gated by a BUFGCE shows nearly the same Clocks row idle and active. On 7-series the BUFGCE is a BUFGCTRL in the netlist (enable CE0).

The bench must connect the netlist through the include `netlist_conn_include` generates (funcsim netlists name each element of a vector port as an escaped scalar), elaborate with
`-timescale 1ns/1ps`, and, when it also measures latency, drive `start` on the falling edge. It must check `valid` pulse width, not only values.

In the closure loop, G4 includes the SAIF goals (`agent/graph/closure.py _saif_g4`): with no `power_saif.json` in the build directory the goal is not met, and the detail says to run
the step. The loop does not run the scenario benches itself: they are written by the Verifier for the block and run by `flow.power_saif`; wiring that into the loop is future work.

## Allowing a gated clock

The standards gate STD-CLK-01 refuses a BUFGCE or BUFHCE by default (use a clock enable). When the specification allows one (for example a power goal with the allowance stated), declare it in `architecture.yaml`:
`clock_gates: [{instance: u_gate, primitive: BUFGCE, enable: en_q, reason: "<the requirement that allows it>"}]`, or put `// std-waive: STD-CLK-01 <the requirement that allows it>` on the instance line. A declared
gate's output counts as its input's clock domain (no STD-CDC-01 second domain); a gate built from logic (`assign gclk = clk & en`) is refused either way. Found in brief 266: without this the agent stopped at stage 2 on a gate the specification allowed.

## Levers: what the Designer gets and what the build records

A spec that mentions power routes the knowledge-bank sections `low-power` and `power-analysis` to every stage (`agent/graph/router.py`, rule added by brief 266; needs
`--skill-routing router`): `low-power-levers-ranked`, `vivado-power-estimation-and-saif`, `vivado-power-opt-design`, and the family skill (`artix7-power-levers`,
`zynqmp-power-levers`). The spec's own words are what route them; a power goal only in `spec.yaml` does not.

`flow/power_levers.py` is the inspection list: with `FDA_POWER_LEVERS=1` the build runs `flow/power_levers.tcl` after `report_power` (the agent's `build` tool sets it when the spec has a
power goal or budget), and `python -m flow.power_levers <build_dir> [rtl files]` writes `power_levers.json`: BUFGCE/BUFHCE with a signal on CE, registers whose CE is a signal by block, block
RAM enables and output registers, DSP48 registers, and a clock built from logic in the RTL. **Advisory**: no gate reads it; an unused lever is not a failure.

## Known gaps and limits

- Vectorless and SAIF estimates are Vivado's models, not measurements at the supply; no board is involved.
- Clock nets take their activity from the timing constraints, not from the SAIF (UG907). See `results/266_low_power/README.md` for what that did to a clock gated part of the time.
- The levers list is ranked by documented effect; sizes are per design.
- Versal is not covered (`power_opt_design` is unsupported there).
