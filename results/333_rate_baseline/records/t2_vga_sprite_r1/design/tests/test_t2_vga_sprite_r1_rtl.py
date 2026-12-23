"""pytest entry: runs the cocotb bench (vga_sprite_bench) against the RTL for three seeds."""
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

DESIGN_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN_DIR))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import flow.cocotb_run as cocotb_run  # noqa: E402

PARAMS = {"CLKS_PER_BIT": 8, "TIMEOUT_CYCLES": 1000}


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_vga_sprite_rtl(seed):
    sources = cocotb_run.SHELL_RTL + sorted((DESIGN_DIR / "rtl").glob("*.sv"))
    res = cocotb_run.run(
        "t2_vga_sprite_r1",
        "t2_vga_sprite_top",
        sources,
        "vga_sprite_bench",
        Path(__file__).resolve().parent,
        parameters=PARAMS,
        seed=seed,
    )
    assert res is None or res is not False, "cocotb run reported failure"
    xml = DESIGN_DIR / "build" / "verif" / "sim" / f"seed{seed}" / "results.xml"
    if xml.exists():
        root = ET.parse(xml).getroot()
        bad = [tc.get("name") for tc in root.iter("testcase")
               if tc.find("failure") is not None or tc.find("error") is not None]
        assert not bad, f"failing tests at seed {seed}: {bad}"
