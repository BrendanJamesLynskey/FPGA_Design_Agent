"""Soak mode (brief 259): the generator. No model call; from a design's register map and its top file it writes the soak pieces.

* ``entries_from_spec``: an operation table from spec.yaml's ``registers.map`` (or ``soak:`` stanza, which wins);
* ``soak_top``: the design's top file with ``soak_wrap`` between the register bus and the core, module renamed ``<top>_soak``;
* ``write_pieces``: soak/ (wrapper, top, ``ops.json``, ``host_soak.py``, ``SOAK.md``) next to the design's rtl, and the SOAK section for BRINGUP.md.
"""
from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

from flow import soak

ROOT = Path(__file__).resolve().parents[1]
HOST = ("h_we", "h_re", "h_addr", "h_wdata", "h_rdata")


class SoakError(ValueError):
    pass


def entries_from_spec(spec: dict, idx_w: int = 4) -> list[soak.Entry]:
    """The operation table. ``spec['soak']['ops']`` (a list of {write|read, addr, and, or, rare}) if given, else derived from registers.map:
    the common map (0x000-0x008, except SCRATCH) is left alone; a WO register is written with random data; an RW register is written with
    random data (a ``bits`` text that names a width of the form ``N:0`` limits the mask; a 'self-clearing' control bit is a rare write); an
    RO register is read twice as often as it is written. The envelope is the register map's: no undefined address, no reserved bit set.
    A design that needs sequencing (a protocol, a handshake) writes the ``soak:`` stanza."""
    st = (spec or {}).get("soak") or {}
    if st.get("ops"):
        return [soak.Entry(is_write="write" in o, addr=int(o.get("write", o.get("read"))), and_mask=int(o.get("and", soak.M32)),
                           or_mask=int(o.get("or", 0)), rare=bool(o.get("rare", False))) for o in st["ops"]]
    regs = ((spec or {}).get("registers") or {}).get("map") or []
    out: list[soak.Entry] = []
    for r in regs:
        off, acc, bits = int(r["offset"]), str(r.get("access", "")).upper(), str(r.get("bits", ""))
        if off in (0x000, 0x004):
            continue
        m = re.match(r"\s*(\d+):0", bits)
        mask = (1 << (int(m.group(1)) + 1)) - 1 if m else soak.M32
        if "self-clearing" in bits or "self clearing" in bits:
            out.append(soak.Entry(True, off, 0, 1, rare=True))              # a self-clearing control bit: written 1, rarely
            continue
        if acc in ("WO", "RW"):
            out.append(soak.Entry(True, off, mask))
            if acc == "RW":
                out.append(soak.Entry(False, off))
        elif acc == "RO":
            out += [soak.Entry(False, off)] * 2
    if not any(not e.is_write for e in out) or not any(e.is_write for e in out):
        raise SoakError("the register map gives no write and read operations: write a soak: stanza in spec.yaml")
    return out[: 1 << idx_w]


def _blank(text: str) -> str:
    """The text with comments and preprocessor lines blanked to spaces (same length, so offsets still match)."""
    return re.sub(r"//[^\n]*|/\*.*?\*/|^[ \t]*`[^\n]*", lambda m: re.sub(r"[^\n]", " ", m.group(0)), text, flags=re.S | re.M)


def _statement(clean: str, at: int) -> tuple[int, int]:
    """Start (first non-blank after the previous ';') and end (after ');') of the statement that contains position ``at``."""
    s = max(clean.rfind(";", 0, at), clean.rfind("endmodule", 0, at))
    s += 1
    while clean[s].isspace():
        s += 1
    depth, i = 0, clean.find("(", s)
    while i < len(clean):
        depth += (clean[i] == "(") - (clean[i] == ")")
        if depth == 0 and clean[i] == ")":
            return s, clean.find(";", i) + 1
        i += 1
    raise SoakError("unbalanced parentheses in the top file")


def soak_top(text: str, top: str, entries: list[soak.Entry], idx_w: int = 4) -> str:
    """The top file with the wrapper between the register bus and the core (the instance that has ``.h_we(`` and is not ``jtag_bus``)."""
    inst = None
    clean = _blank(text)
    for m in re.finditer(r"\.h_we\s*\(", clean):
        s, e = _statement(clean, m.start())
        mod = re.match(r"\s*(\w+)", clean[s:e]).group(1)
        if mod != "jtag_bus":
            inst = (s, e)
            break
    if inst is None:
        raise SoakError("no core instance with a .h_we port found next to jtag_bus in the top file")
    s, e = inst
    body = text[s:e]
    nets = {}
    for p in HOST + ("rst",):
        m = re.search(r"\.%s\s*\(\s*([^)]*?)\s*\)" % p, body)
        if not m:
            raise SoakError(f"the core instance has no .{p}(...) connection")
        nets[p] = m.group(1)
        body = body[:m.start()] + f".{p}(sk_{p[2:] if p.startswith('h_') else p})" + body[m.end():]
    n_ent = soak.pack_table(entries, idx_w)
    tid = soak.table_id(entries, idx_w)
    w = (1 << idx_w) * soak.ENT_W
    decl = (f"// ---- soak mode (brief 259): generated; the wrapper sits between the register bus and the core\n"
            f"    localparam logic [{w - 1}:0] SOAK_OPTAB = {w}'h{n_ent:x};\n"
            f"    logic sk_rst, sk_we, sk_re; logic [11:0] sk_addr; logic [31:0] sk_wdata, sk_rdata;\n"
            f"    soak_wrap #(.IDX_W({idx_w}), .OPTAB(SOAK_OPTAB), .TABLE_ID(32'h{tid:08x})) u_soak (\n"
            f"        .clk(clk), .rst({nets['rst']}), .h_we({nets['h_we']}), .h_re({nets['h_re']}), .h_addr({nets['h_addr']}),\n"
            f"        .h_wdata({nets['h_wdata']}), .h_rdata({nets['h_rdata']}),\n"
            f"        .c_rst(sk_rst), .c_we(sk_we), .c_re(sk_re), .c_addr(sk_addr), .c_wdata(sk_wdata), .c_rdata(sk_rdata));\n")
    out = text[:s] + decl + "    " + body + text[e:]
    out, n = re.subn(r"\bmodule\s+%s\b" % re.escape(top), f"module {top}_soak", out, count=1)
    if n != 1:
        raise SoakError(f"module {top} not found in the top file")
    return out


