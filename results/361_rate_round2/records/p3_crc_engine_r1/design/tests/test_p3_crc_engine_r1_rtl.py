"""Pytest entry: runs the cocotb bench on the register core for several seeds."""
import re
import sys
from pathlib import Path

DESIGN_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN_DIR))
sys.path.insert(0, str(DESIGN_DIR / "tests"))

from flow import cocotb_run  # noqa: E402

SEEDS = (1, 2, 3)


def _core_name(sources):
    """The simulated toplevel is the register core: the module with the h_* port
    that does not instantiate jtag_bus (the top does)."""
    best = None
    for f in sources:
        txt = f.read_text()
        for m in re.finditer(r"\bmodule\s+(\w+)(.*?)\bendmodule", txt, re.S):
            name, body = m.group(1), m.group(2)
            if "h_we" in body and "h_rdata" in body and "jtag_bus" not in body:
                if "core" in name:
                    return name
                best = best or name
    return best or "p3_crc_engine_core"


def test_p3_crc_engine_r1_rtl():
    sources = sorted((DESIGN_DIR / "rtl").glob("*.sv"))
    top = _core_name(sources)
    for seed in SEEDS:
        cocotb_run.run(
            "p3_crc_engine_r1",
            top,
            sources,
            "test_crc_engine",
            DESIGN_DIR / "tests",
            parameters={},
            seed=seed,
        )
