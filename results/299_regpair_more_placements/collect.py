"""Collect the build facts of the builds of brief 299 into records/builds.json.

    python3 results/299_regpair_more_placements/collect.py

Per point: routed WNS, TNS, WHS of the test clock (MMCM output, `c0` in the timing summary) and of the board clock, from
the post-route timing summary of the bitstream that was programmed; the worst setup path (source, destination, levels); LUT, FF, RAM
and DSP counts; total on-chip power and junction temperature; the flow's gates; the SHA-256 of the bitstream and the build ID.
Bitstreams are not committed; their hashes are.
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
            out[m.group(1)] = {"wns_ns": float(m.group(2)), "tns_ns": float(m.group(3)), "tns_failing": int(m.group(4)),
                               "whs_ns": float(m.group(6))}
    return out


def worst(text: str) -> dict:
    g = lambda k: (re.search(rf"^\s*{k}:\s+(.*)$", text, re.M) or [None, None])[1]
    return {"slack_ns": float(re.search(r"Slack \(\w+\)\s*:\s*(-?\d+\.\d+)", text).group(1)), "source": g("Source"),
            "destination": g("Destination"), "data_path": g("Data Path Delay"), "levels": g("Logic Levels"),
            "requirement": g("Requirement")}


def main() -> int:
    rows = {}
    for bid in points.BUILDS:
        row = points.BUILDS[bid][0]
        n = points.name(bid)
        b = ROOT / "designs" / n / "build" / "base"
        if not (b / "gates.json").is_file():
            continue
        gj = json.loads((b / "gates.json").read_text())
        run = json.loads((b / "run.json").read_text())
        man = json.loads((b / "manifest.json").read_text()) if (b / "manifest.json").is_file() else {}
        t = intra((b / "timing_summary.rpt").read_text())
        bit = b / "b296_nexys_regpair_top.bit"
        keep = HERE / "records" / "builds" / n
        keep.mkdir(parents=True, exist_ok=True)
        for f in ("timing_summary.rpt", "timing_worst_setup.rpt", "power.rpt", "utilization.rpt", "gates.json", "manifest.json"):
            if (b / f).is_file():
                shutil.copyfile(b / f, keep / f)
        stage = gj["stages"].get("post_route", {})
        pid = json.loads((b / "placement_id.json").read_text()) if (b / "placement_id.json").is_file() else {}
        if pid:
            (keep / "placement_id.json").write_text(json.dumps(pid, indent=1) + "\n")
        rows[n] = {
            "row": row, "build": bid, "design": n, "placement": points.BUILDS[bid][1], "place_directive": points.directive(bid),
            "place_directive_recorded": gj["stages"].get("post_route", {}).get("place_directive"), "timing_margin_ns": points.margin(bid),
            "fingerprint": {k: (pid.get("route") or {}).get(k) for k in ("placement_sha256", "routing_sha256", "cells", "nets")},
            "fingerprint_after_place": (pid.get("place") or {}).get("placement_sha256"), "build_clock_mhz": round(points.mhz(bid), 3),
            "test_clock": t.get("c0"), "board_clock": t.get("sys_clk_pin"),
            "worst_setup_path": worst((b / "timing_worst_setup.rpt").read_text()),
            "gates": gj["gates"], "gates_pass": gj["pass"],
            "build_id": run.get("build_id"), "build_stamp": run.get("build_stamp"), "vivado": gj.get("vivado_version"),
            "bitstream_sha256": hashlib.sha256(bit.read_bytes()).hexdigest() if bit.is_file() else None,
            "wall_s": run.get("wall_s"), "scope_anon_peak_mib": run.get("scope_anon_peak_mib"),
            "route_stage": {k: stage.get(k) for k in ("timing", "power", "utilization") if k in stage},
        }
    (HERE / "records").mkdir(exist_ok=True)
    (HERE / "records" / "builds.json").write_text(json.dumps(rows, indent=1) + "\n")
    for n, r in rows.items():
        c = r["test_clock"] or {}
        print(n, r["build_clock_mhz"], "WNS", c.get("wns_ns"), "WHS", c.get("whs_ns"), "gates", r["gates_pass"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
