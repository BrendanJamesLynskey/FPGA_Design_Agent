# ce_sync 0.1.0

Level synchroniser with a clock enable: STAGES flip-flops in series, all enabled together by one free-running divide-by-M enable, so each stage has M destination clock periods to settle. It trades latency for MTBF. Our own block, not an AMD macro (xpm_cdc_single has no clock enable); the technique is the owner's practice. Datasheet: ip_lib/ce_sync/DATASHEET.md.

Generated from `ip.yaml` by `flow/net/ipdoc.py`; do not edit by hand.

**Verification: not assessed: no requirements recorded (no verif/testplan.yaml), so nothing here is traced to a requirement.** [VERIFIED.md](VERIFIED.md) is the generated, hash-pinned record; [what the label means](../../docs/verified.md).

Status: simulated clock by clock against a Python model (cocotb, Icarus Verilog 12) at six (W, STAGES, M) points, with the latency range, the input-hold contract and a metastability-injection model checked; seeded faults run; its constraints and MTBF measured out of context on an UltraScale+ part (see the evidence and the gaps); not run on a board.

## Parameters

| Name | Default | Allowed | Note |
|---|---|---|---|
| `W` | 1 | 1..64 | bits, each synchronised on its own |
| `STAGES` | 2 | 2..8 | flip-flops in the chain |
| `M` | 2 | 1..16 | enable period in destination clocks; 1 is an ordinary synchroniser (no clock enable in effect) |
| `INIT` | 0 | 0..2147483647 | the value of every stage at configuration (its low W bits) |

Out-of-space values fail at elaboration with `$error` (tested: `W=0`, `W=65`, `STAGES=1`, `STAGES=9`, `M=0`, `M=17`).

## Interfaces

- `d`: native (dir slave); d[W]. an asynchronous LEVEL (each bit on its own), stable for at least M x (STAGES + 1) dst_clk; never a single-cycle pulse, never a bus whose bits must be seen together
- `q`: native (dir master); q[W]. d synchronised to dst_clk, (STAGES - 1) x M + 1 to STAGES x M clocks late; changes only on an enable edge

Clocks: `dst_clk` (the destination clock; the enable counter runs on it from configuration, so its phase is arbitrary). Reset: `none`, active none, no reset input; every register loads INIT (the counter 0) at configuration.

## Latency and throughput

- d to q: between (STAGES - 1) x M + 1 and STAGES x M destination clocks after d changed (measured at every enable phase at six points; both ends reached); the free-running enable phase decides where in the range
- q update: q changes only on an enable edge, so it holds each value for a multiple of M clocks
- input contract: d stable for at least M x (STAGES + 1) clocks is always seen at q (measured at every phase); a level shorter than M clocks can be missed (measured: a one-clock pulse is missed at some phase)
- throughput: one new level per M clocks at most: a level shorter than M clocks may be missed, and q holds a value for a multiple of M clocks

## Evidence

cocotb against ip_lib/ce_sync/model.py clock by clock at six points; the declared latency range measured at every enable phase with both ends reached; the input-hold contract (a level held M x (STAGES + 1) clocks is seen at every phase, a one-clock pulse is missed at some); a metastability-injection model (stage 0 forced to X for a random resolution delay shorter than its settling time, then to a random old-or-new value per bit) in which q is never X and moves from old to new once, with a negative control (resolution beyond the settling time) in which X does reach q. Tests: `ip_lib/ce_sync/tb/test_ce_sync_rtl.py`.

Try it: `python3 -m pytest ip_lib/ce_sync/tb/test_ce_sync_rtl.py`.

Parameter points simulated: `W=1, STAGES=2, M=2`; `W=1, STAGES=3, M=2`; `W=4, STAGES=2, M=3`; `W=1, STAGES=2, M=1`; `W=2, STAGES=4, M=4`; `W=1, STAGES=2, M=5`.

Seeded faults (`faults.yaml`, run by `hil/ip_faults.py --blocks ce_sync`):

| Fault | What it breaks | Result |
|---|---|---|
| `enable_every_clock` | the enable is always high, so the chain is an ordinary synchroniser with one clock per stage and the multicycle constraint would be wrong | caught |
| `divider_short_period` | the counter restarts at 1, so the enable comes every M - 1 clocks | caught |
| `output_one_stage_early` | q is taken from the stage before the last, one enable period early | caught |
| `later_stages_free_running` | stages after the first are not clock-enabled, so they get one clock to settle, not M | caught |
| `first_stage_free_running` | the first stage samples the input every clock and the second sees it with one clock to settle | caught |
| `inverted_data` | the first stage inverts the level | caught |
| `stage_dropped` | the last stage is bypassed, so the chain has one stage fewer than declared | caught |

## Boundary and reuse

- Registered outputs: yes: q is the last chain flip-flop.
- Clock crossings: the block IS a clock crossing, for levels; its constraints (constraints/ce_sync.tcl) write a false path to the first stage and a multicycle path of M between stages.
- Part, board or pin: none (ASYNC_REG on the stages, DONT_TOUCH deliberately off (it turns the clock enable into a LUT hold mux); the MTBF figure Vivado reports is UltraScale and UltraScale+ only).
- Depends on: nothing.

## Cost table

measured in results/251_ce_sync (out of context, xck26, against xpm_cdc_single with 2, 3 and 4 stages).

Licence: MIT (this repository).

## Known gaps and limits

- Levels only: a pulse shorter than M x (STAGES + 1) clocks may be missed, and a multi-bit value is not seen coherently (each bit settles on its own), so a bus needs a handshake or Gray code around it; the enable phase is free-running and unrelated to anything outside the block; the multicycle constraint must be applied (constraints/ce_sync.tcl) or the tools time one period per stage; whether Vivado credits the multicycle in report_synchronizer_mtbf is measured in results/251_ce_sync.
- Board: no board run of this entry is recorded; its evidence is simulation.
- Cost: no out-of-context characterisation (no `characterisation:` in ip.yaml), so resources, Fmax and power are not measured for this entry.
- The metastability model is behavioural (a forced X and a random resolution delay): it shows the chain is built so that a late resolution inside the settling time cannot reach q, not the failure rate; the failure rate is a device property (Vivado report_synchronizer_mtbf on UltraScale+, none on 7-series).
- No board run, and no 7-series build: the 7-series gate (settling slack per stage) is exercised by the flow tests on recorded text, not by a 7-series run of this block.

## Next steps

1. Run the block on the owner's board with a slow asynchronous input and compare the observed latency with the declared range.
2. Add a registered-enable variant if the enable's fan-out to W x STAGES clock-enable pins limits Fmax at wide W.

## History

- 0.1.0 (2026-11-30): First version (brief 251): a level synchroniser whose STAGES flip-flops are clock-enabled by one free-running divide-by-M enable, with its own constraints (`constraints/ce_sync.tcl`: a false path to the first stage, a multicycle path of M, hold M - 1, between stages), a cycle-accurate model, a metastability-injection bench, and seven seeded faults.

Full entries: [CHANGELOG.md](CHANGELOG.md).
