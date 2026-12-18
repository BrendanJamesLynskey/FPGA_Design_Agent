"""Pytest entry: runs the cocotb bench (clkmeter_bench) on the register core, three seeds."""
import re
import sys
from pathlib import Path

import pytest

DESIGN_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN_DIR))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from clkmeter_params import RTL_PARAMS  # noqa: E402

NAME = "p1_clkmeter_t327_loose"


def _toplevel(sources):
    """The register core: a module (not the top, not jtag_bus) with the h_we port."""
    best = None
    for s in sources:
        txt = s.read_text()
        for m in re.finditer(r"\bmodule\s+(\w+)\b(.*?);", txt, re.S):
            name = m.group(1)
            body = txt[m.end():]
            end = body.find("endmodule")
            body = body[: end if end >= 0 else None]
            hdr = m.group(0)
            if "h_we" in hdr or "h_we" in body[:3000]:
                if "core" in name:
                    return name
                if best is None and name != "freq_meter_top" and "jtag" not in name:
                    best = name
    return best or "freq_meter_core"


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_clkmeter_rtl(seed):
    from flow import cocotb_run
    sources = sorted((DESIGN_DIR / "rtl").glob("*.sv"))
    cocotb_run.run(
        NAME,
        _toplevel(sources),
        sources,
        "clkmeter_bench",
        Path(__file__).resolve().parent,
        parameters=dict(RTL_PARAMS),
        seed=seed,
    )
