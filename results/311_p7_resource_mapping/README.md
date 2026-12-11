# Brief 311 (p7): one small model mapped onto each resource type of the K26, stages A and B

Pre-registered predictions (stage A, `PREREG.md`) and one-layer micro-benchmarks (stage B) of a small quantised CNN layer, built 23 ways for the K26 (`xck26-sfvc784-2LV-c`, the device on the KR260): weights held as logic constants, LUTRAM, shift registers, flip-flops, block RAM, UltraRAM or DSP registers, arithmetic in LUTs or DSP48E2 slices, at 1, 2, 4 and 8 bit. Out-of-context Vivado 2026.1 synthesis, placement and routing; every design is also simulated bit-exact against the trained layer (23 of 23 pass). No board, no agent run; this is the data for stage C (whole model) and the vision showcase.

## Headline

- **At one to four bits, weights folded into logic (known at build time) are the cheapest way to run a layer per multiply-accumulate, as fast as any design measured, and zero weights are free; at eight bits the DSP designs need fewer LUTs.** The 2-bit parallel layer (576 multiply-accumulates every clock) took 569 LUTs; the same layer at 4 bit 3784 LUTs, at 8 bit 17662. Letting the weights be loaded (flip-flops, same 4 bit) cost 15739 LUTs, 4.2 times as many.
- **The predictions were right about shape and wrong about size and speed.** Over 22 designs the median absolute error was 13 % for LUTs, 11 % for flip-flops and 15 % for Fmax; 22 of 22 designs used fewer LUTs than predicted, so the model is biased high. The large misses: constant weights (the model counted a full adder tree for weights that are zero or fold away: 2-bit -83 %), DSP designs (Vivado put first-level adders into DSP slices: 864 slices against 576 predicted, Fmax 349.9 MHz against 640) and Fmax in general (block RAM and the shift registers of the control path set limits the model did not include).
- **Vivado 2026.1 did not honour two of the forced mappings, and used DSP slices as adders:** `ram_style = "ultra"` is ignored when the RAM has initial values (it built block RAM); `ram_style = "block"` was infeasible when a DSP absorbs the read register (it built LUTRAM, so 0 block RAMs where 4 and 8 were forced); and `use_dsp = "yes"` also moved first-level adders into slices, so the DSP count is above the number of multipliers. Details under "Attributes".

Interview note: the planner predicted every cost before measuring and the pre-registration is committed first; where the model was wrong (10 of 22 LUT figures by more than 15 %) the cause is named from the synthesis log. Weights as constants beat weights in memory per multiply-accumulate; the memory-backed designs show what each RAM type costs in registers and clock.

## The model, the dataset and the frozen layer

A 3-layer CNN (conv 1->8, conv 8->8, conv 8->16, all 3x3, then a 400->10 dense layer) trained on **Fashion-MNIST** (Zalando Research, **MIT licence**; 28x28 padded to 32x32, so a later 32x32 camera input fits) on the CPU, one recipe (`train.py`: seed 311, Adam, 6 epochs), at 1, 2, 4 and 8 bits. Weights: signed integers in -(2^(b-1)-1)..(2^(b-1)-1) (1 bit: a sign bit); activations: unsigned b-bit after a clipped ReLU (1 bit: a sign bit). The frozen layer is conv2: 8 input channels x 3x3 = 72 taps, 8 outputs.

| precision | test accuracy (10 000 images) | zero weights in the frozen layer (of 576) |
| --- | --- | --- |
| 1 bit | 66.4 % | none (a weight is a sign bit) |
| 2 bit | 80.4 % | 468 |
| 4 bit | 86.7 % | 110 |
| 8 bit | 88.6 % | 7 |

The recipe was changed twice before any hardware result, for faults seen in the first runs (`recipe_history.json`): scaling weights by the largest weight left 2-bit weights 564 of 576 zero (accuracy 55.6 %), and 8-bit logits were not scaled like the others (67.8 %). The 1-bit model scored 78.8 % under the second version and 66.4 % under the final one; it was not tuned back. These accuracies are for the stated recipe only, not a claim about the best attainable.

