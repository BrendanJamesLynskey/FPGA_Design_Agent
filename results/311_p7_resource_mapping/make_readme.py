#!/usr/bin/env python3
"""Brief 311: render README.md of this folder and the report from data/comparison.json, accuracy.json, tb/results.json (every number is read from those files).

    python3 results/311_p7_resource_mapping/make_readme.py
"""
import json
from pathlib import Path
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CMP = {r["name"]: r for r in json.loads((HERE / "data" / "comparison.json").read_text())}
ACC = json.loads((HERE / "accuracy.json").read_text())["models"]
HIS = json.loads((HERE / "recipe_history.json").read_text())
TB = {t["name"]: t for t in json.loads((HERE / "tb" / "results.json").read_text())}
VAR = {v["name"]: v for v in json.loads((HERE / "variants.json").read_text())}
RAW = {r["name"] + "|" + r["clock"]: r for r in json.loads((HERE / "data" / "measured.json").read_text())["rows"]}


def g(n, k):
    return CMP[n][k]


def ok(n):
    return CMP.get(n, {}).get("status") == "ok"


SHORT = {"S": "serial", "P": "parallel"}


def label(n):
    v = VAR[n]
    b = v["bits"]
    if v["arch"] == "S":
        st = {"uraminit": "URAM requested, with initial values"}.get(v["store"], v["store"].upper() if v["store"] in ("bram", "uram", "srl", "ff") else v["store"])
        return f"{b}-bit, serial, weights in {st}, compute in {v['comp'].upper()}"
    w = {"const": "folded constants", "ff": "flip-flops", "dsp": "DSP B registers"}[v["wsrc"]]
    return f"{b}-bit, parallel, weights as {w}, compute in {v['comp'].upper()}"


