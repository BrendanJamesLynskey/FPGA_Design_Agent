"""Summarise brief 296: per build, the tool's Fmax and the three sweeps' first-failure, all-fail and clean frequencies.

    python3 results/296_nexys_registered_margin/summarise.py

Reads records/builds.json (collect.py) and results/board_v2/b296_pt_<build>.json (flow/board_check.py), copies the board results to
records/board/, and writes records/summary.json and records/summary.md. The Fmax estimate is 1000 / (T - WNS) of the build's test clock (T the build clock's period).
"""
from __future__ import annotations

import json
import shutil
import statistics
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def main() -> int:
    builds = json.loads((HERE / "records/builds.json").read_text())
    (HERE / "records/board").mkdir(exist_ok=True)
    out: dict = {}
    for n, b in builds.items():
        src = ROOT / "results/board_v2" / f"{n}.json"
        if n.endswith("_a"):                      # the first builds: one run each, kept as records/first_bitstream (amendment 2)
            runs = sorted((HERE / "records/first_bitstream").glob(f"{n}_2*.json"))
            if not runs:
                continue
            board = {"results": [json.loads(r.read_text()) for r in runs]}
        elif src.is_file():
            shutil.copyfile(src, HERE / "records/board" / src.name)
            board = json.loads(src.read_text())
        else:
            continue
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
                          "first_fail_err_bits": fails[0].get("err_bits_union") if fails else None,
                          "first_fail_hung_runs": fails[0].get("hung_runs") if fails else None})
        firsts = [x["f_first_mhz"] for x in loads if x["f_first_mhz"] is not None]
        alls = [x["f_all_mhz"] for x in loads if x["f_all_mhz"] is not None]
        med = lambda v: statistics.median(v) if len(v) == len(loads) and v else None   # noqa: E731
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
    (HERE / "records/summary.json").write_text(json.dumps(out, indent=1) + "\n")
    rows = ["| Circuit | Tool Fmax (MHz) | Load | Last clean (MHz) | First failure (MHz) | All fail (MHz) | Stop | Die temp (C) | VCCINT (V) |", "|---|---|---|---|---|---|---|---|---|"]
    for n, r in out.items():
        for i, l in enumerate(r["loads"], 1):
            rows.append(f"| {r['row']} | {r['fmax_tool_mhz']} | {i} | {l['f_clean_mhz']} | {l['f_first_mhz']} | {l['f_all_mhz']} | {l['up_stop']} | "
                        f"{l['temp_c_min']} to {l['temp_c_max']} | {l['vccint_v_min']} to {l['vccint_v_max']} |")
    (HERE / "records/summary.md").write_text("\n".join(rows) + "\n")
    print("\n".join(rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
