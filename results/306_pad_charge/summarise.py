"""Summarise brief 306: the model's predictions against the tool's figures, the board's first-failure clocks, and the comparisons stated in PREREG.md.

    python3 results/306_pad_charge/summarise.py

Reads records/builds.json (collect.py), results/board_v2/b306_pt_<build>.json (flow/board_check.py; copied to records/board/), the pre-registered predictions (records/predictions.json,
from the table of 304's records), the amended table (flow/pad_charge.py, in-sample for D, E and F) and brief 304's records/summary.json for the arms B and C (not rebuilt here). Writes records/summary.json and records/summary.md.
"""
from __future__ import annotations

import json
import math
import shutil
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT))
import builds as points  # noqa: E402
from flow import pad_charge  # noqa: E402

RESULT = {"D": "D_a", "E": "E_a", "F": "F_a"}      # a rebuild (suffix _b, PREREG.md) would be listed here by an amendment
SETTING = {"B": (4, "SLOW"), "C": (12, "FAST"), "D": (4, "FAST"), "E": (12, "SLOW"), "F": (12, "FAST")}
PREDICTED_RANK = ["C", "F", "D", "E", "B"]


def cls(r: float) -> str:
    """PREREG.md: not separable within 3 % (2 grid steps)."""
    return "higher" if r >= 1.03 else "lower" if r <= 0.97 else "tie"


def board_of(n: str) -> list[dict]:
    src = ROOT / "results/board_v2" / f"{n}.json"
    keep = HERE / "records/board" / f"{n}.json"
    loads = []
    if not src.is_file():
        src = keep                         # a re-run from the committed copy
    if not src.is_file():
        return loads
    keep.parent.mkdir(parents=True, exist_ok=True)
    if src != keep:
        shutil.copyfile(src, keep)
    for run in json.loads(src.read_text())["results"]:
        sc = run.get("steps", {}).get("selfcheck", {})
        up = sc.get("summary", {}).get("up", {})
        temps = [x["xadc_before"]["temp_c"] for x in sc.get("up", []) + sc.get("down", []) if "xadc_before" in x]
        vint = [x["xadc_before"]["vccint_v"] for x in sc.get("up", []) + sc.get("down", []) if "xadc_before" in x]
        fails = [x for x in sc.get("up", []) if x.get("nfail") or any(not r.get("ok") for r in x.get("runs", []))]
        low = [x for x in sc.get("up", [])[:3] if any(not r.get("ok") for r in x.get("runs", []))]
        ff = fails[0] if fails else None
        loads.append({"pass": run.get("pass"), "f_clean_mhz": up.get("f_clean_mhz"), "f_first_mhz": up.get("f_first_mhz"), "f_all_mhz": up.get("f_all_mhz"),
                      "up_stop": sc.get("up_stop"), "down_highest_clean_mhz": sc.get("summary", {}).get("down", {}).get("highest_clean_mhz"),
                      "void_steps": up.get("void_steps"), "lowest_steps_clean": not low,
                      "temp_c_min": min(temps) if temps else None, "temp_c_max": max(temps) if temps else None,
                      "vccint_v_min": min(vint) if vint else None, "vccint_v_max": max(vint) if vint else None,
                      "first_fail_errcnt_per_run": [r.get("errcnt") for r in ff["runs"]] if ff else None})
    return loads


