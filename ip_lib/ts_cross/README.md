# ts_cross 0.1.0

Crossing a time value from the time-of-day (PTP) clock domain into a fast datapath domain: the datapath owns a free-running time counter in its own clock, advanced by a fixed increment every clock, and the time domain sends a time value now and then by a request/acknowledge handshake; the datapath loads it plus the transit time it expects. A timestamp costs no crossing and no latency on the fast path; the price is an accuracy bound of one destination clock period plus drift, and a step in time_o at every update. Our own block. Datasheet: ip_lib/ts_cross/DATASHEET.md.

Generated from `ip.yaml` by `flow/net/ipdoc.py`; do not edit by hand.

**Verification: not assessed: no requirements recorded (no verif/testplan.yaml), so nothing here is traced to a requirement.** [VERIFIED.md](VERIFIED.md) is the generated, hash-pinned record; [what the label means](../../docs/verified.md).

Status: simulated against the simulation time (cocotb, Icarus Verilog 12, timescale 1 ns / 1 fs) across destination clock offsets of up to 100 ppm, update intervals of 2 us and 20 us, synchroniser depths of 2 and 3 and flow/cdc_inject.py's delay model, with the measured error inside the stated bound in every run; seeded faults run (one caught only under the delay model); out-of-context synthesis on an UltraScale+ part (cells, CDC classes, resources); not placed and routed, not run on a board.

## Parameters

| Name | Default | Allowed | Note |
|---|---|---|---|
| `W` | 64 | 8..64 | bits of the time value, in time units |
| `F` | 16 | 0..24 | fractional bits of the per-clock increment |
| `INC` | 406720388 | 1..4611686018427387903 | time units per destination clock times 2^F (default 6206.0606 ps x 2^16, the 161.1328125 MHz user clock with the unit ps); model.inc_for computes it |
| `SRC_INC` | 10000 | 1..4611686018427387903 | time units per source clock (default 10000 ps, a 100 MHz source clock); the block adds it to src_time because xpm_cdc_handshake takes the data one source clock after the request |
| `STAGES` | 2 | 2..4 | xpm_cdc_handshake DEST_SYNC_FF, the request synchroniser, in destination clocks |
| `ASTAGES` | 2 | 2..4 | xpm_cdc_handshake SRC_SYNC_FF, the acknowledge synchroniser, in source clocks |

Out-of-space values fail at elaboration with `$error` (tested: `W=7`, `W=65`, `F=25`, `STAGES=1`, `STAGES=5`, `ASTAGES=1`, `ASTAGES=5`).

## Interfaces

- `src_time`: native (dir slave); src_time[W]. the time at the source clock edge that accepts src_update, in the unit INC is made from; read at that edge only (a coherent value in the source domain)
- `src_update`: native (dir slave); src_update, src_busy. one source clock wide; ignored while src_busy (a request is in flight until the acknowledge has returned)
- `time_o`: native (dir master); time_o[W], epoch[16], upd_p, valid. the destination's time, registered, in the destination clock; steps at an update (forwards or backwards); epoch counts updates so that two stamps can be checked to be in one epoch

Clocks: `src_clk` (the time-of-day domain's clock; the toggle request is made and the acknowledge synchronised here), `dst_clk` (the fast datapath's clock; the time counter runs on it and the request is synchronised to it). Reset: `none`, active none, no reset input; every register loads its initial value at configuration, both domains together (reset model: reprogram).

## Latency and throughput

- request to load: STAGES + 1 to STAGES + 2 destination clocks after xpm_cdc_handshake takes the data (one more when the first stage resolves a clock late), then the load happens on the next clock; measured inside the window with and without the delay model
- src_busy: high for the request and the release, two passes through the handshake; measured 90 to 150 ns at a 100 MHz source; model.round_trip gives the upper bound from the clock periods
- time_o: a register read: no latency on the fast path, one counter value per destination clock
- accuracy: |time_o - true time| at most one destination clock period (transit) + one time unit (truncation) + drift (the clock offset in ppm times the longest time since a load); model.accuracy_bound; measured inside it in every run of the sweep
- throughput: one update per round trip at most (src_busy); the destination counter makes one value per clock

## Evidence

