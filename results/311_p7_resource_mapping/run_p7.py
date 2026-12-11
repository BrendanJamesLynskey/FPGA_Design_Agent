#!/usr/bin/env python3
"""Brief 311 stage B: out-of-context Vivado runs of every mapping at two clocks, and the parsing of the records.

    python3 results/311_p7_resource_mapping/run_p7.py list
    python3 results/311_p7_resource_mapping/run_p7.py run   [--clock 2.0] [--only name,name] # takes a heavy slot (prefix 311), one Vivado session at a time
    python3 results/311_p7_resource_mapping/run_p7.py parse                                   # rebuild data/measured.json from the run directories

Clocks: 2.0 ns (the target; 500 MHz) and 1.25 ns (a stress run for the highest clean clock; faster than the clock buffer allows, 1.379 ns). Fmax is
min(setup-derived estimate, slice minimum period, clock-buffer limit) as in results/185_dsp_slices/run_dsp.py (flow.ipchar.parse + flow.fmax_cap).
Run directories: build/311/run/<clock>/<name>/ (not committed); small evidence files are copied to results/311_p7_resource_mapping/raw/<name>_<clock>/.
"""
import argparse, datetime, json, re, shutil, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from flow import ipchar  # noqa: E402

HANDOFF = Path("/home/brendan/Claude_sandbox/_handoff")
WORK = ROOT / "build" / "311" / "run"
PART = "xck26-sfvc784-2LV-c"
CLOCKS = {"2.0": 2.0, "1.25": 1.25}
PEAK_G = 4
PREFIX = "311"
ATTR_RE = re.compile(r"ram_style|rom_style|use_dsp|shreg_extract|RAM_STYLE|ROM_STYLE|USE_DSP|SHREG|attribute", re.I)


def variants():
    return json.loads((HERE / "variants.json").read_text())


def write_jobs(vs, clk, path):
    srcs = sorted({str(HERE / "rtl" / f"{v['name']}{s}.sv") for v in vs for s in ("", "_ooc")})
    lines = [f"set p7(part) {PART}", "set p7(sources) {" + " ".join(srcs) + "}", "set p7(jobs) {}"]
    for v in vs:
        lines.append(f"lappend p7(jobs) {{{v['name']} {v['name']}_ooc {WORK / clk / v['name']} {CLOCKS[clk]}}}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n")


def per_design_sources(v):
    return [str(HERE / "rtl" / f"{v['name']}.sv"), str(HERE / "rtl" / f"{v['name']}_ooc.sv")]


