"""pytest entry of the console bench (scripted run, brief 337B3)."""
from pathlib import Path

from flow import cocotb_run

HERE = Path(__file__).resolve().parent


def test_console():
    cocotb_run.run("mbv_console", "mbv_console_top", sorted((HERE.parent / "rtl").glob("*.sv")), "console_tb", HERE,
                   parameters={"HEARTBEAT_MS": 1}, seed=1)
