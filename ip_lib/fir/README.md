# fir 0.2.0

FIR filter with runtime-loadable coefficients, full-precision output and valid/ready streams, in four implementations that trade multipliers for speed: multiply-accumulate (MAC) engines on DSP slices with block RAM or with LUT RAM, one time-shared DSP MAC, and a fully parallel form with one LUT-built multiplier per tap.

Generated from `ip.yaml` by `flow/net/ipdoc.py`; do not edit by hand.

**Verification: not assessed: no requirements recorded (no verif/testplan.yaml), so nothing here is traced to a requirement.** [VERIFIED.md](VERIFIED.md) is the generated, hash-pinned record; [what the label means](../../docs/verified.md).

Status: simulated bit-exact against ip_lib/fir/model.py: every variant at four parameter points, a differential test across the variants, and an adversarial bench (coefficient beats between samples, reloads with results in flight, resets mid-stream); measured out of context on an Artix-7 (xc7a100t, Vivado 2026.1); not yet run on a board.

## Parameters

| Name | Default | Allowed | Note |
|---|---|---|---|
| `IMPL` | dsp_bram | dsp_bram, dist_ram, serial, lut_mult, dsp_bram_reg, dist_ram_reg, serial_reg | implementation variant (see variants) |
| `TAPS` | 16 | 2..256 | number of taps (lut_mult up to 64) |
| `DATA_W` | 16 | 4..24 | sample bits, signed |
| `COEF_W` | 16 | 4..18 | coefficient bits, signed |
| `FOLD` | 4 | 1..256 | taps per multiply-accumulate engine for dsp_bram and dist_ram (2..min(TAPS, 256) there); serial and lut_mult ignore it |

Constraints: `DATA_W + COEF_W + clog2(TAPS) <= 48`.

Out-of-space values fail at elaboration with `$error` (tested: `IMPL=fast`, `TAPS=1, FOLD=1`, `FOLD=32`, `DATA_W=25`, `COEF_W=19`, `DATA_W=24, COEF_W=18, TAPS=256, FOLD=8`, `IMPL=lut_mult, TAPS=65`).

## Interfaces

- `coefficients`: valid/ready stream; c_valid, c_ready, c_data (signed COEF_W), c_last. h[0] first; c_last (or the TAPS-th beat) ends a load; no sample is taken while c_valid is high
- `samples`: valid/ready stream; s_valid, s_ready, s_data (signed DATA_W)
- `results`: valid/ready stream; m_valid, m_ready, m_data (signed ACC_W = DATA_W + COEF_W + clog2(TAPS))
- `status`: native; busy (high while the memories are cleared after reset)

Clocks: `clk`. Reset: `rst`, active high, synchronous.

## Latency and throughput

- sample_to_result: the LATENCY localparam of fir (clocks from the accepting clock to m_valid, with m_ready high); per variant below
- after_reset: busy for FOLD clocks (folded variants) or one clock (lut_mult)
- throughput: one sample every II clocks (the II localparam; per variant below); results wait for m_ready without loss

## Evidence

Bit-exact against `ip_lib/fir/model.py` (plain Python written from the definition, not from the RTL); cocotb with Icarus Verilog 12. Every variant at four parameter points with random input gaps and output back-pressure, a coefficient reload mid-stream and the full-precision corner; the measured latency and II equal the declared ones; a differential test feeds every variant the same values and compares their outputs; an adversarial bench (written by an independent reviewer) interleaves coefficient beats with samples, reloads with results in flight and resets mid-stream, rebuilding the expected outputs from the handshakes. Tests: `ip_lib/fir/tb/test_fir_rtl.py`.

Try it: `python3 -m pytest ip_lib/fir/tb/test_fir_rtl.py`.