def run(clk, only):
    vs = [v for v in variants() if not only or v["name"] in only]
    for v in vs:                                   # one job per Vivado design: sources differ, so each gets its own job file (only its two files read)
        pass
    batch = WORK / clk / "_batch"
    batch.mkdir(parents=True, exist_ok=True)
    rc_all = 0
    for v in vs:
        wd = WORK / clk / v["name"]
        for m in ("done.txt", "error.txt"):
            (wd / m).unlink(missing_ok=True)
        jf = batch / f"{v['name']}.tcl"
        jf.write_text(f"set p7(part) {PART}\nset p7(sources) {{{' '.join(per_design_sources(v))}}}\nset p7(jobs) {{}}\n"
                      f"lappend p7(jobs) {{{v['name']} {v['name']}_ooc {wd} {CLOCKS[clk]}}}\n")
        unit = f"fda-311-{v['name']}-{clk.replace('.', '')}-{int(time.time())}"
        cmd = ["systemd-run", "--user", "--scope", "--quiet", f"--unit={unit}", "-p", f"MemoryMax={PEAK_G + 2}G", "nice", "-n", "15",
               ipchar.vivado(), "-mode", "batch", "-nojournal", "-log", str(wd.parent / "_batch" / f"{v['name']}.log"),
               "-source", str(HERE / "p7_char.tcl"), "-tclargs", str(jf)]
        t0 = time.time()
        rc = subprocess.run(cmd, cwd=batch, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode
        print(f"{v['name']} @{clk}: exit {rc} {int(time.time() - t0)} s", flush=True)
        rc_all |= rc
    parse()
    return rc_all


def prim(txt, name):
    m = re.search(rf"^\|\s*{re.escape(name)}\s*\|\s*(\d+)\s*\|", txt, re.M)
    return int(m.group(1)) if m else 0


def parse():
    rows = []
    for v in variants():
        for clk, ns in CLOCKS.items():
            wd = WORK / clk / v["name"]
            if not ((wd / "done.txt").exists() or (wd / "error.txt").exists()):
                continue
            r = ipchar.parse(wd, ns, PART)
            r.update({"name": v["name"], "clock": clk, "clock_ns": ns})
            if r["status"] == "ok":
                u = (wd / "utilization.rpt").read_text()
                r["uram"] = prim(u, "URAM") or prim(u, "URAM288") or (ipchar._row(u, "URAM") or 0)
                r["dsp"] = r.get("dsp") or 0
                r["lutram"] = r.get("lutram") or 0
                r["srl"] = r.get("srl") or 0
                r["bram_tiles"] = r.get("bram_tiles") or 0
                r["runtime_s"] = int((wd / "done.txt").read_text().strip())
                r["ff_design"] = r["ff"] - v["wrapper_ffs"]
                ts = (wd / "timing_summary.rpt").read_text()
                mp = [float(m.group(1)) for m in re.finditer(r"^Min Period\s+\S+\s+\S+\s+\S+\s+([\d.]+)\s+[\d.]+\s+-?[\d.]+", ts, re.M)]
                r["min_period_required_ns"] = max(mp, default=None)
                r["min_period_mhz"] = round(1000 / max(mp), 1) if mp else None
                dst = HERE / "raw" / f"{v['name']}_{clk}"
                dst.mkdir(parents=True, exist_ok=True)
                for fn in ("utilization.rpt", "timing_worst_setup.rpt", "power.rpt"):
                    shutil.copy(wd / fn, dst / fn)
                (dst / "timing_summary_head.txt").write_text("\n".join(ts.splitlines()[:60]) + "\n")
                lg = WORK / clk / "_batch" / f"{v['name']}.log"
                if lg.exists():
                    kw = re.compile(r"Mapping Report|User Attribute|\bAuto\b|ignor|attribute|shreg|SRL|ram_style|rom_style|use_dsp|DSP Report|URAM|Block RAM|RAMB|Extracted|Synth 8-(3|5)\d{3}", re.I)
                    lines = [l.rstrip() for l in lg.read_text(errors="replace").splitlines() if kw.search(l) and "Route 35" not in l and "Multithreading" not in l]
                    seen, uniq = set(), []
                    for l in lines:
                        if l not in seen:
                            seen.add(l); uniq.append(l)
                    lines = uniq
                    (dst / "synth_messages.txt").write_text("\n".join(lines[:300]) + "\n")
                    pat = re.compile(r"Synth 8-(6849|12183|7082)|^\|\S+ +\| \S+ +\| (User Attribute|Implied) |^\|\S+ +\| \S+ +\| (User|Auto) ", re.I)
                    fl = []
                    for l in lg.read_text(errors="replace").splitlines():
                        if pat.search(l):
                            l = re.sub(r"\[[^]]*\.sv:\d+\]", "", l).rstrip()
                            if l not in fl:
                                fl.append(l)
                    (dst / "attribute_findings.txt").write_text("\n".join(fl) + "\n")
                    r["attribute_messages"] = len([l for l in lines if re.search(r"ignor|attribute", l, re.I)])
            rows.append(r)
    out = {"schema": "fda-311/measured/1", "part": PART, "date": datetime.date.today().isoformat(), "rows": rows}
    d = HERE / "data"; d.mkdir(exist_ok=True)
    (d / "measured.json").write_text(json.dumps(out, indent=1) + "\n")
    print("wrote data/measured.json", len(rows), "rows")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["list", "run", "parse"])
    ap.add_argument("--clock", default="2.0")
    ap.add_argument("--only", default="")
    a = ap.parse_args()
    if a.cmd == "list":
        for v in variants():
            print(v["name"])
        return 0
    if a.cmd == "parse":
        parse()
        return 0
    return run(a.clock, set(filter(None, a.only.split(","))))


if __name__ == "__main__":
    sys.exit(main())
