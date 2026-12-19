"""Brief 340: ``simulate`` always runs under a named wall-clock cap below the tool server's 1800 s idle limit, and stops early with a plain result when simulation time
stops advancing. Written before the code (committed failing first)."""
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

from agent.core import tools as T
from agent.core.runner import RunResult
from agent.core import dispatch
from agent.core.session import ROOT
from agent.tests.test_42_harness import HEAD, _bench


def test_the_cap_is_named_and_below_the_tool_limit():
    assert T.SIM_WALL_CAP_S < 1800 and T.SIM_WALL_CAP_S >= 300


def test_simulate_runs_under_the_watchdog_without_h2(session):
    _bench(session, "\n@cocotb.test()\nasync def t(dut):\n    for _ in range(3):\n        await RisingEdge(dut.clk)\n")
    seen = {}

    class R:
        def run(self, kind, argv, cwd, env=None, timeout=600):
            if kind == "simulate":
                seen["argv"], seen["timeout"] = argv, timeout
            return RunResult(0, "1 passed", "", 0.1)

    session.runner = R()
    assert dispatch(session, "simulate", {"sim": "icarus"})["ok"]
    argv = [str(a) for a in seen["argv"]]
    assert any(a.endswith("sim_watchdog.py") for a in argv) and argv[argv.index("--limit") + 1] == str(T.SIM_WALL_CAP_S)
    assert seen["timeout"] < 1800


def test_a_stop_is_a_plain_result_with_the_clock_hint(session):
    _bench(session, "\n@cocotb.test()\nasync def t(dut):\n    for _ in range(3):\n        await RisingEdge(dut.clk)\n")
    hang = {"limit_s": 600, "reason": "cap", "test": {"name": "bench.t", "index": 1, "of": 1}, "sim_time_ns": 40.0, "sim_time_advancing": True, "tail": "x"}

    class R:
        def run(self, kind, argv, cwd, env=None, timeout=600):
            return RunResult(124, "FDA_HANG " + json.dumps(hang) + "\n", "", 600.0) if kind == "simulate" else RunResult(0, "", "", 0)

    session.runner = R()
    r = dispatch(session, "simulate", {"sim": "icarus"})
    assert not r["ok"] and r["kind"] == "sim_hang"
    assert "40 ns" in r["output"] and "bench.t" in r["output"] and "1 ps" in r["output"] and "cocotb.clock.Clock" in r["output"]


def test_the_watchdog_stops_a_stalled_simulation_early_and_writes_progress(tmp_path):
    (tmp_path / "build" / "b").mkdir(parents=True)
    log = tmp_path / "build" / "b" / "sim.log"
    prog = tmp_path / "progress.json"
    script = ("import time,sys\nl=open(sys.argv[1],'w')\n"
              "l.write('cocotb.regression running t (1/1)\\n'); l.write('   100.00ns INFO x\\n'); l.flush()\ntime.sleep(60)\n")
    t0 = time.monotonic()
    p = subprocess.run([sys.executable, str(ROOT / "flow" / "sim_watchdog.py"), "--limit", "50", "--stall", "3", "--heartbeat", "0.5", "--root", str(tmp_path),
                        "--progress", str(prog), "--", sys.executable, "-c", script, str(log)], capture_output=True, text=True, timeout=60)
    wall = time.monotonic() - t0
    assert p.returncode == 124 and wall < 20, (wall, p.stdout)
    h = json.loads(p.stdout.split("FDA_HANG ", 1)[1].splitlines()[0])
    assert h["reason"] == "stalled" and h["sim_time_ns"] == 100.0 and h["test"]["name"] == "t"
    assert json.loads(prog.read_text())["sim_time_ns"] == 100.0


CLK = """
@cocotb.test()
async def test_slow_clock(dut):
    # a clock driven by a coroutine that wakes every 1 ps: one event per picosecond
    async def clk():
        while True:
            dut.clk.value = 1
            await Timer(1, unit="ps")
            dut.clk.value = 0
            await Timer(1, unit="ps")
    cocotb.start_soon(clk())
    dut.rst.value = 0
    await Timer(1, unit="ms")
"""


@pytest.mark.skipif(shutil.which("iverilog") is None, reason="needs Icarus (the CI python job has none)")
def test_a_one_ps_clock_bench_is_stopped_at_the_cap_with_sim_time_and_wall_time(tmp_path):
    """Measured: wall time to the stop and the simulation time reached (written into results/340_gate_defer_sim_cap/sim_cap_measured.json by the replay script)."""
    (tmp_path / "cnt.sv").write_text("module cnt(input logic clk, input logic rst, output logic [7:0] q);\n"
                                     "always_ff @(posedge clk) if (rst) q <= 0; else q <= q + 1;\nendmodule\n")
    (tmp_path / "slowbench.py").write_text(HEAD + CLK)
    (tmp_path / "test_run_rtl.py").write_text(
        "from cocotb_tools.runner import get_runner\n"
        "def test_run():\n    r = get_runner('icarus')\n"
        "    r.build(sources=['cnt.sv'], hdl_toplevel='cnt', build_dir='build/b', always=True, timescale=('1ns','1ps'))\n"
        "    r.test(test_module='slowbench', hdl_toplevel='cnt', build_dir='build/b', log_file='build/b/sim.log', test_dir='.', timescale=('1ns','1ps'))\n")
    env = {**os.environ, "PYTHONPATH": str(tmp_path)}
    t0 = time.monotonic()
    p = subprocess.run([sys.executable, str(ROOT / "flow" / "sim_watchdog.py"), "--limit", "15", "--stall", "10", "--heartbeat", "1", "--root", str(tmp_path),
                        "--", sys.executable, "-m", "pytest", "-q", "-s", "-p", "no:cacheprovider", "test_run_rtl.py"],
                       capture_output=True, text=True, timeout=120, cwd=tmp_path, env=env)
    wall = time.monotonic() - t0
    assert p.returncode == 124 and wall < 60
    h = json.loads(p.stdout.split("FDA_HANG ", 1)[1].splitlines()[0])
    assert h["test"]["name"].endswith("test_slow_clock") and h["sim_time_ns"] is not None and h["sim_time_ns"] < 1e6   # 1 ms of simulated time not reached
