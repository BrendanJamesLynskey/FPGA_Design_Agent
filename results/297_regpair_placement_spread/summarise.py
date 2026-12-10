"""Summarise brief 297: per build, the tool's Fmax and the three sweeps' first-failure, all-fail and clean frequencies; per pair, the tool and board ratios.

    python3 results/297_regpair_placement_spread/summarise.py

Reads records/builds.json (collect.py) and results/board_v2/b297_pt_<build>.json (flow/board_check.py), copies the board results to
records/board/, and writes records/summary.json and records/summary.md. The Fmax estimate is 1000 / (T - WNS) of the build's test clock (T the build clock's period).
"""
from __future__ import annotations

import json
import shutil
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import builds as points  # noqa: E402


def ratio_class(r: float) -> str:
    """PREREG.md: gain if r >= 1.03, loss if r <= 0.97, else none."""
    return "gain" if r >= 1.03 else "loss" if r <= 0.97 else "none"


def main() -> int:
    builds = json.loads((HERE / "records/builds.json").read_text())
    (HERE / "records/board").mkdir(exist_ok=True)
    out: dict = {}
    for n, b in builds.items():
        src = ROOT / "results/board_v2" / f"{n}.json"
        if src.is_file():
            shutil.copyfile(src, HERE / "records/board" / src.name)
            board = json.loads(src.read_text())
        else:
            board = {"results": []}                  # a build that was not swept on the board: its tool figures only
        t = 1000.0 / b["build_clock_mhz"]
        wns = b["test_clock"]["wns_ns"]
        fmax = 1000.0 / (t - wns)
        loads = []
        for run in board["results"]:
            sc = run.get("steps", {}).get("selfcheck", {})
            s = sc.get("summary", {})
            temps = [x["xadc_before"]["temp_c"] for x in sc.get("up", []) + sc.get("down", []) if "xadc_before" in x]
            vint = [x["xadc_before"]["vccint_v"] for x in sc.get("up", []) + sc.get("down", []) if "xadc_before" in x]
            up = s.get("up", {})
            fails = [x for x in sc.get("up", []) if x.get("nfail")]
            loads.append({"pass": run.get("pass"), "f_clean_mhz": up.get("f_clean_mhz"), "f_first_mhz": up.get("f_first_mhz"), "f_all_mhz": up.get("f_all_mhz"),
                          "up_stop": sc.get("up_stop"), "down_highest_clean_mhz": s.get("down", {}).get("highest_clean_mhz"),
                          "void_steps": up.get("void_steps"), "temp_c_min": min(temps) if temps else None, "temp_c_max": max(temps) if temps else None,
                          "vccint_v_min": min(vint) if vint else None, "vccint_v_max": max(vint) if vint else None,
                          "first_fail_groups_wrong": fails[0].get("groups_wrong_union") if fails else None,
                          "first_fail_hung_runs": fails[0].get("hung_runs") if fails else None})
        firsts = [x["f_first_mhz"] for x in loads if x["f_first_mhz"] is not None]
        alls = [x["f_all_mhz"] for x in loads if x["f_all_mhz"] is not None]
        med = lambda v: statistics.median(v) if len(v) == len(loads) and v else None   # noqa: E731  (None when a load had no value or there is no load)
        f_first, f_all = med(firsts), med(alls)
        out[n] = {"row": b["row"], "build_clock_mhz": b["build_clock_mhz"], "wns_ns": wns, "fmax_tool_mhz": round(fmax, 1),
                  "worst_path": b["worst_setup_path"]["source"] + " -> " + b["worst_setup_path"]["destination"],
                  "loads": loads, "f_clean_median_mhz": med([x["f_clean_mhz"] for x in loads if x["f_clean_mhz"] is not None]), "f_first_median_mhz": f_first, "f_all_median_mhz": f_all,
                  "ratio_first": round(f_first / fmax, 3) if f_first else None, "margin_first_pct": round((f_first / fmax - 1) * 100, 1) if f_first else None,
                  "ratio_all": round(f_all / fmax, 3) if f_all else None, "margin_all_pct": round((f_all / fmax - 1) * 100, 1) if f_all else None,
                  "f_top_clean_median_mhz": med([x["f_clean_mhz"] for x in loads if x["f_first_mhz"] is None and x["f_clean_mhz"] is not None]) if not firsts else None,
                  "bitstream_sha256": b["bitstream_sha256"], "build_id": b["build_id"]}
    for r in out.values():
        top = r["f_top_clean_median_mhz"]
        r["ratio_top_clean"] = round(top / r["fmax_tool_mhz"], 3) if top else None
        r["margin_top_clean_pct"] = round((top / r["fmax_tool_mhz"] - 1) * 100, 1) if top else None
    # per-variant ranges and the pre-registered decision (PREREG.md): the build's first failure is the median over its 3 loads
    fp = {n: b["fingerprint"] for n, b in builds.items()}
    def rng(row, key):
        v = [r[key] for r in out.values() if r["row"] == row and r[key] is not None]
        return {"n": len(v), "lowest": min(v), "highest": max(v), "spread_pct": round((max(v) / min(v) - 1) * 100, 1)} if v else None
    ranges = {row: {"board_first_mhz": rng(row, "f_first_median_mhz"), "board_all_mhz": rng(row, "f_all_median_mhz"), "tool_fmax_mhz": rng(row, "fmax_tool_mhz")} for row in ("igmp_base", "igmp_reg")}
    def decide(key):
        b, r = ranges["igmp_base"][key], ranges["igmp_reg"][key]
        if not b or not r:
            return "not decided"
        return "seen beyond placement" if r["lowest"] > b["highest"] else "not separable"
    pairs = {}
    for pid, (bb, rb) in points.PAIRS.items():
        nb, nr = points.name(bb), points.name(rb)
        if nb in out and nr in out:
            b, r = out[nb], out[nr]
            pairs[pid] = {"base": nb, "registered": nr, "margin_ns": points.margin(bb), "tool_ratio": round(r["fmax_tool_mhz"] / b["fmax_tool_mhz"], 3),
                          "board_ratio_first": round(r["f_first_median_mhz"] / b["f_first_median_mhz"], 3) if r["f_first_median_mhz"] and b["f_first_median_mhz"] else None}
    med = lambda row, key: statistics.median([r[key] for r in out.values() if r["row"] == row and r[key] is not None]) if any(r["row"] == row and r[key] is not None for r in out.values()) else None   # noqa: E731
    mb, mr = med("igmp_base", "f_first_median_mhz"), med("igmp_reg", "f_first_median_mhz")
    distinct = {row: len({fp[n]["placement_sha256"] for n in fp if out.get(n, {}).get("row") == row}) for row in ("igmp_base", "igmp_reg")}
    decision = {"board_first_failure": decide("board_first_mhz"), "tool_fmax": decide("tool_fmax_mhz"), "median_of_medians_ratio": round(mr / mb, 3) if mb and mr else None,
                "distinct_placements": distinct}
    (HERE / "records/summary.json").write_text(json.dumps({"builds": out, "ranges": ranges, "pairs": pairs, "decision": decision}, indent=1) + "\n")
    rows = ["| Build | Margin (ns) | Tool Fmax (MHz) | Load | Last clean (MHz) | First failure (MHz) | All fail (MHz) | Stop | Die temp (C) | VCCINT (V) |", "|---|---|---|---|---|---|---|---|---|---|"]
    for n, r in out.items():
        for i, l in enumerate(r["loads"], 1):
            rows.append(f"| {n} | {builds[n]['timing_margin_ns']:g} | {r['fmax_tool_mhz']} | {i} | {l['f_clean_mhz']} | {l['f_first_mhz']} | {l['f_all_mhz']} | {l['up_stop']} | "
                        f"{l['temp_c_min']} to {l['temp_c_max']} | {l['vccint_v_min']} to {l['vccint_v_max']} |")
    (HERE / "records/summary.md").write_text("\n".join(rows) + "\n")
    print("\n".join(rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