def main() -> int:
    builds = json.loads((HERE / "records/builds.json").read_text())
    preds = json.loads((HERE / "records/predictions.json").read_text())
    s304 = json.loads((ROOT / "results/304_boundary_real_pin/records/summary.json").read_text())["builds"]
    out: dict = {}
    for arm in "DEF":
        n = points.name(RESULT[arm])
        if n not in builds:
            continue
        b = builds[n]
        drive, slew = SETTING[arm]
        pred = preds[arm]["predicted_h_slew_mhz"]
        pred_drive = preds[arm]["predicted_h_drive_mhz"]
        amended = pad_charge.loop_fmax_mhz(True, "LVCMOS33", drive, slew, bank=b["bank"])
        loads = board_of(n)
        med = statistics.median([x["f_first_mhz"] for x in loads if x["f_first_mhz"] is not None]) if loads and all(x["f_first_mhz"] for x in loads) else None
        tool = b["fmax_loop_mhz"]
        o, i = b["out_side"], b["in_side"]
        r = {"arm": arm, "drive_ma": drive, "slew": slew, "pin": b["pin"], "bank": b["bank"], "target_mhz": b["target_mhz"],
             "predicted_h_slew_mhz": pred, "predicted_h_drive_mhz": pred_drive, "tool_fmax_loop_mhz": tool, "loop_slack_ns": b["loop_slack_ns"],
             "pred_over_tool": round(pred / tool, 3), "within_10_percent": abs(pred - tool) / tool <= 0.10,
             "amended_table_mhz_in_sample": amended, "amended_over_tool": round(amended / tool, 3), "h_drive_over_tool": round(pred_drive / tool, 3), "h_drive_within_10_percent": abs(pred_drive - tool) / tool <= 0.10,
             "out_data_path_ns": o["data_path_ns"], "out_pad_buffer_ns": o["pad_buffer_ns"], "out_route_ns": o["route_ns"], "in_data_path_ns": i["data_path_ns"],
             "in_pad_buffer_ns": i["pad_buffer_ns"], "clock_uncertainty_ns": o["clock_uncertainty_ns"], "clock_path_skew_out_ns": o["clock_path_skew_ns"], "clock_path_skew_in_ns": i["clock_path_skew_ns"],
             "loads": loads, "f_first_median_mhz": med, "board_over_tool": round(med / tool, 3) if med else None,
             "bitstream_sha256": b["bitstream_sha256"], "build_id": b["build_id"], "placement_sha256": b["placement_sha256"], "routing_sha256": b["routing_sha256"],
             "scope_anon_peak_mib": b.get("scope_anon_peak_mib"), "power_w": b["power"]["total_w"], "junction_c": b["power"]["junction_c"]}
        if med:
            tf = 1000.0 / med
            r["share_out"], r["share_in"] = round(o["data_path_ns"] / tf, 3), round(i["data_path_ns"] / tf, 3)
            r["share_sum"] = round(r["share_out"] + r["share_in"], 3)
        out[arm] = r
    # arms B and C: 304's records (same board and die, the day before)
    for arm, bn in (("B", "b304_pt_B_b"), ("C", "b304_pt_C_b")):
        x = s304[bn]
        out[arm] = {"arm": arm, "drive_ma": SETTING[arm][0], "slew": SETTING[arm][1], "pin": "C17", "bank": 15, "from_brief": 304, "tool_fmax_loop_mhz": x["tool_fmax_loop_mhz"],
                    "predicted_h_slew_mhz": preds[arm]["predicted_h_slew_mhz"], "f_first_median_mhz": x["f_first_median_mhz"], "board_over_tool": x["ratio_first_to_loop"]}
    comp: dict = {}
    d = [a for a in "DEF" if a in out]
    comp["model_passes"] = {a: out[a]["within_10_percent"] for a in d}
    comp["model_pass_count"] = sum(out[a]["within_10_percent"] for a in d)
    f = {a: out[a]["f_first_median_mhz"] for a in out if out[a].get("f_first_median_mhz")}
    if len(f) == 5:
        order = sorted(f, key=lambda a: -f[a])
        comp["board_rank"] = order
        comp["predicted_rank"] = PREDICTED_RANK
        pairs = [(PREDICTED_RANK[i], PREDICTED_RANK[j]) for i in range(5) for j in range(i + 1, 5)]
        res = {}
        for x, y in pairs:
            c = cls(f[x] / f[y])
            res[f"{x}>{y}"] = "as predicted" if c == "higher" else "tie" if c == "tie" else "reversed"
        comp["pairs"] = res
        comp["pairs_as_predicted"] = sum(v == "as predicted" for v in res.values())
        comp["pairs_tie"] = sum(v == "tie" for v in res.values())
        comp["pairs_reversed"] = sum(v == "reversed" for v in res.values())
        g = lambda a, b: f[a] / f[b]    # noqa: E731
        gm = lambda *v: math.exp(sum(math.log(x) for x in v) / len(v))   # noqa: E731
        comp["board_slew_effect"] = round(gm(g("D", "B"), g("C", "E")), 3)
        comp["board_drive_effect"] = round(gm(g("E", "B"), g("C", "D")), 3)
        comp["board_more_important"] = "slew" if abs(math.log(comp["board_slew_effect"])) > abs(math.log(comp["board_drive_effect"])) else "drive"
        t = {a: out[a]["tool_fmax_loop_mhz"] for a in out}
        comp["tool_slew_effect"] = round(gm(t["D"] / t["B"], t["C"] / t["E"]), 3)
        comp["tool_drive_effect"] = round(gm(t["E"] / t["B"], t["C"] / t["D"]), 3)
        comp["board_C_over_F"] = round(g("C", "F"), 3)
        comp["board_E_over_D"] = round(g("E", "D"), 3)
    (HERE / "records/summary.json").write_text(json.dumps({"arms": out, "comparisons": comp}, indent=1) + "\n")
    rows = ["| Arm | Drive, slew | Pin (bank) | Build clock (MHz) | Predicted H_slew (MHz) | Tool Fmax_loop (MHz) | Predicted / tool | Load | Last clean (MHz) | First failure (MHz) | Die temp (C) | VCCINT (V) |",
            "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for a in "DEF":
        r = out.get(a)
        if not r:
            continue
        for k, l in enumerate(r["loads"] or [None], 1):
            if l:
                rows.append(f"| {a} | {r['drive_ma']}, {r['slew']} | {r['pin']} ({r['bank']}) | {r['target_mhz']} | {r['predicted_h_slew_mhz']} | {r['tool_fmax_loop_mhz']} | {r['pred_over_tool']} | {k} | {l['f_clean_mhz']} | {l['f_first_mhz']} | {l['temp_c_min']} to {l['temp_c_max']} | {l['vccint_v_min']} to {l['vccint_v_max']} |")
            else:
                rows.append(f"| {a} | {r['drive_ma']}, {r['slew']} | {r['pin']} ({r['bank']}) | {r['target_mhz']} | {r['predicted_h_slew_mhz']} | {r['tool_fmax_loop_mhz']} | {r['pred_over_tool']} | not swept | | | | |")
    (HERE / "records/summary.md").write_text("\n".join(rows) + "\n")
    print("\n".join(rows))
    print(json.dumps(comp, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