## Designs and how they are measured

Two architectures behind one port rule (patch in, 8 accumulators out, valid in, valid out, all registered): **serial** (S: one 72-tap engine, one output channel per clock, the weight word of the channel read from the store; one patch per 8 clocks) and **parallel** (P: 8 x 72 products, one patch per clock). Every adder level is registered (7 levels). Compute is `*` in LUTs (`use_dsp = "no"`) or in DSP48E2 (`use_dsp = "yes"`); 1-bit layers are XNOR and a popcount tree. Each design sits in an out-of-context wrapper of kept registers on every port (excluded from the FF counts). Resources, WNS, power and the Min Period checks come from the routed design at a 2.0 ns target; Fmax is min(setup estimate, the smallest Min Period of a primitive, the clock-buffer limit) from the 1.25 ns stress run where one was made (7 designs: `p7_s_lutrom_lut_b1`, `p7_s_ff_lut_b1`, `p7_s_bram_lut_b1`, `p7_s_lutram_lut_b4`, `p7_p_const_lut_b1`, `p7_p_const_lut_b2`, `p7_p_const_lut_b4`; the pass was stopped when weekly usage reached its limit, and the stress run of `p7_p_ff_lut_b1` was cut off and is not recorded), else from the 2.0 ns run. The 1.25 ns runs use the setup estimate 1000 / (1.25 - WNS), not flow.ipchar's 2 x pulse-width rule, which over-penalises a Min Period shortfall (brief 185). Power is `report_power` after routing with default switching activity (vectorless): an estimate, not a measurement; DSP-heavy designs are shown at their default rate.

## Results (2.0 ns target)

