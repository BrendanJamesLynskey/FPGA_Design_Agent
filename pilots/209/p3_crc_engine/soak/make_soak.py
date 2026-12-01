"""Build the p3 soak variant from the agent's run3 design (brief 259, hand build). Run from the repo root:
    .venv/bin/python pilots/209/p3_crc_engine/soak/make_soak.py
Writes soak/rtl/ (run3's rtl, with crc32_core given a CNT_W counter-width parameter, and the generated soak top) and soak/soak/ (wrapper,
ops.json, host_soak.py, SOAK.md). Nothing in run3/ is changed."""
import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT))
from flow import soak, soak_gen  # noqa: E402

RUN3 = HERE.parent / "run3" / "design"


def table() -> list[soak.Entry]:
    """p3's operation table (16 slots, drawn by the low 4 bits of the generator state): mostly pushes, so BUSY_CYCLES and BYTE_COUNT
    climb; INIT is rare (one in 2**k of the draws that pick it, k set by the host's rare mask) so the counters run long between clears;
    TAIL_LEN is written within its legal range (0..3); no reserved bit is set, no unmapped address is touched."""
    P4, PN, TAIL, CTRL, SCR, CRC, BCNT, BUSY = 0x14, 0x18, 0x1C, 0x10, 0x08, 0x20, 0x24, 0x28
    return [soak.Entry(True, P4)] * 6 + [soak.Entry(True, PN)] * 2 + [
        soak.Entry(True, TAIL, 0x3),
        soak.Entry(True, CTRL, 0, 1, rare=True),
        soak.Entry(True, SCR),
        soak.Entry(False, CRC), soak.Entry(False, CRC),
        soak.Entry(False, BCNT), soak.Entry(False, BUSY), soak.Entry(False, TAIL)]


def core_variant(text: str) -> str:
    """crc32_core with a counter-width parameter CNT_W (default 32: the same design). BYTE_COUNT and BUSY_CYCLES are CNT_W wide and wrap."""
    t = text.replace("parameter int unsigned HB_HALF   = 50_000_000", "parameter int unsigned HB_HALF   = 50_000_000,\n    parameter int unsigned CNT_W     = 32")
    t = t.replace("logic [31:0] crc, bytes, busy, scratch;", "logic [31:0] crc, scratch;\n    logic [CNT_W-1:0] bytes, busy;")
    t = t.replace("bytes <= bytes + 32'd4;", "bytes <= bytes + CNT_W'(4);")
    t = t.replace("bytes <= bytes + {30'd0, tail};", "bytes <= bytes + CNT_W'(tail);")
    t = t.replace("busy <= busy + 32'd1;", "busy <= busy + CNT_W'(1);")
    t = t.replace("h_rdata <= bytes;", "h_rdata <= 32'(bytes);").replace("h_rdata <= busy;", "h_rdata <= 32'(busy);")
    assert t.count("CNT_W") >= 6, "core_variant: the run3 core changed shape"
    return t


def main() -> None:
    rtl = HERE / "rtl"
    rtl.mkdir(exist_ok=True)
    for f in sorted((RUN3 / "rtl").glob("*.sv")):
        if f.name not in ("crc32_top.sv", "crc32_core.sv"):
            shutil.copyfile(f, rtl / f.name)
    (rtl / "crc32_core.sv").write_text(core_variant((RUN3 / "rtl" / "crc32_core.sv").read_text()))
    ents = table()
    (rtl / "crc32_top.sv").write_text(soak_gen.soak_top((RUN3 / "rtl" / "crc32_top.sv").read_text(), "crc32_top", ents))
    shutil.copyfile(ROOT / "flow" / "soak_rtl" / "soak_wrap.sv", rtl / "soak_wrap.sv")
    print("wrote", rtl)


if __name__ == "__main__":
    main()