Parameter points simulated: `IMPL=['dsp_bram', 'dist_ram', 'serial', 'lut_mult', 'dsp_bram_reg', 'dist_ram_reg', 'serial_reg'], TAPS=16, DATA_W=16, COEF_W=16, FOLD=4`; `IMPL=['dsp_bram', 'dist_ram', 'serial', 'lut_mult', 'dsp_bram_reg', 'dist_ram_reg', 'serial_reg'], TAPS=7, DATA_W=12, COEF_W=10, FOLD=3`; `IMPL=['dsp_bram', 'dist_ram', 'serial', 'lut_mult', 'dsp_bram_reg', 'dist_ram_reg', 'serial_reg'], TAPS=33, DATA_W=18, COEF_W=18, FOLD=8`; `IMPL=['dsp_bram', 'dist_ram', 'serial', 'lut_mult', 'dsp_bram_reg', 'dist_ram_reg', 'serial_reg'], TAPS=2, DATA_W=4, COEF_W=4, FOLD=2`.

Seeded faults (`faults.yaml`, run by `hil/ip_faults.py --blocks fir`):

| Fault | What it breaks | Result |
|---|---|---|
| `delay_no_shift` | the sample leaving one engine's segment does not reach the next engine (folded variants with more than one MAC) | caught |
| `acc_not_cleared` | each output adds onto the last one's partial sums | caught |
| `sweep_wrong_way` | the delay line is read forwards, so the taps meet the wrong samples | caught |
| `coef_wrong_field` | a coefficient is written into the field of the wrong MAC engine | caught |
| `sample_with_coef` | a sample offered beside a coefficient beat is acknowledged and then dropped | caught |
| `ram_one_read_register` | the RAM's read latency drops to one clock, so data and the MAC pipeline flags are a clock apart | caught |
| `product_unsigned` | the LUT multipliers treat negative samples as large positive ones | caught |
| `delay_line_broadcast` | every tap sees the previous sample instead of its own delay | caught |
| `latency_declared_short` | the declared LATENCY no longer matches the clocks the folded variants take, so a caller reading it would be wrong | caught |
| `coef_while_products_form` | a coefficient can land while a sample's products are being formed, so that sample mixes old and new coefficients | caught |
| `regin_sample_held_forever` | a held sample is never released, so the same sample is taken again and again (reg variants) | not run |
| `regin_sample_not_captured` | the holding register never captures the sample (reg variants) | not run |

## Variants

Selected by `IMPL`; every variant has the same ports, the same bit-exact result and the same tests. Latency is clocks from an accepted input to its result; II (initiation interval) is clocks between accepted inputs, 1 meaning a new input every clock.

| Variant | What | Latency | II | Use when |
|---|---|---|---|---|
| `dsp_bram` | ceil(TAPS/FOLD) MAC engines on DSP slices, each taking FOLD taps in turn; samples and coefficients in block RAM | `FOLD + 8 + clog2(ceil(TAPS / FOLD))` | `FOLD + 3` | guidance: longer filters at sample rates well below the clock, with DSP slices and block RAM to spare |
| `dist_ram` | the same engines with the samples and coefficients in LUT RAM | `FOLD + 8 + clog2(ceil(TAPS / FOLD))` | `FOLD + 3` | guidance: short coefficient sets, or block RAM already spoken for |
| `serial` | one DSP MAC engine time-shared over every tap; memory type left to synthesis | `TAPS + 8` | `TAPS + 3` | the fewest DSP slices, when a new sample every TAPS + 3 clocks is fast enough |
| `lut_mult` | fully parallel: one multiplier per tap built from LUTs, all taps summed every clock (direct form) | `2 + clog2(TAPS)` | `1` | a sample every clock with no DSP slices to spare; measured: 15 to 42 times the LUTs of dsp_bram and about half its Fmax (105-127 MHz against 239-241 with the boundary timed) |
| `dsp_bram_reg` | dsp_bram with the coefficient and sample inputs held in one register each, so c_valid, s_valid and the data inputs reach no control state and no ready signal | `FOLD + 9 + clog2(ceil(TAPS / FOLD))` | `FOLD + 3` | the stream inputs come from another block or a pin and the filter must meet a faster clock than dsp_bram does with its boundary timed; one clock more latency, the same II, about 45 flip-flops more (one per input data bit and valid); c_ready and s_ready depend only on registers, so a sample offered in the same clock as c_valid rises is accepted in that clock (the base variants never accept a sample while c_valid is high); once c_valid has been high for a clock no sample is accepted until it falls; acceptance order is kept and a coefficient and a sample accepted in the same clock are applied coefficient first; the first gap between two accepted samples is 2 clocks, then the declared II; m_ready is not registered |
| `dist_ram_reg` | dist_ram with the coefficient and sample inputs held in one register each | `FOLD + 9 + clog2(ceil(TAPS / FOLD))` | `FOLD + 3` | the same as dsp_bram_reg, for the LUT RAM variant; one clock more latency, the same II |
| `serial_reg` | serial with the coefficient and sample inputs held in one register each | `TAPS + 9` | `TAPS + 3` | the same as dsp_bram_reg, for the one-DSP variant; one clock more latency, the same II |

