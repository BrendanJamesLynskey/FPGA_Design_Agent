# Brief 311 (p7) stage A: pre-registered predictions

Written before any Vivado run (the commit of this file carries the time; `predict.py` and `predictions.json` are committed with it). Predictions are not edited after measuring; a wrong prediction is a result.

## What is predicted, and the model it is predicted on

- **Model.** A 3-layer quantised CNN (conv 1->8, conv 8->8, conv 8->16, all 3x3, then a 400->10 dense layer) on **Fashion-MNIST** (Zalando Research, **MIT licence**), 28x28 padded to 32x32, trained on the CPU (`train.py`, seed 311, 6 epochs, one recipe) at 1, 2, 4 and 8 bits. Test accuracy (10 000 images): see `accuracy.json` (1 bit 66.4 %, 2 bit 80.4 %, 4 bit 86.7 %, 8 bit 88.6 %). The recipe was changed twice before this file, for two faults found in the first runs (weight scaling by the largest weight gave 2-bit weights that were 98 % zero; the 8-bit logits were not scaled like the others); the earlier accuracies are in the README. No further changes.
- **Frozen layer.** conv2: 8 input channels x 3x3 = **72 taps, 8 output channels** (576 weights per precision), integer weights and integer accumulators exactly as in `train.py`; the weight values are in `frozen/b<bits>/weights.json` (the 2-bit layer has 468 zero weights of 576, the 4-bit 110, the 8-bit 7, the 1-bit layer none, a weight is a bit). Predictions use these real values.
- **Part and clock.** `xck26-sfvc784-2LV-c` (the K26 on the KR260), Vivado 2026.1, out-of-context synthesis, place and route, one thread. Target clock **2.0 ns (500 MHz)**; a second run at **1.25 ns** for the highest clean clock. The clock-buffer limit of the part is 725 MHz (results/199_dsp_fmax), so no Fmax above 725 is predicted.
- **Interface.** Every mapping: clk, in_valid, a 72 x B-bit patch in, out_valid, 8 accumulators out (all registered at the wrapper, kept registers that are excluded from the FF count). Two architectures, because a memory-backed weight store cannot be read 576 words wide in one clock for free:
  - **S, serial:** one 72-tap dot-product engine; output channels one per clock; the weight word of channel c (72 x B bits) comes from the store. One patch per 8 clocks.
  - **P, parallel:** 8 x 72 products and 8 adder trees; one patch per clock. Weights are literals (const), flip-flops (ff) or DSP B registers (dsp).
  Every adder level is registered (7 levels for 72 terms). Latency is clocks from the in_valid sample edge to the out_valid edge.

## How each measure is read from Vivado (2026.1)

| measure | source |
| --- | --- |
| LUT | `report_utilization` after routing, "CLB LUTs" (includes LUT as memory) |
| FF | "CLB Registers" minus the wrapper's kept registers (`variants.json` `wrapper_ffs`) |
| LUTRAM, SRL | "LUT as Distributed RAM", "LUT as Shift Register" |
| BRAM | "Block RAM Tile" (a RAMB36 = 1, a RAMB18 = 0.5) |
| URAM | "URAM" |
| DSP | "DSPs" |
| WNS | `report_timing_summary` at 2.0 ns |
| Fmax | min(1000 / (T - WNS) from the 1.25 ns run, minimum-period checks of RAM/DSP primitives, 1000 / 1.379 ns clock buffer), `flow.ipchar.parse` + `flow.fmax_cap`; one run, an estimate |
| latency | the Icarus bench (`tb/p7_tb.sv`), bit-exact against the Python integer layer |
| power | `report_power` after routing, vectorless (default toggle rates); an estimate, not a measurement; not predicted |

## Mappings run, and skipped

Weight storage x compute x precision (22 designs):

- **S, LUT compute:** 1-bit with every store (LUT ROM, LUTRAM, SRL, flip-flop ring, BRAM, URAM); 2-bit with BRAM; 4-bit with LUT ROM, LUTRAM, BRAM; 8-bit with LUT ROM and BRAM.
- **S, DSP compute (72 DSP48E2):** 4-bit and 8-bit with BRAM.
- **P const (weights folded into logic):** 1, 2, 4, 8 bit. **P ff:** 1 and 4 bit. **P dsp (weights in B registers):** 4 and 8 bit.

