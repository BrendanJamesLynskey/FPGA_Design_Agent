#!/usr/bin/env python3
"""Brief 284, part 4: how many of the placement settings in the recorded studies were distinct, from the records alone (no Vivado).

    python3 results/284_placement_fingerprint/retro_count.py        # writes retro_count.json next to this file

No study before this brief recorded a placement fingerprint, so identity cannot be proved from these records. What the records allow:

* **Different** reports (a different WNS, TNS, endpoint counts or a different path list, to the picosecond) from one netlist and one deterministic tool
  show a different placement or routing (216 and 178d measured that an identical rerun gives the identical result). Where only the placer directive
  changed, a different result is a different placement.
* **Identical** reports are a hint, not proof: two placements that differ in a cell off the reported paths give identical summaries.

Reads results/248_pblock (runs.json, raw/*/timing_summary.rpt, fastpath_top50.rpt.gz), results/178_tournament (runs/*/impl_*.json, seeds/records) and
results/216_closure_recipes/live (the cache of Vivado outcomes per design). Old results are not edited.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).with_name("retro_count.json")
_VOLATILE = re.compile(r"^\| (Date|Host|Command|Design State)\s*:")


def norm_hash(text: str, start_at: str | None = None) -> str:
    """Hash of a report with the lines that change from run to run (date, host, the command's file name) removed."""
    if start_at and start_at in text:
        text = text[text.index(start_at):]
    lines = [ln for ln in text.splitlines() if not _VOLATILE.match(ln)]
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()[:12]


def groups(keyed: dict[str, str]) -> dict:
    """Group setting names by their evidence key."""
    g = defaultdict(list)
    for name, k in keyed.items():
        g[k].append(name)
    return {"settings": len(keyed), "distinct": len(g), "identical_groups": [sorted(v) for v in g.values() if len(v) > 1]}


def study_248() -> dict:
    runs = json.loads((ROOT / "results/248_pblock/runs.json").read_text())
    out = {}
    by = defaultdict(list)
    for r in runs:
        if r.get("status") == "ok":
            by[(r["design"], r["arm"])].append(r)
    for (design, arm), rs in sorted(by.items()):
        tup, summ, top50 = {}, {}, {}
        for r in rs:
            d = ROOT / "results/248_pblock/raw" / design / f"{r['arm']}_{r['seed']}"
            tup[r["seed"]] = json.dumps([r["wns_ns"], r["whs_ns"], r["lut"], r["ff"], r["fastpath_delay_ns"], r["fastpath_top50_mean_ns"]])
            if (d / "timing_summary.rpt").exists():
                summ[r["seed"]] = norm_hash((d / "timing_summary.rpt").read_text())
            if (d / "fastpath_top50.rpt.gz").exists():
                top50[r["seed"]] = norm_hash(gzip.open(d / "fastpath_top50.rpt.gz", "rt").read(), "Timing Report")
        out[f"{design}/{arm}"] = {"by_summary_numbers": groups(tup), "by_timing_summary_report": groups(summ), "by_fastpath_top50_report": groups(top50)}
    return out


def rule_248_on_distinct(identical: dict) -> dict:
    """The pre-registered rule of results/248_pblock/PREREG.md (arm B helps a design when the median fast-path delay is at least 5 % below arm A's and
    range_B <= range_A; a pblock helps overall when arm B helps on two of three designs) recomputed with each group of identical settings counted once
    (the first setting in the group is kept, the others dropped), per arm. Not a new experiment: the same 45 runs with the duplicates removed."""
    import statistics
    runs = json.loads((ROOT / "results/248_pblock/runs.json").read_text())
    out, helps = {}, 0
    for design in sorted({r["design"] for r in runs}):
        e = {}
        for arm in "ABC":
            drop = {x for grp in identical[f"{design}/{arm}"]["by_fastpath_top50_report"]["identical_groups"] for x in grp[1:]}
            v = [r["fastpath_delay_ns"] for r in runs if r["design"] == design and r["arm"] == arm and r.get("status") == "ok" and r["seed"] not in drop]
            e[arm] = {"settings_kept": len(v), "median_delay_ns": round(statistics.median(v), 4), "range_delay_ns": round(max(v) - min(v), 4)}
        gain = (e["A"]["median_delay_ns"] - e["B"]["median_delay_ns"]) / e["A"]["median_delay_ns"]
        e["B_gain_vs_A_pct"] = round(100 * gain, 2)
        e["B_spread_not_wider"] = e["B"]["range_delay_ns"] <= e["A"]["range_delay_ns"]
        e["B_helps"] = bool(gain >= 0.05 and e["B_spread_not_wider"])
        helps += e["B_helps"]
        out[design] = e
    return {"designs": out, "arm_B_helps_on": helps, "pblock_helps_overall": helps >= 2}


def study_178() -> dict:
    out = {}
    for dd in sorted((ROOT / "results/178_tournament/runs").glob("*")):
        try:
            top = json.loads((dd / "impl_top2.json").read_text())
        except OSError:
            continue
        per_syn = defaultdict(dict)
        for c in top["candidates"]:
            if c.get("status") == "ok":
                syn, _, imp = c["id"].partition("/")
                per_syn[syn][imp] = json.dumps([c["wns_ns"], c["tns_ns"], c["whs_ns"], c["lut"], c["ff"], c["levels"]])
        allk = {f"{s}/{i}": k for s, v in per_syn.items() for i, k in v.items()}
        out[dd.name] = {"per_synthesis": {s: groups(v) for s, v in per_syn.items()}, "all_candidates": groups(allk)}
    return out


def study_178d() -> dict:
    out = {}
    for dd in sorted((ROOT / "results/178_tournament/seeds/records").glob("*")):
        for sd in sorted(p for p in dd.glob("*") if p.is_dir()):
            keyed = {}
            for f in sorted(sd.glob("*.json")):
                r = json.loads(f.read_text())
                if r.get("status") == "ok":
                    keyed[f.stem] = json.dumps([r["wns_ns"], r["tns_ns"], r["whs_ns"], r["lut"], r["ff"]])
            if keyed:
                out[f"{dd.name}/{sd.name}"] = groups(keyed)
    return out


def study_216() -> dict:
    out = {}
    for f in sorted((ROOT / "results/216_closure_recipes/live").glob("*/cache.json")):
        c = json.loads(f.read_text())
        keyed = {}
        for plan, r in c.items():
            if r.get("status") == "ok" and r.get("wns_ns") is not None:
                keyed[plan] = json.dumps([r["wns_ns"], r.get("tns_ns"), r.get("whs_ns"), r["lut"], r["ff"], r.get("levels")])
        out[f.parent.name] = groups(keyed)
    return out


def main() -> None:
    s248 = study_248()
    res = {"method": __doc__.split("\n\n")[0], "248_pblock": s248, "248_rule_on_distinct_settings": rule_248_on_distinct(s248), "178_tournament": study_178(), "178d_seeds": study_178d(), "216_live_cache": study_216()}
    OUT.write_text(json.dumps(res, indent=1) + "\n")
    for name in ("248_pblock", "178d_seeds", "216_live_cache"):
        print("==", name)
        for k, v in res[name].items():
            if "settings" in v:
                print(f"  {k}: {v['distinct']} distinct of {v['settings']}")
            else:
                print(f"  {k}: " + "; ".join(f"{a}: {b['distinct']}/{b['settings']}" for a, b in v.items()))
    print("== 178_tournament (per synthesis)")
    for k, v in res["178_tournament"].items():
        print(f"  {k}: " + "; ".join(f"{s}: {g['distinct']}/{g['settings']}" for s, g in v["per_synthesis"].items()))
    print("== 248 rule on distinct settings:", res["248_rule_on_distinct_settings"]["arm_B_helps_on"], "of 3 designs")


if __name__ == "__main__":
    main()
