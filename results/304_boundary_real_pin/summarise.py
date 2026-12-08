"""Summarise brief 304: per build, the tool's loop figure and the board's first-failure clocks; the comparisons stated in PREREG.md.

    python3 results/304_boundary_real_pin/summarise.py

Reads records/builds.json (collect.py) and results/board_v2/b304_pt_<build>.json (flow/board_check.py), copies the board results to records/board/,
and writes records/summary.json and records/summary.md. The second builds (A_b, B_b, C_b; PREREG.md, amendment 1) are the results; the first builds are tool figures only.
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

RESULT = {"A": "A_b", "B": "B_b", "C": "C_b"}


def cls(r: float) -> str:
    """PREREG.md: gain if r >= 1.03, loss if r <= 0.97, else none (not separable)."""
    return "gain" if r >= 1.03 else "loss" if r <= 0.97 else "none"


def main() -> int:
    builds = json.loads((HERE / "records/builds.json").read_text())
    (HERE / "records/board").mkdir(exist_ok=True)
    out: dict = {}
    for n, b in builds.items():
        src = ROOT / "results/board_v2" / f"{n}.json"
        loads = []
        if src.is_file():
            shutil.copyfile(src, HERE / "records/board" / src.name)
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
        med = lambda v: statistics.median(v) if v and len(v) == len(loads) else None   # noqa: E731
        f_first = med([x["f_first_mhz"] for x in loads if x["f_first_mhz"] is not None])
        f_all = med([x["f_all_mhz"] for x in loads if x["f_all_mhz"] is not None])
        fl = b["fmax_loop_mhz"]
        o, i = b["out_side"], b["in_side"]
        r = {"arm": b["arm"], "target_mhz": b["target_mhz"], "tool_fmax_loop_mhz": fl, "tool_fmax_design_mhz": b["fmax_design_mhz"], "loop_slack_ns": b["loop_slack_ns"],
             "loads": loads, "f_first_median_mhz": f_first, "f_all_median_mhz": f_all, "ratio_first_to_loop": round(f_first / fl, 3) if f_first and fl else None,
             "d_out_ns": o["data_path_ns"], "d_in_ns": i["data_path_ns"], "d_out_fabric_ns": o["fabric_ns"], "d_in_fabric_ns": i["fabric_ns"], "pad_buffers_ns": b["pad_buffers_ns"],
             "bitstream_sha256": b["bitstream_sha256"], "build_id": b["build_id"], "placement_sha256": b["placement_sha256"], "routing_sha256": b["routing_sha256"]}
        f_char = 1000.0 / (max(o["fabric_ns"], i["fabric_ns"]) / 0.75)
        r["f_char_mhz"] = round(f_char, 1)
        if f_first:
            tf = 1000.0 / f_first
            r["f_first_over_f_char"] = round(f_first / f_char, 3)
            r["share_out"] = round(o["data_path_ns"] / tf, 3)
            r["share_in"] = round(i["data_path_ns"] / tf, 3)
            r["share_sum"] = round(r["share_out"] + r["share_in"], 3)
        out[n] = r
    pairs = {}
    for pid, (x, y) in {"B_over_A": ("A", "B"), "C_over_B": ("B", "C")}.items():
        a, b = out.get(points.name(RESULT[x])), out.get(points.name(RESULT[y]))
        if not a or not b:
            continue
        tool = b["tool_fmax_loop_mhz"] / a["tool_fmax_loop_mhz"]
        e = {"base": points.name(RESULT[x]), "other": points.name(RESULT[y]), "tool_ratio": round(tool, 3), "tool_class": cls(tool)}
        if a["f_first_median_mhz"] and b["f_first_median_mhz"]:
            e["board_ratio_first"] = round(b["f_first_median_mhz"] / a["f_first_median_mhz"], 3)
            e["board_class"] = cls(e["board_ratio_first"])
            e["ranking_seen"] = e["board_class"] == e["tool_class"]
            e["magnitude_within_0_15"] = abs(e["board_ratio_first"] - tool) <= 0.15
        pairs[pid] = e
    (HERE / "records/summary.json").write_text(json.dumps({"builds": out, "pairs": pairs}, indent=1) + "\n")
    rows = ["| Build | Target (MHz) | Tool Fmax_loop (MHz) | Load | Last clean (MHz) | First failure (MHz) | All fail (MHz) | Die temp (C) | VCCINT (V) |", "|---|---|---|---|---|---|---|---|---|"]
    for n, r in out.items():
        for k, l in enumerate(r["loads"], 1):
            rows.append(f"| {n} | {r['target_mhz']} | {r['tool_fmax_loop_mhz']} | {k} | {l['f_clean_mhz']} | {l['f_first_mhz']} | {l['f_all_mhz']} | {l['temp_c_min']} to {l['temp_c_max']} | {l['vccint_v_min']} to {l['vccint_v_max']} |")
        if not r["loads"]:
            rows.append(f"| {n} | {r['target_mhz']} | {r['tool_fmax_loop_mhz']} | not swept | | | | | |")
    (HERE / "records/summary.md").write_text("\n".join(rows) + "\n")
    print("\n".join(rows))
    print(json.dumps(pairs, indent=1))
    for n, r in out.items():
        print(n, {k: r.get(k) for k in ("f_first_median_mhz", "ratio_first_to_loop", "f_char_mhz", "f_first_over_f_char", "share_out", "share_in", "share_sum")})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
