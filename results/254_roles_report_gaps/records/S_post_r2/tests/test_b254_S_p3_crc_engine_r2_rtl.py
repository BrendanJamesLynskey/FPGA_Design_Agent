import sys
from pathlib import Path

design_dir = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(design_dir))
sys.path.insert(0, str(Path(__file__).resolve().parent))
for _p in design_dir.parents:
    if (_p / "flow").is_dir():
        sys.path.insert(0, str(_p))
        break

import pytest  # noqa: E402

from flow import cocotb_run  # noqa: E402


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_p3_crc_engine_core(seed):
    sources = sorted((design_dir / "rtl").glob("*.sv"))
    cocotb_run.run(
        "p3_crc_engine_core",
        "p3_crc_engine_core",
        sources,
        "bench_p3_crc",
        design_dir / "tests",
        parameters={},
        seed=seed,
    )
