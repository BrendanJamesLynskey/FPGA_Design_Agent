"""Run one input sequence on a design and record every port on every clock (brief 461, docs/customer_pages.md).

An input sequence (a *witness*) is a cocotb fragment that a model wrote. It asserts nothing. The same one is run on the delivered design and on a copy
with one fault in it; :func:`difference` then says what differs at the ports, and an empty answer means that the fault shows nowhere.

    python flow/witness.py <job.json>          (inside the sandbox; writes witness.json beside the job)

The job names the design's folder, the fragment and its parameters. This file and ``flow/tbkit.py`` are the trusted part; the fragment is scanned before it
gets here (``agent/graph/fault_step.py``)."""

from __future__ import annotations

import ast
import json
import re
import sys
from pathlib import Path
from typing import Any

import yaml

if __package__ in (None, ""):                                 # run as a file, in the sandbox
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from flow import sources, srcorder  # noqa: E402

#: the serial pins' names on the supported boards, the design's input first
SERIAL = (("UART_TXD_IN", "UART_RXD_OUT"), ("uart_txd_in", "uart_rxd_out"), ("RsRx", "RsTx"), ("uart_rx", "uart_tx"), ("uart_rxd", "uart_txd"))
FOLDER, MODULE, RECORD = "witness", "fda_witness", "witness.json"
#: what the shell's parameters are in a witness run unless the fragment says otherwise: a register access takes about 1,300 clocks
SHORT = {"CLKS_PER_BIT": 8, "TIMEOUT_CYCLES": 2000}

HEAD = '''import json
import cocotb, cocotb.utils
from cocotb.triggers import Timer, RisingEdge, FallingEdge, ValueChange, ClockCycles, First, with_timeout
from flow import tbkit
'''
TAIL = '''

_T = []


def _note(label, value=None):
    _T.append(["note", int(cocotb.utils.get_sim_time("ns")) // 10, str(label), str(value)])


async def _record(dut):
    names = [(n, d) for n, d, w in tbkit._M["ports"] if n != tbkit._M["clock"]]
    last, clk, c = {}, getattr(dut, tbkit._M["clock"]), 0
    while True:
        await FallingEdge(clk)
        c += 1
        for n, d in names:
            v = str(getattr(dut, n).value)
            if last.get(n) != v:
                last[n] = v
                _T.append(["in" if d == "input" else "port", c, n, v])


@cocotb.test(timeout_time=5, timeout_unit="ms")
async def run_witness(dut):
    req = tbkit.Uart.request

    async def logged(self, cmd, addr, data=0):
        r = await req(self, cmd, addr, data)
        _note(f"shell {'read' if cmd == 1 else 'write'} 0x{addr:02X}" + ("" if cmd == 1 else f" = 0x{data:X}"), f"status {r[0]}, data 0x{r[1]:X}")
        return r
    tbkit.Uart.request = logged
    try:
        tbkit.idle_inputs(dut)
        tbkit.start_clock(dut)
        cocotb.start_soon(_record(dut))
        await tbkit.cycles(dut, 2)
        if tbkit._M.get("reset"):
            await tbkit.reset(dut)
        await witness(dut, _note)
        await tbkit.cycles(dut, 20)
        _T.append(["end", 0, "finished", ""])
    except Exception as e:
        _T.append(["end", 0, "stopped", f"{type(e).__name__}: {e}"[:300]])
        if not isinstance(e, AssertionError):
            raise
    finally:
        with open(tbkit.RECORD, "w") as f:
            f.write(json.dumps(_T))
'''


class NoInterface(ValueError):
    """The design's interface cannot be read well enough to drive it."""


# ---- the interface, from spec.yaml ----------------------------------------------------------------------------------------------------

_RANGE = re.compile(r"(?<![A-Za-z0-9_\]])\[(\d+)(?::(\d+))?\]")


def _value(v: Any) -> Any:
    return v.get("value", v.get("default")) if isinstance(v, dict) else v


def interface(design: Path) -> dict[str, Any]:
    """Top module, ports, clock, reset, parameters and registers, as the specification names them. :class:`NoInterface` when a part is missing."""
    try:
        s = yaml.safe_load((Path(design) / "spec.yaml").read_text())
        params = {k: _value(v) for k, v in (s.get("parameters") or {}).items()}
        ports = []
        for p in s["ports"]:
            w = p.get("width") or 1
            w = params.get(w, w) if isinstance(w, str) else w
            d = str(p.get("direction") or p["dir"]).lower()
            ports.append((p["name"], {"in": "input", "out": "output"}.get(d, d), int(w)))
        top = s["top"]
    except (OSError, yaml.YAMLError, KeyError, TypeError, ValueError, AttributeError) as e:
        raise NoInterface(f"the specification does not give the interface: {type(e).__name__} {e}"[:200]) from None
    if not ports or any(d not in ("input", "output", "inout") for _, d, _ in ports):
        raise NoInterface("the specification lists no ports, or a port without a known direction")
    names = [p[0] for p in ports]
    clock = next((c[k] for c in s.get("clocks") or [] if isinstance(c, dict) for k in ("port", "name") if c.get(k) in names), None)
    if clock is None:
        raise NoInterface("the specification names no clock that is a port")
    r = s.get("reset") if isinstance(s.get("reset"), dict) else {}
    reset = next((r[k] for k in ("port", "name") if r.get(k) in names), None)
    low = "low" in str(r.get("polarity")) if r.get("polarity") else bool(reset and reset.upper().endswith("N"))
    serial = next(((a, b) for a, b in SERIAL if (a, "input", 1) in ports and (b, "output", 1) in ports), (None, None))
    return {"top": top, "ports": ports, "uart_in": serial[0], "uart_out": serial[1], "clock": clock, "reset": reset, "reset_low": low, "params": params, "registers": s.get("registers") or {}}


