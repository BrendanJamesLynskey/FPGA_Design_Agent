"""pytest entry: run the cocotb bench against the RTL register core, three seeds."""
import re
import sys
from pathlib import Path

DESIGN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN))
sys.path.insert(0, str(DESIGN.parents[1])) if len(DESIGN.parents) > 1 else None

from flow import cocotb_run  # noqa: E402

NAME = "p3_crc_engine_t327_loose"
SEEDS = (1, 2, 3)


def _core_name(sources):
    """The register core is the module with the h_we port that is not the thin top."""
    for s in sources:
        text = s.read_text()
        for m in re.finditer(r"\bmodule\s+(\w+)(.*?)\bendmodule", text, re.S):
            body = m.group(2)
            if "h_we" in body and "BSCANE2" not in body and "jtag_bus" not in body:
                return m.group(1)
    return "crc32_core"


def test_crc_engine_rtl():
    sources = sorted((DESIGN / "rtl").glob("*.sv"))
    top = _core_name(sources)
    for seed in SEEDS:
        cocotb_run.run(NAME, top, sources, "crc_bench", DESIGN / "tests",
                       parameters={}, seed=seed)
