import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from flow import cocotb_run


def test_p4_fir_dsp_r1_rtl():
    design_dir = Path(__file__).resolve().parents[1]
    sources = sorted((design_dir / "rtl").glob("*.sv"))
    bus = design_dir / "data" / "jtag_bus.sv"
    if bus.exists():
        sources.append(bus)
    for seed in (1, 2, 3):
        cocotb_run.run(
            "p4_fir_dsp_r1",
            "p4_fir_dsp_core",
            sources,
            "bench_p4_fir_dsp",
            design_dir / "tests",
            parameters={},
            seed=seed,
        )
