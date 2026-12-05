#!/usr/bin/env python3
"""Brief 283, pre-registration amendment 1: re-run rows whose LUT count differs from the control run's by more than 5 %.

    python3 results/283_ipchar_timed_boundary/apply_rerun.py [--ctl build/ipchar_ctl] [--rerun build/ipchar_rerun]

For every row of every char file whose LUT count differs from the control (boundary off) run by more than 5 % and that has a re-run report under --rerun, writes
records/reruns.json (first result, re-run result, whether the re-run netlist matches the control) and, only when the re-run matches the control's netlist within 5 %,
replaces the row in ip_lib/<block>/char/<part>.json (keeping before_boundary). No Vivado needed. Run score.py afterwards.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from flow import ipchar, ipvariants as iv  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ctl", default=str(ROOT / "build" / "ipchar_ctl"))
    ap.add_argument("--rerun", default=str(ROOT / "build" / "ipchar_rerun"))
    a = ap.parse_args()
    out = []
    for fb in sorted((HERE / "before").glob("*.json")):
        block, part = fb.stem.split("__")
        clock = json.loads(fb.read_text())["clock_ns"]
        f = iv.char_file(block, part)
        d = json.loads(f.read_text())
        rows = {(r["variant"], json.dumps(r["params"], sort_keys=True)): r for r in d["results"]}
        ipchar.BUILD = Path(a.ctl)
        ctl = {(j["variant"], json.dumps(j["params"], sort_keys=True)): ipchar.parse(j["wd"], clock, part) for j in ipchar.jobs(block, part, set(), clock) if (j["wd"] / "done.txt").exists()}
        ipchar.BUILD = Path(a.rerun)
        rr = {(j["variant"], json.dumps(j["params"], sort_keys=True)): ipchar.parse(j["wd"], clock, part, True) for j in ipchar.jobs(block, part, set(), clock) if (j["wd"] / "done.txt").exists()}
        changed = False
        for k, c in ctl.items():
            r = rows[k]
            if not c.get("lut") or abs(r["lut"] - c["lut"]) / c["lut"] <= 0.05:
                continue
            e = {"block": block, "part": part, "variant": k[0], "params": json.loads(k[1]), "control_lut": c["lut"], "first_lut": r["lut"],
                 "first": {x: r.get(x) for x in ("lut", "ff", "wns_ns", "fmax_mhz", "worst_path_port")}}
            n = rr.get(k)
            if n is None or n.get("status") != "ok":
                e["rerun"] = "not run"
            else:
                match = abs(n["lut"] - c["lut"]) / c["lut"] <= 0.05
                e["rerun"] = {x: n.get(x) for x in ("lut", "ff", "wns_ns", "fmax_mhz", "worst_path_port")}
                e["rerun_matches_control_netlist"] = match
                e["row_in_char_file"] = "replaced by the re-run" if match else "first result kept, flagged: netlist differs from the control"
                if match:
                    new = dict(r)
                    new.update({x: v for x, v in n.items() if x != "status"})
                    new["before_boundary"] = r["before_boundary"]
                    rows[k] = new
                    changed = True
            out.append(e)
        if changed:
            order = {json.dumps(x["params"], sort_keys=True): i for i, x in enumerate(d["results"])}
            d["results"] = [rows[(x["variant"], json.dumps(x["params"], sort_keys=True))] for x in d["results"]]
            f.write_text(json.dumps(d, indent=1) + "\n")
    (HERE / "records" / "reruns.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
