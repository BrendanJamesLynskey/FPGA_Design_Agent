# ts_cross datasheet (version 0.1.0, brief 252)

Crossing a time value from the time-of-day (PTP) clock domain into a fast datapath domain. The datapath owns a **free-running time counter in its own clock** (`acc`, advanced by `INC / 2^F` time units every
destination clock). The time-of-day domain now and then samples its time and sends it through a request/acknowledge handshake; the datapath loads it, plus the transit time it expects, into the counter. A timestamp is
a register read in the datapath's own clock: no crossing, no latency, no bit-by-bit synchronised bus. Our own block, written from scratch; the design idea (a counter in the destination domain, corrected from the
time domain) is the one Edwards (2026, section 5.8) gives. Every figure below is measured in simulation (`results/252_cdc_uptake/`, Icarus Verilog 12, cocotb, timescale 1 ns / 1 fs) or in an out-of-context
Vivado synthesis run on one UltraScale+ part; none is from a board and none is from a real PTP source.

## Ports and parameters

Source domain (`src_clk`): `src_time[W]` (the time at the edge that accepts `src_update`), `src_update` (one clock), `src_busy` (a request is in flight). Destination domain (`dst_clk`): `time_o[W]` (registered), `epoch[16]`,
`upd_p` (one clock when `time_o` has just stepped), `valid` (at least one update loaded). No reset input. `W` 8..64; `F` 0..24 fractional bits of the increment; `INC` time units per destination clock times 2^F (the
nominal period of `dst_clk` in the unit you want, times 2^F, rounded: `model.inc_for(period, F)`; the default is 6206.0606 ps x 2^16 for the 161.1328125 MHz user clock, unit ps); `STAGES` 2..4 (request
synchroniser, destination clocks); `ASTAGES` 2..4 (acknowledge synchroniser, source clocks).

## Behaviour (measured; `model.py` states the formulas and the bench asserts them)

| Figure | Value |
|---|---|
| Request to load (source edge that sampled the time, to the destination edge that loads it) | `STAGES` to `STAGES + 1` destination periods nominal; up to `STAGES + 2` when the first stage resolves a clock late (the delay model) |
| What the load adds | `(STAGES + 1)` periods, the middle of the window `[STAGES, STAGES + 2]` that includes the late resolution |
| Error of `time_o` against the source time | nominal `0` to `+1` destination period (always ahead); with a late resolution `-1` to `+1` period |
| Accuracy bound | `1 period + 1 time unit + drift`; drift = clock offset in ppm x the longest time since a load (update period + `STAGES + 2` destination periods + `ASTAGES + 2` source periods); `model.accuracy_bound` |
| Measured, 161.13 MHz destination (6.206 ns), 100 MHz source, 36 runs (`results/252_cdc_uptake/ts_cross_sweep.json`) | worst error 6.03 ns at 0 ppm against a bound of 6.21 ns; with the destination 100 ppm off and an update every 20 us the worst was 8.10 ns against 8.22 ns; every run inside its bound |
| `src_busy` high | 40 to 70 ns at `STAGES` 2 or 3, `ASTAGES` 2 and a 100 MHz source (measured over the sweep); `model.round_trip` gives the upper bound from the clock periods |
| Between updates | `time_o` advances by `INC / 2^F` (rounded down) every destination clock; it never stalls |
| At an update | `time_o` **steps**, by up to the error accumulated since the last one, forwards or backwards; `epoch` counts the updates (16 bits, wraps) |

## What a user could get wrong

* **Two stamps from different epochs must not be subtracted.** `time_o` steps at every update, backwards as well as forwards (the destination counter runs at its own crystal's rate, the source's time is the truth,
  and the load moves the counter onto it). An interval measured across an update has the step in it. Take `epoch` with the stamp and compare only stamps of one epoch, or accept the step. There is no slew.
* **The bound is against the SOURCE counter, not against UTC.** Whatever the PTP servo, the grandmaster and the cable add is in `src_time` already and is not in this bound. A 6 ns result from this block on a source
  that is itself +-20 ns of UTC is not a 6 ns timestamp (Edwards 2026, ch. 14 makes the same point about clock agreement).
