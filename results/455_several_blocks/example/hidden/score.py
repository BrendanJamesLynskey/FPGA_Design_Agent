#!/usr/bin/env python3
"""Runs the hidden tests on a folder of RTL under Icarus: score.py <rtl folder> <json> [name]. No model, no judgement: the figures are the tests'."""
import json, os, shutil, sys, tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
HERE = Path(__file__).resolve().parent


def score(rtl: Path, name: str = "design") -> dict:
    from cocotb_tools.runner import get_runner
    files = sorted(p for p in Path(rtl).rglob("*") if p.suffix in (".sv", ".v"))
    inc = sorted({p.parent for p in Path(rtl).rglob("*") if p.suffix in (".svh", ".vh")})
    pk = [p for p in files if "endpackage" in p.read_text()]
    files = pk + [p for p in files if p not in pk]
    build = Path(tempfile.mkdtemp(prefix="score455_"))
    os.environ["PYTHONPATH"] = str(HERE)
    try:
        r = get_runner("icarus")
        r.build(sources=files, includes=inc, hdl_toplevel="knit_feeder", build_dir=build, always=True, build_args=["-g2012"], timescale=("1ns", "1ps"), log_file=str(build / "build.log"))
        xml = r.test(hdl_toplevel="knit_feeder", test_module="test_hidden", build_dir=build, test_dir=build, results_xml=str(build / "r.xml"), log_file=str(build / "sim.log"), extra_env={"PYTHONPATH": str(HERE)})
        cases = {c.get("name"): (None if c.find("failure") is None and c.find("error") is None else "failed") for c in ET.parse(xml).getroot().iter("testcase")}
        log = (build / "sim.log").read_text()
        why = [x.strip()[:300] for x in log.splitlines() if "AssertionError" in x]
        return {"name": name, "pass": bool(cases) and not any(cases.values()), "tests": {k: v is None for k, v in cases.items()}, "why": why}
    except BaseException as e:                                              # a design that does not build or crashes scores nothing
        b = build / "build.log"
        return {"name": name, "pass": False, "tests": {}, "design_fault": "does not build or run", "why": [f"{type(e).__name__}: {e}"[:300], (b.read_text()[-600:] if b.is_file() else "")]}
    finally:
        shutil.rmtree(build, ignore_errors=True)


if __name__ == "__main__":
    res = score(Path(sys.argv[1]), sys.argv[3] if len(sys.argv) > 3 else "design")
    Path(sys.argv[2]).write_text(json.dumps(res, indent=1) + "\n")
    print(res["name"], sum(res["tests"].values()), "of", len(res["tests"]), "failed:", ", ".join(k for k, v in res["tests"].items() if not v) or "none")
