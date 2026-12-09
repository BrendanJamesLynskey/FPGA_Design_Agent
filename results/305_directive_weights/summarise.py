#!/usr/bin/env python3
"""Brief 305: apply the pre-registered decision rule (PREREG.md) to the records.

    python3 results/305_directive_weights/summarise.py <work dir>     # copies the records, writes records/summary.json and records/summary.md

Rule (written first), on fir16 and udp_tx_6p5ns, comparing the set `extra_netdelay` with brief 303's bare `ExtraNetDelay_high` record:
 (a) the set gives the SAME placement hash (after route) as the bare directive on both designs: redundant, keep weights;
 (b) the set's placement is distinct and the bare directive beats it by more than 0.1 ns on at least one design without losing by more than 0.1 ns on
     the other: apply the change;
 (c) otherwise keep the weights.
fir64 does not enter the rule: reported as the directive's WNS gain over the baseline against the 0.1 ns margin."""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REC = HERE / "records"
R303 = HERE.parent / "303_closure_directives_live" / "records" / "summary.json"
MARGIN = 0.1
COPY = ("placement_id.json", "timing_summary.rpt", "utilization.rpt", "worst_path.rpt", "done.txt", "run.tcl")


def main() -> int:
    work = Path(sys.argv[1]).resolve()
    rows = json.loads((work / "measure.json").read_text())
    for r in rows:
        src, dst = work / r["fixture"] / f"{r['arm']}_{r['build']}", REC / r["fixture"] / f"{r['arm']}_{r['build']}"
        dst.mkdir(parents=True, exist_ok=True)
        for f in COPY:
            if (src / f).is_file():
                shutil.copy2(src / f, dst / f)
    s303 = json.loads(R303.read_text())["designs"]
    out: dict = {"margin_ns": MARGIN, "designs": {}}
    md: list[str] = []

    def row(arm, fx, period, w, pp, pr, rt, wall, anon, chg, note=""):
        fmax = round(1000 / (period - w), 1) if w is not None else None
        md.append(f"| {arm} | {w} | {fmax} | `{str(pp)[:12]}` | `{str(pr)[:12]}` | `{str(rt)[:12]}` | {wall} | {anon} / {chg} | {note} |")
        return {"arm": arm, "wns_ns": w, "fmax_mhz": fmax, "placement_after_place": pp, "placement_after_route": pr, "routing": rt, "wall_s": wall,
                "scope_anon_peak_mib": anon, "scope_memory_peak_mib": chg, "note": note}

    hdr = ["| arm | WNS (ns) | tool Fmax (MHz) | placement after place | placement after route | routing | wall (s) | peak anon / charged (MiB) | note |", "|---|---|---|---|---|---|---|---|---|"]
    verdicts = {}
    for fx in ("fir16", "udp_tx_6p5ns"):
        per = s303[fx]["clock_ns"]
        a303 = {a["arm"]: a for a in s303[fx]["arms"]}
        base, bare = a303["baseline"], a303["ExtraNetDelay_high"]
        r = next(x for x in rows if x["fixture"] == fx and x["arm"] == "set_extra_netdelay" and x["build"] == 1)
        pid = r["placement_id"]
        ps, pr = pid["place"], pid["route"]
        md += [f"### {fx} ({per} ns)", ""] + hdr
        d = [row("baseline (303)", fx, per, base["wns_ns"], base["placement_after_place"], base["placement_after_route"], base["routing"], base["wall_s"],
                 base["scope_anon_peak_mib"], base["scope_memory_peak_mib"]),
             row("ExtraNetDelay_high (303)", fx, per, bare["wns_ns"], bare["placement_after_place"], bare["placement_after_route"], bare["routing"], bare["wall_s"],
                 bare["scope_anon_peak_mib"], bare["scope_memory_peak_mib"]),
             row("extra_netdelay set (305)", fx, per, r["wns_ns"], ps["placement_sha256"], pr["placement_sha256"], pr["routing_sha256"], r["wall_s"],
                 r["scope_anon_peak_mib"], r["scope_memory_peak_mib"])]
        same = pr["placement_sha256"] == bare["placement_after_route"]
        diff = round(bare["wns_ns"] - r["wns_ns"], 3)       # positive: the bare directive is better than the set
        verdicts[fx] = {"same_placement": same, "bare_minus_set_wns_ns": diff, "set_wns_ns": r["wns_ns"], "bare_wns_ns": bare["wns_ns"]}
        md += ["", f"Same placement hash after route as the bare directive: **{same}**; bare directive minus set WNS: {diff} ns.", ""]
        out["designs"][fx] = {"clock_ns": per, "arms": d, **verdicts[fx]}
    # rule
    if all(v["same_placement"] for v in verdicts.values()):
        branch = "a"
    else:
        distinct = [v for v in verdicts.values() if not v["same_placement"]]
        gain = any(v["bare_minus_set_wns_ns"] > MARGIN for v in distinct)
        lose = any(v["bare_minus_set_wns_ns"] < -MARGIN for v in verdicts.values())
        branch = "b" if gain and not lose else "c"
    out["branch"] = branch
    md += [f"### Decision rule", "", f"Branch **({branch})** fired: " + {"a": "the set and the bare directive give the same placement on both designs; the directive is redundant, weights kept.",
           "b": "the set is distinct and the bare directive beats it by more than 0.1 ns on one design without losing by more than 0.1 ns on the other: apply the change.",
           "c": "neither (a) nor (b): weights kept."}[branch], ""]
    fx = "fir64_8ns"
    rs = {r["arm"]: r for r in rows if r["fixture"] == fx and r["build"] == 1}
    base, dr = rs["baseline"], rs["ExtraNetDelay_high"]
    per = 8.0
    md += [f"### {fx} ({per} ns), not in the rule", ""] + hdr
    d = []
    for nm, r in (("baseline", base), ("ExtraNetDelay_high", dr)):
        p = r["placement_id"]
        d.append(row(nm, fx, per, r["wns_ns"], p["place"]["placement_sha256"], p["route"]["placement_sha256"], p["route"]["routing_sha256"], r["wall_s"],
                     r["scope_anon_peak_mib"], r["scope_memory_peak_mib"]))
    g = round(dr["wns_ns"] - base["wns_ns"], 3)
    out["designs"][fx] = {"clock_ns": per, "arms": d, "directive_gain_ns": g, "gain_holds": g > MARGIN}
    md += ["", f"Directive minus baseline WNS: {g} ns ({'above' if g > MARGIN else 'not above'} the 0.1 ns margin).", ""]
    for r in rows:
        if r["build"] > 1:
            md.append(f"Spare build: {r['fixture']} {r['arm']} #{r['build']}: WNS {r.get('wns_ns')}")
    (REC / "summary.json").write_text(json.dumps(out, indent=1) + "\n")
    (REC / "summary.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
