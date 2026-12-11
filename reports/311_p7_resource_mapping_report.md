# Brief 311 report: (p7) one small model on each resource type of the K26, stages A and B

## Headline

A 72-tap, 8-output convolution layer of a small Fashion-MNIST classifier was built 23 ways for the K26 and run through Vivado 2026.1 out of context. With the weights folded into logic as constants the 2-bit layer (576 multiply-accumulates per clock) takes 569 LUTs and the 4-bit one 3784; letting the 4-bit weights be loaded into flip-flops takes 15739. The pre-registered LUT predictions were too high in all 22 of 22 cases (median error 13 %), the largest misses being constant weights and DSP designs, and Vivado ignored two forced mappings (UltraRAM with initial values, block RAM next to DSPs). Nothing here is on the board yet.

Interview note: predictions were written and committed before any run, so the misses are measured results, and each is traced to a line in the synthesis log. The main lesson for the agent is that LUT cost of a folded layer depends on the weight values (zeros and repeated values), which a size model must take as input.

## What was done

- Trained the model at 1, 2, 4 and 8 bits (Fashion-MNIST, MIT licence), froze conv2, wrote the pre-registration (`results/311_p7_resource_mapping/PREREG.md`), generated and simulated bit-exact RTL for every mapping, ran out-of-context synthesis, placement and routing at 2.0 ns for 22 designs (the UltraRAM design with synthesis only) and a 1.25 ns stress run for those listed in the README, and compared prediction with measurement. Tables, causes and the stage C proposal are in `results/311_p7_resource_mapping/README.md`.
- Accuracy per precision: 1 bit 66.4 %, 2 bit 80.4 %, 4 bit 86.7 %, 8 bit 88.6 %.

## How it was verified

- `python3 results/311_p7_resource_mapping/run_tb.py`: 23 of 23 designs pass the Icarus bench bit-exact against the integer layer computed in Python (404 patches each, including all-ones, all-zeros and alternating patterns; torch's own convolution agrees with the integer rule, asserted in `train.py`). Latency measured by the bench: 19 clocks serial, 10 parallel.
- Vivado runs: every record in `results/311_p7_resource_mapping/data/measured.json`, per-run evidence under `raw/`. The pre-registration commit precedes the first run (see the hand-back message for hashes and times).

## What is illustrative

- Power is a vectorless `report_power` estimate. Fmax is an estimate from one run (setup slack or Min Period, capped at the 725 MHz clock-buffer limit). The 1-bit model's accuracy is low and untuned. The designs are micro-benchmarks of one layer in a wrapper of kept registers, not a product block.

## Known gaps

See `results/311_p7_resource_mapping/README.md`, Known gaps and limits (one run per point, easy 2.0 ns target, SRL16E and RAMB36E2 minimum periods hiding differences, not run: DSP logic-unit and SIMD popcount, DDR baseline).

## Gotchas

- `ram_style = "ultra"` needs a RAM without initial values (Vivado 2026.1 ignores it otherwise, warning Synth 8-12183).
- A weight RAM forced to block RAM becomes LUTRAM when a DSP absorbs its read register (warning Synth 8-6849).
- `use_dsp = "yes"` on a product register lets Vivado also place first-level adders in DSP slices, so the DSP count exceeds the multiplier count.
- A shift register of control tags (SRL16E, Min Period 1.524 ns) caps the Fmax of every design at 656 MHz unless the tag pipeline is kept in flip-flops.

## Follow-ups for the planner

- Stage C, about five mappings, proposed in the results README; before it, one short re-test of the serial DSP design with the weight RAM's output register kept outside the slice, and of the tag pipeline in flip-flops (to see Fmax above 656 MHz).
- The agent's size predictor (brief 177 family) could take weight sparsity and distinct-value count as inputs; this data set (23 designs) is a starting point and the 307 p4 r2 LUT miss has the same cause.

## Course impact

- Changes: none made in this brief. Candidate: the FPGA course part on arithmetic (`FPGA_Design_Course/lessons/part8/`) could cite the folded-constant against loaded-weight cost (4.2 times at 4 bit) and the two ignored attributes; left to a course-sync brief.