Measured at TAPS 16, DATA_W 16, COEF_W 16, FOLD 4: built alone (out of context) on an Artix-7, xc7a100tcsg324-1, for a 4.0 ns clock (250 MHz), Vivado 2026.1 (build 6511674). Not run on a board.

| Variant | DSP | Block RAM tiles | LUT | Fmax estimate (MHz) | II | Latency |
|---|---|---|---|---|---|---|
| `dsp_bram` | 4 | 2 | 361 | 241 | 7 | 14 |
| `dist_ram` | 4 | 0 | 449 | 227 | 7 | 14 |
| `serial` | 1 | 0 | 182 | 244 | 19 | 24 |
| `lut_mult` | 0 | 0 | 5394 | 117 | 1 | 6 |
| `dsp_bram_reg` | 4 | 2 | 369 | 256 | 7 | 15 |
| `dist_ram_reg` | 4 | 0 | 457 | 268 | 7 | 15 |
| `serial_reg` | 1 | 0 | 186 | 241 | 19 | 25 |

Fmax is estimated from one routed run at the target clock (1000 / (period - WNS)); it is not a closure at that frequency. WNS (worst slack against the clock) below zero means the target was missed. The block's ports are timed: every input and output has a delay of a quarter of the period against a virtual clock that carries the block's clock insertion (briefs 274 and 276; an assumed budget, not a measured parent), so WNS and Fmax include the paths at the ports. Each row's `before_boundary` field in the JSON keeps the figures measured with the ports unconstrained.

<details><summary>Every measured point (21 rows; source: <a href="char/xc7a100tcsg324-1.json">char/xc7a100tcsg324-1.json</a>)</summary>

