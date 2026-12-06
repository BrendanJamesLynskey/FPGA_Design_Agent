# dds_awg 0.3.0

DDS/AWG stimulus source: phase accumulator, sine table, triangle, saw and square, amplitude shift. f_out = f_tick * step / 2**PHASE_W.

Generated from `ip.yaml` by `flow/net/ipdoc.py`; do not edit by hand.

**Verification: not assessed: no requirements recorded (no verif/testplan.yaml), so nothing here is traced to a requirement.** [VERIFIED.md](VERIFIED.md) is the generated, hash-pinned record; [what the label means](../../docs/verified.md).

Status: simulated bit-exact against hil/instruments/models.py in both variants and measured out of context on an Artix-7 (xc7a100t, Vivado 2026.1); the 0.1.0 design (one table, before the variants) was measured on the Nexys A7-100T inside b30_hil_audio (1 kHz sine at the audio jack, 999.99 Hz, THD 1.32 %); the 0.2.0 variants have not been run on a board.

## Parameters

| Name | Default | Allowed | Note |
|---|---|---|---|
| `IMPL` | bram | bram, lut, bram_reg, lut_reg | implementation variant of the sine table (see variants); the _reg variants register tick, step, wave and amp_shift once (brief 286) |
| `PHASE_W` | 32 | 8..48 | accumulator width |
| `LUT_W` | 8 | 4..12 | sine table address bits (must not exceed PHASE_W) |
| `OUT_W` | 16 | 4..24 | output sample bits |

Constraints: `LUT_W <= PHASE_W`.

Out-of-space values fail at elaboration with `$error` (tested: `LUT_W=2`, `IMPL=rom`).

## Interfaces

- `sample`: native; tick, step, wave, amp_shift -> sample (signed), phase_o

Clocks: `clk`. Reset: `rst`, active high, synchronous.

## Latency and throughput

- tick_to_sample: 1 clock
- throughput: one sample per tick

## Evidence

Bit-exact against the Python models in `hil/instruments/models.py` (plain Python written from the definitions, not from the RTL); cocotb with Icarus Verilog 12. Tests: `hil/tests/test_30_ip_rtl.py`, `designs/b30_hil_audio/tests/test_hil_audio_rtl.py`.

Try it: `python3 -m pytest hil/tests/test_30_ip_rtl.py designs/b30_hil_audio/tests/test_hil_audio_rtl.py`.

Parameter points simulated: `PHASE_W=32, LUT_W=8, OUT_W=16`; `PHASE_W=24, LUT_W=6, OUT_W=12`; `IMPL=lut, PHASE_W=32, LUT_W=8, OUT_W=16`; `IMPL=lut, PHASE_W=24, LUT_W=6, OUT_W=12`; `IMPL=['bram_reg', 'lut_reg'], PHASE_W=32, LUT_W=8, OUT_W=16`; `IMPL=['bram_reg', 'lut_reg'], PHASE_W=24, LUT_W=6, OUT_W=12`.

Seeded faults (`faults.yaml`, run by `hil/ip_faults.py`):

| Fault | What it breaks | Result |
|---|---|---|
| `sine_wrong_slice` | the table address skips the top phase bit, so the sine runs at twice the frequency (bram variant) | caught |
| `lut_sine_wrong_slice` | the same fault in the lut variant's table address (added with the variants) | caught |
| `bram_next_entry` | the registered table read is one entry ahead of the phase (bram variant) | caught |
| `triangle_no_fold` | the triangle is a saw at twice the rate | caught |
| `shift_logical` | amplitude scaling shifts zeros into negative samples | caught |
| `regin_step_not_captured` | the _reg variants never capture the phase step (the phase never advances) | not run |

## Variants

Selected by `IMPL`; every variant has the same ports, the same bit-exact result and the same tests. Latency is clocks from an accepted input to its result; II (initiation interval) is clocks between accepted inputs, 1 meaning a new input every clock.

| Variant | What | Latency | II | Use when |
|---|---|---|---|---|
| `bram` | sine table in block RAM, addressed one clock early so the RAM's output register delivers the sample on time | `1` | `1` | measured: at LUT_W 12, 137 LUTs against 871 and faster (174 against 148 MHz); at LUT_W 8 still the fewer LUTs (133 against 171) but slower (180 against 195 MHz); boundary timed, brief 283 |
| `lut` | sine table as an asynchronous ROM in LUTs, read from the phase register | `1` | `1` | measured: the faster choice at LUT_W 8 (195 against 180 MHz) for 58 more LUTs; the crossover between LUT_W 8 and 12 was not measured |
| `bram_reg` | the bram variant with tick, step, wave and amp_shift registered once, so no path runs from those ports into the ROM address or the output stage | `2` | `1` | the control inputs come from another block or a pin and the generator must meet a faster clock than bram does with its boundary timed; every output (sample, phase_o) is one clock later, the sample sequence is unchanged; about 40 flip-flops more (tick, step, wave, amp_shift) |
| `lut_reg` | the lut variant with tick, step, wave and amp_shift registered once | `2` | `1` | the same, for the LUT ROM variant; one clock more latency |

