"""Brief 303: apply the pre-registered rules (PREREG.md) to the records.

    python3 results/303_closure_directives_live/summarise.py <work dir>    # copies the records, writes records/summary.json and records/summary.md

Rules (written first): a directive HELPS on a design if its routed WNS beats the baseline's by more than 0.1 ns and its placement is distinct (not the same
routed placement and routing hash as the baseline); HURTS if worse by more than 0.1 ns; otherwise TIES. Duplicates: a directive arm whose routed placement
hash and routing hash equal another arm's on the same design. Repeat: identical placement hash after place, after route, routing hash and WNS. Tool Fmax =
1000 / (period - WNS)."""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from flow import placement_id as PID      # noqa: E402

REC = HERE / "records"
MARGIN = 0.1
COPY = ("placement_id.json", "timing_summary.rpt", "utilization.rpt", "worst_path.rpt", "done.txt", "run.tcl")
ARMS = ["baseline", "Explore", "AltSpreadLogic_high", "ExtraNetDelay_high"]


def main() -> int:
    work = Path(sys.argv[1]).resolve()
    rows = json.loads((work / "measure.json").read_text())
    for r in rows:
        src = work / r["fixture"] / f"{r['arm']}_{r['build']}"
        dst = REC / r["fixture"] / f"{r['arm']}_{r['build']}"
        dst.mkdir(parents=True, exist_ok=True)
        for f in COPY:
            if (src / f).is_file():
                shutil.copy2(src / f, dst / f)
    out: dict = {"margin_ns": MARGIN, "designs": {}, "cells": [], "repeat": {}}
    md: list[str] = []
    for fx in dict.fromkeys(r["fixture"] for r in rows):
        rs = {(r["arm"], r["build"]): r for r in rows if r["fixture"] == fx}
        base = rs[("baseline", 1)]
        period = base["clock_ns"]
        md += [f"### {fx} ({period} ns)", "", "| arm | WNS (ns) | tool Fmax (MHz) | placement after place | placement after route | routing | verdict vs baseline | duplicate of | wall (s) | wall / baseline | peak anon (MiB) | peak incl. cache (MiB) |",
               "|---|---|---|---|---|---|---|---|---|---|---|---|"]
        seen: dict[str, str] = {}
        d_rows = []
        for arm in ARMS:
            r = rs[(arm, 1)]
            pid = r.get("placement_id") or {}
            ident = PID.identity(pid)
            w = r.get("wns_ns")
            fmax = round(1000 / (period - w), 1) if w is not None else None
            dup = seen.get(ident) if ident else None
            if ident and ident not in seen:
                seen[ident] = arm
            if arm == "baseline":
                verdict = "baseline"
            elif dup:
                verdict = "tie (duplicate)"
            else:
                diff = round(w - base["wns_ns"], 3)
                verdict = "helps" if diff > MARGIN else "hurts" if diff < -MARGIN else "ties"
                out["cells"].append({"design": fx, "directive": arm, "wns_diff_ns": diff, "verdict": verdict})
            if dup and arm != "baseline":
                out["cells"].append({"design": fx, "directive": arm, "wns_diff_ns": round(w - base["wns_ns"], 3), "verdict": "ties", "duplicate_of": dup})
            ps, pr = (pid.get("place") or {}), (pid.get("route") or {})
            md.append(f"| {arm} | {w} | {fmax} | `{str(ps.get('placement_sha256'))[:12]}` | `{str(pr.get('placement_sha256'))[:12]}` | `{str(pr.get('routing_sha256'))[:12]}` | {verdict} | {dup or ''} | {r.get('wall_s')} | {round(r['wall_s'] / base['wall_s'], 2)} | {r.get('scope_anon_peak_mib')} | {r.get('scope_memory_peak_mib')} |")
            d_rows.append({"arm": arm, "status": r["status"], "wns_ns": w, "tns_ns": r.get("tns_ns"), "fmax_mhz": fmax, "placement_after_place": ps.get("placement_sha256"),
                           "placement_after_route": pr.get("placement_sha256"), "routing": pr.get("routing_sha256"), "verdict": verdict, "duplicate_of": dup,
                           "wall_s": r.get("wall_s"), "wall_ratio": round(r["wall_s"] / base["wall_s"], 2), "scope_anon_peak_mib": r.get("scope_anon_peak_mib"), "scope_memory_peak_mib": r.get("scope_memory_peak_mib"),
                           "lut": r.get("lut"), "ff": r.get("ff"), "cells": pr.get("cells"), "nets": pr.get("nets")})
        best = max((x for x in d_rows if x["wns_ns"] is not None), key=lambda x: x["wns_ns"])
        out["designs"][fx] = {"clock_ns": period, "arms": d_rows, "best_arm": best["arm"], "best_wns_ns": best["wns_ns"]}
        md += ["", f"Best WNS: {best['wns_ns']} ns, arm `{best['arm']}`.", ""]
        for arm in ARMS[1:]:
            if (arm, 2) in rs:
                a, b = rs[(arm, 1)], rs[(arm, 2)]
                pa, pb = (a.get("placement_id") or {}), (b.get("placement_id") or {})
                f = lambda p: (p["place"]["placement_sha256"], p["route"]["placement_sha256"], p["route"]["routing_sha256"], p["route"]["wns_ns"])
                differ = [n for n, x, y in zip(("placement_after_place", "placement_after_route", "routing", "wns_ns"), f(pa), f(pb)) if x != y]
                out["repeat"][f"{fx}/{arm}"] = {"verdict": "repeatable" if not differ else "not repeatable", "fields_that_differ": differ,
                                              "wns_ns": [a.get("wns_ns"), b.get("wns_ns")], "wall_s": [a.get("wall_s"), b.get("wall_s")]}
    cells = {}
    for c in out["cells"]:
        cells[(c["design"], c["directive"])] = c
    out["cells"] = list(cells.values())
    cnt = {k: sum(1 for c in out["cells"] if c["verdict"] == k) for k in ("helps", "hurts", "ties")}
    out["counts"] = cnt
    out["duplicates"] = sum(1 for c in out["cells"] if c.get("duplicate_of"))
    md += ["### Cells (design x directive)", "", f"helps {cnt['helps']}, hurts {cnt['hurts']}, ties {cnt['ties']}; duplicate placements: {out['duplicates']}", ""]
    md += ["| design | directive | WNS minus baseline WNS (ns) | verdict | duplicate of |", "|---|---|---|---|---|"]
    md += [f"| {c['design']} | {c['directive']} | {c['wns_diff_ns']} | {c['verdict']} | {c.get('duplicate_of', '')} |" for c in out["cells"]]
    md += ["", "### Repeat", "", "| build pair | verdict | WNS (ns) | wall (s) | fields that differ |", "|---|---|---|---|---|"]
    md += [f"| {k} | {v['verdict']} | {v['wns_ns'][0]} / {v['wns_ns'][1]} | {v['wall_s'][0]} / {v['wall_s'][1]} | {', '.join(v['fields_that_differ'])} |" for k, v in out["repeat"].items()]
    (REC / "summary.json").write_text(json.dumps(out, indent=1) + "\n")
    (REC / "summary.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
