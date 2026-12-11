#!/usr/bin/env python3
"""Brief 311 stage A: the pre-registered predictions, from a written structural model (no Vivado output was read to make them).

    python3 predict.py   -> predictions.json (and prints the PREREG tables)

The model counts registers from the RTL structure and estimates LUTs from rules of thumb (below). Vivado results are compared with the output in compare.py.
Rules (UltraScale+, LUT6, CARRY8; all decided before any run):
  adder of two operands, result width w: w LUTs (carry chain); popcount levels with w <= 3: 0.67 w LUTs (LUT6 can do a 2-3 bit sum directly)
  multiplier unsigned B x signed B in LUTs: B=2: 4, B=4: 20, B=8: 75 LUTs (no DSP); constant multiplier: (nonzero signed-digit terms - 1) adders of width B+3; 0 LUTs for weight 0 and for 1-bit weights
  weight store: LUT ROM W LUTs (one per word bit, a function of the 3-bit channel counter); LUTRAM 8 words x W bits: W/1.75 LUTs (RAM32M16: 8 LUTs per 14 bits);
  SRL ring 8 deep: W LUTs as shift register; FF ring 8W flip-flops; BRAM: ceil(W/72) RAMB36 (72-bit simple dual port, 512 deep, 8 used); URAM: ceil(W/72) URAM288.
  A register after a BRAM/URAM read is absorbed into the RAM's output register (-W FF); operand, multiplier registers of a DSP product are absorbed (A,B,M registers).
  Fmax (xck26 -2LV, out of context, clock-buffer limit 725 MHz, results/199_dsp_fmax): set by the slowest registered stage:
    adder level (<= 23 bit): 720; LUT multiplier B=2: 700, B=4: 600, B=8: 400; constant multiplier B=4: 550, B=8: 450; BRAM with its output register: 620, URAM with output register: 600;
    DSP with A, B, M registers: 700; wide fan-out of one source over >300 loads: -15 %.
"""
import json, math
from pathlib import Path
HERE = Path(__file__).resolve().parent
AW = {1: 8, 2: 9, 4: 14, 8: 23}
NT, NO = 72, 8
CLOCK_NS = 2.0


def weights(b):
    return json.loads((HERE / "frozen" / f"b{b}" / "weights.json").read_text())["weights"]


def tree(n, w_in, cap, popcount):
    luts = ffs = 0.0
    cur = [w_in] * n
    lv = 0
    while len(cur) > 1:
        lv += 1
        nxt = []
        for i in range(0, len(cur), 2):
            if i + 1 < len(cur):
                w = min(max(cur[i], cur[i + 1]) + 1, cap)
                luts += (0.67 * w if (popcount and w <= 3) else w)
            else:
                w = cur[i]
            ffs += w
            nxt.append(w)
        cur = nxt
    return luts, ffs, lv


def csd_terms(v):
    """Number of non-zero digits of |v| in canonical signed-digit form."""
    v = abs(v); n = 0
    while v:
        if v & 1:
            d = 2 - (v & 3)
            v -= d; n += 1
        v >>= 1
    return n


def mult_luts(b):
    return {2: 4, 4: 20, 8: 75}[b]