def _fields(bits: str) -> str:
    """Of a register's text only the bit ranges and the field names after them: the rest may say what the design does."""
    out, covered = [], set()
    for m in _RANGE.finditer(bits):
        hi = int(m.group(1))
        span = set(range(int(m.group(2)) if m.group(2) else hi, hi + 1))
        if span <= covered:
            continue
        covered |= span
        w = re.match(r"\s*([A-Z][A-Z0-9_]+)\b(?!\[)", bits[m.end():])
        out.append((m.group(0) + " " + (w.group(1) if w else "")).strip())
    return ", ".join(out)


def sheet(design: Path) -> str:
    """The interface as plain lines, for the writer of a fault and for its judge."""
    i = interface(design)
    out = [f"Top module: {i['top']}", f"Clock port: {i['clock']} (runs at a period of 10 ns here)"]
    if i["reset"]:
        out.append(f"Reset port: {i['reset']}, {'active low' if i['reset_low'] else 'active high'}")
    out += ["Parameters (name = default):"] + [f"  {k}" + ("" if v is None else f" = {v}") for k, v in i["params"].items()]
    out += ["Ports (name, direction, width):"] + [f"  {n} {d} {w}" for n, d, w in i["ports"]]
    regs = i["registers"].get("map") if isinstance(i["registers"], dict) else None
    if regs:
        out.append("Design registers" + (" (shell ADDR = 0x80 + offset):" if not srcorder.no_shell(design) else ":"))
        for g in regs:
            off, rv = g.get("offset"), g.get("reset")
            out.append(f"  {g.get('name')}: offset {f'0x{off:02X}' if isinstance(off, int) else off}, {g.get('access')}, "
                       f"reset {'none stated' if rv in (None, 'None') else rv}; fields: {_fields(str(g.get('bits', ''))) or '-'}")
    return "\n".join(out) + "\n"


# ---- one run ---------------------------------------------------------------------------------------------------------------------------

def top_parameters(design: Path, top: str) -> set[str]:
    """The parameters the top module really has: one the specification names and the module lacks is not passed to it."""
    for f in rtl_files(design):
        m = re.search(r"\bmodule\s+" + re.escape(top) + r"\b(.*?)\)\s*;", sources.strip_comments(f.read_text(errors="replace"), "sv"), re.S)
        if m:
            return set(re.findall(r"\b([A-Za-z_]\w*)\s*=(?!=)", m.group(1)))
    raise NoInterface(f"no file of rtl/ holds the module {top}")


def rtl_files(design: Path) -> list[Path]:
    return [p for p in sorted((Path(design) / "rtl").rglob("*")) if p.suffix in (".sv", ".v")]


def bench_top(i: dict[str, Any], over: dict[str, Any]) -> str:
    """The module the simulator starts: every input a register, every two-way pin with a driver of the sequence's own and the board's pull-up."""
    out, conn = ["`timescale 1ns/1ps", "module tb_top;"], []
    for n, d, w in i["ports"]:
        rng = f"[{w - 1}:0] " if w > 1 else ""
        if d == "input":
            out.append(f"  reg {rng}{n};")
        elif d == "output":
            out.append(f"  wire {rng}{n};")
        else:
            out += [f"  wire {rng}{n};", f"  reg {rng}{n}_oe = 0;", f"  reg {rng}{n}_out = 0;"]
            out += ([f"  for (genvar i = 0; i < {w}; i++) begin assign {n}[i] = {n}_oe[i] ? {n}_out[i] : 1'bz; pullup({n}[i]); end"] if w > 1 else
                    [f"  assign {n} = {n}_oe ? {n}_out : 1'bz;", f"  pullup({n});"])
        conn.append(f".{n}({n})")
    def text(v: Any) -> str:
        return f'"{v}"' if isinstance(v, str) else str(int(v))
    ov = ", ".join(f".{k}({text(v)})" for k, v in over.items())
    return "\n".join([*out, f"  {i['top']} " + (f"#({ov}) " if ov else "") + "dut_i (" + ", ".join(conn) + ");", "endmodule"]) + "\n"