| design | patch rate | LUT | FF | LUTRAM | SRL | BRAM | URAM | DSP | WNS at 2.0 ns | Fmax MHz (bound) | latency (clocks) | power W (estimate) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `p7_s_lutrom_lut_b1` (1-bit, serial, weights in lutrom, compute in LUT) | 1 per 8 clocks | 254 | 477 | 0 | 8 | 0 | 0 | 0 | 0.667 | 656.2 (minimum period of a primitive in the design, 1.25 ns run) | 19 | 0.301 |
| `p7_s_lutram_lut_b1` (1-bit, serial, weights in lutram, compute in LUT) | 1 per 8 clocks | 290 | 496 | 42 | 8 | 0 | 0 | 0 | 0.514 | 656.2 (minimum period of a primitive in the design, 2.0 ns run) | 19 | 0.319 |
| `p7_s_srl_lut_b1` (1-bit, serial, weights in SRL, compute in LUT) | 1 per 8 clocks | 284 | 562 | 0 | 48 | 0 | 0 | 0 | 0.644 | 656.2 (minimum period of a primitive in the design, 2.0 ns run) | 19 | 0.31 |
| `p7_s_ff_lut_b1` (1-bit, serial, weights in FF, compute in LUT) | 1 per 8 clocks | 244 | 1045 | 0 | 8 | 0 | 0 | 0 | 0.575 | 656.2 (minimum period of a primitive in the design, 1.25 ns run) | 19 | 0.321 |
| `p7_s_bram_lut_b1` (1-bit, serial, weights in BRAM, compute in LUT) | 1 per 8 clocks | 248 | 425 | 0 | 8 | 1 | 0 | 0 | 0.204 | 510.2 (minimum period of a primitive in the design, 1.25 ns run) | 19 | 0.331 |
| `p7_s_uraminit_lut_b1` (1-bit, serial, weights in URAM requested, with initial values, compute in LUT) | 1 per 8 clocks | 248 | 425 | 0 | 8 | 1 | 0 | 0 | 0.204 | 510.2 (minimum period of a primitive in the design, 2.0 ns run) | 19 | 0.331 |
| `p7_s_uram_lut_b1` (1-bit, serial, weights in URAM, compute in LUT) | 1 per 8 clocks | 248 | 424 | 0 | 8 | 0 | 1 | 0 | synthesis only | synthesis only | 19 | synthesis only |
| `p7_s_bram_lut_b2` (2-bit, serial, weights in BRAM, compute in LUT) | 1 per 8 clocks | 727 | 948 | 0 | 11 | 2 | 0 | 0 | 0.074 | 510.2 (minimum period of a primitive in the design, 2.0 ns run) | 19 | 0.38 |
| `p7_s_lutrom_lut_b4` (4-bit, serial, weights in lutrom, compute in LUT) | 1 per 8 clocks | 2250 | 1835 | 0 | 12 | 0 | 0 | 0 | 0.047 | 512.0 (setup slack at the target clock of the run, 2.0 ns run) | 19 | 0.462 |
| `p7_s_lutram_lut_b4` (4-bit, serial, weights in lutram, compute in LUT) | 1 per 8 clocks | 2219 | 2003 | 168 | 12 | 0 | 0 | 0 | 0.28 | 656.2 (minimum period of a primitive in the design, 1.25 ns run) | 19 | 0.409 |
| `p7_s_bram_lut_b4` (4-bit, serial, weights in BRAM, compute in LUT) | 1 per 8 clocks | 2112 | 1715 | 0 | 12 | 4 | 0 | 0 | -0.383 | 419.6 (setup slack at the target clock of the run, 2.0 ns run) | 19 | 0.498 |
| `p7_s_bram_dsp_b4` (4-bit, serial, weights in BRAM, compute in DSP) | 1 per 8 clocks | 563 | 679 | 168 | 12 | 0 | 0 | 108 | -0.423 | 412.7 (setup slack at the target clock of the run, 2.0 ns run) | 19 | 0.532 |
| `p7_s_lutrom_lut_b8` (8-bit, serial, weights in lutrom, compute in LUT) | 1 per 8 clocks | 6525 | 3462 | 0 | 15 | 0 | 0 | 0 | -0.515 | 397.6 (setup slack at the target clock of the run, 2.0 ns run) | 19 | 0.726 |
| `p7_s_bram_lut_b8` (8-bit, serial, weights in BRAM, compute in LUT) | 1 per 8 clocks | 6494 | 3237 | 0 | 15 | 8 | 0 | 0 | -1.725 | 268.5 (setup slack at the target clock of the run, 2.0 ns run) | 19 | 0.831 |
| `p7_s_bram_dsp_b8` (8-bit, serial, weights in BRAM, compute in DSP) | 1 per 8 clocks | 1029 | 1181 | 330 | 15 | 0 | 0 | 108 | -0.272 | 440.1 (setup slack at the target clock of the run, 2.0 ns run) | 19 | 0.621 |
| `p7_p_const_lut_b1` (1-bit, parallel, weights as folded constants, compute in LUT) | 1 per clock | 990 | 1485 | 0 | 33 | 0 | 0 | 0 | 0.752 | 656.2 (minimum period of a primitive in the design, 1.25 ns run) | 10 | 0.37 |
| `p7_p_const_lut_b2` (2-bit, parallel, weights as folded constants, compute in LUT) | 1 per clock | 569 | 1192 | 0 | 118 | 0 | 0 | 0 | 0.873 | 656.2 (minimum period of a primitive in the design, 1.25 ns run) | 10 | 0.347 |
| `p7_p_const_lut_b4` (4-bit, parallel, weights as folded constants, compute in LUT) | 1 per clock | 3784 | 6140 | 0 | 72 | 0 | 0 | 0 | 0.546 | 656.2 (minimum period of a primitive in the design, 1.25 ns run) | 10 | 0.574 |
| `p7_p_const_lut_b8` (8-bit, parallel, weights as folded constants, compute in LUT) | 1 per clock | 17662 | 17375 | 0 | 89 | 0 | 0 | 0 | -0.313 | 432.3 (setup slack at the target clock of the run, 2.0 ns run) | 10 | 1.371 |
| `p7_p_ff_lut_b1` (1-bit, parallel, weights as flip-flops, compute in LUT) | 1 per clock | 2258 | 2945 | 0 | 33 | 0 | 0 | 0 | 0.097 | 525.5 (setup slack at the target clock of the run, 2.0 ns run) | 10 | 0.411 |
| `p7_p_ff_lut_b4` (4-bit, parallel, weights as flip-flops, compute in LUT) | 1 per clock | 15739 | 13041 | 0 | 65 | 0 | 0 | 0 | 0.125 | 533.3 (setup slack at the target clock of the run, 2.0 ns run) | 10 | 0.755 |
| `p7_p_dsp_dsp_b4` (4-bit, parallel, weights as DSP B registers, compute in DSP) | 1 per clock | 3435 | 3249 | 0 | 65 | 0 | 0 | 864 | -0.858 | 349.9 (setup slack at the target clock of the run, 2.0 ns run) | 10 | 1.875 |
| `p7_p_dsp_dsp_b8` (8-bit, parallel, weights as DSP B registers, compute in DSP) | 1 per clock | 5699 | 5633 | 0 | 89 | 0 | 0 | 864 | -0.943 | 339.8 (setup slack at the target clock of the run, 2.0 ns run) | 10 | 2.251 |

