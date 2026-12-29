#!/usr/bin/env python3
"""Generate a Quartus project for a design whose board is built by Quartus (brief 351).

    python3 -m flow.quartus.project designs/<name> --out <build dir>     # prints the prepare record (JSON), as flow/prepare.py does

Reads the design's ``build.yaml`` (the same keys the Vivado flow reads: ``top``, ``part``, ``board``, ``sources``, ``constraints``,
``generics``) and the board's ``pins.yaml`` and writes ``<out>/<top>.qpf`` and ``<out>/<top>.qsf``:

* the family and device from the board file (the build.yaml ``part`` must be the board's part);
* every source by its kind (``.sv`` SYSTEMVERILOG_FILE, ``.v`` VERILOG_FILE, ``.vhd``/``.vhdl`` VHDL_FILE) and every ``.sdc`` as SDC_FILE.
  An ``.xdc``, listed or lying beside build.yaml, is refused: Quartus does not read XDC, and silently dropping it would leave the design
  unconstrained (the agent writes design.sdc instead: agent/core/constraints_sdc.py);
* one ``set_location_assignment`` and one ``IO_STANDARD`` per bit of every top-level port whose name is in the board's pin list, or whose
  entry in the design's spec.yaml ties it to a connector pin (brief 493, flow/connector_ports.py: a signal on a cable keeps its own name). A
  port the board does not have is listed in ``unassigned_ports`` and left without a location, never guessed: the fitter then places it
  anywhere and the ``pins_assigned`` gate (flow/quartus/gates.py) fails on the fitter's own report;
* for MAX 10, the internal configuration mode "single image with memory initialisation" (``INTERNAL_FLASH_UPDATE_MODE "SINGLE IMAGE
  WITH ERAM"``), without which the assembler refuses a design with initialised memory;
* the build.yaml generics and, when the top has a ``BUILD_STAMP`` parameter, the build stamp (the first 8 hex digits of the SHA-256 over
  every source and constraint file, path and content: the same formula as flow/prepare.py, so a design in the repository gets the same
  stamp from either flow).

Top-level port parsing (``top_ports``) reads an ANSI-style SystemVerilog or Verilog port list whose ranges are integer literals; anything
else (a non-ANSI header, a parameterised range, an interface port) raises ValueError naming what it could not read, so a port is never
silently left out. VHDL tops are not supported yet.
"""

from __future__ import annotations

import argparse
import glob
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from flow import connector_ports  # noqa: E402
KINDS = {".sv": "SYSTEMVERILOG_FILE", ".svh": None, ".v": "VERILOG_FILE", ".vh": None, ".vhd": "VHDL_FILE", ".vhdl": "VHDL_FILE"}


# ---- the board ------------------------------------------------------------------------------------------------------------

def board_file(board: str) -> dict[str, Any]:
    f = ROOT / "boards" / board / "board.yaml"
    if not f.is_file():
        raise SystemExit(f"quartus project: no board file boards/{board}/board.yaml")
    return yaml.safe_load(f.read_text()) or {}


def board_pins(board: str) -> dict[str, dict[str, Any]]:
    """Every port of the board's pin list: ``{port: {pin, iostandard, bank?, group, source}}`` (the group's source on each pin)."""
    b = board_file(board)
    f = ROOT / "boards" / board / str(b.get("master_pins") or "pins.yaml")
    data = yaml.safe_load(f.read_text()) or {}
    out: dict[str, dict[str, Any]] = {}
    for g in data.get("groups", []):
        for port, p in (g.get("pins") or {}).items():
            if port in out:
                raise ValueError(f"{f.name}: port {port} is listed twice")
            out[port] = {**p, "group": g["name"], "source": g["source"], **({"direction": g["direction"]} if g.get("direction") else {})}
    return out


def scalar_name(port: str) -> str | None:
    """The scalar spelling of a board port with an index (``KEY[0]``: ``KEY0``; ``HEX0[7]``: ``HEX07``), or None for a port without one."""
    m = re.fullmatch(r"(\w+)\[(\d+)\]", port)
    return m.group(1) + m.group(2) if m else None


