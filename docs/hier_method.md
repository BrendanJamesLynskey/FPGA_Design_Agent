# Hierarchical design and verification behind `--hier on` (brief 382)

Design note, written before the code. Default is `off`, and `off` must change nothing.

## What is there today
Stage 1 writes `architecture.yaml` (blocks, interfaces as `{name, between, protocol}`) and it is approved and frozen. In stage 2 one
Modeller, one Verifier and one Designer each work on the whole design, and the gate simulates the whole. An interface has a name and a
protocol word: no signals, reset values or rules that a program could check. Requirements are not mapped to blocks.

## What round 1's stage-2 repair loops say
Source: the 34 runs of `results/333_rate_baseline/records/`, failing gate lines and the files changed between the stage-2 snapshots.

| Failed stage-2 visits (55) | Count | Would a block test have seen it? |
|---|---|---|
| synthesis report gate (timing) | 15 | no |
| customer requirement pending on formal (one run) | 6 | no |
| simulator time limit (two runs) | 10 | no |
| failing bench, with the verification level and customer gates (12 runs) | 24 | see below |

Of the 12 runs with a failing bench, 6 were fixed in the bench alone. In the other 6 the RTL changed: 4 faults lie inside one module
(a gated LED crossing, a CLEAR reading, I2C SCL timing, SPI SCLK idle level), 1 is a status bit composed across modules, 1 is a pad
direction at the top. **So few: at most 4 of 34 runs (8 of 55 visits) had a fault a block test could have seen.** In each the whole-design
bench found it on the first visit, so no visit would have happened earlier; the gain could only be a smaller thing to debug. Round 1's
designs are small (30 of 34 have two or more modules). This is not evidence about larger requests.

## Design: the least new machinery
No new stage, gate name, graph node or role prompt change while the switch is off.

1. **Contracts** (`contracts.yaml`, the Designer, stage 1): per block the module, instance name, files, clock, reset and requirement ids; per
   interface the producer, consumer, signals (width, driver, reset value), handshake, who may stall (and for how long), ordering and error
   behaviour. Code checks it (`flow/contracts.py`); the stage-1 exit refuses a missing or contradictory one. It is frozen with the architecture
   and changed only by the existing `ARCH_CHANGE_REQUEST.yaml` path.
2. **Block benches** (new role `blocktests`, stage 2, before the RTL): one call per block. It may read only a packet code makes for that block
   (its contract slice, parameters, the texts of its requirements) and write `tests/blocks/<block>_bench.py`. No RTL, no other file.
   The harness writes the pytest entry and runs two seeds, so convention misses cannot happen there.
3. **Monitors**: plain Verilog generated from the contracts (reset values, handshake rules, stall bound, unknown values, and in the whole design
   the wiring between the two ends), added by `flow/cocotb_run.py` to every simulation: block tests and whole alike, Icarus and Verilator.
4. **Gate**: after lint and the model check, the block tests run first. The whole-design simulation starts only when every block passes. A block
   whose contract slice, packet, bench and RTL are unchanged since it passed is not run again, so a contract change re-tests only what it touches.
5. **Routing**: a monitor line names the interface, rule and side, so code picks the owner: the RTL of the driving block, the block bench when the
   bench drove the breaking value, or the top-level wiring.
6. **Integration**: the Verifier also gets a generated summary of the interfaces and of the requirements no single block holds.

Blocks are done one after another. Brief 265 runs a verification lane beside a design lane; it has no per-block lanes, and its turn budget and
file attribution are shared, so `--hier on` refuses `--concurrency on`. It also refuses VHDL and services other than the default.

## Reused
The architecture approval and change path, `RoleJail`, `run_writing_role`, `flow/cocotb_run.py`, the stage-2 gate and its owner map.

