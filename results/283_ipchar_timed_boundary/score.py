#!/usr/bin/env python3
"""Brief 283: score the re-measured characterisation (boundary timed) against the old one (before/) and the same-flow control (boundary off).

    python3 results/283_ipchar_timed_boundary/score.py [--ctl build/ipchar_ctl]

Reads  results/283_ipchar_timed_boundary/before/<block>__<part>.json   (the files as they were before the re-run)
       ip_lib/<block>/char/<part>.json                                  (the re-run, boundary timed)
       <ctl>/...                                                        (the control re-run reports, boundary off; optional)
Writes results/283_ipchar_timed_boundary/records/rows.json, records/summary.json, records/ranking.json and records/worst_setup/<block>__<part>__<variant>_<point>.rpt.
No Vivado needed. The summary numbers are what the README quotes.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from flow import ipchar, ipvariants as iv  # noqa: E402

DROP = 3.0          # percent, pre-registered threshold


def key(r):
    return (r["variant"], json.dumps(r["params"], sort_keys=True))


def fsetup(r, clock):
    if r.get("fmax_setup_mhz") is not None:
        return r["fmax_setup_mhz"]
    return round(1000.0 / (clock - r["wns_ns"]), 1) if r.get("wns_ns") is not None else None


def pct(a, b):
    return None if a is None or b is None or not a else round(100.0 * (b - a) / a, 1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ctl", default=str(ROOT / "build" / "ipchar_ctl"))
    a = ap.parse_args()
    ctl_dir = Path(a.ctl)
    rows, missing = [], []
    for fb in sorted((HERE / "before").glob("*.json")):
        block, part = fb.stem.split("__")
        old = json.loads(fb.read_text())
        new_f = iv.char_file(block, part)
        new = json.loads(new_f.read_text())
        newrows = {key(r): r for r in new["results"]}
        clock = old["clock_ns"]
        ipchar.BUILD = ctl_dir
        ctl = {}
        for j in ipchar.jobs(block, part, set(), clock):
            if (j["wd"] / "done.txt").exists():
                ctl[(j["variant"], json.dumps(j["params"], sort_keys=True))] = (ipchar.parse(j["wd"], clock, part), j["wd"])
        ipchar.BUILD = ROOT / "build" / "ipchar"
        for o in old["results"]:
            k = key(o)
            n = newrows.get(k)
            if n is None or "before_boundary" not in n or n.get("status") != "ok":
                missing.append({"block": block, "part": part, "variant": o["variant"], "params": o["params"],
                                "why": "no re-measured row" if n is None else n.get("status") if n.get("status") != "ok" else "not re-measured"})
                continue
            c = ctl.get(k, (None, None))[0]
            row = {"block": block, "part": part, "variant": o["variant"], "params": o["params"], "clock_ns": clock,
                   "old_wns": o.get("wns_ns"), "new_wns": n.get("wns_ns"), "ctl_wns": c and c.get("wns_ns"),
                   "old_fmax": o.get("fmax_mhz"), "new_fmax": n.get("fmax_mhz"), "ctl_fmax": c and c.get("fmax_mhz"),
                   "old_fmax_setup": fsetup(o, clock), "new_fmax_setup": fsetup(n, clock), "ctl_fmax_setup": c and fsetup(c, clock),
                   "new_bound": n.get("fmax_bound"), "worst_path_port": n.get("worst_path_port"),
                   "old_lut": o.get("lut"), "new_lut": n.get("lut"), "ctl_lut": c and c.get("lut"),
                   "old_ff": o.get("ff"), "new_ff": n.get("ff"), "ctl_ff": c and c.get("ff"),
                   "new_whs": n.get("whs_ns"), "new_wpws": n.get("wpws_ns")}
            row["new_vs_old_pct"] = pct(row["old_fmax"], row["new_fmax"])
            row["setup_new_vs_old_pct"] = pct(row["old_fmax_setup"], row["new_fmax_setup"])
            row["ctl_vs_old_pct"] = pct(row["old_fmax_setup"], row["ctl_fmax_setup"]) if c else None
            row["new_vs_ctl_pct"] = pct(row["ctl_fmax_setup"], row["new_fmax_setup"]) if c else None
            rows.append(row)
            if True:                  # the main run's worst setup report (boundary timed), kept as evidence
                pid = ipchar.point_id(o["params"])
                src = ROOT / "build" / "ipchar" / block / (part if part != iv.DEFAULT_PART else "") / f"{o['variant']}_{pid}" / "timing_worst_setup.rpt"
                dst = HERE / "records" / "worst_setup"
                dst.mkdir(parents=True, exist_ok=True)
                if src.exists():
                    (dst / f"{block}__{part}__{o['variant']}_{pid}.rpt").write_text(src.read_text())
    (HERE / "records").mkdir(exist_ok=True)
    (HERE / "records" / "rows.json").write_text(json.dumps(rows, indent=1) + "\n")

    def drops(r):
        return r["new_vs_old_pct"] is not None and r["new_vs_old_pct"] < -DROP
    sd = [r for r in rows if r["setup_new_vs_old_pct"] is not None and r["setup_new_vs_old_pct"] < -DROP]
    d = [r for r in rows if drops(r)]
    withc = [r for r in rows if r["ctl_fmax_setup"] is not None]
    spread = [abs(r["ctl_vs_old_pct"]) for r in withc if r["ctl_vs_old_pct"] is not None]
    wns_d = [round(r["new_wns"] - r["old_wns"], 3) for r in rows if r["new_wns"] is not None and r["old_wns"] is not None]
    per_block = {}
    for r in rows:
        b = f"{r['block']} ({r['part']})"
        w = per_block.setdefault(b, {"rows": 0, "worst_fmax_change_pct": 0.0, "worst_setup_change_pct": 0.0, "worst_wns_change_ns": 0.0, "rows_at_port": 0})
        w["rows"] += 1
        w["worst_fmax_change_pct"] = min(w["worst_fmax_change_pct"], r["new_vs_old_pct"] or 0)
        w["worst_setup_change_pct"] = min(w["worst_setup_change_pct"], r["setup_new_vs_old_pct"] or 0)
        if r["new_wns"] is not None and r["old_wns"] is not None:
            w["worst_wns_change_ns"] = min(w["worst_wns_change_ns"], round(r["new_wns"] - r["old_wns"], 3))
        w["rows_at_port"] += r["worst_path_port"] not in (None, "none")
    summary = {
        "drop_threshold_pct": DROP,
        "rows_old": sum(len(json.loads(f.read_text())["results"]) for f in (HERE / "before").glob("*.json")),
        "rows_scored": len(rows), "rows_missing": missing,
        "rows_fmax_drop_gt_3pct": len(d), "rows_setup_fmax_drop_gt_3pct": len(sd),
        "drops_with_worst_path_at_port": sum(r["worst_path_port"] not in (None, "none") for r in d),
        "drops_worst_path_reg_to_reg": sum(r["worst_path_port"] == "none" for r in d),
        "rows_worst_path_at_port": sum(r["worst_path_port"] not in (None, "none") for r in rows),
        "rows_worse_wns": sum(1 for x in wns_d if x < 0), "rows_better_wns": sum(1 for x in wns_d if x > 0), "rows_same_wns": sum(1 for x in wns_d if x == 0),
        "rows_lut_or_ff_changed": sum(1 for r in rows if (r["old_lut"], r["old_ff"]) != (r["new_lut"], r["new_ff"])),
        "rows_with_control": len(withc),
        "control_vs_old_abs_pct": {"min": min(spread), "median": round(statistics.median(spread), 1), "max": max(spread)} if spread else None,
        "control_rows_beyond_3pct_of_old": sum(1 for x in spread if x > DROP),
        "drops_beyond_control": sum(1 for r in d if r["new_vs_ctl_pct"] is not None and r["new_vs_ctl_pct"] < -DROP),
        "rows_missed_clock_old": sum(1 for r in rows if r["old_wns"] is not None and r["old_wns"] < 0),
        "rows_missed_clock_new": sum(1 for r in rows if r["new_wns"] is not None and r["new_wns"] < 0),
        "rows_fmax_bound_clock_buffer_old_new": [sum(1 for r in rows if r["old_fmax"] is not None and r["old_fmax_setup"] is not None and r["old_fmax"] < r["old_fmax_setup"]),
                                                 sum(1 for r in rows if r["new_bound"] and "setup" not in r["new_bound"])],
        "worst_row_fmax_change_pct": min((r["new_vs_old_pct"] for r in rows if r["new_vs_old_pct"] is not None), default=None),
        "median_row_fmax_change_pct": round(statistics.median([r["new_vs_old_pct"] for r in rows if r["new_vs_old_pct"] is not None]), 1),
        "rows_fmax_drop_gt_3pct_a7": sum(1 for r in d if r["part"].startswith("xc7a")),
        "rows_a7": sum(1 for r in rows if r["part"].startswith("xc7a")),
        "rows_fmax_drop_gt_3pct_k26": sum(1 for r in d if r["part"].startswith("xck26")),
        "rows_k26": sum(1 for r in rows if r["part"].startswith("xck26")),
        "rows_fmax_drop_gt_3pct_z7": sum(1 for r in d if r["part"].startswith("xc7z")),
        "rows_z7": sum(1 for r in rows if r["part"].startswith("xc7z")),
        "worst_path_kinds": {k: sum(1 for r in rows if r["worst_path_port"] == k) for k in ("none", "input", "output", "input and output")},
        "per_block": per_block,
    }
    (HERE / "records" / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")

    # ranking: for each part and block with two or more variants, each characterised point, the lookup's order by Fmax and the "meets the clock" flag, before and after
    import importlib
    ranking = []
    orig = iv.char_file
    try:
        for fb in sorted((HERE / "before").glob("*.json")):
            block, part = fb.stem.split("__")
            y = iv.yaml.safe_load((iv.IP / block / "ip.yaml").read_text()) if hasattr(iv, "yaml") else None
            if not y or len(y.get("variants") or {}) < 2:
                continue
            clock = json.loads(fb.read_text())["clock_ns"]
            for pt in y["characterisation"]["points"]:
                params = iv.point(block, pt, None)
                res = {}
                for tag, fn in (("before", lambda b, p=None, _fb=fb: _fb), ("after", orig)):
                    iv.char_file = fn
                    out = {}
                    for obj in ("fmax", "throughput"):
                        rs = iv.choose(block, {k: v for k, v in params.items() if k != y.get("variant_param")}, part=part, clock_ns=clock, objective=obj)
                        out[obj] = [r["variant"] for r in rs if r["fits"]]
                        out[obj + "_all"] = [r["variant"] for r in rs]
                    res[tag] = out
                ranking.append({"block": block, "part": part, "point": params, "clock_ns": clock, "before": res["before"], "after": res["after"],
                                "order_changed": res["before"]["fmax_all"] != res["after"]["fmax_all"] or res["before"]["throughput_all"] != res["after"]["throughput_all"],
                                "fits_changed": res["before"]["fmax"] != res["after"]["fmax"]})
    finally:
        iv.char_file = orig
    (HERE / "records" / "ranking.json").write_text(json.dumps(ranking, indent=1) + "\n")
    print(json.dumps({k: v for k, v in summary.items() if k not in ("per_block",)}, indent=1))
    print("ranking points:", len(ranking), "order changed:", sum(r["order_changed"] for r in ranking), "fits changed:", sum(r["fits_changed"] for r in ranking))


if __name__ == "__main__":
    main()
