"""p3 soak: the operation table, two references, the RTL simulation hook (brief 259, hand build)."""
import json
import os
import sys
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT))
from flow import cocotb_run, soak  # noqa: E402
from make_soak import table  # noqa: E402  (this directory)

M32 = soak.M32
P4, PN, TAIL, CTRL, SCR, CRC, BCNT, BUSY = 0x14, 0x18, 0x1C, 0x10, 0x08, 0x20, 0x24, 0x28


class ZlibRef:
    """An independent reference from the specification alone: zlib.crc32 for the CRC, plain counters of ``cnt_w`` bits.
    Shares no code or reading with the RTL or with model.py."""

    def __init__(self, cnt_w: int = 32):
        self.w = (1 << cnt_w) - 1
        self.reset()

    def reset(self):
        self.msg = b""
        self.crc = 0
        self.bytes = self.busy = self.scr = self.tail = 0

    def write(self, a, v):
        a, v = a & 0xFFF, v & M32
        if a == SCR:
            self.scr = v
        elif a == CTRL:
            if v & 1:
                self.crc, self.bytes, self.busy = 0, 0, 0
                self.msg = b""
        elif a == P4:
            self.crc = zlib.crc32(v.to_bytes(4, "little"), self.crc)
            self.bytes, self.busy = (self.bytes + 4) & self.w, (self.busy + 1) & self.w
        elif a == PN and self.tail:
            self.crc = zlib.crc32(v.to_bytes(4, "little")[: self.tail], self.crc)
            self.bytes, self.busy = (self.bytes + self.tail) & self.w, (self.busy + 1) & self.w
        elif a == TAIL and v <= 3:
            self.tail = v

    def read(self, a):
        return {SCR: self.scr, TAIL: self.tail, CRC: self.crc, BCNT: self.bytes, BUSY: self.busy}.get(a & 0xFFF, 0)


