"""pytest entry: runs the cocotb bench against the RTL register core for several seeds."""
import re
import sys
from pathlib import Path

DESIGN_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN_DIR))
sys.path.insert(0, str(Path(__file__).resolve().parent))

try:
    from flow import cocotb_run
except ImportError:  # find the repo root that holds flow/
    for p in Path(__file__).resolve().parents:
        if (p / "flow").is_dir():
            sys.path.insert(0, str(p))
            break
    from flow import cocotb_run

SEEDS = (1, 2, 3)


def _toplevel(sources):
    """The register core: the module whose port list has h_we (the top only wraps jtag_bus)."""
    for src in sources:
        text = re.sub(r"//[^\n]*", "", src.read_text())
        for m in re.finditer(r"\bmodule\s+(\w+)\b(.*?);", text, re.S):
            if re.search(r"\bh_we\b", m.group(2)):
                return m.group(1)
    return "p5_async_fifo_soak_core"


def test_p5_async_fifo_r3_rtl():
    sources = sorted((DESIGN_DIR / "rtl").glob("*.sv"))
    top = _toplevel(sources)
    for seed in SEEDS:
        cocotb_run.run(
            "p5_async_fifo_r3",
            top,
            sources,
            "bench_p5_async_fifo,bench_p5_structure",
            DESIGN_DIR / "tests",
            parameters={},
            seed=seed,
        )