def prepare(design: Path, fragment: str, params: dict[str, Any]) -> Path:
    """Write the run's files into ``<design>/witness`` (``design`` is a copy, never the delivered folder) and return the job file."""
    i = interface(design)
    have = top_parameters(design, i["top"])
    full = {**SHORT, **params}
    over = {k: v for k, v in full.items() if k in i["params"] and k in have}
    seen = {**i["params"], **{k: v for k, v in full.items() if k in over or k not in i["params"]}}
    d = Path(design) / FOLDER
    d.mkdir(parents=True, exist_ok=True)
    (d / "tb_top.sv").write_text(bench_top(i, over))
    (d / f"{MODULE}.py").write_text(HEAD + "\n" + fragment.rstrip() + "\n" + TAIL)
    (d / RECORD).unlink(missing_ok=True)
    job = {"env": {"TB_PARAMS": json.dumps(seen), "TB_META": json.dumps({k: i[k] for k in ("ports", "clock", "reset", "reset_low", "uart_in", "uart_out")}), "TB_RECORD": str(d / RECORD)}}
    (d / "job.json").write_text(json.dumps(job))
    return d / "job.json"


def fragment_of(text: str) -> tuple[str, dict[str, Any]]:
    """The ``python`` block of an answer and its PARAMS. ValueError with the reason when it cannot be used."""
    blocks = re.findall(r"```(?:python)?[ \t]*\n(.*?)\n```", text, re.S)
    code = (max(blocks, key=len) if blocks else text).strip() + "\n"
    try:
        tree = ast.parse(code)
        params = next(ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "PARAMS")
        assert isinstance(params, dict), "PARAMS is not a dictionary"
        for k, v in params.items():                          # they are written into the module the simulator starts
            assert isinstance(k, str) and re.fullmatch(r"[A-Za-z_]\w*", k), f"PARAMS: {k!r} is not a parameter name"
            assert isinstance(v, int) or isinstance(v, str) and re.fullmatch(r"[\w .+'-]*", v), f"PARAMS: {k} must be a whole number or a plain word"
        assert any(isinstance(n, ast.AsyncFunctionDef) and n.name == "witness" for n in tree.body), "no async function witness"
    except (SyntaxError, StopIteration, AssertionError, ValueError) as e:
        raise ValueError(f"the witness fragment is not usable: {type(e).__name__} {e}") from None
    return code, params


# ---- what two recordings say -----------------------------------------------------------------------------------------------------------

def difference(a: list, b: list, serial: str | None = None) -> str:
    """What differs at the output ports between the recording on the delivered design and the one on the changed design; "" if nothing does."""
    def ports(rows: list) -> dict[str, list]:
        m: dict[str, list] = {}
        for k, c, n, v in rows:
            if k == "port":
                m.setdefault(n, []).append((c, v))
        return m

    def show(z: list, i: int) -> str:
        return ", ".join(f"clock {c}: {v}" for c, v in z[max(0, i - 2):i + 10]) or "(no further change)"
    pa, pb, out = ports(a), ports(b), []
    for n in sorted(set(pa) | set(pb)):
        x, y = pa.get(n, []), pb.get(n, [])
        if x == y:
            continue
        i = next((i for i in range(min(len(x), len(y))) if x[i] != y[i]), min(len(x), len(y)))
        if n == serial:
            out.append(f"{n} (the serial answers; what they said is in the notes): first differs at clock {min(z[i][0] for z in (x, y) if i < len(z))}")
        else:
            out.append(f"{n}: changes from just before the first difference\n    DELIVERED: {show(x, i)}\n    CHANGED:   {show(y, i)}")
    return "\n".join(out)


def notes(rows: list, cap: int = 70) -> str:
    said = [f"{x[2]} -> {x[3]}" if x[0] == "note" else f"[run {x[2]} {x[3]}]" for x in rows if x[0] in ("note", "end")]
    return "\n".join(f"  {i}. {s}" for i, s in enumerate(said[:cap], 1)) + (f"\n  ... {len(said) - cap} more" if len(said) > cap else "")


def ended(rows: list) -> tuple[str, str]:
    """("finished" | "stopped" | "cut", why)."""
    return (rows[-1][2], rows[-1][3]) if rows and rows[-1][0] == "end" else ("cut", "the recording has no end")


def main(argv: list[str] | None = None) -> int:
    from flow import cocotb_run                               # here, not above: the command line loads this module on machines without cocotb
    d = Path((argv if argv is not None else sys.argv[1:])[0]).resolve().parent
    job = json.loads((d / "job.json").read_text())
    design = d.parent
    shell = [] if srcorder.no_shell(design) else cocotb_run.SHELL_RTL
    cocotb_run.run("witness", "tb_top", [*shell, *rtl_files(design), d / "tb_top.sv"], MODULE, d, seed=1, build_root=d / "sim", extra_env=job["env"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