def _p3_model():
    """run3's model.py loaded by path under its own name (a bare ``import model`` finds whichever design's model a test imported first)."""
    import importlib.util
    if "p3_run3_model" not in sys.modules:
        spec = importlib.util.spec_from_file_location("p3_run3_model", HERE.parent / "run3" / "design" / "model.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules["p3_run3_model"] = mod
        spec.loader.exec_module(mod)
    return sys.modules["p3_run3_model"]


class ModelRef:
    """The design's own model.py, with its two counters held to ``cnt_w`` bits (model.py is 32-bit only)."""

    def __init__(self, cnt_w: int = 32):
        self.cls, self.w = _p3_model().Model, (1 << cnt_w) - 1
        self.reset()

    def reset(self):
        self.m = self.cls()

    def write(self, a, v):
        self.m.write_reg(a, v)
        self.m.bytes &= self.w
        self.m.busy &= self.w

    def read(self, a):
        return self.m.read_reg(a)


def refs(cnt_w: int, entries=None) -> dict:
    """name -> f(seed, n_ops, rare_mask) -> (signature, trace)."""
    entries = entries or table()
    out = {}
    for name, cls in (("zlib", ZlibRef), ("model.py", ModelRef)):
        r = cls(cnt_w)
        out[name] = (lambda s, n, m, r=r: (lambda t: (soak.run_ref(r, entries, s, n, m, trace=t), t))([]))
    return out


SIM_TOP = """// soak_sim_top: soak_wrap and the p3 core, for simulation (cocotb drives the host side).
module soak_sim_top #(parameter int CNT_W = 8) (
    input logic clk, input logic rst, input logic h_we, input logic h_re, input logic [11:0] h_addr,
    input logic [31:0] h_wdata, output logic [31:0] h_rdata
);
    localparam logic [{w}:0] OPTAB = {wb}'h{tab:x};
    logic c_rst, c_we, c_re; logic [11:0] c_addr; logic [31:0] c_wdata, c_rdata; logic [1:0] led; logic sfp;
    soak_wrap #(.IDX_W(4), .OPTAB(OPTAB), .TABLE_ID(32'h{tid:08x})) u_soak (.clk(clk), .rst(rst), .h_we(h_we), .h_re(h_re), .h_addr(h_addr),
        .h_wdata(h_wdata), .h_rdata(h_rdata), .c_rst(c_rst), .c_we(c_we), .c_re(c_re), .c_addr(c_addr), .c_wdata(c_wdata), .c_rdata(c_rdata));
    crc32_core #(.CNT_W(CNT_W)) u_core (.clk(clk), .rst(c_rst), .locked(1'b1), .build_word(32'h0), .h_we(c_we), .h_re(c_re),
        .h_addr(c_addr), .h_wdata(c_wdata), .h_rdata(c_rdata), .led(led), .sfp_tx_disable(sfp));
endmodule
"""


def sim_sources(build: Path, core_text: str | None = None, entries=None) -> list[Path]:
    """The RTL of a soak simulation: the p3 core (``core_text``, a mutated one for a fault test), the wrapper, the sim stubs, the sim top."""
    entries = entries or table()
    build.mkdir(parents=True, exist_ok=True)
    wb = 16 * soak.ENT_W
    (build / "soak_sim_top.sv").write_text(SIM_TOP.format(w=wb - 1, wb=wb, tab=soak.pack_table(entries), tid=soak.table_id(entries)))
    core = build / "crc32_core.sv"
    core.write_text(core_text if core_text is not None else (HERE / "rtl" / "crc32_core.sv").read_text())
    return [core, ROOT / "flow" / "soak_rtl" / "soak_wrap.sv", HERE / "rtl" / "xilinx_sim_stubs.sv", build / "soak_sim_top.sv"]


def rtl_sim(seeds: list[int], n_ops: int, rare_mask: int, cnt_w: int = 8, core_text: str | None = None, name: str = "p3_soak") -> dict:
    """The RTL signature (and the trace of folded reads) of each seed, in simulation. {seed: {"sig": int, "trace": [[op, addr, value]], "ops": int}}."""
    out = ROOT / "build" / "sim" / f"{name}_files"
    res = out / "result.json"
    res.unlink(missing_ok=True)
    cocotb_run.run(name, "soak_sim_top", sim_sources(out, core_text), "soak_bench", HERE / "tests", parameters={"CNT_W": cnt_w},
                   extra_env={"SOAK_SEEDS": ",".join(map(str, seeds)), "SOAK_N_OPS": str(n_ops), "SOAK_RARE": str(rare_mask), "SOAK_OUT": str(res)})
    return {int(k): v for k, v in json.loads(res.read_text()).items()}


def c_ref_binary(out_dir: Path | None = None) -> Path:
    """Compile p3_ref.c (gcc -O2) once into ``out_dir`` (default build/soak_ref); the fast reference for board-length runs."""
    import shutil
    import subprocess
    out_dir = out_dir or ROOT / "build" / "soak_ref"
    out_dir.mkdir(parents=True, exist_ok=True)
    exe = out_dir / "p3_ref"
    src = HERE / "p3_ref.c"
    if not exe.is_file() or exe.stat().st_mtime < src.stat().st_mtime:
        cc = shutil.which("gcc") or shutil.which("cc")
        if not cc:
            raise RuntimeError("no C compiler: p3_ref.c cannot be built (the Python references cover short runs only)")
        subprocess.run([cc, "-O2", "-o", str(exe), str(src)], check=True)
    return exe


def c_ref(cnt_w: int = 32, exe: Path | None = None):
    """(ref_run, ref_at): the C reference as the two callables flow.soak.run_soak takes. ref_run(seed, n, rare) -> (signature, []);
    ref_at(seed, counts, rare) -> {count: signature}."""
    import subprocess
    exe = exe or c_ref_binary()

    def at(seed: int, counts: list[int], rare: int, n: int | None = None) -> dict[int, int]:
        cs = sorted(set(counts))
        out = subprocess.run([str(exe), str(seed), str(rare), str(cnt_w), str(n if n is not None else (cs[-1] if cs else 0)), *map(str, cs)],
                             check=True, capture_output=True, text=True).stdout.split("\n")
        return {int(a): int(b, 16) for a, b in (l.split() for l in out if l.strip())}

    def run(seed: int, n: int, rare: int):
        return at(seed, [], rare, n)[n], []
    return run, lambda seed, counts, rare: at(seed, counts, rare)
