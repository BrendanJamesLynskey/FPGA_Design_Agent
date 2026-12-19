"""Brief 340 item 3: the measured cost of a clock driven from a 1 ps coroutine against cocotb.clock.Clock at the real period (6.4 ns), on a tiny counter in Icarus.
Each bench simulates the same span; the 1 ps bench runs under flow/sim_watchdog.py with a cap. Writes sim_cap_measured.json next to this file.
    python3 results/340_gate_defer_sim_cap/measure_sim_cap.py"""
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPAN_US = 20          # simulated span of both benches
CAP_S = 60            # cap for the slow bench in this measurement (the agent's cap is 600 s)
HEAD = "import cocotb\nfrom cocotb.triggers import RisingEdge, Timer\nfrom cocotb.clock import Clock\n"
SLOW = HEAD + f"""
@cocotb.test()
async def test_clock(dut):
    async def clk():
        while True:
            dut.clk.value = 1
            await Timer(3200, unit="ps")
            dut.clk.value = 0
            await Timer(3200, unit="ps")
    async def pulse():                      # the pattern seen in 338: a driver that wakes every 1 ps
        while True:
            await Timer(1, unit="ps")
    cocotb.start_soon(clk())
    cocotb.start_soon(pulse())
    dut.rst.value = 0
    await Timer({SPAN_US}, unit="us")
"""
SLOW_LOGGED = SLOW.replace("    cocotb.start_soon(clk())\n", """    async def tick():                       # logs the simulation time every 100 ns so the watchdog can see it advance
        while True:
            await Timer(100, unit="ns")
            dut._log.info("tick")
    cocotb.start_soon(tick())
    cocotb.start_soon(clk())
""")
GOOD = HEAD + f"""
@cocotb.test()
async def test_clock(dut):
    cocotb.start_soon(Clock(dut.clk, 6.4, unit="ns").start())
    dut.rst.value = 0
    await Timer({SPAN_US}, unit="us")
"""


def run(body: str, cap: int) -> dict:
    with tempfile.TemporaryDirectory() as td:
        t = Path(td)
        (t / "cnt.sv").write_text("module cnt(input logic clk, input logic rst, output logic [7:0] q);\n"
                                  "always_ff @(posedge clk) if (rst) q <= 0; else q <= q + 1;\nendmodule\n")
        (t / "bench.py").write_text(body)
        (t / "test_run_rtl.py").write_text(
            "from cocotb_tools.runner import get_runner\n"
            "def test_run():\n    r = get_runner('icarus')\n"
            "    r.build(sources=['cnt.sv'], hdl_toplevel='cnt', build_dir='build/b', always=True, timescale=('1ns','1ps'))\n"
            "    r.test(test_module='bench', hdl_toplevel='cnt', build_dir='build/b', log_file='build/b/sim.log', test_dir='.', timescale=('1ns','1ps'))\n")
        env = {**os.environ, "PYTHONPATH": str(t)}
        t0 = time.monotonic()
        p = subprocess.run([sys.executable, str(ROOT / "flow" / "sim_watchdog.py"), "--limit", str(cap), "--heartbeat", "1", "--root", str(t), "--",
                            sys.executable, "-m", "pytest", "-q", "-s", "-p", "no:cacheprovider", "test_run_rtl.py"],
                           capture_output=True, text=True, timeout=cap + 120, cwd=t, env=env)
        wall = time.monotonic() - t0
        out = {"returncode": p.returncode, "wall_s": round(wall, 1)}
        if "FDA_HANG " in p.stdout:
            h = json.loads(p.stdout.split("FDA_HANG ", 1)[1].splitlines()[0])
            out.update({"stopped": True, "reason": h["reason"], "sim_time_ns": h["sim_time_ns"], "test": (h.get("test") or {}).get("name")})
        else:
            out["stopped"] = False
        return out


if __name__ == "__main__":
    res = {"span_us": SPAN_US, "cap_s": CAP_S, "clock_6_4ns": run(GOOD, 120), "one_ps_coroutine": run(SLOW, CAP_S), "one_ps_coroutine_logging_every_100ns": run(SLOW_LOGGED, CAP_S)}
    (Path(__file__).parent / "sim_cap_measured.json").write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps(res, indent=1))
