"""ip_lib/ce_sync under cocotb + Icarus Verilog 12 against ip_lib/ce_sync/model.py at several (W, STAGES, M), and the elaboration guards.
HIL_RTL_CE_SYNC points the tests at a seeded-fault copy of rtl/ (hil/ip_faults.py --blocks ce_sync)."""
from __future__ import annotations

import os
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
from cocotb_tools.runner import get_runner

ROOT = Path(__file__).resolve().parents[3]
BLOCK = ROOT / "ip_lib" / "ce_sync"
TB = BLOCK / "tb"
BUILD = Path(os.environ.get("HIL_BUILD", ROOT / "build" / "hil_ip"))
POINTS = [(1, 2, 2), (1, 3, 2), (4, 2, 3), (1, 2, 1), (2, 4, 4), (1, 2, 5)]      # (W, STAGES, M)


def rtl_dir() -> Path:
    return Path(os.environ.get("HIL_RTL_CE_SYNC", BLOCK / "rtl"))


@pytest.mark.parametrize("w,stages,m", POINTS)
def test_point(w, stages, m):
    build = BUILD / f"ce_sync_{w}_{stages}_{m}"
    r = get_runner("icarus")
    srcs = sorted(str(f) for f in rtl_dir().glob("*.sv"))
    params = {"W": w, "STAGES": stages, "M": m}
    r.build(sources=srcs, hdl_toplevel="ce_sync", parameters=params, build_dir=build, timescale=("1ns", "1ps"), always=True, build_args=["-g2012"])
    env = {"PYTHONPATH": os.pathsep.join([str(ROOT), str(TB), os.environ.get("PYTHONPATH", "")]),
           "CS_W": str(w), "CS_STAGES": str(stages), "CS_M": str(m), **({"CS_RECORD": os.environ["CS_RECORD"]} if "CS_RECORD" in os.environ else {})}
    res = r.test(test_module="ce_sync_cocotb", hdl_toplevel="ce_sync", build_dir=build, test_dir=TB, parameters=params, extra_env=env,
                 results_xml=str(build / "results.xml"), log_file=build / "sim.log", timescale=("1ns", "1ps"))
    cases = list(ET.parse(res).getroot().iter("testcase"))
    bad = [c.get("name") for c in cases if c.find("failure") is not None or c.find("error") is not None]
    assert len(cases) == 5 and not bad, f"ce_sync W={w} STAGES={stages} M={m}: failed {bad} (log {build / 'sim.log'})"


@pytest.mark.parametrize("param,value", [("W", 0), ("W", 65), ("STAGES", 1), ("STAGES", 9), ("M", 0), ("M", 17)])
def test_guard_rejects_out_of_space(param, value):
    vvp = BUILD / f"guard_ce_sync_{param}_{value}.vvp"
    vvp.parent.mkdir(parents=True, exist_ok=True)
    srcs = sorted(str(f) for f in rtl_dir().glob("*.sv"))
    r = subprocess.run(["iverilog", "-g2012", "-o", str(vvp), "-s", "ce_sync", f"-Pce_sync.{param}={value}", *srcs], capture_output=True, text=True)
    if r.returncode != 0:                      # a value so far out that the code does not elaborate (W = 0) is rejected too
        return
    out = subprocess.run(["vvp", str(vvp)], capture_output=True, text=True)
    assert "ERROR" in out.stdout and "ce_sync:" in out.stdout, f"{param}={value} was accepted: {out.stdout}"