def predict(v):
    b = v["bits"]; aw = AW[b]; W = NT * b
    pw = 1 if b == 1 else 2 * b
    w = weights(b)
    lut = ff = lutram = srl = bram = uram = dsp = 0.0
    note = []
    lat = 19 if v["arch"] == "S" else 10
    if v["arch"] == "S":
        tl, tf, lv = tree(NT, pw, aw if b > 1 else 7, b == 1)
        lut += tl; ff += tf
        ff += W + 8 + W                                  # pr, control, wr
        ff += NT * pw                                    # products
        ff += lv * 4 + aw + 8 * aw + 4                   # tags, fin, outputs, valids
        lut += 20 + 8
        if v["comp"] == "lut":
            lut += NT * (0 if b == 1 else mult_luts(b)) + (NT if b == 1 else 0)     # xnor: one LUT per tap
            note.append("products in LUTs" if b > 1 else "XNOR in one LUT per tap, popcount tree")
        else:
            dsp += NT; ff -= W + W + NT * pw             # pr in AREG, wr in BREG, products in MREG
            note.append("72 multiplies in DSP48E2 (A,B,M registers absorb pr, wr, products)")
        s = v["store"]
        if s == "lutrom": lut += W; note.append(f"weights: LUT ROM, {W} LUTs (3-bit address)")
        elif s == "lutram": lut += W / 1.75; lutram += W / 1.75; note.append(f"weights: LUTRAM, {W}/1.75")
        elif s == "srl": lut += W; srl += W; note.append(f"weights: SRL ring, one SRL per word bit ({W})")
        elif s == "ff": ff += 8 * W; note.append(f"weights: ring of {8 * W} flip-flops")
        elif s == "bram": bram += math.ceil(W / 72); ff -= W; note.append(f"weights: {math.ceil(W / 72)} RAMB36 (72 b wide, 8 of 512 words used), output register absorbs wr")
        elif s in ("uram", "uraminit"): uram += math.ceil(W / 72); ff -= W; note.append(f"weights: {math.ceil(W / 72)} URAM288 (72 b wide, 8 of 4096 words), output register absorbs wr")
        fm_list = [720]
        if v["comp"] == "lut" and b > 1: fm_list.append({2: 700, 4: 600, 8: 400}[b])
        if v["comp"] == "dsp": fm_list.append(700)
        if s == "bram": fm_list.append(620)
        if s in ("uram", "uraminit"): fm_list.append(600)
        if s in ("lutrom", "lutram", "srl", "ff") and W > 300: fm_list.append(620)
        fm = min(fm_list)
    else:
        tl, tf, lv = tree(NT, pw, aw if b > 1 else 7, b == 1)
        ff += W + 1 + NO * tf + (lv + 1) + NO * aw
        lut += NO * tl + 8 * aw // 8
        src = v["wsrc"]
        if src == "const":
            ff += NO * NT * pw
            if b == 1: lut += 0; note.append("weights are literals: XNOR with a constant is a wire or an inverter, no LUT before the register")
            else:
                nz = 0; lut_m = 0
                for c in range(NO):
                    for t in range(NT):
                        k = csd_terms(w[c][t])
                        if k == 0: nz += 1
                        lut_m += max(0, k - 1) * (b + 3) + (b + 1 if k == 1 and abs(w[c][t]) != 1 << (abs(w[c][t]).bit_length() - 1) else 0)
                lut += lut_m
                note.append(f"weights are literals: {nz} of {NO * NT} are zero (product removed), others signed-digit shift-add, {lut_m:.0f} LUTs")
            fm = {1: 720, 2: 700, 4: 550, 8: 450}[b]
        else:
            lut += NO * NT * 1.7                              # write-address decoder, 10 bit compare per weight
            if src == "ff":
                ff += NO * NT * b
                ff += NO * NT * pw
                lut += NO * NT * (1 if b == 1 else mult_luts(b))
                note.append("weights in flip-flops (576 x B, enable from a decoder), variable-weight products in LUTs")
                fm = {1: 650, 4: 520}[b]
            else:
                dsp += NO * NT
                note.append("weights in DSP B registers (written one at a time), 576 multiplies in DSP48E2, products in MREG")
                fm = 640
    return {"name": v["name"], "bits": b, "arch": v["arch"], "lut": round(lut), "ff": round(ff), "lutram": round(lutram), "srl": round(srl),
            "bram": round(bram), "uram": round(uram), "dsp": round(dsp), "fmax_mhz": fm, "latency": lat, "note": "; ".join(note)}


def main():
    vs = json.loads((HERE / "variants.json").read_text())
    pr = [predict(v) for v in vs]
    for p, v in zip(pr, vs):
        p["wrapper_ffs"] = v["wrapper_ffs"]
    (HERE / "predictions.json").write_text(json.dumps({"clock_ns": CLOCK_NS, "part": "xck26-sfvc784-2LV-c", "predictions": pr}, indent=1) + "\n")
    print("| mapping | LUT | FF (design) | LUTRAM | SRL | BRAM | URAM | DSP | Fmax MHz | latency | reasoning |")
    print("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for p in pr:
        print(f"| {p['name']} | {p['lut']} | {p['ff']} | {p['lutram']} | {p['srl']} | {p['bram']} | {p['uram']} | {p['dsp']} | {p['fmax_mhz']} | {p['latency']} | {p['note']} |")


if __name__ == "__main__":
    main()