Cost per unit of work (a serial design does 72 multiply-accumulates per clock, a parallel one 576):

| design | LUT per (MAC per clock) | DSP per (MAC per clock) | dynamic mW per (MAC per clock) |
| --- | --- | --- | --- |
| `p7_p_const_lut_b1` | 1.72 | 0.0 | 0.14 |
| `p7_s_ff_lut_b1` | 3.39 | 0.0 | 0.46 |
| `p7_s_bram_lut_b1` | 3.44 | 0.0 | 0.58 |
| `p7_s_uraminit_lut_b1` | 3.44 | 0.0 | 0.58 |
| `p7_s_lutrom_lut_b1` | 3.53 | 0.0 | 0.17 |
| `p7_p_ff_lut_b1` | 3.92 | 0.0 | 0.21 |
| `p7_s_srl_lut_b1` | 3.94 | 0.0 | 0.31 |
| `p7_s_lutram_lut_b1` | 4.03 | 0.0 | 0.42 |
| `p7_p_const_lut_b2` | 0.99 | 0.0 | 0.1 |
| `p7_s_bram_lut_b2` | 10.1 | 0.0 | 1.26 |
| `p7_p_dsp_dsp_b4` | 5.96 | 1.5 | 2.74 |
| `p7_p_const_lut_b4` | 6.57 | 0.0 | 0.49 |
| `p7_s_bram_dsp_b4` | 7.82 | 1.5 | 3.38 |
| `p7_p_ff_lut_b4` | 27.32 | 0.0 | 0.81 |
| `p7_s_bram_lut_b4` | 29.33 | 0.0 | 2.89 |
| `p7_s_lutram_lut_b4` | 30.82 | 0.0 | 1.68 |
| `p7_s_lutrom_lut_b4` | 31.25 | 0.0 | 2.4 |
| `p7_p_dsp_dsp_b8` | 9.89 | 1.5 | 3.39 |
| `p7_s_bram_dsp_b8` | 14.29 | 1.5 | 4.6 |
| `p7_p_const_lut_b8` | 30.66 | 0.0 | 1.87 |
| `p7_s_bram_lut_b8` | 90.19 | 0.0 | 7.5 |
| `p7_s_lutrom_lut_b8` | 90.62 | 0.0 | 6.06 |

## Prediction against measurement

Error = (measured - predicted) / predicted. FF counts exclude the wrapper registers. Predictions are in `predictions.json` and `PREREG.md`, committed before the first Vivado run (and extended once, before the stress runs, for the UltraRAM design: see the addendum there).

