#!/usr/bin/env python3
"""Brief 274: measure the three boundary fixtures with and without the block-alone boundary delays, through the real flow/ipchar.tcl.

    python3 flow/tests/fixtures/ooc_boundary/measure.py <workdir> [clock_ns]

Six out-of-context place-and-route runs (3 fixtures x boundary delays off / 25 %), part xc7a100tcsg324-1, one Vivado session per run. Writes
<workdir>/<fixture>_<off|on>/ reports and <workdir>/summary.json. Take a heavy slot first (_handoff/take_heavy_slot.sh) and run it under systemd-run.
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from flow import ipchar, ooc_clock_src  # noqa: E402

HERE = Path(__file__).resolve().parent
PART = "xc7a100tcsg324-1"
FIXTURES = {"gated_out": "a: output register on the BUFGCE clock", "gated_rereg": "b: output re-registered on clk", "ce_only": "c: clock enables only"}


def run_one(work: Path, name: str, tag: str, clock_ns: float, frac: str) -> dict:
    wd = work / f"{name}_{tag}"
    env = dict(os.environ, **{ooc_clock_src.ENV_IO: frac})
    os.environ[ooc_clock_src.ENV_IO] = frac           # write_jobs reads it
    job = {"block": name, "wd": wd, "top": name, "clock_ns": clock_ns, "generics": {}, "sources": [str(HERE / f"{name}.sv")]}
    jobs = work / f"jobs_{name}_{tag}.tcl"
    ipchar.write_jobs([job], PART, jobs)
    subprocess.run([ipchar.vivado(), "-mode", "batch", "-nojournal", "-log", str(work / f"vivado_{name}_{tag}.log"), "-source", str(ROOT / "flow" / "ipchar.tcl"),
                    "-tclargs", str(jobs)], check=True, env=env, cwd=work, timeout=1800)
    return parse(wd)


def parse(wd: Path) -> dict:
    t = (wd / "timing_summary.rpt").read_text()
    m = re.search(r"WNS\(ns\)\s+TNS\(ns\).*?\n\s*-+.*?\n\s*(-?\d+\.\d+|inf|NA)", t, re.S)
    out = {"wns_ns": float(m.group(1)) if m and m.group(1) not in ("inf", "NA") else None}
    o = wd / "timing_worst_output.rpt"
    txt = o.read_text() if o.exists() else ""
    sl = re.search(r"Slack \((?:MET|VIOLATED)\)\s*:\s*(-?\d+\.\d+)ns", txt)
    sk = re.search(r"Clock Path Skew:\s*(-?\d+\.\d+)ns", txt)
    sp = re.search(r"Source:\s+(\S+)", txt)
    out.update(output_path_slack_ns=float(sl.group(1)) if sl else None, output_path_skew_ns=float(sk.group(1)) if sk else None,
               output_path_source=sp.group(1) if sp else None)
    return out


def main() -> int:
    work = Path(sys.argv[1]).resolve()
    clock_ns = float(sys.argv[2]) if len(sys.argv) > 2 else 10.0
    work.mkdir(parents=True, exist_ok=True)
    res = {"part": PART, "clock_ns": clock_ns, "io_fraction_on": ooc_clock_src.DEFAULT_IO_FRACTION, "clk_src": ooc_clock_src.site(PART), "runs": {}}
    for name in FIXTURES:
        for tag, frac in (("off", "0"), ("on", str(ooc_clock_src.DEFAULT_IO_FRACTION))):
            res["runs"][f"{name}_{tag}"] = run_one(work, name, tag, clock_ns, frac)
            print(name, tag, res["runs"][f"{name}_{tag}"], flush=True)
    (work / "summary.json").write_text(json.dumps(res, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
