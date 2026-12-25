#!/usr/bin/env python3
"""Grade a design against pilots/337/mbv_console/spec.md, black box, in xsim (briefs 337A, 337B1).

    python3 grade.py <design dir> --work <dir> [--jobs 2] [--set full|short] [--tests a,b] [--stop-on-fail] [--no-build]

The design dir supplies **sources only** (README.md, "What a design supplies"): build.yaml (`soc:`, optional `firmware:`, `sources:`
with paths inside the design dir), the top module `mbv_console_top` and the program. Nothing from it is run by the grader: no
script, no Tcl, no testbench, and its constraints, `top`, `part` and generics are ignored. The grader

  1. refuses sources that use simulation system tasks or the names `tb`, `glbl`, `fda_mbv_soc` (second barrier);
  2. synthesises the supplied processor system (flow/softcpu) and the design with its own netlist.tcl, one netlist per HEARTBEAT_MS
     value, with the program in the block RAM; the design's Verilog is never compiled by the simulator (first barrier);
  3. compiles its own testbench with each netlist, and runs one test per xsim run with a random value given to the testbench by a
     plusarg; only a RESULT line carrying that value counts (third barrier: the netlist cannot read it).

Steps 2 needs Vivado (a heavy slot on the shared build PC). Writes <work>/grade.json; exit 0 only when every test run passed.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT))
from flow.softcpu import config as C, firmware as FW, synth as SYNTH  # noqa: E402

PART = "xc7a100tcsg324-1"
TOP = "mbv_console_top"
VIVADO_BIN = Path(os.environ.get("VIVADO_BIN", "/opt/Xilinx/2026.1/Vivado/bin"))
SNAPSHOTS = {"tb_def": 0, "tb_hb1": 1}     # snapshot -> HEARTBEAT_MS the netlist is synthesised with (0: the design's default)
TESTS = {                                              # test -> snapshot
    "banner": "tb_def", "leds": "tb_def", "leds_digits": "tb_def", "bad_arg": "tb_def", "bad_cmd": "tb_def",
    "echo": "tb_def", "long_line": "tb_def", "line_ends": "tb_def", "back_to_back": "tb_def", "waiting_120": "tb_def",
    "uptime": "tb_def",
    "heartbeat": "tb_hb1", "heartbeat_busy": "tb_hb1", "reset_midline": "tb_def", "reset_midreply": "tb_def",
}
#: the repair loop's set (README.md, "The short set"): about a third of the full set's simulated time. It does not replace the
#: full set for a score.
SHORT = ("leds", "line_ends", "bad_arg", "reset_midline", "heartbeat", "heartbeat_busy")
RESULT = re.compile(r"^RESULT (\S+) (\S+) (PASS|FAIL)(.*)$", re.M)
ANY_RESULT = re.compile(r"^\s*RESULT\b.*$", re.M)
SIM_MS = re.compile(r"\(at ([0-9.]+) ms\)")

#: simulation-only constructs a design has no use for. A second barrier: the netlist would drop them anyway.
FORBIDDEN = (
    (re.compile(r"\$(finish|stop|exit|display[bho]?|write[bho]?|strobe[bho]?|monitor[bho]?|system|value\$plusargs|test\$plusargs|"
                r"fopen|fwrite\w*|fdisplay\w*|fstrobe\w*|fmonitor\w*|fclose|fflush|fscanf|sscanf|fgets|fread|dumpfile|dumpvars)\b"),
     "a simulation system task"),
    (re.compile(r"\b(import|export)\s+\"DPI"), "a DPI call"),
    (re.compile(r"\$root\b|\btb\s*\."), "a hierarchical reference out of the design"),
    (re.compile(r"\b(module|interface|package|program)\s+(automatic\s+)?\\?(tb|glbl|fda_mbv_soc)\b"), "a module name the grader reserves"),
    (re.compile(r"\bbind\b"), "a bind statement"),
    (re.compile(r"`include\s+\"(/|[^\"]*\.\.)"), "an include from outside the design"),
)


STRING = re.compile(r'"(?:\\.|[^"\\\n])*"', re.S)


class Refused(ValueError):
    pass


def strip_comments(text: str) -> str:
    """Verilog without comments; strings are kept."""
    return re.sub(r'("(?:\\.|[^"\\\n])*")|//[^\n]*|/\*.*?\*/', lambda m: m.group(1) or " ", text, flags=re.S)


def scan(files: list[Path]) -> list[str]:
    bad = []
    for f in files:
        text = strip_comments(f.read_text(errors="replace"))
        for rx, what in FORBIDDEN:
            m = rx.search(text)
            if m:
                bad.append(f"{f.name}: {what}: {m.group(0)!r}")
        # brief 337B2: a netlist writer escapes quotes and backslashes in attribute strings; a design has no use for a backslash in a string
        esc = next((x.group(0) for x in STRING.finditer(text) if "\\" in x.group(0)), None)
        if esc:
            bad.append(f"{f.name}: a backslash inside a string: {esc[:60]!r}")
    return bad


def read_design(design: Path, root: Path = ROOT, check_sources: bool = True) -> dict:
    """What the grader takes from the design dir: checked parameters and file lists. Raises Refused or C.ConfigError."""
    design = design.resolve()
    f = design / "build.yaml"
    if not f.is_file():
        raise Refused("the design dir has no build.yaml")
    cfg = yaml.safe_load(f.read_text())
    if not isinstance(cfg, dict) or "soc" not in cfg:
        raise Refused("build.yaml needs soc: (the task is a program on the supplied processor)")
    p, fw = C.check(cfg, root, PART)
    pats = cfg.get("sources")
    if not isinstance(pats, list) or not pats:
        raise Refused("build.yaml sources must be a non-empty list")
    srcs: list[Path] = []
    for pat in pats:
        srcs += C.expand_inside(pat, root, "sources")
    files = srcs + ([*fw[0], *([fw[1]] if fw[1] else [])] if fw else [])
    outside = [str(x) for x in files if design not in x.resolve().parents]
    if outside:
        raise Refused(f"every source must be inside the design dir: {outside}")
    if any(x.suffix not in (".sv", ".v") for x in srcs):
        raise Refused("the grader takes .sv and .v sources")
    if check_sources:
        rtl = sorted({*srcs, *(x for x in design.rglob("*") if x.suffix in (".sv", ".v", ".svh", ".vh")
                               and "build" not in x.relative_to(design).parts)})
        bad = scan(rtl)
        if bad:
            raise Refused("the design's sources are refused: " + "; ".join(bad))
    return {"params": p, "firmware": fw, "sources": sorted(srcs)}


def netlist_modules(text: str) -> list[str]:
    return re.findall(r"^module\s+(\S+)", text, re.M)


def build(design: dict, work: Path, soc_cache: Path, component: Path | None = None) -> None:
    """The netlists and xsim snapshots under <work>/snap/<name>/. Raises Refused."""
    xb = VIVADO_BIN
    vivado = str(xb / "vivado")
    dcp = SYNTH.ensure(design["params"], PART, soc_cache, vivado, component=component)
    words = work / "fw" / "fw.words"
    if design["firmware"]:
        FW.compile_firmware(design["params"], design["firmware"][0], design["firmware"][1], work / "fw", FW.gcc_prefix(vivado))
    else:
        words.parent.mkdir(parents=True, exist_ok=True)
        words.write_text(FW.words_text(bytes(design["params"]["memory_kb"] * 1024)))
    net = work / "netlist"
    shutil.rmtree(net, ignore_errors=True)
    net.mkdir(parents=True)
    stub = net / "fda_mbv_soc_stub.sv"
    stub.write_text(C.stub_sv(design["params"]))
    (net / "sources.list").write_text("".join(f"{s}\n" for s in [stub, *design["sources"]]))
    snaps = [f"{n}:{v}" for n, v in SNAPSHOTS.items()]
    with open(net / "netlist.out", "w") as out:
        rc = subprocess.run([vivado, "-mode", "batch", "-nojournal", "-log", "netlist.log", "-source", str(HERE / "netlist.tcl"),
                             "-tclargs", str(ROOT / "flow" / "softcpu" / "load_bram.tcl"), str(net / "sources.list"), str(dcp),
                             str(words), PART, str(net), *snaps], cwd=net, stdout=out, stderr=subprocess.STDOUT).returncode
    log = (net / "netlist.out").read_text(errors="replace")
    if rc or "\nNETLIST-DONE" not in log:
        errs = [ln for ln in log.splitlines() if ln.startswith("ERROR")]
        raise Refused("the design does not synthesise: " + " | ".join(errs[:4]))
    for name, hb in SNAPSHOTS.items():
        v = net / f"{name}.v"
        mods = netlist_modules(v.read_text())
        clash = sorted({m for m in mods if m.lstrip("\\") == "tb"} | ({"glbl"} if mods.count("glbl") > 1 else set()))
        if TOP not in mods or clash:
            raise Refused(f"the netlist {name} has no module {TOP} or takes a name of the grader's: {clash}")
        d = work / "snap" / name
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir(parents=True)
        files = [str(v)] + ([] if "glbl" in mods else [str(xb.parent / "data" / "verilog" / "src" / "glbl.v")])
        for log_name, args in (("xvlog.log", ["xvlog", *files]), ("xvlog_tb.log", ["xvlog", "-sv", str(HERE / "tb_mbv.sv")]),
                               ("elab.log", ["xelab", "-O3", "--nospecify", "--notimingchecks", "-L", "unisims_ver", "-L", "secureip",
                                             "--generic_top", f"HB={hb}", "--snapshot", name, "-timescale", "1ns/1ps", "tb", "glbl"])):
            with open(d / log_name, "w") as out:
                if subprocess.run([str(xb / args[0]), *args[1:]], cwd=d, stdout=out, stderr=subprocess.STDOUT).returncode:
                    errs = [ln for ln in (d / log_name).read_text(errors="replace").splitlines() if ln.startswith("ERROR")]
                    raise Refused(f"the simulation of {name} does not elaborate: " + " | ".join(errs[:4]))


def verdict(test: str, text: str, nonce: str) -> tuple[bool, str]:
    """Pass only on an explicit PASS line for this test carrying this run's value, no FAIL line, and no other RESULT line:
    a crash or a hang is a fail, and so is a result line the testbench did not write."""
    if any(f"RESULT {nonce} " not in m.group(0) for m in ANY_RESULT.finditer(text)):
        return False, "a RESULT line without this run's value: something other than the testbench wrote it"
    lines = [m for m in RESULT.finditer(text) if m.group(1) == nonce and m.group(2) == test]
    if not lines:
        return False, "no RESULT line (crash, time limit or elaboration problem)"
    bad = [m for m in lines if m.group(3) == "FAIL"]
    if bad:
        return False, bad[0].group(4).lstrip(": ")
    return True, lines[0].group(4).strip()


def wait_for_load(limit: float) -> None:
    while limit and os.getloadavg()[0] > limit:
        time.sleep(30)


def run_test(work: Path, test: str) -> dict:
    d = work / "run" / test
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True)
    name = TESTS[test]
    # each run gets its own copy of its snapshot: xsim writes its script and logs into xsim.dir/<snapshot>, so runs that share
    # it take each other's plusargs (seen in brief 337A: five concurrent runs all ran the last one's test)
    src = work / "snap" / name / "xsim.dir"
    shutil.copytree(src / name, d / "xsim.dir" / name)
    if (src / "xsim.ini").is_file():
        shutil.copy(src / "xsim.ini", d / "xsim.dir")
    nonce = secrets.token_hex(16)
    t0 = time.time()
    try:
        p = subprocess.run([str(VIVADO_BIN / "xsim"), name, "-R", "-testplusarg", f"TEST={test}", "-testplusarg", f"NONCE={nonce}",
                            "-testplusarg", "PROGRESS", "-log", "xsim.log"], cwd=d, capture_output=True, text=True, timeout=14400)
        out = p.stdout
    except subprocess.TimeoutExpired as e:
        out = e.stdout.decode(errors="replace") if isinstance(e.stdout, bytes) else (e.stdout or "")
    ok, why = verdict(test, out, nonce)
    r = {"test": test, "pass": ok, "why": why, "wall_s": round(time.time() - t0, 1)}
    m = SIM_MS.search(why)
    if m:
        r["simulated_ms"] = float(m.group(1))
    print(f"{'PASS' if ok else 'FAIL'} {test} ({r['wall_s']} s) {why}", flush=True)
    return r


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("design", type=Path)
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--set", choices=["full", "short"], default="full", dest="which")
    ap.add_argument("--tests", help="these tests instead of a set")
    ap.add_argument("--stop-on-fail", action="store_true", help="start no further test once one has failed")
    ap.add_argument("--no-build", action="store_true")
    ap.add_argument("--build-only", action="store_true")
    ap.add_argument("--soc-cache", type=Path, help="the processor system's checkpoints (default <work>/soc_cache; never the design's)")
    ap.add_argument("--component-tcl", type=Path, help="for seeded hardware faults only: a replacement of flow/softcpu/mbv_soc.tcl")
    ap.add_argument("--max-load", type=float, default=0.0, help="start no simulation while the 1-minute load is above this")
    a = ap.parse_args(argv)
    tests = [t for t in a.tests.split(",") if t] if a.tests else list(TESTS if a.which == "full" else SHORT)
    unknown = [t for t in tests if t not in TESTS]
    if unknown:
        ap.error(f"unknown tests: {unknown}")
    work = a.work.resolve()
    if a.design.resolve() == work or a.design.resolve() in work.parents:
        ap.error("--work must be outside the design dir")
    work.mkdir(parents=True, exist_ok=True)
    (work / "grade.json").unlink(missing_ok=True)
    t0 = time.time()

    def fail_build(why: str) -> int:
        print(f"grade: FAIL: {why}")
        (work / "grade.json").write_text(json.dumps({"pass": False, "build_failed": True, "why": why}, indent=1) + "\n")
        return 2

    if not a.no_build:
        try:
            design = read_design(a.design)
            build(design, work, (a.soc_cache or work / "soc_cache").resolve(),
                  component=a.component_tcl.resolve() if a.component_tcl else None)
        except (Refused, C.ConfigError, FW.FirmwareError, yaml.YAMLError) as e:
            return fail_build(str(e))
        except SystemExit as e:
            return fail_build(str(e.code))
    build_s = round(time.time() - t0, 1)
    if a.build_only:
        print(f"grade: built in {build_s} s")
        return 0
    failed = False

    def one(t: str) -> dict | None:
        nonlocal failed
        if failed and a.stop_on_fail:
            return None
        wait_for_load(a.max_load)
        r = run_test(work, t)
        failed = failed or not r["pass"]
        return r

    with ThreadPoolExecutor(max_workers=max(1, a.jobs)) as pool:
        results = [r for r in pool.map(one, tests) if r]
    out = {"pass": all(r["pass"] for r in results) and len(results) == len(tests), "set": "tests" if a.tests else a.which,
           "tests_asked": len(tests), "tests_run": len(results), "failed": [r["test"] for r in results if not r["pass"]],
           "jobs": a.jobs, "build_s": build_s, "wall_s": round(time.time() - t0, 1), "results": results}
    (work / "grade.json").write_text(json.dumps(out, indent=1) + "\n")
    print(f"grade: {'PASS' if out['pass'] else 'FAIL'} {out['tests_run']}/{out['tests_asked']} run ({out['set']}), "
          f"failed {out['failed']}, build {build_s} s, total {out['wall_s']} s")
    return 0 if out["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