| design | LUT predicted / measured (error) | FF predicted / measured (error) | Fmax MHz predicted / measured (error) | DSP | BRAM | URAM | LUTRAM | SRL |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `p7_s_lutrom_lut_b1` | 338 / 254 (-25 %) | 548 / 477 (-13 %) | 720 / 656.2 (-9 %) | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 8 |
| `p7_s_lutram_lut_b1` | 308 / 290 (-6 %) | 548 / 496 (-9 %) | 720 / 656.2 (-9 %) | 0 / 0 | 0 / 0 | 0 / 0 | 41 / 42 | 0 / 8 |
| `p7_s_srl_lut_b1` | 338 / 284 (-16 %) | 548 / 562 (+3 %) | 720 / 656.2 (-9 %) | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 72 / 48 |
| `p7_s_ff_lut_b1` | 266 / 244 (-8 %) | 1124 / 1045 (-7 %) | 720 / 656.2 (-9 %) | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 8 |
| `p7_s_bram_lut_b1` | 266 / 248 (-7 %) | 476 / 425 (-11 %) | 620 / 510.2 (-18 %) | 0 / 0 | 1 / 1 | 0 / 0 | 0 / 0 | 0 / 8 |
| `p7_s_uraminit_lut_b1` | 266 / 248 (-7 %) | 476 / 425 (-11 %) | 600 / 510.2 (-15 %) | 0 / 0 | 0 / 1 | 1 / 0 | 0 / 0 | 0 / 8 |
| `p7_s_uram_lut_b1` (synthesis only) | 266 / 248 (-7 %) | 476 / 424 (-11 %) | not measured | 0 / 0 | 0 / 0 | 1 / 1 | 0 / 0 | 0 / 8 |
| `p7_s_bram_lut_b2` | 735 / 727 (-1 %) | 993 / 948 (-5 %) | 620 / 510.2 (-18 %) | 0 / 0 | 2 / 2 | 0 / 0 | 0 / 0 | 0 / 11 |
| `p7_s_lutrom_lut_b4` | 2461 / 2250 (-9 %) | 2056 / 1835 (-11 %) | 600 / 512.0 (-15 %) | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 12 |
| `p7_s_lutram_lut_b4` | 2338 / 2219 (-5 %) | 2056 / 2003 (-3 %) | 600 / 656.2 (+9 %) | 0 / 0 | 0 / 0 | 0 / 0 | 165 / 168 | 0 / 12 |
| `p7_s_bram_lut_b4` | 2173 / 2112 (-3 %) | 1768 / 1715 (-3 %) | 600 / 419.6 (-30 %) | 0 / 0 | 4 / 4 | 0 / 0 | 0 / 0 | 0 / 12 |
| `p7_s_bram_dsp_b4` | 733 / 563 (-23 %) | 616 / 679 (+10 %) | 620 / 412.7 (-33 %) | 72 / 108 | 4 / 0 | 0 / 0 | 0 / 168 | 0 / 12 |
| `p7_s_lutrom_lut_b8` | 7278 / 6525 (-10 %) | 3882 / 3462 (-11 %) | 400 / 397.6 (-0 %) | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 15 |
| `p7_s_bram_lut_b8` | 6702 / 6494 (-3 %) | 3306 / 3237 (-2 %) | 400 / 268.5 (-33 %) | 0 / 0 | 8 / 8 | 0 / 0 | 0 / 0 | 0 / 15 |
| `p7_s_bram_dsp_b8` | 1302 / 1029 (-21 %) | 1002 / 1181 (+18 %) | 620 / 440.1 (-29 %) | 72 / 108 | 8 / 0 | 0 / 0 | 0 / 330 | 0 / 15 |
| `p7_p_const_lut_b1` | 1339 / 990 (-26 %) | 2481 / 1485 (-40 %) | 720 / 656.2 (-9 %) | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 33 |
| `p7_p_const_lut_b2` | 3361 / 569 (-83 %) | 6049 / 1192 (-80 %) | 700 / 656.2 (-6 %) | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 118 |
| `p7_p_const_lut_b4` | 6655 / 3784 (-43 %) | 10921 / 6140 (-44 %) | 550 / 656.2 (+19 %) | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 72 |
| `p7_p_const_lut_b8` | 19455 / 17662 (-9 %) | 20633 / 17375 (-16 %) | 450 / 432.3 (-4 %) | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 89 |
| `p7_p_ff_lut_b1` | 2895 / 2258 (-22 %) | 3057 / 2945 (-4 %) | 650 / 525.5 (-19 %) | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 33 |
| `p7_p_ff_lut_b4` | 18153 / 15739 (-13 %) | 13225 / 13041 (-1 %) | 520 / 533.3 (+2 %) | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 65 |
| `p7_p_dsp_dsp_b4` | 6633 / 3435 (-48 %) | 6313 / 3249 (-49 %) | 640 / 349.9 (-45 %) | 576 / 864 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 65 |
| `p7_p_dsp_dsp_b8` | 11194 / 5699 (-49 %) | 11417 / 5633 (-51 %) | 640 / 339.8 (-47 %) | 576 / 864 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 89 |

