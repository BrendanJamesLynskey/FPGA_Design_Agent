"""Brief 286 selection rule: rows of ip_lib/*/char/*.json whose worst path is at a port and whose timed Fmax is more than
3 % below before_boundary. Run from the repo root: python results/286_registered_boundary/select.py"""
import glob
import json

for f in sorted(glob.glob("ip_lib/*/char/*.json")):
    d = json.load(open(f))
    for r in d["results"]:
        b = r.get("before_boundary")
        if not b or r.get("status") != "ok" or not b.get("fmax_mhz") or not r.get("fmax_mhz"):
            continue
        drop = (r["fmax_mhz"] / b["fmax_mhz"] - 1) * 100
        p = r.get("worst_path_port")
        if p and p != "none" and drop < -3:
            print(d["block"], d["part"], r["variant"], json.dumps(r["params"], sort_keys=True), p, f"{drop:.1f}%", r["fmax_mhz"], b["fmax_mhz"])