* **The drift term has a clock offset in it that the block does not know.** `INC` is made from the nominal period; a crystal 100 ppm off drifts 100 ns in a millisecond. Choose the update interval from your crystal's
  tolerance and the accuracy you need: `drift = ppm x interval`. With a crystal tolerance of 50 ppm and a 1 us bound on the drift, update at least every 20 us.
* **`src_time` must be a coherent value at the source edge.** The block reads it at one edge only (it is registered into `data`), so it must be a counter value of the source domain that is correct at that edge. Do not
  feed it a value that was itself crossed bit by bit. The unit is whatever `INC` is made in; a source in nanoseconds and `INC` in picoseconds are different units.
* **No reset.** Every register loads its initial value at configuration, both domains together (reset model: reprogram). `valid` stays 0, and `time_o` counts from zero, until the first update is loaded.
* **A new request while `src_busy` is dropped, not queued.** `src_update` is ignored while a request is in flight. Updates are rate-limited to one per round trip (about 70 ns here at most); a source that
  wants every update must wait for `src_busy` to fall.
* **The constraints are part of the block.** `constraints/ts_cross.tcl` (applied after synthesis, from `flow/build.tcl`, like `flow/xpm_cdc.tcl`) writes a false path to the first stage of each toggle chain and a max
  delay of `STAGES` destination periods from the data register to the counter. Without it the data path to the counter is an untimed crossing. It finds the cells by the property `TS_CROSS` the RTL puts on them.
  The data bus is a multi-bit crossing and is safe only because the destination reads it `STAGES` or more clocks after the request toggled and the source holds it until the acknowledge returns: a longer data path than
  `STAGES` periods breaks that, so the max delay is a bound that matters, not a formality (measured in simulation: a data register that changes while the request is in flight gives a wrong time, a seeded fault).
* **A first stage that resolves late shifts the load one clock.** The offset the block adds (`STAGES + 1` periods) is centred on the window that includes that clock; without that clock the error is `0` to `+1` period
  (always ahead), with it `-1` to `+1`. A block centred on the nominal window would be accurate in a zero-delay simulation and outside its bound under the delay model (seeded fault `offset_ignores_late_resolution`).
* **`report_cdc` raises Critical rows on the data path (measured).** In the out-of-context synthesis on xck26 (`results/252_cdc_uptake/summary.md`) Vivado reports 64 rows of CDC-1 (Critical, "1-bit unknown CDC circuitry") from `data_reg` to `acc_reg`, beside the two expected CDC-3 (Info, synchronised with ASYNC_REG) rows, with the max-delay exception already applied. `flow/cdc_structure.py` classes the same crossings as a hand-built handshake (64) and two synchronisers, none unsafe. The flow's post-synthesis gate `post_synth_cdc_no_critical` (STD-CDC-02) fails on Critical rows, so a design that instantiates the block needs a `cdc_waivers` entry for them with the reason (the data is read only after the request has crossed; this datasheet), or the data path rebuilt on `xpm_cdc_handshake`. Neither is done here; no design instantiates the block yet.

## Verification

`model.py` states the formulas (increment, transit window, load offset, accuracy bound, round trip); `tb/ts_cross_cocotb.py` measures: the error of `time_o` against the simulation time at every destination edge after
the first update, against the bound (nine points: `STAGES` 2 to 4, offsets of 0, +-20, 50 and +-100 ppm, update intervals of 1.5 us to 6 us, delay model off and four seeds); one epoch per accepted request and one-clock
`upd_p`; the free-running increment between updates; the `src_busy` time inside the model window. 36 further runs (`results/252_cdc_uptake/ts_cross_sweep.py`). Nine seeded faults (`faults.yaml`), all caught
(`results/252_cdc_uptake/faults.json`); one is caught only under the delay model. The delay model is cycle-level: it shows the bound survives a late resolution, not how often one happens.