Skipped, with the reason: URAM and SRL at 4 and 8 bit, LUTRAM at 8 bit (they show the same behaviour as at the widths run; the 1-bit and 4-bit points are enough for the trend; the 8-bit LUTRAM word is 576 bits and the same shape as the 4-bit one); DSP compute at 1 and 2 bit (a 1- or 2-bit multiply in a DSP48E2 wastes it; the DSP logic unit (48-bit XOR) and SIMD (four 12-bit adds) modes would help the popcount tree, but need a hand-instantiated slice per 48 taps, which is stage C work if the stage B tree results make it worthwhile); weights in DSP registers for the serial engine (a slice register holds one weight, not eight channels); DDR through the PS (needs the board and the PS, stage C).

## Predictions

Rules of the model are at the top of `predict.py`. FF is the design's flip-flops (wrapper registers removed). Latency 19 (S) and 10 (P) clocks are the register stages of the RTL as written.

| mapping | LUT | FF (design) | LUTRAM | SRL | BRAM | URAM | DSP | Fmax MHz | latency | reasoning |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| p7_s_lutrom_lut_b1 | 338 | 548 | 0 | 0 | 0 | 0 | 0 | 720 | 19 | XNOR in one LUT per tap, popcount tree; weights: LUT ROM, 72 LUTs (3-bit address) |
| p7_s_lutram_lut_b1 | 308 | 548 | 41 | 0 | 0 | 0 | 0 | 720 | 19 | XNOR in one LUT per tap, popcount tree; weights: LUTRAM, 72/1.75 |
| p7_s_srl_lut_b1 | 338 | 548 | 0 | 72 | 0 | 0 | 0 | 720 | 19 | XNOR in one LUT per tap, popcount tree; weights: SRL ring, one SRL per word bit (72) |
| p7_s_ff_lut_b1 | 266 | 1124 | 0 | 0 | 0 | 0 | 0 | 720 | 19 | XNOR in one LUT per tap, popcount tree; weights: ring of 576 flip-flops |
| p7_s_bram_lut_b1 | 266 | 476 | 0 | 0 | 1 | 0 | 0 | 620 | 19 | XNOR in one LUT per tap, popcount tree; weights: 1 RAMB36 (72 b wide, 8 of 512 words used), output register absorbs wr |
| p7_s_uram_lut_b1 | 266 | 476 | 0 | 0 | 0 | 1 | 0 | 600 | 19 | XNOR in one LUT per tap, popcount tree; weights: 1 URAM288 (72 b wide, 8 of 4096 words), output register absorbs wr |
| p7_s_bram_lut_b2 | 735 | 993 | 0 | 0 | 2 | 0 | 0 | 620 | 19 | products in LUTs; weights: 2 RAMB36 (72 b wide, 8 of 512 words used), output register absorbs wr |
| p7_s_lutrom_lut_b4 | 2461 | 2056 | 0 | 0 | 0 | 0 | 0 | 600 | 19 | products in LUTs; weights: LUT ROM, 288 LUTs (3-bit address) |
| p7_s_lutram_lut_b4 | 2338 | 2056 | 165 | 0 | 0 | 0 | 0 | 600 | 19 | products in LUTs; weights: LUTRAM, 288/1.75 |
| p7_s_bram_lut_b4 | 2173 | 1768 | 0 | 0 | 4 | 0 | 0 | 600 | 19 | products in LUTs; weights: 4 RAMB36 (72 b wide, 8 of 512 words used), output register absorbs wr |
| p7_s_bram_dsp_b4 | 733 | 616 | 0 | 0 | 4 | 0 | 72 | 620 | 19 | 72 multiplies in DSP48E2 (A,B,M registers absorb pr, wr, products); weights: 4 RAMB36 (72 b wide, 8 of 512 words used), output register absorbs wr |
| p7_s_lutrom_lut_b8 | 7278 | 3882 | 0 | 0 | 0 | 0 | 0 | 400 | 19 | products in LUTs; weights: LUT ROM, 576 LUTs (3-bit address) |
| p7_s_bram_lut_b8 | 6702 | 3306 | 0 | 0 | 8 | 0 | 0 | 400 | 19 | products in LUTs; weights: 8 RAMB36 (72 b wide, 8 of 512 words used), output register absorbs wr |
| p7_s_bram_dsp_b8 | 1302 | 1002 | 0 | 0 | 8 | 0 | 72 | 620 | 19 | 72 multiplies in DSP48E2 (A,B,M registers absorb pr, wr, products); weights: 8 RAMB36 (72 b wide, 8 of 512 words used), output register absorbs wr |
| p7_p_const_lut_b1 | 1339 | 2481 | 0 | 0 | 0 | 0 | 0 | 720 | 10 | weights are literals: XNOR with a constant is a wire or an inverter, no LUT before the register |
| p7_p_const_lut_b2 | 3361 | 6049 | 0 | 0 | 0 | 0 | 0 | 700 | 10 | weights are literals: 468 of 576 are zero (product removed), others signed-digit shift-add, 0 LUTs |
| p7_p_const_lut_b4 | 6655 | 10921 | 0 | 0 | 0 | 0 | 0 | 550 | 10 | weights are literals: 110 of 576 are zero (product removed), others signed-digit shift-add, 1001 LUTs |
| p7_p_const_lut_b8 | 19455 | 20633 | 0 | 0 | 0 | 0 | 0 | 450 | 10 | weights are literals: 7 of 576 are zero (product removed), others signed-digit shift-add, 9240 LUTs |
| p7_p_ff_lut_b1 | 2895 | 3057 | 0 | 0 | 0 | 0 | 0 | 650 | 10 | weights in flip-flops (576 x B, enable from a decoder), variable-weight products in LUTs |
| p7_p_ff_lut_b4 | 18153 | 13225 | 0 | 0 | 0 | 0 | 0 | 520 | 10 | weights in flip-flops (576 x B, enable from a decoder), variable-weight products in LUTs |
| p7_p_dsp_dsp_b4 | 6633 | 6313 | 0 | 0 | 0 | 0 | 576 | 640 | 10 | weights in DSP B registers (written one at a time), 576 multiplies in DSP48E2, products in MREG |
| p7_p_dsp_dsp_b8 | 11194 | 11417 | 0 | 0 | 0 | 0 | 576 | 640 | 10 | weights in DSP B registers (written one at a time), 576 multiplies in DSP48E2, products in MREG |