## Where the predictions were wrong, and why

- **Constant weights shrink more than the model allowed.** The model priced a full adder tree and a shift-add per non-zero weight. Zero weights remove their products and the tree around them (2-bit: 569 LUTs measured against 3361 predicted), and 1-bit and 4-bit layers fold well below the estimate (-26 % and -43 %). The 8-bit layer, with almost no zero weights, was close (-9 %). So the LUT cost of a folded layer depends on the weight values, as the owner's 307 run suggested; the model needs the sparsity and the distinct-value count as inputs.
- **DSP slices were also used as adders.** The synthesis DSP report lists `(C+A:B)` slices for the first adder level of the trees, so the parallel DSP layers used 864 slices for 576 multipliers, the serial DSP ones 108 for 72. LUT and FF counts fell by about half against the prediction, the DSP count rose by half, and the critical path moved into the slice chain: Fmax 349.9 and 339.8 MHz (predicted 640), and the highest vectorless power (2.251 W for the 8-bit parallel layer).
- **Block RAM was infeasible next to a DSP.** With DSP multipliers the weight RAM that the design forces to block RAM was built as LUTRAM (168 and 330 LUTRAM, 0 BRAM) because the DSP absorbs the read register (warning Synth 8-6849).
- **Fmax limits the model did not include.** Every design has a small tag shift register in its control path that Vivado maps to SRL16E, whose Min Period check (1.524 ns, 656 MHz) caps every LUT-only design below the 720 MHz predicted; a RAMB36E2 in this configuration reports a Min Period of 1.96 ns (510 MHz), under the 620 MHz predicted for block RAM designs; and 8-bit LUT multipliers with block-RAM weights missed 2.0 ns by 1.725 ns.
- **The shift-register store merged duplicate bits.** 72 SRLs were predicted for the 1-bit ring and 48 were built, which is consistent with weight bit-columns that are identical across taps being shared (an inference from the counts, not checked in the netlist).
- **Latency was exact for every design** (19 clocks serial, 10 parallel), because it follows from the registers written in the RTL; the simulation measured it.

## What it means (recommendations, not decisions)

- **Cheapest per multiply-accumulate per clock:** at 1, 2 and 4 bit the folded-constant parallel layer (1.72, 0.99 and 6.57 LUTs); at 8 bit the DSP designs (9.89 LUTs and 1.5 slices per unit) against 30.66 in LUTs.
- **Highest clock:** no design was measured above the 656 MHz Min Period of the SRL16E control registers; the stress run reached that bound for the 1-, 2- and 4-bit folded-constant layers, the 4-bit LUTRAM design and two of the 1-bit serial designs (their setup estimate is higher); weights in block RAM are held at 510.2 MHz by the RAM, and the DSP layers are the slowest (339.8 MHz) as built here.
- **Lowest estimated dynamic power per unit of work:** folded-constant 2- and 1-bit layers (0.1 and 0.14 mW per unit); DSP layers the highest (2.74 to 3.39). Vectorless, to be checked on the board.
- **Memory-backed weights** are the way to a model whose weights change or do not fit as constants: LUTRAM at 4 bit (2219 LUTs, 168 as LUTRAM, 656.2 MHz) was the best serial 4-bit store; block RAM costs the fewest flip-flops, but clocks at 510 MHz at most and used 4 RAMB36 for an 8-word store.
- **Proposed for stage C** (whole model on the board, about five mappings): (1) every layer as folded constants at 2 bit; (2) folded constants at 4 bit; (3) serial LUTRAM weights at 4 bit; (4) serial block-RAM weights with DSP compute at 8 bit, after re-testing that the weight RAM can be a block RAM next to the DSPs (registered output outside the slice); (5) a mixed per-layer mapping: the 8-bit first layer on DSPs, the middle layers as folded 2- and 4-bit constants, the dense layer with serial LUTRAM weights. Accuracy per precision (1 bit 66.4 %, 2 bit 80.4 %, 4 bit 86.7 %, 8 bit 88.6 %) belongs beside the cost in that choice.