def board_port(name: str, pins: dict[str, dict[str, Any]], tied: dict[str, Any] | None = None) -> str | None:
    """The board port a top-level port bit is, or None: its own name, or the scalar spelling of one bit (brief 352 for connectors; brief 460B for every group with an
    index: a customer's one-bit ``KEY0`` is ``KEY[0]``). An index the board does not have, or a spelling that could mean two of its ports, is None. The name is never changed.
    ``tied`` (brief 493, ``flow.connector_ports.ties``): a port with a name of its own that spec.yaml ties to a connector pin is that pin's board port; a near miss of a board
    name is not."""
    if name in pins:
        return name
    hits = [p for p in pins if scalar_name(p) == name]
    if hits:
        return hits[0] if len(hits) == 1 else None
    tie = (tied or {}).get(name)
    return tie.port if tie and tie.port in pins and not connector_ports.near_board_name(name, pins) else None


# ---- the top's ports ------------------------------------------------------------------------------------------------------

def _strip_comments(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", " ", text, flags=re.S)
    return re.sub(r"//[^\n]*", " ", text)


def _balanced(text: str, i: int) -> int:
    """Index just past the parenthesis that closes the one at ``text[i]``."""
    depth = 0
    for j in range(i, len(text)):
        if text[j] == "(":
            depth += 1
        elif text[j] == ")":
            depth -= 1
            if depth == 0:
                return j + 1
    raise ValueError("unbalanced parentheses in the module header")


_DECL = re.compile(r"^(input|output|inout)\b\s*(.*)$", re.S)
_TYPE_WORDS = {"wire", "logic", "reg", "bit", "var", "tri", "signed", "unsigned", "uwire"}


def top_ports(text: str, top: str) -> list[tuple[str, str]]:
    """The top module's ports as ``[(direction, bit name)]``, buses expanded bit by bit (``LEDR[0]`` ...), in declaration order."""
    t = _strip_comments(text)
    m = re.search(rf"\bmodule\s+{re.escape(top)}\b", t)
    if not m:
        raise ValueError(f"module {top} is not in the top file")
    i = m.end()
    while t[i].isspace():
        i += 1
    if t[i] == "#":
        i = t.index("(", i)
        i = _balanced(t, i)
        while t[i].isspace():
            i += 1
    if t[i] != "(":
        raise ValueError(f"module {top}: no port list after the module name")
    body = t[i + 1:_balanced(t, i) - 1]
    ports: list[tuple[str, str]] = []
    direction: str | None = None
    rng: tuple[int, int] | None = None
    for item in (s.strip() for s in body.split(",")):
        if not item:
            continue
        d = _DECL.match(item)
        if d:
            direction, rest = d.group(1), d.group(2)
            rng = None
            # the range (if any) sits after the type words and before the name
            rm = re.search(r"\[\s*([^\]:]+)\s*:\s*([^\]]+)\s*\]", rest)
            if rm:
                try:
                    rng = (int(rm.group(1)), int(rm.group(2)))
                except ValueError:
                    raise ValueError(f"module {top}: port range [{rm.group(1)}:{rm.group(2)}] is not an integer range; "
                                     f"write the board top with literal ranges") from None
                rest = rest[:rm.start()] + " " + rest[rm.end():]
            words = [w for w in rest.split() if w not in _TYPE_WORDS]
            if len(words) != 1:
                raise ValueError(f"module {top}: cannot read the port declaration {item!r}")
            name = words[0]
        else:
            if direction is None:
                raise ValueError(f"module {top}: {item!r} has no direction (a non-ANSI header is not supported)")
            if "[" in item:
                raise ValueError(f"module {top}: cannot read the port declaration {item!r}")
            name = item.split()[-1]
        if not re.fullmatch(r"[A-Za-z_]\w*", name):
            raise ValueError(f"module {top}: cannot read the port name in {item!r}")
        if rng is None:
            ports.append((direction, name))
        else:
            lo, hi = min(rng), max(rng)
            ports += [(direction, f"{name}[{b}]") for b in range(lo, hi + 1)]
    return ports


# ---- the project ----------------------------------------------------------------------------------------------------------

def _expand(patterns: list[str]) -> list[Path]:
    out: list[Path] = []
    for pat in patterns:
        hits = sorted(Path(h) for h in glob.glob(pat if Path(pat).is_absolute() else str(ROOT / pat)))
        if not hits:
            raise SystemExit(f"quartus project: no files match {pat}")
        out += hits
    return out


def _rel(f: Path) -> str:
    try:
        return str(f.resolve().relative_to(ROOT))
    except ValueError:
        return str(f.resolve())


def sources_sha256(files: list[Path]) -> str:
    """flow/prepare.py's formula (path relative to the repository, NUL, content, NUL), so the stamp is the same from either flow."""
    h = hashlib.sha256()
    for f in files:
        h.update(_rel(f).encode() + b"\0" + f.read_bytes() + b"\0")
    return h.hexdigest()


def _q(s: str) -> str:
    return f'"{s}"' if re.search(r"[\s\"]", s) else s


#: brief 458: the registers of the shared shell's synchronisers, marked here for the timing analyser (it gives an MTBF only to a marked chain, and does not read
#: AMD's ASYNC_REG). In the project file, not in the source: the shell's sources are part of the benchmark's recorded fingerprint (benchmark/GRADER_DEPS.json).
SHELL_SYNCHRONISERS = {"shell/rtl/sync2.sv": ("sync2", ("s1", "s2")), "shell/rtl/reset_sync.sv": ("reset_sync", ("q",))}


def synchroniser_marks(sources: list[Path]) -> list[str]:
    """One assignment per register of :data:`SHELL_SYNCHRONISERS` whose source is in the build (an assignment to a missing entity would only be ignored)."""
    here = {_rel(s) for s in sources}
    return [f"set_instance_assignment -name SYNCHRONIZER_IDENTIFICATION FORCED_IF_ASYNCHRONOUS -to {r} -entity {entity}"
            for src, (entity, regs) in SHELL_SYNCHRONISERS.items() if src in here for r in regs]


def qsf_text(top: str, family: str, device: str, sources: list[Path], sdcs: list[Path], generics: dict[str, Any],
             assigned: list[tuple[str, dict[str, Any]]], threads: int = 1) -> str:
    L = [f"# generated by flow/quartus/project.py (brief 351); do not edit, regenerate",
         f'set_global_assignment -name FAMILY "{family}"',
         f"set_global_assignment -name DEVICE {device}",
         f"set_global_assignment -name TOP_LEVEL_ENTITY {top}",
         "set_global_assignment -name PROJECT_OUTPUT_DIRECTORY .",
         f"set_global_assignment -name NUM_PARALLEL_PROCESSORS {int(threads)}",
         # unused pins as inputs, tri-stated with weak pull-ups (Quartus's own default for MAX 10, written down so it is not a guess)
         'set_global_assignment -name RESERVE_ALL_UNUSED_PINS_WEAK_PULLUP "AS INPUT TRI-STATED WITH WEAK PULL-UP"',
         # the timing analyser runs every corner in the compile flow (slow 85 C, slow 0 C, fast 0 C for a C7 MAX 10)
         "set_global_assignment -name TIMING_ANALYZER_MULTICORNER_ANALYSIS ON"]
    if family == "MAX 10":
        # the internal configuration mode that allows initialised memory (ROMs, RAM contents): in the default mode the assembler refuses
        # such a design (error 14703, found by brief 351 on t1_pattern_sequencer). It only shapes the configuration-flash image (.pof);
        # the SRAM .sof is the same kind of file either way
        L.append('set_global_assignment -name INTERNAL_FLASH_UPDATE_MODE "SINGLE IMAGE WITH ERAM"')
    for s in sources:
        kind = KINDS.get(s.suffix.lower())
        if kind:
            L.append(f"set_global_assignment -name {kind} {_q(str(s))}")
    for s in sdcs:
        L.append(f"set_global_assignment -name SDC_FILE {_q(str(s))}")
    L += synchroniser_marks(sources)
    for k, v in generics.items():
        L.append(f"set_parameter -name {k} {v}")
    for port, p in assigned:
        L.append(f"set_location_assignment PIN_{p['pin']} -to {_q(port)}")
        L.append(f'set_instance_assignment -name IO_STANDARD "{p["iostandard"]}" -to {_q(port)}')
    return "\n".join(L) + "\n"


def assigned_pins(design: Path) -> dict[str, dict[str, Any]]:
    """``{top port bit: the board pin it gets, with "port" the board's own name}`` for the review page (brief 352); reads the sources, writes nothing."""
    from flow import vendor
    cfg = yaml.safe_load((Path(design) / "build.yaml").read_text()) or {}
    pins, top = board_pins(str(vendor.board_of(cfg))), str(cfg["top"])
    text = next((t for t in (s.read_text(errors="replace") for s in _expand(cfg.get("sources") or [])) if re.search(rf"\bmodule\s+{re.escape(top)}\b", t)), None)
    out: dict[str, dict[str, Any]] = {}
    tied = connector_ports.of_design(Path(design), ROOT / "boards" / str(vendor.board_of(cfg)))
    for _, p in top_ports(text, top) if text else []:
        b = board_port(p, pins, tied)
        if b:
            out[p] = {**pins[b], "port": b}
    return out


def generate(design: Path, out: Path, threads: int = 1) -> dict[str, Any]:
    design = Path(design).resolve()
    cfg = yaml.safe_load((design / "build.yaml").read_text()) or {}
    sys.path.insert(0, str(ROOT))
    from flow import vendor
    board = vendor.board_of(cfg)
    if vendor.vendor_for_board(board) != "quartus":
        raise SystemExit(f"quartus project: board {board} is not a Quartus board (its board.yaml has no 'flow: quartus')")
    b = board_file(board)
    if str(cfg.get("part", b["part"])).upper() != str(b["part"]).upper():
        raise SystemExit(f"quartus project: build.yaml part {cfg.get('part')} is not the board's part {b['part']}")
    srcs = _expand(cfg.get("sources") or [])
    cons = _expand(cfg.get("constraints") or [])
    bad = [c for c in cons if c.suffix.lower() != ".sdc"] + [f for f in sorted(design.glob("*.xdc")) if f not in cons]
    if bad:
        raise SystemExit("quartus project: Quartus reads SDC, not XDC: " + ", ".join(_rel(c) for c in bad)
                         + " (put the clocks, delays and exceptions in design.sdc and delete the XDC; pins come from the board's pin list by port name)")
    unknown = [s for s in srcs if s.suffix.lower() not in KINDS]
    if unknown:
        raise SystemExit("quartus project: unknown source kind: " + ", ".join(_rel(s) for s in unknown))
    top = str(cfg["top"])
    top_files = [s for s in srcs if re.search(rf"\bmodule\s+{re.escape(top)}\b", s.read_text(errors="replace"))]
    if len(top_files) != 1:
        raise SystemExit(f"quartus project: module {top} is in {len(top_files)} source files, expected 1")
    top_text = top_files[0].read_text(errors="replace")
    try:
        ports = top_ports(top_text, top)
    except ValueError as e:
        raise SystemExit(f"quartus project: {e}") from None
    pins = board_pins(board)
    tied = connector_ports.of_design(design, ROOT / "boards" / board)
    where = {p: board_port(p, pins, tied) for _, p in ports}
    twice = sorted({b for b in where.values() if b and list(where.values()).count(b) > 1})
    if twice:
        raise SystemExit(f"quartus project: board port {twice[0]} is used by two top-level ports: {', '.join(p for p, b in where.items() if b == twice[0])}")
    assigned = [(p, pins[b]) for p, b in where.items() if b]
    unassigned = [p for p, b in where.items() if not b]
    stamp = sources_sha256(srcs + cons)
    generics = dict(cfg.get("generics") or {})
    if re.search(r"\bparameter\b[^;,)]*\bBUILD_STAMP\b", _strip_comments(top_text)):
        # as a decimal integer: Quartus 25.1std reads set_parameter's 32'h... as a 96-bit string ("truncated value with size 96",
        # warning 10230, found on the first real build), so the stamp would not reach the register
        generics["BUILD_STAMP"] = str(int(stamp[:8], 16))
    out = Path(out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{top}.qpf").write_text(f'# generated by flow/quartus/project.py (brief 351)\nPROJECT_REVISION = "{top}"\n')
    (out / f"{top}.qsf").write_text(qsf_text(top, b["family"], b["part"], srcs, cons, generics, assigned, threads))
    return {"design": _rel(design), "variant": "base", "vendor": "quartus", "top": top, "part": b["part"], "family": b["family"],
            "board": board, "sources_sha256": stamp, "build_stamp": stamp[:8],
            "files": [_rel(f) for f in srcs + cons], "sdc": [str(c) for c in cons],
            "ports": len(ports), "assigned_ports": len(assigned), "unassigned_ports": unassigned, "generics": generics}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("design", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--threads", type=int, default=1)
    a = ap.parse_args(argv)
    rec = generate(a.design if a.design.is_absolute() else Path.cwd() / a.design, a.out, a.threads)
    json.dump(rec, sys.stdout)
    print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