## Expected shape (written before the runs)

- 1-bit: LUT-only designs cost a few hundred LUTs; the store choice moves a few hundred flip-flops or LUTs; BRAM and URAM save the 72-bit word register.
- 4- and 8-bit compute in LUTs costs about 20 and 75 LUTs per multiply; DSP compute removes them (72 slices) and is the faster one.
- Folded constants (P const) beat variable weights in LUTs by a wide margin at 4 and 8 bit, and zero weights remove logic outright (2-bit: 81 % of weights are zero).
- Weights written through a decoder (P ff, P dsp) pay about 1.7 LUTs per weight for the write-enable decode.
- Fmax: the registered adder levels reach the clock-buffer region (about 720 MHz); LUT multipliers lower it with width; BRAM and URAM read paths are slower than DSP paths.
- Power: not predicted; recorded as a vectorless estimate.

## Method notes

Attributes forced, by design: `rom_style = "distributed"` (LUT ROM), `ram_style = "distributed" | "block" | "ultra"`, `shreg_extract = "yes" | "no"` (SRL or flip-flop ring), `use_dsp = "no" | "yes"` on the product registers. Which of them Vivado ignored is read from the synthesis logs per design and reported in the README (`raw/*/synth_messages.txt`).

## Addendum, 2026-12-11 14:35 (after the first six 2.0 ns runs, before the 1.25 ns pass; not a change of any prediction above)

The first six runs showed that Vivado 2026.1 ignores `ram_style = "ultra"` on a RAM that carries initial values (WARNING Synth 8-12183: "ignored because a non-zero INIT value is applied"), and implemented the 1-bit "URAM" design in a block RAM. That design is kept as `p7_s_uraminit_lut_b1` (its prediction above, 1 URAM, was made for the design as written; the measured 0 URAM is a result). A real UltraRAM design needs no initial values and a loader, so a new design `p7_s_uram_lut_b1` has no initial block and takes whole weight words through a write port (the bench loads them first). Its prediction is the same as the first one (1 URAM, 266 LUT, 476 FF, 600 MHz, latency 19); no other prediction changed (`predictions.json` gained two rows with the same numbers for the two names; the old row for the old name is that of `p7_s_uraminit_lut_b1`). The prediction made for the 1.25 ns pass is unchanged for all designs. 23 designs in all.