| Variant | TAPS | DATA_W | COEF_W | FOLD | LUT | FF | LUT RAM | Block RAM tiles | DSP | WNS (ns) | Fmax estimate (MHz) | Dynamic power (W) | Latency | II |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `dsp_bram` | 16 | 16 | 16 | 4 | 361 | 563 | 0 | 2 | 4 | -0.147 | 241.1 | 0.060 | 14 | 7 |
| `dsp_bram` | 32 | 16 | 16 | 8 | 378 | 576 | 0 | 2 | 4 | -0.188 | 238.8 | 0.061 | 18 | 11 |
| `dsp_bram` | 64 | 12 | 12 | 16 | 287 | 464 | 0 | 2 | 4 | -0.148 | 241.1 | 0.054 | 26 | 19 |
| `dist_ram` | 16 | 16 | 16 | 4 | 449 | 563 | 88 | 0 | 4 | -0.401 | 227.2 | 0.042 | 14 | 7 |
| `dist_ram` | 32 | 16 | 16 | 8 | 467 | 576 | 88 | 0 | 4 | -0.095 | 244.2 | 0.043 | 18 | 11 |
| `dist_ram` | 64 | 12 | 12 | 16 | 352 | 464 | 64 | 0 | 4 | -0.316 | 231.7 | 0.033 | 26 | 19 |
| `serial` | 16 | 16 | 16 | 4 | 182 | 269 | 24 | 0 | 1 | -0.105 | 243.6 | 0.012 | 24 | 19 |
| `serial` | 32 | 16 | 16 | 8 | 192 | 279 | 24 | 0 | 1 | -0.208 | 237.6 | 0.013 | 40 | 35 |
| `serial` | 64 | 12 | 12 | 16 | 196 | 237 | 32 | 0 | 1 | -0.095 | 244.2 | 0.011 | 72 | 67 |
| `lut_mult` | 16 | 16 | 16 | 4 | 5394 | 1552 | 0 | 0 | 0 | -4.542 | 117.1 | 0.067 | 6 | 1 |
| `lut_mult` | 32 | 16 | 16 | 8 | 10135 | 3145 | 0 | 0 | 0 | -5.562 | 104.6 | 0.125 | 7 | 1 |
| `lut_mult` | 64 | 12 | 12 | 16 | 12119 | 4818 | 0 | 0 | 0 | -3.880 | 126.9 | 0.144 | 8 | 1 |
| `dsp_bram_reg` | 16 | 16 | 16 | 4 | 369 | 599 | 0 | 2 | 4 | 0.091 | 255.8 | 0.060 | 15 | 7 |
| `dsp_bram_reg` | 32 | 16 | 16 | 8 | 388 | 612 | 0 | 2 | 4 | 0.245 | 266.3 | 0.062 | 19 | 11 |
| `dsp_bram_reg` | 64 | 12 | 12 | 16 | 293 | 492 | 0 | 2 | 4 | 0.243 | 266.2 | 0.055 | 27 | 19 |
| `dist_ram_reg` | 16 | 16 | 16 | 4 | 457 | 599 | 88 | 0 | 4 | 0.264 | 267.7 | 0.043 | 15 | 7 |
| `dist_ram_reg` | 32 | 16 | 16 | 8 | 474 | 612 | 88 | 0 | 4 | 0.208 | 263.7 | 0.045 | 19 | 11 |
| `dist_ram_reg` | 64 | 12 | 12 | 16 | 355 | 492 | 64 | 0 | 4 | 0.205 | 263.5 | 0.034 | 27 | 19 |
| `serial_reg` | 16 | 16 | 16 | 4 | 186 | 305 | 24 | 0 | 1 | -0.156 | 240.6 | 0.013 | 25 | 19 |
| `serial_reg` | 32 | 16 | 16 | 8 | 195 | 315 | 24 | 0 | 1 | -0.198 | 238.2 | 0.014 | 41 | 35 |
| `serial_reg` | 64 | 12 | 12 | 16 | 196 | 265 | 32 | 0 | 1 | -0.109 | 243.4 | 0.010 | 73 | 67 |

Dynamic power is vectorless (default toggle rates, no simulation activity): use it to rank variants, not as a measurement. Regenerate with `python3 -m flow.ipchar fir` (Vivado, minutes per point).

</details>

## Boundary and reuse

- Registered outputs: yes.
- Clock crossings: none.
- Part, board or pin: none (memories and multipliers are inferred; use_dsp and ram_style attributes steer the variants; no primitive is instantiated).
- Depends on: nothing.

## Cost table

measured costs are in the Variants section above.

Licence: MIT (this repository).

## Known gaps and limits

- No rounding or saturation: the output carries every bit; no symmetric-coefficient or polyphase (decimating, interpolating) forms yet; coefficients are loaded one at a time (the folded variants take three clocks per coefficient).
- Board: no board run of this entry is recorded; its evidence is simulation and out-of-context builds.
- Seeded faults not run: `regin_sample_held_forever`, `regin_sample_not_captured`.

## Next steps

1. Run a variant on a board (for example behind the b30 audio path) and compare its output with model.py.
2. Add rounding and saturation options, then symmetric-coefficient and polyphase forms, each with its own tests.

## History

- 0.2.0 (brief 286): New variants `dsp_bram_reg`, `dist_ram_reg`, `serial_reg`: the coefficient and sample inputs are held in one register each (a holding register per stream, ready from registers only); one clock more latency, II unchanged. A coefficient and a sample accepted in the same clock: the coefficient is applied first. The four earlier variants are unchanged; the differential bench now compares all seven.
- 0.1.0 (2026-11-12): First version: four implementation variants (`dsp_bram`, `dist_ram`, `serial`, `lut_mult`) behind one contract, bit-exact against `model.py` at four parameter points, a differential test across the variants, seeded faults, and an out-of-context characterisation on the xc7a100t.

Full entries: [CHANGELOG.md](CHANGELOG.md).
