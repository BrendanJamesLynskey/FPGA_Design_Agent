"""pytest entry: runs the cocotb bench p2_bench against rtl/*.sv, one run per seed."""
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DESIGN = HERE.parent
for p in [DESIGN] + list(DESIGN.parents):
    if (p / "flow").is_dir():
        sys.path.insert(0, str(p))
        break
sys.path.insert(0, str(DESIGN))

import flow.cocotb_run  # noqa: E402

SEEDS = (1, 2, 3)


def test_p2_bram_rom_r2_rtl():
    sources = sorted((DESIGN / "rtl").glob("*.sv"))
    for seed in SEEDS:
        # A 200-pass run is about 8 million clocks, far over the 30-minute limit of a run:
        # the long-run test uses 5 passes in every seed (REQ-14b 200 passes is left to hardware).
        os.environ["P2_LONG"] = "0"
        res = flow.cocotb_run.run(
            "p2_bram_rom_r2",
            "p2_bram_rom_core",
            sources,
            "p2_bench,p2_bench_static",
            HERE,
            parameters={},
            seed=seed,
        )
        if isinstance(res, bool):
            assert res, f"cocotb run failed for seed {seed}"
