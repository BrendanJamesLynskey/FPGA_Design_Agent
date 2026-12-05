#!/usr/bin/env python3
"""Brief 284: copy the measurement's records into results/284_placement_fingerprint/records and write measured.json and measured.md.

    python3 results/284_placement_fingerprint/summarise.py <work dir>      # the work dir that measure.py wrote (build/284)
"""
from __future__ import annotations

import json
import shutil
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from flow import placement_id as P  # noqa: E402

KEEP = ("placement_id.json", "timing_summary.rpt", "utilization.rpt", "run.tcl", "done.txt")


def main() -> int:
    work = Path(sys.argv[1]).resolve()
    rows = json.loads((work / "measure.json").read_text())
    out, md = {}, []
    for fx in dict.fromkeys(r["fixture"] for r in rows):
        rs = [r for r in rows if r["fixture"] == fx]
        for r in rs:
            dst = HERE / "records" / fx / r["setting"]
            dst.mkdir(parents=True, exist_ok=True)
            for f in KEEP:
                if (work / fx / r["setting"] / f).exists():
                    shutil.copy2(work / fx / r["setting"] / f, dst / f)
        g_pl, g_res = defaultdict(list), defaultdict(list)
        for r in rs:
            rt = r["placement_id"]["route"]
            g_pl[rt["placement_sha256"][:12]].append(r["setting"])
            g_res[P.identity(r["placement_id"])].append(r["setting"])
        recs = [r["placement_id"] for r in rs]
        out[fx] = {"block": rs[0]["block"], "variant": rs[0]["variant"], "params": rs[0]["params"], "clock_ns": rs[0]["clock_ns"],
                   "runs": len(rs), "distinct_placements": P.distinct(recs), "distinct_results": P.distinct(recs, by="result"),
                   "identical_placement_groups": [v for v in g_pl.values() if len(v) > 1], "rows": [
                       {"setting": r["setting"], "wns_ns": r.get("wns_ns"), "tns_ns": r.get("tns_ns"), "whs_ns": r.get("whs_ns"), "lut": r.get("lut"), "ff": r.get("ff"),
                        "cells": r["placement_id"]["route"]["cells"], "nets": r["placement_id"]["route"]["nets"],
                        "placement_sha12": r["placement_id"]["route"]["placement_sha256"][:12], "routing_sha12": r["placement_id"]["route"]["routing_sha256"][:12],
                        "placed_wns_ns": r["placement_id"]["place"]["wns_ns"], "run_s": r.get("wall_s"),
                        "dump_s_place": r["placement_id"]["place"]["dump_s"], "dump_s_route": r["placement_id"]["route"]["dump_s"],
                        "hash_s_route": r["placement_id"]["route"]["hash_s"], "dump_bytes_route": r["placement_id"]["route"]["dump_bytes"]} for r in rs]}
        md.append(f"### {fx} ({rs[0]['block']} {rs[0]['variant']}, {rs[0]['clock_ns']} ns)\n")
        md.append("| setting | placement hash | routing hash | WNS (ns) | cells | nets | dump s (placed / routed) | hash s | run s |\n|---|---|---|---|---|---|---|---|---|")
        for x in out[fx]["rows"]:
            md.append(f"| {x['setting']} | `{x['placement_sha12']}` | `{x['routing_sha12']}` | {x['wns_ns']} | {x['cells']} | {x['nets']} | {x['dump_s_place']} / {x['dump_s_route']} | {x['hash_s_route']} | {x['run_s']} |")
        md.append(f"\n{out[fx]['distinct_placements']} distinct placements in {out[fx]['runs']} runs; identical groups: {out[fx]['identical_placement_groups'] or 'none'}.\n")
    (HERE / "measured.json").write_text(json.dumps(out, indent=1) + "\n")
    (HERE / "measured.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
