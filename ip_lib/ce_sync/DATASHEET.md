# ce_sync datasheet (version 0.1.0, brief 251)

A level synchroniser whose flip-flops are clock-enabled once every `M` destination clocks. `STAGES` flip-flops in series share one free-running
divide-by-`M` enable, so each stage has `M` clock periods to settle instead of one. It trades latency for MTBF. It is our own block (AMD's
`xpm_cdc_single` has no clock enable); the technique is the owner's practice, and the macro and report it is compared with are the ones
Edwards (2026, section 5.3) recommends. Every figure below is measured in simulation (`results/251_ce_sync/`, Icarus Verilog 12, cocotb) or in an
out-of-context Vivado run on one UltraScale+ part; none is from a board.

## Ports and parameters

`dst_clk`; `d[W]` (asynchronous, a level); `q[W]` (synchronised). No reset input. `W` 1..64 (each bit synchronised on its own), `STAGES` 2..8, `M` 1..16
(1 is an ordinary synchroniser), `INIT` (the value every stage loads at configuration; the enable counter loads 0).

## Behaviour (measured; the model declares the formulas and the test asserts them)

| Figure | Value |
|---|---|
| Latency, d changes to q shows it | `(STAGES - 1) x M + 1` to `STAGES x M` destination clocks; the free-running enable phase decides where |
| Examples | `STAGES 2, M 2`: 3 to 4 clocks. `STAGES 2, M 1`: 2 clocks. `STAGES 4, M 4`: 13 to 16 clocks (each end reached in the tests) |
| Settling time of each stage | `M` destination clock periods, less the stage's clock-to-output, routing and set-up (the multicycle path of M) |
| Shortest level always seen at q | `M x (STAGES + 1)` clocks (the contract); a level shorter than `M` clocks can be missed (a one-clock pulse is missed at some enable phase, measured) |
| q update rate | q changes only on an enable edge: it holds each value for a multiple of `M` clocks |

## The input contract

* **d is a level.** It must stay stable for at least `M x (STAGES + 1)` destination clocks. Use the block for levels (status, mode, enable and
  ready flags, interrupt levels held until acknowledged) or inside a handshake. **Never use it for a single-cycle pulse**: with `M > 1` the
  first stage samples only one clock in `M`, so a short pulse can fall between two enable edges and be lost. (Use a toggle synchroniser or a
  handshake for pulses.)
* **Bits are independent.** `W > 1` is `W` copies of the chain on one enable. A change of several bits at once can appear at q over two enable
  periods with a mixture of old and new bits. A value whose bits must be seen together needs a handshake, a Gray code or a multi-bit macro around it.

## What a user could guess wrong

* **The constraints are part of the block.** Without `constraints/ce_sync.tcl` (applied after synthesis, like `flow/xpm_cdc.tcl`) the tools time
  one period from stage to stage, the multicycle credit does not exist, and the first stage is an unconstrained crossing.
  The file writes, per instance, a false path to the first stage's D pin and `set_multicycle_path M -setup` and `M - 1 -hold` between stages,
  scoped to the chain's own cells (found by their name and the `CE_SYNC_M` attribute the RTL puts on them).
* **The enable phase is arbitrary.** The counter runs from configuration and has no relation to anything outside the block, so the latency is a
  range, not a number, and two instances are not phase-aligned with each other.
* **No reset.** Every register loads `INIT` (the counter 0) at configuration (reset model: reprogram). Nothing in the block can be reset by a
  signal, and the output holds `INIT` for at least `STAGES x M` clocks after configuration.
* **ASYNC_REG is on every stage and DONT_TOUCH is deliberately not.** Without ASYNC_REG the tools may place the stages apart and
  `report_synchronizer_mtbf` does not see the chain. With DONT_TOUCH (measured, Vivado 2026.1, xck26) synthesis builds the enable as a LUT hold
  mux in front of each flip-flop instead of using its CE pin: the LUT sits on the asynchronous input and between the stages, `report_cdc` raises
  CDC-17 (MUX hold controlled CDC structure) and `report_synchronizer_mtbf` writes no report ("not a properly formed synchronizer chain").
  Do not add DONT_TOUCH to the stages, and check after synthesis that each stage's CE pin is driven by the enable counter, not constant 1.
* **A multi-stage chain is not a longer multicycle.** Each stage-to-stage path is a multicycle path of `M`, not of `M x STAGES`.
* **7-series.** Vivado reports no MTBF there (and AMD publishes no device constants), so the flow gates a spec's MTBF requirement on the settling
  slack of each stage, not on a figure.
* **What the MTBF report says about this block** is measured in `results/251_ce_sync/README.md`; read it before quoting an MTBF.

## Verification

Model `model.py` (written from the stated behaviour); bench `tb/ce_sync_cocotb.py`: clock by clock against the model, the latency range at every
enable phase, the input-hold contract, and a metastability-injection model (stage 0 forced to X for a random resolution delay shorter than the
settling time it has, then to a random old-or-new value per bit): q is never X and moves from the old to the new value once; a negative
control with a resolution delay longer than the settling time shows X reaching q, so the check can fail. Six parameter points; 7 seeded faults
(`faults.yaml`), all caught (`results/251_ce_sync/faults.json`). The injection model is behavioural: it shows the structure absorbs a late
resolution, not the failure rate.