Measured at PHASE_W 32, LUT_W 8, OUT_W 16: built alone (out of context) on an Artix-7, xc7a100tcsg324-1, for a 4.0 ns clock (250 MHz), Vivado 2026.1 (build 6511674). Not run on a board.

| Variant | DSP | Block RAM tiles | LUT | Fmax estimate (MHz) | II | Latency |
|---|---|---|---|---|---|---|
| `bram` | 0 | 0.5 | 133 | 180 | 1 | 1 |
| `lut` | 0 | 0 | 171 | 195 | 1 | 1 |
| `bram_reg` | 0 | 0.5 | 135 | 197 | 1 | 2 |
| `lut_reg` | 0 | 0 | 172 | 216 | 1 | 2 |

Fmax is estimated from one routed run at the target clock (1000 / (period - WNS)); it is not a closure at that frequency. WNS (worst slack against the clock) below zero means the target was missed. The block's ports are timed: every input and output has a delay of a quarter of the period against a virtual clock that carries the block's clock insertion (briefs 274 and 276; an assumed budget, not a measured parent), so WNS and Fmax include the paths at the ports. Each row's `before_boundary` field in the JSON keeps the figures measured with the ports unconstrained.

<details><summary>Every measured point (8 rows; source: <a href="char/xc7a100tcsg324-1.json">char/xc7a100tcsg324-1.json</a>)</summary>

| Variant | PHASE_W | LUT_W | OUT_W | LUT | FF | LUT RAM | Block RAM tiles | DSP | WNS (ns) | Fmax estimate (MHz) | Dynamic power (W) | Latency | II |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `bram` | 32 | 8 | 16 | 133 | 49 | 0 | 0.5 | 0 | -1.551 | 180.1 | 0.011 | 1 | 1 |
| `bram` | 32 | 12 | 16 | 137 | 49 | 0 | 2 | 0 | -1.751 | 173.9 | 0.019 | 1 | 1 |
| `lut` | 32 | 8 | 16 | 171 | 56 | 0 | 0 | 0 | -1.118 | 195.4 | 0.014 | 1 | 1 |
| `lut` | 32 | 12 | 16 | 871 | 100 | 0 | 0 | 0 | -2.772 | 147.7 | 0.080 | 1 | 1 |
| `bram_reg` | 32 | 8 | 16 | 135 | 88 | 0 | 0.5 | 0 | -1.084 | 196.7 | 0.010 | 2 | 1 |
| `bram_reg` | 32 | 12 | 16 | 136 | 88 | 0 | 2 | 0 | -1.148 | 194.3 | 0.018 | 2 | 1 |
| `lut_reg` | 32 | 8 | 16 | 172 | 95 | 0 | 0 | 0 | -0.626 | 216.2 | 0.010 | 2 | 1 |
| `lut_reg` | 32 | 12 | 16 | 871 | 139 | 0 | 0 | 0 | -2.454 | 154.9 | 0.047 | 2 | 1 |

Dynamic power is vectorless (default toggle rates, no simulation activity): use it to rank variants, not as a measurement. Regenerate with `python3 -m flow.ipchar dds_awg` (Vivado, minutes per point).

</details>

## Boundary and reuse

- Registered outputs: yes.
- Clock crossings: none.
- Part, board or pin: none (the sine table is built in an initial block with $sin; Vivado 2026.1 synthesises it; rom_style attributes steer the variants).
- Depends on: nothing.

## Cost table

measured costs are in the Variants section above; in context inside b30_hil_audio the 0.1.0 design measured 115 LUT, 48 FF, 1 RAMB18 at PHASE_W 32, LUT_W 8, OUT_W 16 (Vivado 2026.1, xc7a100t -1, timing met at 100 MHz; results/vivado_2026_1_remeasure/b30_hil_audio.json).

Licence: MIT (this repository).

## Known gaps and limits

- No table interpolation: the sine's spurs are set by LUT_W (about -6 dB per bit below the carrier, 8 bits: SFDR near 48 dB for the table alone); no phase offset input.
- Seeded faults not run: `regin_step_not_captured`.
- The 0.2.0 variants have not been run on a board; the board measurement is of the 0.1.0 single-table design.

## Next steps

1. Run the 0.2.0 variants on the Nexys A7 inside b30_hil_audio and repeat the audio-jack tone measurement.

## History

- 0.3.0 (brief 286): New variants `bram_reg` and `lut_reg`: tick, step, wave and amp_shift are registered once, every output one clock later, the sample sequence unchanged. `bram` and `lut` are unchanged.
- 0.2.0 (2026-11-12; reset change 2026-11-14): 2026-11-14 (brief 70): the `bram` variant's table register has no reset or enable pin: the reset and the tick choose the read address instead (AMD DRC REQP-1840), and the table is a constant computed by a function (the old `$rtoi` in an initial block is not read by the reset check's front end). Same values and behaviour; the sine table entries are bit-identical (checked against the old expression for four table sizes).
- 0.1.0 (2026-11-11): First version: simulated against the Python models, seeded faults caught, measured on the Nexys A7-100T inside designs/b30_hil_audio where noted in README.md.

Full entries: [CHANGELOG.md](CHANGELOG.md).
