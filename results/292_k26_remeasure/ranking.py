#!/usr/bin/env python3
"""Brief 292: what the IP lookup reads for each K26 block, before (the rows' before_clock_source) and after (the rows), and the variant ranking check of brief 283.

    python3 results/292_k26_remeasure/ranking.py       writes records/lookup.json, records/ranking.json and records/before/<block>.json
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from flow import ipvariants as iv  # noqa: E402

PART = "xck26-sfvc784-2LV-c"
BLOCKS = ["arp_responder", "icmp_echo", "igmp_join", "ipv4_udp_rx", "ipv4_udp_tx", "sg_dma"]
FIELDS = ("lut", "ff", "wns_ns", "fmax_setup_mhz", "fmax_mhz", "fmax_bound", "worst_path_port")

(HERE / "records" / "before").mkdir(parents=True, exist_ok=True)
lookup, ranking = [], []
orig = iv.char_file
for b in BLOCKS:
    d = json.loads(orig(b, PART).read_text())
    old = json.loads(json.dumps(d))
    for r in old["results"]:
        r.update({k: v for k, v in r.pop("before_clock_source").items() if k in FIELDS})
    fb = HERE / "records" / "before" / f"{b}.json"
    fb.write_text(json.dumps(old, indent=1) + "\n")
    f = [r["fmax_mhz"] for r in d["results"]]
    g = [r["fmax_mhz"] for r in old["results"]]
    lookup.append({"block": b, "rows": len(f), "clock_ns": d["clock_ns"], "fmax_before": [min(g), max(g)], "fmax_after": [min(f), max(f)],
                   "meets_clock_before": sum(r["wns_ns"] >= 0 for r in old["results"]), "meets_clock_after": sum(r["wns_ns"] >= 0 for r in d["results"])})
    y = iv.yaml.safe_load((iv.IP / b / "ip.yaml").read_text())
    if len(y.get("variants") or {}) < 2:
        continue
    for pt in y["characterisation"]["points"]:
        params = iv.point(b, pt, None)
        res = {}
        for tag, fn in (("before", lambda blk, p=None, _fb=fb: _fb), ("after", orig)):
            iv.char_file = fn
            out = {}
            for obj in ("fmax", "throughput"):
                rs = iv.choose(b, {k: v for k, v in params.items() if k != y.get("variant_param")}, part=PART, clock_ns=d["clock_ns"], objective=obj)
                out[obj] = [r["variant"] for r in rs if r["fits"]]
                out[obj + "_all"] = [r["variant"] for r in rs]
            res[tag] = out
        ranking.append({"block": b, "point": params, "clock_ns": d["clock_ns"], **res,
                        "order_changed": res["before"]["fmax_all"] != res["after"]["fmax_all"] or res["before"]["throughput_all"] != res["after"]["throughput_all"],
                        "fits_changed": res["before"]["fmax"] != res["after"]["fmax"]})
iv.char_file = orig
(HERE / "records" / "lookup.json").write_text(json.dumps(lookup, indent=1) + "\n")
(HERE / "records" / "ranking.json").write_text(json.dumps(ranking, indent=1) + "\n")
print(json.dumps(lookup))
for r in ranking:
    print(r["block"], r["point"], "before", r["before"]["fmax_all"], r["before"]["fmax"], "after", r["after"]["fmax_all"], r["after"]["fmax"], r["order_changed"], r["fits_changed"])
