"""Summarise brief 295: per build, stage and board load, the die temperature, VCCINT and the first-failure, all-fail and last-clean clocks.

    python3 results/295_nexys_hot_margin/summarise.py

Reads records/builds.json (collect.py) and every records/board/b295_pt_<build>_<time>.json (copies of results/board_v2/runs/, one board_check load each, in time order),
and writes records/summary.json and records/summary.md. Fmax_tool is 1000 / (T - WNS) of the build's test clock, T the build clock's period.
"""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main() -> int:
    builds = json.loads((HERE / "records/builds.json").read_text())
    rows: list[dict] = []
    for f in sorted((HERE / "records/board").glob("b295_pt_*.json")):
        run = json.loads(f.read_text())
        name = f.name.rsplit("_", 2)[0]
        b = builds[name]
        fmax = 1000.0 / (1000.0 / b["build_clock_mhz"] - b["test_clock"]["wns_ns"])
        sc = run["steps"]["selfcheck"]
        for kind, st in sc["stages"].items():
            if "up" not in st:
                continue
            s, c, se = st["summary"], st["conditions"], st["settle"]
            row = {"file": f.name, "build": name, "row": b["row"], "stage": kind, "heater_banks": se["banks"], "settled": se["settled"],
                   "settle_temp_c": se["temp_c"], "settle_spread_c": se["spread_c"], "drift_c_per_min": se["drift_c_per_min"], "settle_seconds": se["seconds"],
                   "sweep_temp_c": [c["temp_c_min"], c["temp_c_max"]], "vccint_v": [c["vccint_v_min"], c["vccint_v_max"]],
                   "f_clean_mhz": s["f_clean_mhz"], "f_first_mhz": s["f_first_mhz"], "f_all_mhz": s["f_all_mhz"], "up_stop": st["up_stop"],
                   "fmax_tool_mhz": round(fmax, 1), "at_first_fail": st["at_first_fail"], "sanity_ok": st["sanity_ok"],
                   "first_fail_err_bits": next((x["err_bits_union"] for x in st["up"] if x.get("nfail")), None)}
            if kind == "hot":
                row["down_highest_clean_mhz"] = st["summary_down"]["highest_clean_mhz"]
                cs = st.get("summary_cooling", {})
                row["cooling"] = {"from_mhz": st.get("cooling_from_mhz"), "f_clean_mhz": cs.get("f_clean_mhz"), "f_first_mhz": cs.get("f_first_mhz"), "f_all_mhz": cs.get("f_all_mhz"),
                                  "at_first_fail": st.get("at_first_fail_cooling"), "temp_c": [st["conditions_cooling"]["temp_c_min"], st["conditions_cooling"]["temp_c_max"]],
                                  "vccint_v": [st["conditions_cooling"]["vccint_v_min"], st["conditions_cooling"]["vccint_v_max"]]}
            rows.append(row)
    amb = {r["build"]: r["f_first_mhz"] for r in rows if r["stage"] == "amb"}
    for r in rows:
        r["ratio_first"] = round(r["f_first_mhz"] / r["fmax_tool_mhz"], 3) if r["f_first_mhz"] else None
        r["ratio_top_clean"] = round(r["f_clean_mhz"] / r["fmax_tool_mhz"], 3) if not r["f_first_mhz"] else None
        a = amb.get(r["build"])
        r["shift_vs_ambient_pct"] = round((r["f_first_mhz"] / a - 1) * 100, 1) if (a and r["f_first_mhz"]) else None
        r["fall_vs_ambient_pct"] = abs(r["shift_vs_ambient_pct"]) if r["shift_vs_ambient_pct"] else None
    out = {"builds": {n: {"fmax_tool_mhz": round(1000.0 / (1000.0 / b["build_clock_mhz"] - b["test_clock"]["wns_ns"]), 1), "wns_ns": b["test_clock"]["wns_ns"],
                          "build_clock_mhz": b["build_clock_mhz"], "bitstream_sha256": b["bitstream_sha256"]} for n, b in builds.items()},
           "loads": {}}
    for r in rows:
        out["loads"][r["file"][:-5] + "__" + r["stage"]] = r
    (HERE / "records/summary.json").write_text(json.dumps(out, indent=1) + "\n")
    md = ["| Circuit | Load (file time) | Stage | Heater banks | Die temp over the sweep (C) | VCCINT (V) | Last clean (MHz) | First failure (MHz) | All fail (MHz) | Settle (spread C, drift C/min) | First failure / tool Fmax | Shift vs ambient (%) |", "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        md.append(f"| {r['row']} | {r['file'][-18:-5]} | {r['stage']} | {r['heater_banks']} | {r['sweep_temp_c'][0]} to {r['sweep_temp_c'][1]} | {r['vccint_v'][0]} to {r['vccint_v'][1]} | "
                  f"{r['f_clean_mhz']} | {r['f_first_mhz']} | {r['f_all_mhz']} | {r['settle_spread_c']}, {r['drift_c_per_min']} | "
                  f"{r['ratio_first'] if r['ratio_first'] else 'at least ' + str(r['ratio_top_clean'])} | {r['shift_vs_ambient_pct']} |")
    md += ["", "Heater-off cooling control after the hot stage:", "", "| Circuit | Load | Started at (MHz) | Die temp (C) | VCCINT (V) | Last clean | First failure | All fail |", "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        if "cooling" in r:
            c = r["cooling"]
            md.append(f"| {r['row']} | {r['file'][-18:-5]} | {c['from_mhz']} | {c['temp_c'][0]} to {c['temp_c'][1]} | {c['vccint_v'][0]} to {c['vccint_v'][1]} | {c['f_clean_mhz']} | {c['f_first_mhz']} | {c['f_all_mhz']} |")
    (HERE / "records/summary.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
