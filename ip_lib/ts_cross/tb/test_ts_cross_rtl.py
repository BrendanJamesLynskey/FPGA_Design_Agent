"""ip_lib/ts_cross under cocotb + Icarus Verilog 12 (brief 252). The bench measures the error of time_o against the simulation time across a destination clock offset and under
flow/cdc_inject.py's delay model; HIL_RTL_TS_CROSS points the tests at a seeded-fault copy of rtl/ (hil/ip_faults.py --blocks ts_cross)."""
from __future__ import annotations

import os
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
from cocotb_tools.runner import get_runner

from ip_lib.ts_cross import model

ROOT = Path(__file__).resolve().parents[3]
BLOCK = ROOT / "ip_lib" / "ts_cross"
TB = BLOCK / "tb"
BUILD = Path(os.environ.get("HIL_BUILD", ROOT / "build" / "hil_ip"))
DST_NOM_FS = 6206060
POINTS = [  # (stages, astages, ppm, upd source clocks, inject seed or None)
    (2, 2, 0, 200, None), (2, 2, 100, 200, None), (2, 2, -100, 400, None), (3, 2, 50, 300, None), (2, 3, 0, 150, None),
    (2, 2, 100, 200, 1), (2, 2, -100, 400, 2), (3, 2, 50, 300, 3), (4, 4, 20, 600, 4),
]


def rtl_dir() -> Path:
    return Path(os.environ.get("HIL_RTL_TS_CROSS", BLOCK / "rtl"))


def build_and_run(tag: str, stages: int, astages: int, ppm: float, upd: int, seed: int | None, extra_env: dict | None = None):
    build = BUILD / f"ts_cross_{tag}"
    srcs = [str(f) for f in sorted(rtl_dir().glob("*.sv"))]
    params = {"STAGES": stages, "ASTAGES": astages, "INC": model.inc_for(DST_NOM_FS / 1000, 16)}
    plus: list[str] = []
    if seed is not None:                                          # the delay model: rewrite the ASYNC_REG first stages (flow/cdc_inject.py)
        from flow import cdc_inject
        srcs, plus, _ = cdc_inject.prepare([Path(s) for s in srcs], build / "inj", seed)
        srcs = [str(s) for s in srcs]
    r = get_runner("icarus")
    r.build(sources=srcs, hdl_toplevel="ts_cross", parameters=params, build_dir=build, timescale=("1ns", "1fs"), always=True, build_args=["-g2012"])
    env = {"PYTHONPATH": os.pathsep.join([str(ROOT), str(TB), os.environ.get("PYTHONPATH", "")]), "TS_STAGES": str(stages), "TS_ASTAGES": str(astages), "TS_PPM": str(ppm),
           "TS_UPD": str(upd), "TS_DST_NOM_FS": str(DST_NOM_FS), **({"FDA_CDC_INJECT_SEED": str(seed)} if seed is not None else {}), **(extra_env or {})}
    res = r.test(test_module="ts_cross_cocotb", hdl_toplevel="ts_cross", build_dir=build, test_dir=TB, parameters=params, extra_env=env, plusargs=plus,
                 results_xml=str(build / "results.xml"), log_file=build / "sim.log", timescale=("1ns", "1fs"))
    cases = list(ET.parse(res).getroot().iter("testcase"))
    bad = [c.get("name") for c in cases if c.find("failure") is not None or c.find("error") is not None]
    return cases, bad, build


def _id(p):
    stages, astages, ppm, upd, seed = p
    return f"s{stages}a{astages}p{str(ppm).replace('-', 'm')}u{upd}i{'none' if seed is None else seed}"


@pytest.mark.parametrize("stages,astages,ppm,upd,seed", POINTS, ids=[_id(p) for p in POINTS])
def test_point(stages, astages, ppm, upd, seed):
    tag = f"{stages}_{astages}_{ppm}_{upd}_{seed}".replace("-", "m")
    cases, bad, build = build_and_run(tag, stages, astages, ppm, upd, seed, {**({"TS_RECORD": os.environ["TS_RECORD"]} if "TS_RECORD" in os.environ else {})})
    assert len(cases) == 3 and not bad, f"ts_cross STAGES={stages} ASTAGES={astages} ppm={ppm} upd={upd} seed={seed}: failed {bad} (log {build / 'sim.log'})"


@pytest.mark.parametrize("param,value", [("W", 7), ("W", 65), ("F", 25), ("STAGES", 1), ("STAGES", 5), ("ASTAGES", 1), ("ASTAGES", 5)])
def test_guard_rejects_out_of_space(param, value):
    vvp = BUILD / f"guard_ts_cross_{param}_{value}.vvp"
    vvp.parent.mkdir(parents=True, exist_ok=True)
    srcs = sorted(str(f) for f in rtl_dir().glob("*.sv"))
    r = subprocess.run(["iverilog", "-g2012", "-o", str(vvp), "-s", "ts_cross", f"-Pts_cross.{param}={value}", *srcs], capture_output=True, text=True)
    if r.returncode != 0:
        return
    out = subprocess.run(["vvp", str(vvp)], capture_output=True, text=True)
    assert "ERROR" in out.stdout and "ts_cross:" in out.stdout, f"{param}={value} was accepted: {out.stdout}"