cocotb against the simulation time: the largest error over every destination edge after the first update, against the bound from model.py, at nine points and in a 36-run sweep (STAGES 2 and 3, offsets 0 and +-100 ppm, update intervals 2 us and 20 us, delay model off and two seeds); one epoch per accepted request; the free-running increment between updates; src_busy duration inside the model window; nine seeded faults (two of the first version replaced when the macro removed their target). Tests: `ip_lib/ts_cross/tb/test_ts_cross_rtl.py`.

Try it: `python3 -m pytest ip_lib/ts_cross/tb/test_ts_cross_rtl.py`.

Parameter points simulated: `STAGES=2, ASTAGES=2`; `STAGES=3, ASTAGES=2`; `STAGES=2, ASTAGES=3`; `STAGES=4, ASTAGES=4`.

Seeded faults (`faults.yaml`, run by `hil/ip_faults.py --blocks ts_cross`):

| Fault | What it breaks | Result |
|---|---|---|
| `no_transit_offset` | the load does not add the transit time, so the destination's time runs behind by the whole transit of the request | caught |
| `offset_one_stage_short` | the load adds one destination period too little, so the error window sits one period behind and leaves the bound | caught |
| `counter_stops_between_updates` | the destination counter does not run between updates | caught |
| `source_clock_not_added` | the data is taken one source clock after the request and the block does not add that clock, so the destination's time is one source period behind (the source period, 10 ns here, is outside the bound) | caught |
| `busy_not_held` | a request is accepted in any state, so the release branch never runs and the source stays in the sending state for ever | caught |
| `acknowledge_never_returns` | the destination never acknowledges, so the source stays busy for ever and only one update is made | caught |
| `epoch_does_not_count` | epoch never changes, so a user cannot tell that time_o stepped | caught |
| `request_never_dropped` | the request is never dropped after the acknowledge, so the handshake never completes and only one update is made | caught |
| `offset_ignores_late_resolution` | the load offset is centred on the nominal transit window (STAGES + 1 to STAGES + 2 periods), not the one that includes a first stage resolving a clock late; correct in a zero-delay simulation, outside the bound under flow/cdc_inject.py's delay model | caught |

## Boundary and reuse

- Registered outputs: yes: time_o, epoch, upd_p and valid are registers of dst_clk; src_busy is a register of src_clk.
- Clock crossings: the block IS a clock crossing, for a time value, built on AMD's xpm_cdc_handshake (data and request) whose own constraints the flow applies (flow/xpm_cdc.tcl); the block adds no constraints of its own.
- Part, board or pin: none (the macro is the same on 7-series and UltraScale+; the accuracy figures are simulation).
- Depends on: nothing.

## Cost table

measured in results/252_cdc_uptake (out-of-context synthesis on xck26, W 64 and 48, STAGES 2 and 3).

Licence: MIT (this repository).

## Known gaps and limits

- Time_o steps at every update, forwards or backwards, by the accumulated error: two stamps in different epochs must not be subtracted; the accuracy bound has the destination clock offset in it, which the block does not know; src_time must be a coherent value (a counter value in the source domain); the unit and the nominal period are fixed by INC at build time; no slew, no frequency correction; no leap or wrap handling of the source time.
- Board: no board run of this entry is recorded; its evidence is simulation.
- Cost: no out-of-context characterisation (no `characterisation:` in ip.yaml), so resources, Fmax and power are not measured for this entry.
- The delay model is cycle-level (one extra destination clock at the first stage, at random): it shows the bound survives a late resolution, not the rate at which one happens.
- One part (xck26) for synthesis, no place and route, no timing of the path from the macro data register through the adder at speed, no board run, no real PTP source behind src_time.
- The bound has no term for the source time itself (its own uncertainty to UTC, the PTP servo): it is the error of the destination against the SOURCE counter, not against UTC.

## Next steps

1. Place and route it in a design with a 161 MHz datapath and measure the path from the macro's data register to the counter.
2. Add a slew option (spread a correction over many clocks) if a user needs time_o never to step backwards.

## History

- 0.1.0 (2026-11-30): First version (brief 252): a time value from the time-of-day domain into a fast domain by a free-running destination counter corrected through a request/acknowledge handshake, with a transit offset centred on the window that includes a late first stage, an epoch counter, its own constraints (`constraints/ts_cross.tcl`), a model of the formulas, a bench that measures the error against the simulation time across a clock offset and under the delay model, and nine seeded faults.

Full entries: [CHANGELOG.md](CHANGELOG.md).