## What could make it worse than today
- **More turns**: one more model call per block on every run, and block failures use up the five stage-2 visits.
- **More bench faults**: benches were already the commonest cause above (6 of 12). Every block adds one.
- **Wrong interface frozen early**: the contract is written before any simulation. A change costs a stage-1 visit (cap 3).
- **Shared misreading**: the block bench author cannot see the RTL, but the Designer wrote the contract it works from. Requirement texts are copied
  from `spec.yaml`, not reworded; signal semantics are the Designer's.
- **False refusals** from monitors stricter than the request (for example a payload that may legally change while stalled).
- **Verifier sight**: it now learns where the block boundaries are (no RTL, and no file it was denied before). The planner should decide this.

# Using it, and what was built

    python -m agent run <spec.md> --name <n> --hier on            # default off

Needs the private prompts `graph/hier/*` (not yet in the pinned knowledge commit, so the switch is refused until the pin moves), all three services,
SystemVerilog and `--concurrency off`. With `--sim-only` the run ends after stage 2 and starts no chip tool. `python3 flow/contracts.py check designs/<name>` checks a contract by hand.

| Piece | Where |
|---|---|
| Contract format, checker, requirement map, packets, monitor generator, ownership of a violation | `flow/contracts.py` |
| Monitors attached to every simulation; a broken contract fails the run even when every test passes | `flow/cocotb_run.py` |
| Block bench author, block gate with its cache, routing, gate lines | `agent/graph/hier.py` |
| Role wall of the block bench author (`blocktests`) | `agent/graph/roles.py` |
| Contracts frozen with the architecture | `flow/architecture.py` |

Run files, all under the design's `build/hier/`: `on` (the marker), `requirement_map.json` (also in `summary.json`), `block_packet.yaml`, `block_results.json`
(a block is run again only when its contract slice, requirement texts, bench or sources change), `monitor_log.jsonl`, `run/<block>/` and `sim/`.

## Monitor rules

| Rule | What it says |
|---|---|
| `reset` | From the second clock of reset, a signal has the value the contract gives it |
| `known` | No unknown value where a value is promised |
| `held`, `payload_stable` | An offer stays, and stays the same, until it is taken |
| `max_stall` | No wait is longer than the bound in the contract |
| `ack_without_req`, `pulse_width` | No answer without a question; a pulse lasts one clock |
| `width` | Each port is as wide as the contract says |
| `wiring` | In the whole design, both ends of an interface between blocks are equal on every clock |

Each monitor
prints an `on` line; a monitor that does not print it fails the run, so silence means "no violation", not "nothing watched". Each rule is reported once per run.
The rules start with the first reset a block sees (brief 455): a reset that comes through a synchroniser is still low for the first clocks of a simulation. A bench that
never resets is watched from the 64th clock, a block without a reset from the first.

## What is not checked, or not known

- Data values, ordering and error behaviour: the contract records `ordering` and `errors`, no monitor checks them. Only the tests can.
- `max_stall` counts clocks and is only as true as the bound the Designer wrote.
- Signals are sampled at the rising edge of each block's one clock: nothing between edges, no falling-edge or DDR interface, no crossing timing.
- A block is built with its module's default parameters; a design whose behaviour depends on parameters set by `top` is tested alone at the defaults.
- The block simulation is Icarus only; the whole design runs on Verilator and Icarus as before.
- The monitors also run inside the mutation run when its copy of the design carries the marker; whether that raises the score has not been measured.
- `axi4` interfaces get only the rules above for each channel written as its own interface, not an AXI protocol check.
- One request has gone through it with a live model (brief 455, [record](../results/455_several_blocks/README.md)): four blocks, simulation only, and every hidden test passes. The flow
  did not sign it off, because of a fault of its own. The block tests found no design fault in it, so whether they find real ones is known only from planted faults
  (`agent/tests/test_382_hier_rtl.py`), and nothing here shows that runs succeed more often.
- The Designer has a tool for the tests of the whole and used it before any block was tested; it has none for the block tests, and it can read them.
