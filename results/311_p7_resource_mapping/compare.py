#!/usr/bin/env python3
"""Brief 311: prediction against measurement (predictions.json from predict.py, data/measured.json from run_p7.py) -> data/comparison.json and the Markdown table.

Error = (measured - predicted) / predicted, in percent (absolute counts when the prediction is 0). Measured FFs are the design's (wrapper registers removed).
Fmax is from the 1.25 ns stress run when its setup slack is negative, else the 2.0 ns run is a lower bound; both are capped by the clock-buffer limit (flow.fmax_cap).
"""
import json
from pathlib import Path
HERE = Path(__file__).resolve().parent


def err(m, p):
    if p == 0:
        return f"{m:+d} abs"
    return f"{100.0 * (m - p) / p:+.0f} %"


def main():
    pred = {p["name"]: p for p in json.loads((HERE / "predictions.json").read_text())["predictions"]}
    meas = json.loads((HERE / "data" / "measured.json").read_text())["rows"]
    by = {}
    for r in meas:
        by.setdefault(r["name"], {})[r["clock"]] = r
    var = {v["name"]: v for v in json.loads((HERE / "variants.json").read_text())}
    tb = {t["name"]: t for t in json.loads((HERE / "tb" / "results.json").read_text())}
    rows = []
    for n, p in pred.items():
        d = by.get(n, {})
        r2, r125 = d.get("2.0"), d.get("1.25")
        if not r2 or r2["status"] != "ok":
            rows.append({"name": n, "status": (r2 or {}).get("status", "not run")}); continue
        fm = None
        if r125 and r125["status"] == "ok" and r125.get("fmax_mhz"):
            fm = r125["fmax_mhz"]
        elif r2.get("fmax_mhz"):
            fm = r2["fmax_mhz"]
        row = {"name": n, "status": "ok", "bits": p["bits"],
               "lut": r2["lut"], "lut_pred": p["lut"], "lut_err": err(r2["lut"], p["lut"]),
               "ff": r2["ff_design"], "ff_pred": p["ff"], "ff_err": err(r2["ff_design"], p["ff"]),
               "lutram": r2["lutram"], "lutram_pred": p["lutram"], "srl": r2["srl"], "srl_pred": p["srl"],
               "bram": r2["bram_tiles"], "bram_pred": p["bram"], "uram": r2["uram"], "uram_pred": p["uram"],
               "dsp": r2["dsp"], "dsp_pred": p["dsp"],
               "wns_2ns": r2["wns_ns"], "fmax_mhz": fm, "fmax_pred": p["fmax_mhz"], "fmax_err": err(round(fm), p["fmax_mhz"]) if fm else None,
               "fmax_run": "1.25 ns" if (r125 and r125["status"] == "ok") else "2.0 ns (lower bound if slack positive)",
               "latency_sim": tb.get(n, {}).get("latency_first"), "latency_pred": p["latency"],
               "power_total_w": (r2.get("power_w") or {}).get("total"), "power_dynamic_w": (r2.get("power_w") or {}).get("dynamic")}
        rows.append(row)
    (HERE / "data" / "comparison.json").write_text(json.dumps(rows, indent=1) + "\n")
    print("| mapping | LUT meas (pred, err) | FF meas (pred, err) | LUTRAM | SRL | BRAM | URAM | DSP | WNS@2.0 | Fmax MHz meas (pred, err) | latency sim (pred) | power W (vectorless) |")
    print("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for r in rows:
        if r["status"] != "ok":
            print(f"| {r['name']} | {r['status']} |"); continue
        print(f"| {r['name']} | {r['lut']} ({r['lut_pred']}, {r['lut_err']}) | {r['ff']} ({r['ff_pred']}, {r['ff_err']}) | {r['lutram']} ({r['lutram_pred']}) | {r['srl']} ({r['srl_pred']}) | "
              f"{r['bram']} ({r['bram_pred']}) | {r['uram']} ({r['uram_pred']}) | {r['dsp']} ({r['dsp_pred']}) | {r['wns_2ns']} | {r['fmax_mhz']} ({r['fmax_pred']}, {r['fmax_err']}) | "
              f"{r['latency_sim']} ({r['latency_pred']}) | {r['power_total_w']} |")


if __name__ == "__main__":
    main()
