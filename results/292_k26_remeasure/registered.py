#!/usr/bin/env python3
"""Brief 292, amendment 1: brief 286's registered variants against their base rows on the K26, before (both without the clock buffer) and now (both with it).

    python3 results/292_k26_remeasure/registered.py      writes records/registered.json from the rewritten char files (rows' before_clock_source = the 286 / 283 figures)
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PART = "xck26-sfvc784-2LV-c"
PAIRS = [("arp_responder", "reg_in", "base"), ("icmp_echo", "bram_reg", "bram"), ("icmp_echo", "lutram_reg", "lutram"), ("igmp_join", "reg_in", "base"), ("ipv4_udp_rx", "reg_cfg", "base")]
out = []
for block, var, base in PAIRS:
    d = json.loads((ROOT / "ip_lib" / block / "char" / f"{PART}.json").read_text())
    rows = d["results"]
    for r in rows:
        if r["variant"] != var:
            continue
        b = next(x for x in rows if x["variant"] == base and x["params"] == r["params"])
        rb, bb = r["before_clock_source"], b["before_clock_source"]
        out.append({"block": block, "variant": var, "base": base, "params": r["params"], "clock_ns": d["clock_ns"],
                    "before": {"variant_fmax": rb["fmax_mhz"], "base_fmax": bb["fmax_mhz"], "gain_pct": round(100 * (rb["fmax_mhz"] - bb["fmax_mhz"]) / bb["fmax_mhz"], 1), "variant_worst": rb["worst_path_port"]},
                    "after": {"variant_fmax": r["fmax_mhz"], "base_fmax": b["fmax_mhz"], "gain_pct": round(100 * (r["fmax_mhz"] - b["fmax_mhz"]) / b["fmax_mhz"], 1),
                              "variant_wns": r["wns_ns"], "variant_worst": r["worst_path_port"], "variant_before_clock_source_wns": rb["wns_ns"]},
                    "variant_lut": [rb["lut"], r["lut"]], "variant_vs_before_pct": round(100 * (r["fmax_mhz"] - rb["fmax_mhz"]) / rb["fmax_mhz"], 1)})
(HERE / "records" / "registered.json").write_text(json.dumps(out, indent=1) + "\n")
summ = {"rows": len(out), "gain_before": sum(o["before"]["gain_pct"] > 3 for o in out), "gain_after": sum(o["after"]["gain_pct"] > 3 for o in out),
        "loss_before": sum(o["before"]["gain_pct"] < -3 for o in out), "loss_after": sum(o["after"]["gain_pct"] < -3 for o in out)}
(HERE / "records" / "registered_summary.json").write_text(json.dumps(summ, indent=1) + "\n")
for o in out:
    print(o["block"], o["variant"], list(o["params"].values())[:1], "before", o["before"]["variant_fmax"], o["before"]["base_fmax"], o["before"]["gain_pct"], "now", o["after"]["variant_fmax"], o["after"]["base_fmax"], o["after"]["gain_pct"], o["after"]["variant_worst"])