## Attributes Vivado ignored or could not apply (from the synthesis logs)

- `ram_style = "ultra"` with initial values: ignored (WARNING Synth 8-12183, "ignored because a non-zero INIT value is applied"); the RAM became a block RAM. A second design without initial values and with a write port (the bench loads the words first) was implemented as UltraRAM: 1 URAM and no block RAM at synthesis (`raw/synth_p7_s_uram_lut_b1/`); it was synthesised only, not placed and routed, because no implementation slot was admitted for it (so no WNS, Fmax or power for that design). The first design is reported as `p7_s_uraminit_lut_b1` (its run was made under the earlier module name `p7_s_uram_lut_b1`, the RTL is identical).
- `ram_style = "block"` next to DSP multipliers: infeasible (WARNING Synth 8-6849), built as LUTRAM.
- `ram_style = "block"` on an 8-word RAM: honoured, with INFO Synth 8-7082 saying the RAM is better mapped onto distributed LUT RAM (shallow depth).
- Honoured (no message, and the resource counts agree): `rom_style = "distributed"`, `ram_style = "distributed"`, `shreg_extract` yes and no, `use_dsp = "no"`, and `use_dsp = "yes"` (which also moved adders into DSP slices).
- The log lines are in `raw/<design>_2.0/attribute_findings.txt`; the list from every design:

- `p7_s_lutram_lut_b1`: 
- `p7_s_bram_lut_b1`: INFO: [Synth 8-7082] The signal mem_reg is implemented as Block RAM but is better mapped onto distributed LUT RAM for the following reason(s): The depth (3 address bits) is shallow. Please use attribute (* ram_style = "distributed; INFO: [Synth 8-7082] The signal u_dut/mem_reg is implemented as Block RAM but is better mapped onto distributed LUT RAM for the following reason(s): The depth (3 address bits) is shallow. Please use attribute (* ram_style = "distr
- `p7_s_uraminit_lut_b1`: INFO: [Synth 8-7082] The signal mem_reg is implemented as Block RAM but is better mapped onto distributed LUT RAM for the following reason(s): The depth (3 address bits) is shallow. Please use attribute (* ram_style = "distributed; INFO: [Synth 8-7082] The signal u_dut/mem_reg is implemented as Block RAM but is better mapped onto distributed LUT RAM for the following reason(s): The depth (3 address bits) is shallow. Please use attribute (* ram_style = "distr; WARNING: [Synth 8-12183] The ram_style = "ultra" set on RAM "p7_s_uram_lut_b1:/mem_reg" is ignored because a non-zero INIT value is applied.; WARNING: [Synth 8-12183] The ram_style = "ultra" set on RAM "p7_s_uram_lut_b1_ooc/u_dut/mem_reg" is ignored because a non-zero INIT value is applied.
- `p7_s_lutram_lut_b4`: 
- `p7_s_bram_dsp_b4`: WARNING: [Synth 8-6849] Infeasible attribute ram_style = "block" set for RAM "p7_s_bram_dsp_b4_ooc/u_dut/mem_reg",trying to implement using LUTRAM
- `p7_s_bram_dsp_b8`: WARNING: [Synth 8-6849] Infeasible attribute ram_style = "block" set for RAM "p7_s_bram_dsp_b8_ooc/u_dut/mem_reg",trying to implement using LUTRAM

## Records

- `PREREG.md`, `predict.py`, `predictions.json`: the pre-registration (stage A), committed before the first Vivado run.
- `train.py`, `accuracy.json`, `recipe_history.json`, `frozen/b<bits>/weights.json` and `vectors.json`: the trained models, the frozen conv2 weights and the integer test patches with their expected accumulators.
- `gen_rtl.py`, `rtl/*.sv`, `variants.json`: the generated designs (one `p7_<arch>_<store>_<compute>_b<bits>.sv` and an `_ooc` wrapper each) and the list with the wrapper register counts.
- `tb/p7_tb.sv`, `tb/data/`, `run_tb.py`, `tb/results.json`: the bit-exact bench (Icarus) and its result for every design.
- `p7_char.tcl`, `run_p7.py`, `data/measured.json`: the out-of-context Vivado flow and the parsed records of every run (clock, WNS, resources, power, Min Period).
- `compare.py`, `data/comparison.json`, `make_readme.py`: the prediction-against-measurement table and this page.
- `raw/<design>_<clock>/`: per run the utilisation, worst setup path, power report, the head of the timing summary, the filtered synthesis messages and `attribute_findings.txt`. Vivado logs, checkpoints and run directories are under `build/311/` (not committed).

## Reproduce

```
python3 results/311_p7_resource_mapping/gen_rtl.py                      # needs frozen/ (committed)
python3 results/311_p7_resource_mapping/run_tb.py                       # Icarus, all designs bit-exact
python3 results/311_p7_resource_mapping/predict.py                      # predictions.json (needs no tool)
# one Vivado session at a time, under a heavy slot (prefix 311), peak about 5 GB:
python3 results/311_p7_resource_mapping/run_p7.py run --clock 2.0       # 2.0 ns target, every design
python3 results/311_p7_resource_mapping/run_p7.py run --clock 1.25 --only <names>
python3 results/311_p7_resource_mapping/run_p7.py parse && python3 results/311_p7_resource_mapping/compare.py
python3 results/311_p7_resource_mapping/make_readme.py
```

Retraining (`train.py`, CPU, about 7 minutes) needs PyTorch (a venv under `_worktrees/311-venv` was used) and the four Fashion-MNIST files in `build/311/data/` (not committed; MIT licence). Training is seeded, but the weights are not guaranteed to be bit-identical on another CPU build; the committed `frozen/` files are the reference for everything after it.

## Known gaps and limits

- One run per point and clock: no repeats, no spread. Place-and-route results of a design this size vary by several percent between runs; differences smaller than that between designs are not findings.
- Resources and WNS are from a 2.0 ns target, which is easy for most designs, so the tool did not push area for speed; Fmax of a design that met 2.0 ns comes from the 1.25 ns stress run only where one was made (seven designs, listed above; the stress pass was stopped for usage reasons), otherwise it is the setup estimate from the 2.0 ns run, which understates a design with slack (the 4-bit LUTRAM design: 581 MHz from the 2.0 ns run, bound 656 from the 1.25 ns run).
- Fmax is also bounded by the minimum-period checks of the shift registers (SRL16E) that Vivado makes of the control path's tag pipeline in every design, and of the clock buffer; both limit all designs equally and hide differences above that.
- Power is `report_power` with default activity, not vectors and not a measurement; its confidence is reported by the tool as Medium and device static power is about 0.29 W in every design.
- One layer of one model, one trained seed; accuracy is for the stated recipe, with the two recipe changes disclosed. The 1-bit model's accuracy (66.4 %) is low; it is a cost study, not an accuracy claim.
- Serial designs write whole words (or a replicated value) through a port that only forces RAM inference, except the UltraRAM design which is loaded by the bench; the parallel flip-flop and DSP designs pay a write-address decoder per weight (about 1 to 2 LUTs per weight) that a real loader might avoid.
- Not run, with reasons in `PREREG.md`: DSP logic unit and SIMD modes for the 1-bit popcount, DSP-register weights in the serial engine, DDR through the PS (stage C needs the board), 2-bit with stores other than block RAM, URAM and SRL beyond 1 bit.
- `p7_s_uram_lut_b1` is a synthesis-only record (utilisation after synthesis, before optimisation, placement and routing); its LUT and FF counts are not comparable to the routed ones above to better than a few percent.
- Vivado 2026.1 only; the parts and speed grade are as named, with the clock-buffer limit of 725 MHz applied by `flow.fmax_cap`.
