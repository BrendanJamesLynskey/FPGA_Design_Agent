#!/usr/bin/env python3
"""Briefs 274 and 276: measure the three boundary fixtures through the real flow/ipchar.tcl.

    python3 flow/tests/fixtures/ooc_boundary/measure.py <workdir> [clock_ns] [tags]

tags (default "off,on"; brief 274): comma list of off (no boundary delays), on (25 %, relative to clk; brief 274), ins (25 %, relative to a virtual clock carrying the block's
clock insertion; brief 276). Out-of-context place-and-route runs, 3 fixtures x tags, part xc7a100tcsg324-1, one Vivado session per run. Writes
<workdir>/<fixture>_<tag>/ reports and <workdir>/summary.json. Take a heavy slot first (_handoff/take_heavy_slot.sh) and run it under systemd-run.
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


TAGS = {"off": ("0", "clk"), "on": (str(ooc_clock_src.DEFAULT_IO_FRACTION), "clk"), "ins": (str(ooc_clock_src.DEFAULT_IO_FRACTION), "insertion")}


def run_one(work: Path, name: str, tag: str, clock_ns: float, frac: str, ref: str = "clk") -> dict:
    wd = work / f"{name}_{tag}"
    env = dict(os.environ, **{ooc_clock_src.ENV_IO: frac, ooc_clock_src.ENV_REF: ref})
    os.environ[ooc_clock_src.ENV_IO] = frac           # write_jobs reads these
    os.environ[ooc_clock_src.ENV_REF] = ref
    job = {"block": name, "wd": wd, "top": name, "clock_ns": clock_ns, "generics": {}, "sources": [str(HERE / f"{name}.sv")]}
    jobs = work / f"jobs_{name}_{tag}.tcl"
    ipchar.write_jobs([job], PART, jobs)
    subprocess.run([ipchar.vivado(), "-mode", "batch", "-nojournal", "-log", str(work / f"vivado_{name}_{tag}.log"), "-source", str(ROOT / "flow" / "ipchar.tcl"),
                    "-tclargs", str(jobs)], check=True, env=env, cwd=work, timeout=1800)
    return parse(wd, work / f"vivado_{name}_{tag}.log")


def parse(wd: Path, log: Path | None = None) -> dict:
    t = (wd / "timing_summary.rpt").read_text()
    m = re.search(r"WNS\(ns\)\s+TNS\(ns\).*?\n\s*-+.*?\n\s*(-?\d+\.\d+|inf|NA)", t, re.S)
    out = {"wns_ns": float(m.group(1)) if m and m.group(1) not in ("inf", "NA") else None}
    o = wd / "timing_worst_output.rpt"
    txt = o.read_text() if o.exists() else ""
    sl = re.search(r"Slack \((?:MET|VIOLATED)\)\s*:\s*(-?\d+\.\d+)ns", txt)
    sk = re.search(r"Clock Path Skew:\s*(-?\d+\.\d+)ns", txt)
    sp = re.search(r"Source:\s+(\S+)", txt)
    # Vivado leaves the "Clock Path Skew" line out of a report when the skew is exactly zero (brief 276: insertion-matched rows)
    out.update(output_path_slack_ns=float(sl.group(1)) if sl else None, output_path_skew_ns=float(sk.group(1)) if sk else (0.0 if sl else None),
               output_path_source=sp.group(1) if sp else None)
    i = wd / "timing_worst_input.rpt"
    itxt = i.read_text() if i.exists() else ""
    isl = re.search(r"Slack \((?:MET|VIOLATED)\)\s*:\s*(-?\d+\.\d+)ns", itxt)
    isk = re.search(r"Clock Path Skew:\s*(-?\d+\.\d+)ns", itxt)
    out.update(input_path_slack_ns=float(isl.group(1)) if isl else None, input_path_skew_ns=float(isk.group(1)) if isk else (0.0 if isl else None))
    if log is not None and log.exists():
        lg = log.read_text()
        m2 = re.search(r"^ooc_boundary: delay \S+ ns on .* reference (\S+), insertion (-?[\d.]+) ns \((\S+)\)", lg, re.M)
        if m2:
            out.update(reference=m2.group(1), insertion_ns_at_synthesis=float(m2.group(2)), insertion_source=m2.group(3))
        rf = re.findall(r"^ooc_boundary_refine: insertion (-?[\d.]+) ns", lg, re.M)
        if rf:
            out.update(insertion_ns_after_place=float(rf[0]), insertion_ns_after_route=float(rf[-1]))
    return out


def main() -> int:
    work = Path(sys.argv[1]).resolve()
    clock_ns = float(sys.argv[2]) if len(sys.argv) > 2 else 10.0
    work.mkdir(parents=True, exist_ok=True)
    tags = (sys.argv[3] if len(sys.argv) > 3 else "off,on").split(",")
    res = {"part": PART, "clock_ns": clock_ns, "io_fraction_on": ooc_clock_src.DEFAULT_IO_FRACTION, "clk_src": ooc_clock_src.site(PART), "runs": {}}
    for name in FIXTURES:
        for tag in tags:
            frac, ref = TAGS[tag]
            res["runs"][f"{name}_{tag}"] = run_one(work, name, tag, clock_ns, frac, ref)
            print(name, tag, res["runs"][f"{name}_{tag}"], flush=True)
    (work / "summary.json").write_text(json.dumps(res, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
