"""Collect the build facts of the builds of brief 306 into records/builds.json.

    python3 results/306_pad_charge/collect.py

Per build: the routed design's worst slack and Fmax of the test clock (post-route timing summary, `c0`), the two pad paths from records/paths (slow corner, made by
paths.tcl from the routed checkpoint: the output side to JA1 and the input side from JA1), the loop slack (their sum, PREREG.md), the loop figure
`Fmax_loop = 1000 / (T - loop slack)`, the data-path delays of the two sides split at the pad buffers, the placement and routing fingerprints (brief 284), power and junction
temperature, the flow's gates, the SHA-256 of the bitstream and the build ID. Bitstreams are not committed; their hashes are.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import builds as points  # noqa: E402


def intra(text: str) -> dict[str, dict[str, float]]:
    out: dict[str, dict[str, float]] = {}
    i = text.index("| Intra Clock Table")
    for line in text[i:].splitlines()[4:]:
        if line.startswith("| Inter Clock Table"):
            break
        m = re.match(r"\s*(\S+)\s+(-?\d+\.\d+)\s+(-?\d+\.\d+)\s+(\d+)\s+(\d+)\s+(-?\d+\.\d+)", line)
        if m:
            out[m.group(1)] = {"wns_ns": float(m.group(2)), "tns_ns": float(m.group(3)), "tns_failing": int(m.group(4)), "whs_ns": float(m.group(6))}
    return out


def side(text: str, kind: str) -> dict:
    """One pad path report: slack, data-path delay, the pad buffer's own delay, setup, clock path delays."""
    f = lambda pat: float(re.search(pat, text).group(1))   # noqa: E731
    d = f(r"Data Path Delay:\s+(-?[\d.]+)ns")
    buf = [float(m.group(1)) for m in re.finditer(r"(?:OBUFT|IBUF|OBUF) \(Prop_\w+\)\s+([\d.]+)\s+[\d.]+ [rf]\s+u_pad/", text)]
    ms = re.search(r"\(Setup_\w+\)\s+(-?[\d.]+)", text)
    r = {"slack_ns": f(r"Slack \(\w+\)\s*:\s+(-?[\d.]+)ns"), "data_path_ns": d, "pad_buffer_ns": buf[0] if buf else None,
         "path_type": re.search(r"Path Type:\s+(.*)", text).group(1).strip(), "clock_uncertainty_ns": f(r"Clock Uncertainty:\s+(-?[\d.]+)ns")}
    cp = re.search(r"Clock Path Skew:\s+(-?[\d.]+)ns", text)
    r["clock_path_skew_ns"] = float(cp.group(1)) if cp else None
    if kind == "in":
        r["setup_ns"] = -float(ms.group(1)) if ms else None
        r["fabric_ns"] = round(d - (r["pad_buffer_ns"] or 0) + (r["setup_ns"] or 0), 3)     # the part a block-alone run sees: after the buffer, plus setup
    else:
        r["fabric_ns"] = round(d - (r["pad_buffer_ns"] or 0), 3)                          # clock-to-output of the register and its route, before the buffer
    r["route_ns"] = float(re.search(r"route\s+(-?[\d.]+)ns", text).group(1))
    return r


def power(text: str) -> dict:
    g = lambda k: float(re.search(rf"\|\s*{k}\s*\|\s*([\d.]+)", text).group(1))   # noqa: E731
    return {"total_w": g(r"Total On-Chip Power \(W\)"), "junction_c": g(r"Junction Temperature \(C\)")}


def main() -> int:
    rows = {}
    for bid in points.BUILDS:
        arm = points.BUILDS[bid][0]
        n = points.name(bid)
        b = ROOT / "designs" / n / "build" / "base"
        if not (b / "gates.json").is_file():
            continue
        gj = json.loads((b / "gates.json").read_text())
        run = json.loads((b / "run.json").read_text())
        t = intra((b / "timing_summary.rpt").read_text())
        pid = json.loads((b / "placement_id.json").read_text()) if (b / "placement_id.json").is_file() else {}
        bit = b / "b304_nexys_realpin_top.bit"      # the tracked design is brief 304's
        keep = HERE / "records" / "builds" / n
        keep.mkdir(parents=True, exist_ok=True)
        for fn in ("timing_summary.rpt", "timing_worst_setup.rpt", "power.rpt", "utilization.rpt", "gates.json", "manifest.json", "placement_id.json"):
            if (b / fn).is_file():
                shutil.copyfile(b / fn, keep / fn)
        pr = HERE / "records" / "paths" / n
        out_s = side(Path(f"{pr}_out.rpt").read_text(), "out")
        in_s = side(Path(f"{pr}_in.rpt").read_text(), "in")
        T = points.period_ns(bid)
        loop = out_s["slack_ns"] + in_s["slack_ns"]
        P = T - loop
        wns = t["c0"]["wns_ns"]
        # the loop's launch/capture clock offset is inside the two slacks (PREREG.md); the uncertainty is counted on both sides, the real loop carries it once
        rows[n] = {
            "build": bid, "arm": arm, "target_mhz": round(points.mhz(bid), 3), "period_ns": round(T, 3),
            "drive_ma": points.ARMS[arm]["drive"], "slew": points.ARMS[arm]["slew"], "pin": points.ARMS[arm]["pin"], "bank": points.ARMS[arm]["bank"], "iob_packed": bool(points.ARMS[arm]["impl"]),
            "design_wns_ns": wns, "fmax_design_mhz": round(1000.0 / (T - wns), 1),
            "out_side": out_s, "in_side": in_s, "loop_slack_ns": round(loop, 3), "loop_period_ns": round(P, 3),
            "fmax_loop_mhz": round(1000.0 / P, 1) if P > 0 else None,
            "pad_buffers_ns": round((out_s["pad_buffer_ns"] or 0) + (in_s["pad_buffer_ns"] or 0), 3),
            "placement_sha256": (pid.get("place") or {}).get("placement_sha256"), "routing_sha256": (pid.get("route") or {}).get("routing_sha256"),
            "power": power((b / "power.rpt").read_text()),
            "gates": gj["gates"], "gates_pass": gj["pass"],
            "build_id": run.get("build_id"), "build_stamp": run.get("build_stamp"), "vivado": gj.get("vivado_version"),
            "bitstream_sha256": hashlib.sha256(bit.read_bytes()).hexdigest() if bit.is_file() else None,
            "wall_s": run.get("wall_s"), "scope_anon_peak_mib": run.get("scope_anon_peak_mib"),
        }
    (HERE / "records").mkdir(exist_ok=True)
    (HERE / "records" / "builds.json").write_text(json.dumps(rows, indent=1) + "\n")
    for n, r in rows.items():
        print(n, r["target_mhz"], "loop slack", r["loop_slack_ns"], "Fmax_loop", r["fmax_loop_mhz"], "Fmax_design", r["fmax_design_mhz"], "out", r["out_side"]["data_path_ns"], r["out_side"]["pad_buffer_ns"],
              "in", r["in_side"]["data_path_ns"], r["in_side"]["pad_buffer_ns"], "gates", r["gates_pass"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
