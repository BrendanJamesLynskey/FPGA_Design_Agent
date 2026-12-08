"""Brief 300: compare the two builds of b299_pt_igmp_base_n1 (place_directive Explore) with the rule of PREREG.md.

    python3 results/300_closure_place_directive/summarise.py        # reads records/builds/{1,2}, writes records/summary.json and records/summary.md

Pass rule (written first): repeatable if and only if the placement hash after place, the placement hash after route, the routing hash and the WNS
(placement_id.json's routed WNS) are identical on the two builds. Brief 299's record of the same build is compared as context (not part of the rule)."""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
REC = HERE / "records"
B299 = ROOT / "results/299_regpair_more_placements/records/builds/b299_pt_igmp_base_n1/placement_id.json"


def fields(pid: dict) -> dict:
    return {"placement_after_place": pid["place"]["placement_sha256"], "placement_after_route": pid["route"]["placement_sha256"],
            "routing": pid["route"]["routing_sha256"], "wns_ns": pid["route"]["wns_ns"], "cells": pid["route"]["cells"], "nets": pid["route"]["nets"]}


def main() -> int:
    b = {n: json.loads((REC / "builds" / str(n) / "placement_id.json").read_text()) for n in (1, 2)}
    f1, f2 = fields(b[1]), fields(b[2])
    f299 = fields(json.loads(B299.read_text()))
    keys = ("placement_after_place", "placement_after_route", "routing", "wns_ns")
    differ = [k for k in keys if f1[k] != f2[k]]
    runs = {}
    for n in (1, 2):
        p = REC / "builds" / str(n) / "run.json"
        if p.is_file():
            r = json.loads(p.read_text())
            runs[n] = {k: r.get(k) for k in ("wall_s", "vivado_peak_rss_mib", "scope_anon_peak_mib", "scope_memory_peak_mib", "max_threads", "cache", "build_id") if k in r}
    out = {"design": "b299_pt_igmp_base_n1", "place_directive": "Explore", "build_1": f1, "build_2": f2, "brief_299_record": f299,
           "verdict": "repeatable" if not differ else "not repeatable", "fields_that_differ": differ,
           "equal_to_brief_299": {k: f1[k] == f299[k] for k in keys} | {"build_2": {k: f2[k] == f299[k] for k in keys}}, "runs": runs}
    (REC / "summary.json").write_text(json.dumps(out, indent=1) + "\n")
    L = ["| Field | Build 1 | Build 2 | Equal | Brief 299's build |", "|---|---|---|---|---|"]
    for k in keys:
        L.append(f"| {k} | `{f1[k]}` | `{f2[k]}` | {'yes' if f1[k] == f2[k] else 'NO'} | `{f299[k]}` |")
    L += ["", f"Verdict by the pre-registered rule: **{out['verdict']}**" + (f" (differs: {', '.join(differ)})" if differ else ""), ""]
    (REC / "summary.md").write_text("\n".join(L))
    print("\n".join(L))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
