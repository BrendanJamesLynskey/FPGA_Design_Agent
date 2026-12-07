"""Brief 286 score: pair every registered-boundary row with the existing variant's row at the same point, from the committed
char files, and write records/rows.json, records/summary.json and records/table.md. Run from the repo root:
python results/286_registered_boundary/score.py"""
from __future__ import annotations

import glob
import json
import statistics
from pathlib import Path

OUT = Path("results/286_registered_boundary/records")
PAIRS = {"word_reg": "word", "byte_reg": "byte", "reg_in": "base", "reg_cfg": "base", "dsp_bram_reg": "dsp_bram",
         "dist_ram_reg": "dist_ram", "serial_reg": "serial", "bram_reg": "bram", "lut_reg": "lut", "lutram_reg": "lutram"}
PART = {"xc7a100tcsg324-1": "Artix-7 xc7a100t-1", "xck26-sfvc784-2LV-c": "Kria K26 -2LV", "xc7z020clg484-1": "Zynq-7000 xc7z020-1"}


def main() -> None:
    rows = []
    for f in sorted(glob.glob("ip_lib/*/char/*.json")):
        d = json.load(open(f))
        by = {(r["variant"], json.dumps(r["params"], sort_keys=True)): r for r in d["results"]}
        for (v, pk), r in by.items():
            if v not in PAIRS or r.get("status") != "ok":
                continue
            b = by.get((PAIRS[v], pk))
            if not b or b.get("status") != "ok":
                continue
            bb = b.get("before_boundary") or {}
            row = {"block": d["block"], "part": d["part"], "clock_ns": d["clock_ns"], "params": r["params"], "base_variant": PAIRS[v],
                   "reg_variant": v, "base_fmax": b["fmax_mhz"], "reg_fmax": r["fmax_mhz"], "base_wns": b["wns_ns"], "reg_wns": r["wns_ns"],
                   "base_lut": b["lut"], "reg_lut": r["lut"], "base_ff": b["ff"], "reg_ff": r["ff"],
                   "base_worst_path": b.get("worst_path_port"), "reg_worst_path": r.get("worst_path_port"),
                   "before_boundary_fmax": bb.get("fmax_mhz"), "latency_base": b.get("latency"), "latency_reg": r.get("latency")}
            row["gain_pct"] = round((r["fmax_mhz"] / b["fmax_mhz"] - 1) * 100, 1)
            if bb.get("fmax_mhz"):
                row["reg_vs_before_pct"] = round((r["fmax_mhz"] / bb["fmax_mhz"] - 1) * 100, 1)
                row["recovers_before"] = r["fmax_mhz"] >= bb["fmax_mhz"] * 0.97
                row["base_lost_pct"] = round((b["fmax_mhz"] / bb["fmax_mhz"] - 1) * 100, 1)
            row["base_meets"] = b["wns_ns"] >= 0
            row["reg_meets"] = r["wns_ns"] >= 0
            rows.append(row)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "rows.json").write_text(json.dumps(rows, indent=1) + "\n")
    sel = [r for r in rows if r.get("base_lost_pct", 0) < -3]          # the rows the selection rule named (base lost more than 3 %)
    g = [r["gain_pct"] for r in rows]
    summ = {"gain_threshold_pct": 3, "rows": len(rows), "blocks": len({r["block"] for r in rows}), "selected_rows_measured": len(sel),
            "gain_median_pct": round(statistics.median(g), 1) if g else None, "gain_min_pct": min(g, default=None), "gain_max_pct": max(g, default=None),
            "rows_gain_gt_3pct": sum(x > 3 for x in g), "rows_gain_le_3pct": sum(x <= 3 for x in g),
            "selected_recover_before": sum(bool(r.get("recovers_before")) for r in sel),
            "selected_reg_worst_path_none": sum(r["reg_worst_path"] == "none" for r in sel),
            "rows_base_missed_clock": sum(not r["base_meets"] for r in rows), "rows_reg_missed_clock": sum(not r["reg_meets"] for r in rows),
            "rows_missed_to_met": sum((not r["base_meets"]) and r["reg_meets"] for r in rows),
            "extra_ff_median": statistics.median([r["reg_ff"] - r["base_ff"] for r in rows]) if rows else None,
            "extra_lut_median": statistics.median([r["reg_lut"] - r["base_lut"] for r in rows]) if rows else None}
    (OUT / "summary.json").write_text(json.dumps(summ, indent=1) + "\n")
    L = ["| Block (part) | Point | Variant | Fmax base / registered (MHz) | Change | Pre-283 Fmax | LUT base / reg | FF base / reg | Latency | Registered worst path | Meets clock |",
         "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        pt = ", ".join(f"{k} {v}" for k, v in r["params"].items() if k in ("CACHE_N", "DIV", "TAPS", "LUT_W", "N_GROUPS", "N_PORTS", "BUF_BYTES")) or "default"
        lat = f"{r['latency_base']} -> {r['latency_reg']}" if r.get("latency_base") is not None else f"+{(r['latency_reg'] or 0)}"
        L.append(f"| {r['block']} ({PART.get(r['part'], r['part'])}) | {pt} | {r['reg_variant']} | {r['base_fmax']} / {r['reg_fmax']} | {r['gain_pct']:+.1f} % | "
                 f"{r.get('before_boundary_fmax', '-')} | {r['base_lut']} / {r['reg_lut']} | {r['base_ff']} / {r['reg_ff']} | {lat} | {r['reg_worst_path']} | "
                 f"{'yes' if r['base_meets'] else 'no'} -> {'yes' if r['reg_meets'] else 'no'} |")
    (OUT / "table.md").write_text("\n".join(L) + "\n")
    print(json.dumps(summ, indent=1))
    print("\n".join(L))


if __name__ == "__main__":
    main()
