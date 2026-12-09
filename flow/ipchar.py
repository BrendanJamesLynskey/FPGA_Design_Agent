#!/usr/bin/env python3
"""Measure each implementation variant of an IP block with Vivado, built alone (out of context, no I/O constraints),
and write the results to ip_lib/<block>/char/<part>.json.

    python3 -m flow.ipchar fir dds_awg adc_histogram [--part xc7a100tcsg324-1] [--only dsp_bram] [--dry-run]
    python3 -m flow.ipchar fir --parse-only          # rebuild the JSON from an earlier run's reports

For each entry, every variant at every point of `characterisation.points` in its ip.yaml is synthesised, placed and
routed in one Vivado batch session (flow/ipchar.tcl), with a clock of `characterisation.clock_ns` on port `clk`. The
JSON (schema "ipchar/1", docs/ip_variants.md) holds LUT, FF, LUT RAM, SRL, block RAM, DSP, WNS at the target clock, an
Fmax estimate (1000 / (period - WNS)), vectorless power, and the variant's latency and II from ip.yaml. Run
directories: build/ipchar/<block>/<variant>_<point>/.

Each point takes a few minutes and up to about 6 GB of memory: run one characterisation at a time. The Vivado session
runs with one thread, under nice, in a memory-capped user scope (MemoryMax=6G).
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from flow import fmax_cap  # noqa: E402
from flow import ooc_clock_src, pad_charge  # noqa: E402
from flow import ipvariants as iv  # noqa: E402
from flow import placement_id  # noqa: E402

BUILD = ROOT / "build" / "ipchar"
NO_RECORD = False      # brief 283: --no-record, a control run that must not touch ip_lib/<block>/char/


def vivado() -> str:
    return os.environ.get("VIVADO") or subprocess.run([sys.executable, str(ROOT / "flow" / "version_pin.py"), "--vivado"],
                                                      capture_output=True, text=True, check=True).stdout.strip()


def point_id(p: dict) -> str:
    return "_".join(f"{k}{v}" for k, v in sorted(p.items()))


BASE = "base"           # the one implementation of an entry without a variants block (brief 63D)


def sources(y: dict) -> list[str]:
    """The entry's RTL and the RTL of the entries it depends on (brief 63D: eth_mac_rgmii uses eth_mac_rmii's CRC)."""
    out = []
    for d in y.get("depends") or []:
        dy = yaml.safe_load((iv.IP / d / "ip.yaml").read_text())
        out += [str(iv.IP / d / f) for f in dy["rtl"]]
    return out + [str(iv.IP / y["name"] / f) for f in y["rtl"]]


def jobs(block: str, part: str, only: set[str], clock_ns: float | None = None) -> list[dict]:
    y = yaml.safe_load((iv.IP / block / "ip.yaml").read_text())
    ch, vp = y["characterisation"], y.get("variant_param")
    out = []
    for name in (y.get("variants") or {BASE: {}}):
        if only and name not in only:
            continue
        for pt in ch["points"]:
            full = iv.point(block, pt, name if y.get("variants") else None)
            params = {k: v for k, v in full.items() if k != vp}
            gen = {k: (f'"{v}"' if isinstance(v, str) else v) for k, v in full.items()}
            out.append({"block": block, "variant": name, "params": params, "generics": gen, "top": y["top"],
                        "clock_ns": clock_ns or ch["clock_ns"], "clock_port": ch.get("clock_port", "clk"), "wd": BUILD / block / (part if part != iv.DEFAULT_PART else "") / f"{name}_{point_id(params)}",
                        "sources": sources(y), "pad_ports": ooc_clock_src.pad_ports(ch.get("pad_ports"))})
    return out


def tcl_list(items) -> str:
    return "{" + " ".join(tcl_word(i) for i in items) + "}"


def tcl_word(v) -> str:
    if isinstance(v, (list, tuple)):
        return tcl_list(v)
    s = str(v)
    return "{" + s + "}" if (not s or re.search(r'[\s"{}$\[\]\\;]', s)) else s


def write_jobs(js: list[dict], part: str, path: Path) -> None:
    srcs = sorted({s for j in js for s in j["sources"]})
    lines = [f"set ipchar(part) {part}", f"set ipchar(sources) {tcl_list(srcs)}", f"set ipchar(clk_src) {{{ooc_clock_src.site(part) or ''}}}",
             f"set ipchar(io_frac) {ooc_clock_src.io_fraction()}", f"set ipchar(io_ref) {ooc_clock_src.io_reference()}",
             f"set ipchar(boundary_tcl) {{{ooc_clock_src.tcl_boundary_file()}}}", "set ipchar(jobs) {}"]
    for j in js:
        g = [x for k, v in j["generics"].items() for x in (k, v)]
        item = [f"{j['block']}/{j['wd'].name}", j["top"], str(j["wd"]), j["clock_ns"], g, j.get("clock_port", "clk")]
        if j.get("pad_ports"):                    # brief 306, opt-in: {port direction delay_ns} per pad-facing port; absent (the old jobs file, byte for byte) when none
            if ooc_clock_src.io_fraction() <= 0:
                raise ValueError("pad ports need the boundary timed (FDA_OOC_IO_DELAY_FRAC above 0): the absolute pad delays are boundary delays")
            d = pad_charge.pad_delays([pad_charge.pad_spec(x) for x in j["pad_ports"]])
            item.append([[s["port"], s["direction"], d[s["port"]]] for s in map(pad_charge.pad_spec, j["pad_ports"])])
        lines.append("lappend ipchar(jobs) " + tcl_list(item))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n")



# ---- report parsing ------------------------------------------------------------------------------------------------
def _row(txt: str, label: str):
    m = re.search(rf"^\|\s*{re.escape(label)}\*?\s*\|\s*([\d.]+)", txt, re.M)
    if not m:
        return None
    return float(m.group(1)) if "." in m.group(1) else int(m.group(1))


def parse(wd: Path, clock_ns: float, part: str | None = None, boundary: bool = False) -> dict:
    if (wd / "error.txt").exists():
        return {"status": "error: " + (wd / "error.txt").read_text().strip().splitlines()[0][:300]}
    if not (wd / "done.txt").exists():
        return {"status": "not run"}
    u = (wd / "utilization.rpt").read_text()
    r = {"status": "ok",
         "lut": _row(u, "Slice LUTs") if _row(u, "Slice LUTs") is not None else _row(u, "CLB LUTs"),
         "ff": _row(u, "Slice Registers") if _row(u, "Slice Registers") is not None else _row(u, "CLB Registers"),
         "lutram": _row(u, "LUT as Distributed RAM"), "srl": _row(u, "LUT as Shift Register"),
         "bram_tiles": _row(u, "Block RAM Tile"), "ramb36": _row(u, "RAMB36/FIFO"), "ramb18": _row(u, "RAMB18"),
         "dsp": _row(u, "DSPs")}
    t = (wd / "timing_summary.rpt").read_text()
    m = re.search(r"WNS\(ns\)\s+TNS\(ns\).*?\n\s*-+.*?\n\s*(-?\d+\.\d+|inf|NA)", t, re.S)
    # "inf"/"NA": no constrained register-to-register path (logic only between input ports and output registers,
    # which an out-of-context run does not time): no Fmax estimate, recorded as None
    r["wns_ns"] = float(m.group(1)) if m and m.group(1) not in ("inf", "NA") else None
    # hold and pulse-width slack from the same summary row (brief 88: pulse width, not setup, can bind a fast block;
    # an Fmax read from WNS alone is then flattering)
    hm = re.search(r"^\s*(WNS\(ns\)\s[^\n]*)\n\s*-+[^\n]*\n\s*([^\n]+)", t, re.M)
    cols = dict(zip(re.split(r"\s{2,}", hm.group(1).strip()), hm.group(2).split())) if hm else {}
    num = lambda k: float(cols[k]) if re.fullmatch(r"-?\d+\.\d+", cols.get(k, "")) else None
    r["whs_ns"], r["wpws_ns"] = num("WHS(ns)"), num("WPWS(ns)")
    r["fmax_setup_mhz"] = round(1000.0 / (clock_ns - r["wns_ns"]), 1) if r["wns_ns"] is not None else None
    r["fmax_mhz"] = r["fmax_setup_mhz"]
    bound = "setup slack at the target clock"
    if r["wpws_ns"] is not None and r["wpws_ns"] < 0 and r["fmax_mhz"] is not None:
        # a 50 % duty clock: the high and low pulses are each period/2, so the period must grow by 2 x the shortfall
        pw = round(1000.0 / (clock_ns - 2 * r["wpws_ns"]), 1)
        if pw < r["fmax_mhz"]:
            r["fmax_mhz"], bound = pw, "pulse width of a primitive in the design (WPWS)"
    if part and r["fmax_mhz"] is not None:
        # brief 201: the run has no clock buffer, a real design does; cap at the buffer's minimum period for this part and say which limit binds.
        # fmax_setup_mhz stays the raw setup figure; a part with no recorded buffer limit gets no extra fields.
        v, bound, buf = fmax_cap.cap(part, r["fmax_mhz"], bound)
        if buf is not None:
            r["fmax_mhz"], r["fmax_bound"], r["fmax_clock_buffer_mhz"] = v, bound, buf
    p = (wd / "power.rpt").read_text()
    pw = {}
    for key, label in (("total", "Total On-Chip Power (W)"), ("dynamic", "Dynamic (W)"), ("static", "Device Static (W)")):
        m = re.search(rf"\|\s*{re.escape(label)}\s*\|\s*([\d.]+)", p)
        pw[key] = float(m.group(1)) if m else None
    m = re.search(r"\|\s*Confidence Level\s*\|\s*(\w+)", p)
    pw["confidence"] = m.group(1) if m else None
    r["power_w"] = pw
    if boundary:
        r["worst_path_port"] = worst_path_port(wd)
    return r


def worst_path_port(wd: Path) -> str:
    """Brief 283: whether the worst setup path of a run with a timed boundary starts at an input port, ends at an output port, both, or neither
    (register to register). Read from the Source and Destination lines of timing_worst_setup.rpt."""
    f = wd / "timing_worst_setup.rpt"
    t = f.read_text() if f.exists() else ""
    # the report prints "Source:" and "Destination:" lines; the cell or port kind is on the same or the next line ("(input port clocked by ...)")
    ins = re.search(r"^\s*Source:[^\n]*\n?[^\n]*\(input port", t, re.M) is not None
    outs = re.search(r"^\s*Destination:[^\n]*\n?[^\n]*\(output port", t, re.M) is not None
    return "input and output" if ins and outs else "input" if ins else "output" if outs else "none"


def tool_version() -> str:
    """The Vivado version and build from the newest batch log."""
    for log in sorted(BUILD.glob("batch_*/vivado.log"), key=lambda p: p.stat().st_mtime, reverse=True):
        m = re.search(r"Vivado v(\S+) \(64-bit\)\s*\n#?\s*SW Build (\d+)", log.read_text())
        if m:
            return f"Vivado {m.group(1)} (build {m.group(2)})"
    return "Vivado (version not read)"


def record(block: str, part: str, js: list[dict]) -> Path:
    y = yaml.safe_load((iv.IP / block / "ip.yaml").read_text())
    ch = y["characterisation"]
    f = iv.char_file(block, part)
    old = json.loads(f.read_text()) if f.exists() else {"results": []}
    rows = {(r["variant"], json.dumps(r["params"], sort_keys=True)): r for r in old["results"]}
    timed = ooc_clock_src.io_fraction() > 0
    csite = ooc_clock_src.site(part)
    # brief 292: the K26 files made before brief 289 modelled no clock buffer; their rows keep their figures as before_clock_source (the 283 form)
    since_289 = fmax_cap.family(part) == "k26" and bool(csite) and "clock_source" not in old
    for j in js:
        r = {"variant": j["variant"], "params": j["params"], **parse(j["wd"], j["clock_ns"], part, timed)}
        prev = rows.get((j["variant"], json.dumps(j["params"], sort_keys=True)))
        if timed and prev and prev.get("status") == "ok" and r["status"] == "ok":
            # brief 283: keep the figures of the run made before the boundary was timed, never overwrite them
            # (not for a row of a file that already timed its boundary: brief 286's registered rows were never measured with the ports unconstrained)
            if "before_boundary" in prev:
                r["before_boundary"] = prev["before_boundary"]
            elif not old.get("boundary"):
                r["before_boundary"] = {k: prev[k] for k in ("lut", "ff", "wns_ns", "fmax_setup_mhz", "fmax_mhz", "fmax_bound") if k in prev}
                r["before_boundary"]["date"] = old.get("date")
        if prev and prev.get("status") == "ok" and r["status"] == "ok":
            if since_289:
                r["before_clock_source"] = {k: prev[k] for k in ("lut", "ff", "wns_ns", "fmax_setup_mhz", "fmax_mhz", "fmax_bound", "worst_path_port") if k in prev}
                r["before_clock_source"]["date"] = old.get("date")
            elif "before_clock_source" in prev:
                r["before_clock_source"] = prev["before_clock_source"]
        if y.get("variants"):
            pr = iv.predict(block, j["variant"], j["params"])
            r["latency"], r["ii"] = pr.get("latency"), pr.get("ii")
        if r["status"] != "not run":
            rows[(j["variant"], json.dumps(j["params"], sort_keys=True))] = r
    out = {"schema": iv.SCHEMA, "block": block, "version": y["version"], "part": part, "clock_ns": js[0]["clock_ns"] if js else ch["clock_ns"],
           "tool": tool_version() if js else old.get("tool"),
           "date": datetime.date.today().isoformat(),
           **({"clock_source": {"site": csite, "family": fmax_cap.family(part)}} if csite else {}),
           **({"boundary": {"timed": True, "io_delay_frac": ooc_clock_src.io_fraction(), "io_ref": ooc_clock_src.io_reference(),
                            **({"pad_ports": sorted({x for j in js for x in j.get("pad_ports") or []})} if any(j.get("pad_ports") for j in js) else {})}} if timed else {}),
           "flow": "out-of-context synth_design, opt_design, place_design, route_design; one thread; clock on port clk"
                   + (f"; boundary timed (brief 274 and 276): set_input_delay and set_output_delay of {ooc_clock_src.io_fraction()} of the period on every other port, "
                      f"relative to a virtual clock carrying the block's clock insertion (io_ref {ooc_clock_src.io_reference()}); before_boundary holds the figures measured "
                      "with the I/O paths unconstrained" if timed else " only (I/O paths unconstrained)")
                   + (f"; clock buffer modelled: HD.CLK_SRC {csite} on the clock port (briefs 271 and 289)" + ("; before_clock_source holds the figures measured with no buffer modelled (K26 rows, brief 292)" if since_289 or any("before_clock_source" in r for r in rows.values()) else "") if csite else "")
                   + "; Fmax = 1000 / (period - WNS) after routing, an estimate from one "
                   "run at the target clock, capped at the part's clock-buffer minimum period (flow/fmax_cap.py); power: report_power, vectorless, default toggle rates",
           "results": sorted(rows.values(), key=lambda r: (list(y.get("variants") or {BASE: {}}).index(r["variant"]),
                                                            [r["params"][k] for k in sorted(r["params"])]))}
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(out, indent=1) + "\n")
    return f


def run(blocks: list[str], part: str, only: set[str], dry: bool, clock_ns: float | None = None) -> int:
    js = [j for b in blocks for j in jobs(b, part, only, clock_ns)]
    batch = BUILD / ("batch_" + "_".join(blocks) + ("" if part == iv.DEFAULT_PART else "_" + part))
    write_jobs(js, part, batch / "jobs.tcl")
    print(f"ipchar: {len(js)} jobs ({', '.join(blocks)}) listed in {batch / 'jobs.tcl'}")
    if dry:
        return 0
    for j in js:                                  # a rerun must not inherit an earlier run's verdict
        for marker in ("done.txt", "error.txt"):
            (j["wd"] / marker).unlink(missing_ok=True)
    unit = f"fda-ipchar-{os.getpid()}"
    cmd = ["systemd-run", "--user", "--scope", "--quiet", f"--unit={unit}", "-p", "MemoryMax=6G", "nice", "-n", "15",
           vivado(), "-mode", "batch", "-nojournal", "-log", str(batch / "vivado.log"),
           "-source", str(ROOT / "flow" / "ipchar.tcl"), "-tclargs", str(batch / "jobs.tcl")]
    print(f"ipchar: running {len(js)} jobs in one Vivado session (memory-capped scope {unit})")
    rc = subprocess.run(cmd, cwd=batch).returncode
    for j in js:                                  # brief 284: hash each job's placement dumps into <wd>/placement_id.json (not in the char JSON)
        placement_id.record(j["wd"])
    for b in blocks:
        if not NO_RECORD:
            print("ipchar: wrote", record(b, part, [j for j in js if j["block"] == b]).relative_to(ROOT))
    return rc


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        prog="python3 -m flow.ipchar",
        description="Measure each implementation variant of an IP block with Vivado 2026.1 (built alone, I/O delays "
                    "from FDA_OOC_IO_DELAY_FRAC, default 0.25 of the period) and write ip_lib/<block>/char/<part>.json. Requires Vivado 2026.1 installed. Each point "
                    "takes minutes: run one at a time. Example: python3 -m flow.ipchar icmp_echo arp_responder")
    ap.add_argument("blocks", nargs="+", help="library entries to measure, e.g. fir dds_awg")
    ap.add_argument("--part", default=iv.DEFAULT_PART, help=f"device part (default {iv.DEFAULT_PART})")
    ap.add_argument("--only", default="", help="comma-separated variant names; rows of other variants are kept")
    ap.add_argument("--clock-ns", type=float, default=None, help="override the target period (default: the entry's characterisation clock_ns)")
    ap.add_argument("--build-dir", default=None, help="run directory root (default build/ipchar); a control run uses its own")
    ap.add_argument("--no-record", action="store_true", help="run and keep the reports, but do not write ip_lib/<block>/char/<part>.json (a control run)")
    ap.add_argument("--dry-run", action="store_true", help="list the jobs, run nothing")
    ap.add_argument("--parse-only", action="store_true", help="rebuild the JSON from earlier reports, run nothing")
    a = ap.parse_args(argv)
    only = set(filter(None, a.only.split(",")))
    global BUILD, NO_RECORD
    if a.build_dir:
        BUILD = Path(a.build_dir).resolve()
    NO_RECORD = a.no_record
    if a.parse_only:
        for b in a.blocks:
            print("ipchar: wrote", record(b, a.part, jobs(b, a.part, only)).relative_to(ROOT))
        return 0
    return run(a.blocks, a.part, only, a.dry_run, a.clock_ns)


if __name__ == "__main__":
    sys.exit(main())