SOAK_MD = """## SOAK (optional soak mode, brief 259)

What it is: the bitstream built from `soak/` has a wrapper (`soak_wrap`) between the register bus and the design. It draws
pseudo-random register operations (xorshift64, seeded from the host), applies them to the design, and folds every value the design
returns into a 32-bit signature. The host computes the same signature from a reference and compares.

1. Read register 0x800 (soak ID). Pass: 0x50AC0001. Read 0x82C (TABLE_ID). Pass: equals `soak_table_id` in `soak/ops.json`.
2. Run `soak/host_soak.py` over the bus for the seeds and operation count named in `soak/ops.json`. Pass: every seed's signature equals the
   reference's, and the operation count equals the request.
3. A mismatch is re-run on the board, re-simulated in RTL with the same seed, and sorted: design bug, reference fault, or board/bring-up fault.
   A directed test is written from the seed (`soak/directed/`).

Limits: one operation per 4 clocks; while a run is going, host accesses to the design are ignored (reads give 0); the wrapper window is
0x800-0x83F. 0 mismatches in N operations says: those operations, from those seeds, gave the reference's results; it does not say the
design is correct for operations the table does not draw. Counter wraps that need more operations than the run has are not reached.
"""

HOST_PY = '''"""Run the soak seeds on the board (generated, brief 259). Usage: python soak/host_soak.py <bus module> ...  (see SOAK.md).
The bus is any object with rd(addr) and wr(addr, value) (flow.host_transport.VivadoBus). The reference is the design's model.py."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from flow import soak  # noqa: E402


def load(entries_json=HERE / "ops.json"):
    o = json.loads(Path(entries_json).read_text())
    return o, [soak.Entry(**e) for e in o["entries"]]


def model_ref():
    import model

    class Ref:
        def __init__(self):
            self.m = model.Model()

        def reset(self):
            self.m = model.Model()

        def write(self, a, v):
            self.m.write_reg(a, v)

        def read(self, a):
            return self.m.read_reg(a)
    return Ref()


def main(bus, seeds=None, n_ops=None):
    o, entries = load()
    seeds = seeds or o["seeds"]
    n_ops = n_ops or o["n_ops"]
    ref = model_ref()
    refs = {"model.py": lambda s, n, r: (soak.run_ref(ref, entries, s, n, r, trace=(t := [])), t)}
    rec = soak.run_soak(bus, entries, refs, list(seeds), n_ops, o["rare_mask"])
    (HERE / "soak_record.json").write_text(json.dumps(rec, indent=1) + "\\n")
    return rec
'''


def write_pieces(design: Path, spec: dict, top: str, top_file: Path | None = None, *, seeds: list[int] | None = None,
                 n_ops: int = 100_000, rare_mask: int = 0xFFFF, idx_w: int = 4) -> dict:
    """Write ``<design>/soak/`` (wrapper, top, ops.json, host_soak.py, SOAK.md) and append the SOAK section to BRINGUP.md (once)."""
    entries = entries_from_spec(spec, idx_w)
    if top_file is None:
        cands = [p for p in sorted((design / "rtl").glob("*.sv")) if re.search(r"\bmodule\s+%s\b" % re.escape(top), p.read_text())]
        if not cands:
            raise SoakError(f"no rtl/*.sv file defines module {top}")
        top_file = cands[0]
    out = design / "soak"
    out.mkdir(exist_ok=True)
    shutil.copyfile(ROOT / "flow" / "soak_rtl" / "soak_wrap.sv", out / "soak_wrap.sv")
    (out / f"{top_file.name}").write_text(soak_top(top_file.read_text(), top, entries, idx_w))
    ops = {"top": f"{top}_soak", "replaces": f"rtl/{top_file.name}", "idx_w": idx_w, "soak_table_id": f"{soak.table_id(entries, idx_w):#010x}",
           "seeds": seeds or list(range(1, 9)), "n_ops": n_ops, "rare_mask": rare_mask, "entries": [e._asdict() for e in entries]}
    (out / "ops.json").write_text(json.dumps(ops, indent=1) + "\n")
    (out / "host_soak.py").write_text(HOST_PY)
    (out / "SOAK.md").write_text(SOAK_MD)
    b = design / "BRINGUP.md"
    if b.is_file() and "## SOAK" not in b.read_text():
        b.write_text(b.read_text().rstrip("\n") + "\n\n" + SOAK_MD)
    return {"dir": str(out), "entries": len(entries), "top": f"{top}_soak"}
