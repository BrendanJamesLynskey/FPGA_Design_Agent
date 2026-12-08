"""Summarise brief 296: per build, the tool's Fmax and the three sweeps' first-failure, all-fail and clean frequencies; per pair, the tool and board ratios.

    python3 results/296_nexys_registered_margin/summarise.py

Reads records/builds.json (collect.py) and results/board_v2/b296_pt_<build>.json (flow/board_check.py), copies the board results to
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
    pairs = {}
    for pid, (bb, rb) in points.PAIRS.items():
        nb, nr = points.name(bb), points.name(rb)
        if nb not in out or nr not in out:
            continue
        b, r = out[nb], out[nr]
        tool = r["fmax_tool_mhz"] / b["fmax_tool_mhz"]
        e = {"base": nb, "registered": nr, "tool_fmax_base_mhz": b["fmax_tool_mhz"], "tool_fmax_registered_mhz": r["fmax_tool_mhz"], "tool_ratio": round(tool, 3),
             "board_f_first_base_mhz": b["f_first_median_mhz"], "board_f_first_registered_mhz": r["f_first_median_mhz"],
             "board_f_all_base_mhz": b["f_all_median_mhz"], "board_f_all_registered_mhz": r["f_all_median_mhz"],
             "board_top_clean_base_mhz": b["f_top_clean_median_mhz"], "board_top_clean_registered_mhz": r["f_top_clean_median_mhz"]}
        fb, fr = b["f_first_median_mhz"], r["f_first_median_mhz"]
        if fb and fr:
            e["board_ratio_first"] = round(fr / fb, 3)
        if b["f_all_median_mhz"] and r["f_all_median_mhz"]:
            e["board_ratio_all"] = round(r["f_all_median_mhz"] / b["f_all_median_mhz"], 3)
        e["tool_class"] = ratio_class(tool)
        if "board_ratio_first" in e:
            e["board_class"] = ratio_class(e["board_ratio_first"])
            e["ranking_seen"] = e["board_class"] == e["tool_class"]
            e["magnitude_within_0_10"] = abs(e["board_ratio_first"] - tool) <= 0.10
        else:
            e["board_class"] = None
            e["ranking_seen"] = None                       # a variant did not fail by 464 MHz: a bound or "not decided" (PREREG.md)
            if fb and not fr and r["f_top_clean_median_mhz"]:
                e["board_ratio_first_lower_bound"] = round(r["f_top_clean_median_mhz"] / fb, 3)
            if fr and not fb and b["f_top_clean_median_mhz"]:
                e["board_ratio_first_upper_bound"] = round(fr / b["f_top_clean_median_mhz"], 3)
        pairs[pid] = e
    (HERE / "records/summary.json").write_text(json.dumps({"builds": out, "pairs": pairs}, indent=1) + "\n")
    rows = ["| Build | Tool Fmax (MHz) | Load | Last clean (MHz) | First failure (MHz) | All fail (MHz) | Stop | Die temp (C) | VCCINT (V) |", "|---|---|---|---|---|---|---|---|---|"]
    for n, r in out.items():
        for i, l in enumerate(r["loads"], 1):
            rows.append(f"| {n} | {r['fmax_tool_mhz']} | {i} | {l['f_clean_mhz']} | {l['f_first_mhz']} | {l['f_all_mhz']} | {l['up_stop']} | "
                        f"{l['temp_c_min']} to {l['temp_c_max']} | {l['vccint_v_min']} to {l['vccint_v_max']} |")
    (HERE / "records/summary.md").write_text("\n".join(rows) + "\n")
    print("\n".join(rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
