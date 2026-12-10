"""Join the builds (records/builds.json, from collect.py) and the board runs (results/board_v2/<point>.json) into records/summary.json
and records/summary.md, and copy each point's board result next to them (records/board/<point>.json).

    python3 results/293_nexys_fmax_validation/summarise.py

Per point: the test clock, the routed WNS of the test clock, runs passed of runs, the signature seen and the reference, the clock
measured on the board, and the operating conditions read at each programming step (die temperature, VCCINT, VCCAUX, VCCBRAM, the
latched minimum and maximum and whether all were inside the Artix-7 -1 recommended operating conditions).
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import points  # noqa: E402

KIND = {"c": "claim", "s": "stress", "f": "follow-up", "x": "positive control", "y": "positive control 2"}


def main() -> int:
    builds = json.loads((HERE / "records" / "builds.json").read_text())
    ref = json.loads((HERE / "reference.json").read_text())["rows"]
    (HERE / "records" / "board").mkdir(exist_ok=True)
    out, md = {}, ["| Row | Point | Test clock (MHz) | Routed WNS (ns) | In-context Fmax estimate (MHz) | Against quoted (%) | Board runs passed | Measured clock (kHz) | Signature | Reference |",
                   "|---|---|---|---|---|---|---|---|---|---|"]
    for n, b in builds.items():
        bf = ROOT / "results" / "board_v2" / f"{n}.json"
        if not bf.is_file():
            continue
        shutil.copyfile(bf, HERE / "records" / "board" / f"{n}.json")
        d = json.loads(bf.read_text())
        runs = d["results"]
        sc = [r["steps"].get("selfcheck", {}) for r in runs]
        conds = [r["steps"].get("program", {}).get("conditions", {}) for r in runs]
        sigs = sorted({s["sig"] for c in sc for s in c.get("starts", []) if "sig" in s})
        khz = sorted({c.get("measured_khz") for c in sc if c.get("measured_khz") is not None})
        temps = [c["now"]["TEMPERATURE"] for c in conds if c.get("now")]
        row = {"row": b["row"], "kind": b["kind"], "test_clock_mhz": b["test_clock_mhz"], "quoted_fmax_mhz": b["quoted_fmax_mhz"],
               "wns_ns": b["test_clock"]["wns_ns"],
               "in_context_fmax_mhz": round(1000.0 / (1000.0 / b["test_clock_mhz"] - b["test_clock"]["wns_ns"]), 1),
               "versus_quoted_pct": round(100.0 * (1000.0 / (1000.0 / b["test_clock_mhz"] - b["test_clock"]["wns_ns"]) / b["quoted_fmax_mhz"] - 1.0), 1), "whs_ns": b["test_clock"]["whs_ns"], "runs": d["runs"], "passed": d["passed"],
               "signatures_seen": sigs, "reference_sig": ref[b["row"]]["sig"], "measured_khz": khz,
               "inside_roc_all_runs": all(c.get("inside_roc") for c in conds), "die_temp_c_range": [min(temps), max(temps)] if temps else None,
               "vccint_v_range": [min(c["now"]["VCCINT"] for c in conds), max(c["now"]["VCCINT"] for c in conds)],
               "worst_path_source": b["worst_setup_path"]["source"], "worst_path_destination": b["worst_setup_path"]["destination"],
               "flow_gates_pass": b["gates_pass"], "build_id": b["build_id"], "bitstream_sha256": b["bitstream_sha256"]}
        out[n] = row
        md.append(f"| {b['row']} | {KIND[b['kind']]} | {b['test_clock_mhz']} | {row['wns_ns']} | {row['in_context_fmax_mhz']} | {row['versus_quoted_pct']} | {d['passed']} of {d['runs']} | "
                  f"{', '.join(map(str, khz))} | {', '.join(sigs)} | {row['reference_sig']} |")
    (HERE / "records" / "summary.json").write_text(json.dumps(out, indent=1) + "\n")
    (HERE / "records" / "summary.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))
    return 0


if __name__ == "__main__":
    sys.exit(main())