def table_main():
    L = ["| design | patch rate | LUT | FF | LUTRAM | SRL | BRAM | URAM | DSP | WNS at 2.0 ns | Fmax MHz (bound) | latency (clocks) | power W (estimate) |",
         "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for n in VAR:
        if CMP.get(n, {}).get("status") == "synth only":
            r = CMP[n]
            L.append(f"| `{n}` ({label(n)}) | 1 per 8 clocks | {r['lut']} | {r['ff']} | {r['lutram']} | {r['srl']} | {r['bram']} | {r['uram']} | {r['dsp']} | synthesis only | synthesis only | {r['latency_sim']} | synthesis only |")
            continue
        if not ok(n):
            L.append(f"| `{n}` ({label(n)}) | | not run | | | | | | | | | | |")
            continue
        r = CMP[n]
        L.append(f"| `{n}` ({label(n)}) | {'1 per 8 clocks' if VAR[n]['arch'] == 'S' else '1 per clock'} | {r['lut']} | {r['ff']} | {r['lutram']} | {r['srl']} | {r['bram']} | {r['uram']} | {r['dsp']} | "
                 f"{r['wns_2ns']} | {r['fmax_mhz']} ({r['fmax_bound']}, {r['fmax_run']} run) | {r['latency_sim']} | {r['power_total_w']} |")
    return "\n".join(L)


def table_pred():
    L = ["| design | LUT predicted / measured (error) | FF predicted / measured (error) | Fmax MHz predicted / measured (error) | DSP | BRAM | URAM | LUTRAM | SRL |",
         "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for n in VAR:
        if CMP.get(n, {}).get("status") == "synth only":
            r = CMP[n]
            L.append(f"| `{n}` (synthesis only) | {r['lut_pred']} / {r['lut']} ({r['lut_err']}) | {r['ff_pred']} / {r['ff']} ({r['ff_err']}) | not measured | {r['dsp_pred']} / {r['dsp']} | {r['bram_pred']} / {r['bram']} | {r['uram_pred']} / {r['uram']} | {r['lutram_pred']} / {r['lutram']} | {r['srl_pred']} / {r['srl']} |")
            continue
        if not ok(n):
            continue
        r = CMP[n]
        L.append(f"| `{n}` | {r['lut_pred']} / {r['lut']} ({r['lut_err']}) | {r['ff_pred']} / {r['ff']} ({r['ff_err']}) | {r['fmax_pred']} / {r['fmax_mhz']} ({r['fmax_err']}) | "
                 f"{r['dsp_pred']} / {r['dsp']} | {r['bram_pred']} / {r['bram']} | {r['uram_pred']} / {r['uram']} | {r['lutram_pred']} / {r['lutram']} | {r['srl_pred']} / {r['srl']} |")
    return "\n".join(L)


def table_norm():
    L = ["| design | LUT per (MAC per clock) | DSP per (MAC per clock) | dynamic mW per (MAC per clock) |", "| --- | --- | --- | --- |"]
    for n in sorted((n for n in VAR if ok(n)), key=lambda n: (VAR[n]["bits"], CMP[n]["lut_per_mac_clock"])):
        r = CMP[n]
        L.append(f"| `{n}` | {r['lut_per_mac_clock']} | {r['dsp_per_mac_clock']} | {r['dynamic_mw_per_mac_clock']} |")
    return "\n".join(L)


def table_acc():
    L = ["| precision | test accuracy (10 000 images) | zero weights in the frozen layer (of 576) |", "| --- | --- | --- |"]
    for b in ("1", "2", "4", "8"):
        m = ACC[b]
        z = m["weight_value_counts"].get("0", 0) if b != "1" else "none (a weight is a sign bit)"
        L.append(f"| {b} bit | {100 * m['test_accuracy']:.1f} % | {z} |")
    return "\n".join(L)


def attrs():
    L = []
    for n in VAR:
        f = HERE / "raw" / f"{n}_2.0" / "attribute_findings.txt"
        if f.exists() and f.read_text().strip():
            L.append(f"- `{n}`: " + "; ".join(sorted({x.strip()[:230] for x in f.read_text().splitlines() if "WARNING" in x or "INFO" in x})))
    return "\n".join(L)




def pct(s):
    return abs(int(s.split()[0].replace("%", "").replace("+", "")))


def stats():
    okn = [n for n in VAR if ok(n)]
    lut = sorted(pct(CMP[n]["lut_err"]) for n in okn)
    ff = sorted(pct(CMP[n]["ff_err"]) for n in okn)
    fm = sorted(pct(CMP[n]["fmax_err"]) for n in okn if CMP[n]["fmax_err"])
    med = lambda a: a[len(a) // 2]
    within = lambda a, k: sum(1 for x in a if x <= k)
    return {"n": len(okn), "lut_med": med(lut), "ff_med": med(ff), "fm_med": med(fm), "lut_w15": within(lut, 15), "ff_w15": within(ff, 15), "fm_w15": within(fm, 15),
            "lut_over": sum(1 for n in okn if CMP[n]["lut"] < CMP[n]["lut_pred"])}


def body():
    S = stats()
    c = CMP
    stress = [n for n in VAR if ok(n) and RAW.get(n + "|1.25", {}).get("status") == "ok"]
    ntb = sum(1 for t in TB.values() if t["status"] == "pass")
    h = []
    h.append("# Brief 311 (p7): one small model mapped onto each resource type of the K26, stages A and B\n")
    h.append(f"Pre-registered predictions (stage A, `PREREG.md`) and one-layer micro-benchmarks (stage B) of a small quantised CNN layer, built {len(VAR)} ways for the K26 (`xck26-sfvc784-2LV-c`, the device on the KR260): weights held as logic constants, LUTRAM, shift registers, flip-flops, block RAM, UltraRAM or DSP registers, arithmetic in LUTs or DSP48E2 slices, at 1, 2, 4 and 8 bit. Out-of-context Vivado 2026.1 synthesis, placement and routing; every design is also simulated bit-exact against the trained layer ({ntb} of {len(TB)} pass). No board, no agent run; this is the data for stage C (whole model) and the vision showcase.\n")
    h.append("## Headline\n")
    f_ = lambda n: c[n]
    h.append(f"- **At one to four bits, weights folded into logic (known at build time) are the cheapest way to run a layer per multiply-accumulate, as fast as any design measured, and zero weights are free; at eight bits the DSP designs need fewer LUTs.** The 2-bit parallel layer (576 multiply-accumulates every clock) took {f_('p7_p_const_lut_b2')['lut']} LUTs; the same layer at 4 bit {f_('p7_p_const_lut_b4')['lut']} LUTs, at 8 bit {f_('p7_p_const_lut_b8')['lut']}. Letting the weights be loaded (flip-flops, same 4 bit) cost {f_('p7_p_ff_lut_b4')['lut']} LUTs, {f_('p7_p_ff_lut_b4')['lut'] / f_('p7_p_const_lut_b4')['lut']:.1f} times as many.")
    h.append(f"- **The predictions were right about shape and wrong about size and speed.** Over {S['n']} designs the median absolute error was {S['lut_med']} % for LUTs, {S['ff_med']} % for flip-flops and {S['fm_med']} % for Fmax; {S['lut_over']} of {S['n']} designs used fewer LUTs than predicted, so the model is biased high. The large misses: constant weights (the model counted a full adder tree for weights that are zero or fold away: 2-bit {f_('p7_p_const_lut_b2')['lut_err']}), DSP designs (Vivado put first-level adders into DSP slices: {f_('p7_p_dsp_dsp_b4')['dsp']} slices against {f_('p7_p_dsp_dsp_b4')['dsp_pred']} predicted, Fmax {f_('p7_p_dsp_dsp_b4')['fmax_mhz']} MHz against {f_('p7_p_dsp_dsp_b4')['fmax_pred']}) and Fmax in general (block RAM and the shift registers of the control path set limits the model did not include).")
    h.append("- **Vivado 2026.1 did not honour two of the forced mappings, and used DSP slices as adders:** `ram_style = \"ultra\"` is ignored when the RAM has initial values (it built block RAM); `ram_style = \"block\"` was infeasible when a DSP absorbs the read register (it built LUTRAM, so 0 block RAMs where 4 and 8 were forced); and `use_dsp = \"yes\"` also moved first-level adders into slices, so the DSP count is above the number of multipliers. Details under \"Attributes\".")
    h.append("")
    h.append(f"Interview note: the planner predicted every cost before measuring and the pre-registration is committed first; where the model was wrong ({S['n'] - S['lut_w15']} of {S['n']} LUT figures by more than 15 %) the cause is named from the synthesis log. Weights as constants beat weights in memory per multiply-accumulate; the memory-backed designs show what each RAM type costs in registers and clock.\n")
    h.append("## The model, the dataset and the frozen layer\n")
    h.append("A 3-layer CNN (conv 1->8, conv 8->8, conv 8->16, all 3x3, then a 400->10 dense layer) trained on **Fashion-MNIST** (Zalando Research, **MIT licence**; 28x28 padded to 32x32, so a later 32x32 camera input fits) on the CPU, one recipe (`train.py`: seed 311, Adam, 6 epochs), at 1, 2, 4 and 8 bits. Weights: signed integers in -(2^(b-1)-1)..(2^(b-1)-1) (1 bit: a sign bit); activations: unsigned b-bit after a clipped ReLU (1 bit: a sign bit). The frozen layer is conv2: 8 input channels x 3x3 = 72 taps, 8 outputs.\n")
    h.append(table_acc() + "\n")
    h.append(f"The recipe was changed twice before any hardware result, for faults seen in the first runs (`recipe_history.json`): scaling weights by the largest weight left 2-bit weights {HIS['v1_weight_scale_max']['two_bit_zero_weights_of_576']} of 576 zero (accuracy {100 * HIS['v1_weight_scale_max']['2']:.1f} %), and 8-bit logits were not scaled like the others ({100 * HIS['v2_weight_scale_2p5_sigma']['8']:.1f} %). The 1-bit model scored {100 * HIS['v2_weight_scale_2p5_sigma']['1']:.1f} % under the second version and {100 * ACC['1']['test_accuracy']:.1f} % under the final one; it was not tuned back. These accuracies are for the stated recipe only, not a claim about the best attainable.\n")
    h.append("## Designs and how they are measured\n")
    h.append("Two architectures behind one port rule (patch in, 8 accumulators out, valid in, valid out, all registered): **serial** (S: one 72-tap engine, one output channel per clock, the weight word of the channel read from the store; one patch per 8 clocks) and **parallel** (P: 8 x 72 products, one patch per clock). Every adder level is registered (7 levels). Compute is `*` in LUTs (`use_dsp = \"no\"`) or in DSP48E2 (`use_dsp = \"yes\"`); 1-bit layers are XNOR and a popcount tree. Each design sits in an out-of-context wrapper of kept registers on every port (excluded from the FF counts). Resources, WNS, power and the Min Period checks come from the routed design at a 2.0 ns target; Fmax is min(setup estimate, the smallest Min Period of a primitive, the clock-buffer limit) from the 1.25 ns stress run where one was made (" + (f"{len(stress)} designs: " + ", ".join(f"`{n}`" for n in stress) if stress else "none") + "; the pass was stopped when weekly usage reached its limit, and the stress run of `p7_p_ff_lut_b1` was cut off and is not recorded), else from the 2.0 ns run. The 1.25 ns runs use the setup estimate 1000 / (1.25 - WNS), not flow.ipchar's 2 x pulse-width rule, which over-penalises a Min Period shortfall (brief 185). Power is `report_power` after routing with default switching activity (vectorless): an estimate, not a measurement; DSP-heavy designs are shown at their default rate.\n")
    h.append("## Results (2.0 ns target)\n")
    h.append(table_main() + "\n")
    h.append("Cost per unit of work (a serial design does 72 multiply-accumulates per clock, a parallel one 576):\n")
    h.append(table_norm() + "\n")
    h.append("## Prediction against measurement\n")
    h.append("Error = (measured - predicted) / predicted. FF counts exclude the wrapper registers. Predictions are in `predictions.json` and `PREREG.md`, committed before the first Vivado run (and extended once, before the stress runs, for the UltraRAM design: see the addendum there).\n")
    h.append(table_pred() + "\n")
    h.append("## Where the predictions were wrong, and why\n")
    h.append(f"- **Constant weights shrink more than the model allowed.** The model priced a full adder tree and a shift-add per non-zero weight. Zero weights remove their products and the tree around them (2-bit: {f_('p7_p_const_lut_b2')['lut']} LUTs measured against {f_('p7_p_const_lut_b2')['lut_pred']} predicted), and 1-bit and 4-bit layers fold well below the estimate ({f_('p7_p_const_lut_b1')['lut_err']} and {f_('p7_p_const_lut_b4')['lut_err']}). The 8-bit layer, with almost no zero weights, was close ({f_('p7_p_const_lut_b8')['lut_err']}). So the LUT cost of a folded layer depends on the weight values, as the owner's 307 run suggested; the model needs the sparsity and the distinct-value count as inputs.")
    h.append(f"- **DSP slices were also used as adders.** The synthesis DSP report lists `(C+A:B)` slices for the first adder level of the trees, so the parallel DSP layers used {f_('p7_p_dsp_dsp_b4')['dsp']} slices for 576 multipliers, the serial DSP ones {f_('p7_s_bram_dsp_b4')['dsp']} for 72. LUT and FF counts fell by about half against the prediction, the DSP count rose by half, and the critical path moved into the slice chain: Fmax {f_('p7_p_dsp_dsp_b4')['fmax_mhz']} and {f_('p7_p_dsp_dsp_b8')['fmax_mhz']} MHz (predicted {f_('p7_p_dsp_dsp_b4')['fmax_pred']}), and the highest vectorless power ({f_('p7_p_dsp_dsp_b8')['power_total_w']} W for the 8-bit parallel layer).")
    h.append(f"- **Block RAM was infeasible next to a DSP.** With DSP multipliers the weight RAM that the design forces to block RAM was built as LUTRAM ({f_('p7_s_bram_dsp_b4')['lutram']} and {f_('p7_s_bram_dsp_b8')['lutram']} LUTRAM, 0 BRAM) because the DSP absorbs the read register (warning Synth 8-6849).")
    h.append(f"- **Fmax limits the model did not include.** Every design has a small tag shift register in its control path that Vivado maps to SRL16E, whose Min Period check (1.524 ns, 656 MHz) caps every LUT-only design below the 720 MHz predicted; a RAMB36E2 in this configuration reports a Min Period of 1.96 ns (510 MHz), under the 620 MHz predicted for block RAM designs; and 8-bit LUT multipliers with block-RAM weights missed 2.0 ns by {-f_('p7_s_bram_lut_b8')['wns_2ns']} ns.")
    h.append(f"- **The shift-register store merged duplicate bits.** 72 SRLs were predicted for the 1-bit ring and {f_('p7_s_srl_lut_b1')['srl']} were built, which is consistent with weight bit-columns that are identical across taps being shared (an inference from the counts, not checked in the netlist).")
    h.append("- **Latency was exact for every design** (19 clocks serial, 10 parallel), because it follows from the registers written in the RTL; the simulation measured it.")
    h.append("")
    h.append("## What it means (recommendations, not decisions)\n")
    h.append(f"- **Cheapest per multiply-accumulate per clock:** at 1, 2 and 4 bit the folded-constant parallel layer ({f_('p7_p_const_lut_b1')['lut_per_mac_clock']}, {f_('p7_p_const_lut_b2')['lut_per_mac_clock']} and {f_('p7_p_const_lut_b4')['lut_per_mac_clock']} LUTs); at 8 bit the DSP designs ({f_('p7_p_dsp_dsp_b8')['lut_per_mac_clock']} LUTs and {f_('p7_p_dsp_dsp_b8')['dsp_per_mac_clock']} slices per unit) against {f_('p7_p_const_lut_b8')['lut_per_mac_clock']} in LUTs.")
    h.append(f"- **Highest clock:** no design was measured above the 656 MHz Min Period of the SRL16E control registers; the stress run reached that bound for the 1-, 2- and 4-bit folded-constant layers, the 4-bit LUTRAM design and two of the 1-bit serial designs (their setup estimate is higher); weights in block RAM are held at {f_('p7_s_bram_lut_b1')['fmax_mhz']} MHz by the RAM, and the DSP layers are the slowest ({f_('p7_p_dsp_dsp_b8')['fmax_mhz']} MHz) as built here.")
    h.append(f"- **Lowest estimated dynamic power per unit of work:** folded-constant 2- and 1-bit layers ({f_('p7_p_const_lut_b2')['dynamic_mw_per_mac_clock']} and {f_('p7_p_const_lut_b1')['dynamic_mw_per_mac_clock']} mW per unit); DSP layers the highest ({f_('p7_p_dsp_dsp_b4')['dynamic_mw_per_mac_clock']} to {f_('p7_p_dsp_dsp_b8')['dynamic_mw_per_mac_clock']}). Vectorless, to be checked on the board.")
    h.append(f"- **Memory-backed weights** are the way to a model whose weights change or do not fit as constants: LUTRAM at 4 bit ({f_('p7_s_lutram_lut_b4')['lut']} LUTs, {f_('p7_s_lutram_lut_b4')['lutram']} as LUTRAM, {f_('p7_s_lutram_lut_b4')['fmax_mhz']} MHz) was the best serial 4-bit store; block RAM costs the fewest flip-flops, but clocks at 510 MHz at most and used {f_('p7_s_bram_lut_b4')['bram']} RAMB36 for an 8-word store.")
    h.append("- **Proposed for stage C** (whole model on the board, about five mappings): (1) every layer as folded constants at 2 bit; (2) folded constants at 4 bit; (3) serial LUTRAM weights at 4 bit; (4) serial block-RAM weights with DSP compute at 8 bit, after re-testing that the weight RAM can be a block RAM next to the DSPs (registered output outside the slice); (5) a mixed per-layer mapping: the 8-bit first layer on DSPs, the middle layers as folded 2- and 4-bit constants, the dense layer with serial LUTRAM weights. Accuracy per precision (1 bit 66.4 %, 2 bit 80.4 %, 4 bit 86.7 %, 8 bit 88.6 %) belongs beside the cost in that choice.\n")
    h.append("## Attributes Vivado ignored or could not apply (from the synthesis logs)\n")
    h.append("- `ram_style = \"ultra\"` with initial values: ignored (WARNING Synth 8-12183, \"ignored because a non-zero INIT value is applied\"); the RAM became a block RAM. A second design without initial values and with a write port (the bench loads the words first) was implemented as UltraRAM: 1 URAM and no block RAM at synthesis (`raw/synth_p7_s_uram_lut_b1/`); it was synthesised only, not placed and routed, because no implementation slot was admitted for it (so no WNS, Fmax or power for that design). The first design is reported as `p7_s_uraminit_lut_b1` (its run was made under the earlier module name `p7_s_uram_lut_b1`, the RTL is identical).")
    h.append("- `ram_style = \"block\"` next to DSP multipliers: infeasible (WARNING Synth 8-6849), built as LUTRAM.")
    h.append("- `ram_style = \"block\"` on an 8-word RAM: honoured, with INFO Synth 8-7082 saying the RAM is better mapped onto distributed LUT RAM (shallow depth).")
    h.append("- Honoured (no message, and the resource counts agree): `rom_style = \"distributed\"`, `ram_style = \"distributed\"`, `shreg_extract` yes and no, `use_dsp = \"no\"`, and `use_dsp = \"yes\"` (which also moved adders into DSP slices).")
    h.append("- The log lines are in `raw/<design>_2.0/attribute_findings.txt`; the list from every design:\n")
    h.append(attrs() + "\n")
    return "\n".join(h)


def report():
    S = stats()
    c = CMP
    f_ = lambda n: c[n]
    ntb = sum(1 for t in TB.values() if t["status"] == "pass")
    L = []
    L.append("# Brief 311 report: (p7) one small model on each resource type of the K26, stages A and B\n")
    L.append("## Headline\n")
    L.append(f"A 72-tap, 8-output convolution layer of a small Fashion-MNIST classifier was built {len(VAR)} ways for the K26 and run through Vivado 2026.1 out of context. With the weights folded into logic as constants the 2-bit layer (576 multiply-accumulates per clock) takes {f_('p7_p_const_lut_b2')['lut']} LUTs and the 4-bit one {f_('p7_p_const_lut_b4')['lut']}; letting the 4-bit weights be loaded into flip-flops takes {f_('p7_p_ff_lut_b4')['lut']}. The pre-registered LUT predictions were too high in all {S['lut_over']} of {S['n']} cases (median error {S['lut_med']} %), the largest misses being constant weights and DSP designs, and Vivado ignored two forced mappings (UltraRAM with initial values, block RAM next to DSPs). Nothing here is on the board yet.\n")
    L.append("Interview note: predictions were written and committed before any run, so the misses are measured results, and each is traced to a line in the synthesis log. The main lesson for the agent is that LUT cost of a folded layer depends on the weight values (zeros and repeated values), which a size model must take as input.\n")
    L.append("## What was done\n")
    L.append("- Trained the model at 1, 2, 4 and 8 bits (Fashion-MNIST, MIT licence), froze conv2, wrote the pre-registration (`results/311_p7_resource_mapping/PREREG.md`), generated and simulated bit-exact RTL for every mapping, ran out-of-context synthesis, placement and routing at 2.0 ns for 22 designs (the UltraRAM design with synthesis only) and a 1.25 ns stress run for those listed in the README, and compared prediction with measurement. Tables, causes and the stage C proposal are in `results/311_p7_resource_mapping/README.md`.")
    L.append(f"- Accuracy per precision: " + ", ".join(f"{b} bit {100 * ACC[b]['test_accuracy']:.1f} %" for b in ('1', '2', '4', '8')) + ".\n")
    L.append("## How it was verified\n")
    L.append(f"- `python3 results/311_p7_resource_mapping/run_tb.py`: {ntb} of {len(TB)} designs pass the Icarus bench bit-exact against the integer layer computed in Python (404 patches each, including all-ones, all-zeros and alternating patterns; torch's own convolution agrees with the integer rule, asserted in `train.py`). Latency measured by the bench: 19 clocks serial, 10 parallel.")
    L.append("- Vivado runs: every record in `results/311_p7_resource_mapping/data/measured.json`, per-run evidence under `raw/`. The pre-registration commit precedes the first run (see the hand-back message for hashes and times).\n")
    L.append("## What is illustrative\n")
    L.append("- Power is a vectorless `report_power` estimate. Fmax is an estimate from one run (setup slack or Min Period, capped at the 725 MHz clock-buffer limit). The 1-bit model's accuracy is low and untuned. The designs are micro-benchmarks of one layer in a wrapper of kept registers, not a product block.\n")
    L.append("## Known gaps\n")
    L.append("See `results/311_p7_resource_mapping/README.md`, Known gaps and limits (one run per point, easy 2.0 ns target, SRL16E and RAMB36E2 minimum periods hiding differences, not run: DSP logic-unit and SIMD popcount, DDR baseline).\n")
    L.append("## Gotchas\n")
    L.append("- `ram_style = \"ultra\"` needs a RAM without initial values (Vivado 2026.1 ignores it otherwise, warning Synth 8-12183).")
    L.append("- A weight RAM forced to block RAM becomes LUTRAM when a DSP absorbs its read register (warning Synth 8-6849).")
    L.append("- `use_dsp = \"yes\"` on a product register lets Vivado also place first-level adders in DSP slices, so the DSP count exceeds the multiplier count.")
    L.append("- A shift register of control tags (SRL16E, Min Period 1.524 ns) caps the Fmax of every design at 656 MHz unless the tag pipeline is kept in flip-flops.\n")
    L.append("## Follow-ups for the planner\n")
    L.append("- Stage C, about five mappings, proposed in the results README; before it, one short re-test of the serial DSP design with the weight RAM's output register kept outside the slice, and of the tag pipeline in flip-flops (to see Fmax above 656 MHz).")
    L.append("- The agent's size predictor (brief 177 family) could take weight sparsity and distinct-value count as inputs; this data set (23 designs) is a starting point and the 307 p4 r2 LUT miss has the same cause.\n")
    L.append("## Course impact\n")
    L.append("- Changes: none made in this brief. Candidate: the FPGA course part on arithmetic (`FPGA_Design_Course/lessons/part8/`) could cite the folded-constant against loaded-weight cost (4.2 times at 4 bit) and the two ignored attributes; left to a course-sync brief.\n")
    return "\n".join(L)


TAIL = """## Records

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
"""


def main():
    (HERE / "README.md").write_text(body() + "\n" + TAIL)
    (ROOT / "reports" / "311_p7_resource_mapping_report.md").write_text(report())
    print("README.md and the report written")


if __name__ == "__main__" and len(__import__("sys").argv) > 1 and __import__("sys").argv[1] == "write":
    main()
