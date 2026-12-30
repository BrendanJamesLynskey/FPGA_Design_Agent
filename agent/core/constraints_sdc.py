"""The constraints stage on a board Quartus builds (brief 352): ``design.sdc`` written from the board's files and checked against them.

``agent/core/constraints.py`` does this for a Vivado board (``design.xdc`` from the master XDC). The two files differ in what they carry:

* an SDC holds timing only. Pins and I/O standards are not in it: ``flow/quartus/project.py`` assigns them from ``boards/<board>/pins.yaml``
  by the top-level port's **name**, so on such a board the top's ports use the board's own names (``LEDR``, ``KEY``; one bit of a group may be
  written as a scalar, ``ARDUINO_IO0`` for ``ARDUINO_IO[0]``, ``KEY0`` for ``KEY[0]``);
* an ``.xdc`` in the design is an error (``FDA-SDC-1``), never ignored: Quartus does not read it, so the design would be unconstrained.

Rules (raw findings, as in constraints.py; the ids that mean the same thing are the same):

- ``FDA-SDC-1`` an XDC file, or an XDC command (``set_property``), in a Quartus design.
- ``FDA-SDC-2`` the board clock's ``create_clock`` is missing or its period is not the board's.
- ``FDA-SDC-3`` no ``derive_clock_uncertainty``: the timing analyser then reports optimistic setup and hold slack.
- ``FDA-CON-1`` a ``create_clock`` on a port that is not one of the board's clock inputs (the ``clocks`` group of pins.yaml).
- ``FDA-CON-5``, ``-10``, ``-11``, ``-12``, ``-13``, ``-17``, ``-18`` waivers without a reason, multicycle pairs, invented or badly ordered I/O delays (the
  same functions as for an XDC: the commands are the same SDC commands).
- ``FDA-CON-6`` a command or a substitution outside the SDC allow-list (an SDC is Tcl: ``exec`` and ``source`` in it are code).
- ``FDA-CON-7`` a port the board's pin list does not have. ``FDA-CON-8`` a port of spec.yaml missing on the top.
- ``FDA-CON-14`` a top port with no clock and no input or output delay (Quartus would report it as unconstrained, after a synthesis).
"""

from __future__ import annotations

import fnmatch
import re
from pathlib import Path
from typing import Any

import yaml

from agent.core import constraints as con
from flow import connector_ports
from flow.quartus import project as qp

SDC_COMMANDS = {
    "create_clock", "create_generated_clock", "derive_pll_clocks", "derive_clock_uncertainty", "set_clock_groups", "set_clock_latency",
    "set_clock_uncertainty", "set_input_delay", "set_output_delay", "set_false_path", "set_multicycle_path", "set_max_delay", "set_min_delay",
    "set_max_skew", "set_net_delay", "set",
}
SDC_SUBSTITUTIONS = {"get_ports", "get_pins", "get_cells", "get_clocks", "get_nets", "get_registers", "get_keepers", "all_inputs", "all_outputs",
                     "all_clocks", "all_registers"}
_GET_PORTS = re.compile(r"\[\s*get_ports\s+(\{[^}]*\}|[^\s\]\[]+(?:\[[^\]]*\])?)\s*\]")


def _board(board_dir: Path) -> dict[str, Any]:
    return yaml.safe_load((Path(board_dir) / "board.yaml").read_text()) or {}


def clock_ports(board_dir: Path) -> set[str]:
    return {p for p, v in qp.board_pins(Path(board_dir).name).items() if v["group"] == "clocks"}


def _slow(board: dict[str, Any], port: str) -> bool:
    return any(re.fullmatch(rx, port) for rx in board.get("slow_ports") or [])


# ---- the generator ----------------------------------------------------------------------------------------------------------

def resource_catalogue(board_dir: Path) -> dict[str, dict[int, str]]:
    """``{resource: {index: board port}}``: every board port in lower case (``ledr[0:9]``), plus board.yaml's ``resources:`` names (``clk50``, ``uart_rx``)."""
    pins = qp.board_pins(Path(board_dir).name)
    cat: dict[str, dict[int, str]] = {}
    for port in pins:
        m = re.match(r"^(\w+?)(?:\[(\d+)\])?$", port)
        cat.setdefault(m.group(1).lower(), {})[int(m.group(2) or 0)] = port
    for name, target in (_board(board_dir).get("resources") or {}).items():
        cat[name] = {i: p for i, p in enumerate(target if isinstance(target, list) else [target]) if p in pins}
    return cat


def _is_output(board: dict[str, Any], pins: dict[str, dict[str, Any]], port: str) -> bool | None:
    """The FPGA-side direction of a board port when the board fixes it: from the pin group's ``direction``, else from the ``resources`` (``uart_tx``)."""
    d = pins[port].get("direction")
    if d in ("in", "out"):
        return d == "out"
    res = board.get("resources") or {}
    return False if port == res.get("uart_rx") else True if port == res.get("uart_tx") else None


def generate_sdc(board_dir: Path, mapping: list[dict[str, str]], tied: dict[str, Any] | None = None) -> dict[str, Any]:
    """``design.sdc`` for ``mapping`` = ``[{resource, port}]``; ``{ok, sdc, ports: {port: width}, needs_timing, errors}``.

    ``port`` must be the board's own name for the resource (the pins are assigned by name), or a name spec.yaml ties to it (``tied``, brief 493). ``needs_timing``: ports that are neither slow nor a clock;
    they get no line here, because a delay that nobody took from a data sheet would be invented."""
    board, pins, cat = _board(board_dir), qp.board_pins(Path(board_dir).name), resource_catalogue(board_dir)
    errors: list[str] = []
    ports: dict[str, int] = {}
    chosen: list[tuple[str, str]] = []                          # (name in the design, board port), one per bit
    for e in mapping:
        res, port = str(e.get("resource", "")).strip().lower(), str(e.get("port", "")).strip()
        m = con._RES_REF.match(res)
        if not m or m.group(1) not in cat:
            errors.append(f"resource {res!r} is not one of this board's: {con.describe_catalogue(cat)}")
            continue
        have = cat[m.group(1)]
        want = sorted(have) if m.group(2) is None else list(range(*(lambda a, b: (min(a, b), max(a, b) + 1))(int(m.group(2)), int(m.group(3) or m.group(2)))))
        gone = [i for i in want if i not in have]
        if gone:
            errors.append(f"resource {res}: no element {gone[0]} (it has {min(have)} to {max(have)})")
            continue
        targets = [have[i] for i in want]
        base = targets[0].split("[")[0]
        if len(targets) == 1 and qp.board_port(port, pins, tied) == targets[0]:
            named = [(port, targets[0])]
        elif len(targets) > 1 and [qp.board_port(f"{port}[{i}]", pins, tied) for i in range(len(targets))] == targets:
            named = [(f"{port}[{i}]", t) for i, t in enumerate(targets)]
        elif port == base and [t for t in targets] == [f"{base}[{i}]" for i in range(len(targets))]:
            named = [(t, t) for t in targets]
        else:
            alias = f" (or {qp.scalar_name(targets[0])})" if len(targets) == 1 and qp.scalar_name(targets[0]) else ""
            errors.append(f"resource {res} -> port {port!r}: on this board the pins are assigned by the port's name, so the top-level port must be called "
                          f"{base if len(targets) > 1 else targets[0]}{alias}, not {port}, unless spec.yaml ties {port} to that connector pin (board_pin_role)" + ("; a bus starts at bit 0" if port == base else ""))
            continue
        dup = [t for _, t in named if t in {b for _, b in chosen}]
        if dup:
            errors.append(f"board port {dup[0]} is mapped twice")
            continue
        chosen += named
        ports[port.split("[")[0]] = max(ports.get(port.split("[")[0], 0), len(targets) if len(targets) > 1 else int((re.search(r"\[(\d+)\]", port) or [0, 0])[1]) + 1)
    clk = board["clock"]
    if not errors and clk["port"] not in {b for _, b in chosen}:
        errors.append(f"the board clock is not in the map: add resource {clk_resource(board)} -> port {clk['port']}")
    if errors:
        return {"ok": False, "errors": errors, "sdc": "", "ports": {}, "needs_timing": []}
    period = 1000.0 / float(clk["freq_mhz"])
    name = clk_resource(board)
    L = ["# design.sdc: written by the board_constraints tool from the board's files (boards/" + Path(board_dir).name + ").",
         "# Timing only: the pins and the I/O standards are assigned from the board's pin list by the top-level port names.", "",
         f"# the board clock, {clk['freq_mhz']} MHz on pin {clk['pin']}",
         f"create_clock -name {name} -period {period:.3f} [get_ports {{{clk['port']}}}]"]
    for n, b in chosen:
        if pins[b]["group"] == "clocks" and b != clk["port"]:
            mhz = pins[b].get("freq_mhz")
            if mhz:
                L.append(f"create_clock -name {b.lower()} -period {1000.0 / float(mhz):.3f} [get_ports {{{n}}}]")
    L += ["# the clocks of any PLL, and the jitter and uncertainty of every clock", "derive_pll_clocks", "derive_clock_uncertainty"]
    needs: list[str] = []
    groups: dict[str, tuple[bool, list[str]]] = {}
    for n, b in chosen:
        if pins[b]["group"] == "clocks":
            continue
        out = _is_output(board, pins, b)
        if not _slow(board, b) or out is None:
            needs.append(n)
            continue
        g = groups.setdefault(n.split("[")[0], (out, []))
        g[1].append(n)
    for base, (out, names) in groups.items():
        ref = f"{base}[*]" if len(names) > 1 else names[0]
        if out:
            L += ["", f"# {base}: a slow output, registered in the design; nothing outside samples it against the clock, so the zero delay is a placeholder and the path is not timed",
                  f"set_output_delay -clock {name} 0.000 [get_ports {{{ref}}}]", f"set_false_path -to [get_ports {{{ref}}}]"]
        else:
            L += ["", f"# {base}: an asynchronous input, synchronised in the design; the zero delay is a placeholder and the path into the synchroniser is not timed",
                  f"set_input_delay -clock {name} 0.000 [get_ports {{{ref}}}]", f"set_false_path -from [get_ports {{{ref}}}]"]
    return {"ok": True, "sdc": "\n".join(L) + "\n", "ports": ports, "needs_timing": needs, "errors": []}


def clk_resource(board: dict[str, Any]) -> str:
    port = board["clock"]["port"]
    return next((k for k, v in (board.get("resources") or {}).items() if v == port), port.lower())


# ---- the checker ------------------------------------------------------------------------------------------------------------

def ports_in(code: str) -> list[str]:
    """Every name or pattern inside the ``[get_ports ...]`` of a line."""
    out: list[str] = []
    for m in _GET_PORTS.finditer(code):
        out += m.group(1).strip("{} ").split()
    return out


def _hits(pattern: str, port: str) -> bool:
    """SDC wildcard match of a design port bit; ``LEDR`` and ``LEDR[*]`` both mean every bit of the bus."""
    rx = fnmatch.translate(pattern.replace("[", "\x01").replace("]", "\x02")).replace("\x01", r"\[").replace("\x02", r"\]")
    return bool(re.match(rx, port)) or port.split("[")[0] == pattern


def check_sdc(text: str, board_dir: Path, tied: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """``tied`` (brief 493): the ports spec.yaml ties to a connector pin, which keep their own names (``flow.connector_ports``)."""
    board, pins = _board(board_dir), qp.board_pins(Path(board_dir).name)
    lines = text.splitlines()
    out: list[dict[str, Any]] = []

    def add(rule: str, n: int, msg: str) -> None:
        out.append({"rule": rule, "line": n, "text": lines[n - 1].strip() if 0 < n <= len(lines) else "", "message": msg})

    clocks, clk = clock_ports(board_dir), board["clock"]
    want = 1000.0 / float(clk["freq_mhz"])
    seen_clock = uncertainty = False
    names = {*pins, *(n for n in map(qp.scalar_name, pins) if n and qp.board_port(n, pins)), *(n for n in tied or {} if qp.board_port(n, pins, tied))}
    for n, raw in enumerate(lines, 1):
        code = raw.split("#", 1)[0]
        if not code.strip():
            continue
        targets = ports_in(code)
        for p in targets:
            if not any(_hits(p, x) for x in names):
                add("FDA-CON-7", n, f"port {p} is not in the board's pin list (boards/{Path(board_dir).name}/pins.yaml). Top-level ports use the board's names: "
                                    f"{', '.join(sorted({x.split('[')[0] for x in pins}))}")
        if re.search(r"\bderive_clock_uncertainty\b", code):
            uncertainty = True
        if re.search(r"\bcreate_clock\b", code):
            for p in targets:
                if p not in clocks:
                    add("FDA-CON-1", n, f"create_clock on port {p}, which is not one of the board's clock inputs ({', '.join(sorted(clocks))})")
            if clk["port"] in targets:
                seen_clock = True
                m = re.search(r"-period\s+\{?([0-9.]+)", code)
                if not m or abs(float(m.group(1)) - want) > 0.001:
                    add("FDA-SDC-2", n, f"the board clock {clk['port']} is {clk['freq_mhz']} MHz: its period is {want:.3f} ns")
        if con._WAIVER.search(code) and not con._comments_above(lines, n):
            add("FDA-CON-5", n, "timing waiver without a comment line above it")
        if con._MULTICYCLE.search(code) and not any(con._ENABLE_WORDS.search(c) for c in con._comments_above(lines, n)):
            add("FDA-CON-5", n, "multicycle path without a comment above it that names the enable making the path multi-cycle")
    if not seen_clock:
        add("FDA-SDC-2", 0, f"no create_clock on the board clock {clk['port']} ({want:.3f} ns)")
    if not uncertainty:
        add("FDA-SDC-3", 0, "no derive_clock_uncertainty: without it the timing analyser leaves the clock's jitter and uncertainty out of every slack")
    out += con._multicycle_pairs(lines) + con._sta_book_findings(lines)
    out += con.io_delay_findings(text, {"slow_ports": [*(board.get("slow_ports") or []), *_alias_patterns(board),
                                                     *(re.escape(n) for n in tied or {} if (b := qp.board_port(n, pins, tied)) and _slow(board, b))]})
    return out


def _alias_patterns(board: dict[str, Any]) -> list[str]:
    """The slow-port patterns for the scalar spelling of one bit (``ARDUINO_IO\\[1\\]`` also as ``ARDUINO_IO1``)."""
    return [p.replace(r"\[", "").replace(r"\]", "") for p in board.get("slow_ports") or [] if r"\[" in p]


def check_sdc_safety(text: str) -> list[dict[str, Any]]:
    """``FDA-CON-6`` (and ``FDA-SDC-1`` for an XDC command): what an SDC may contain. The timing analyser evaluates the file as Tcl."""
    out: list[dict[str, Any]] = []
    known: set[str] = set()
    for n, raw in enumerate(text.replace("\r\n", "\n").replace("\r", "\n").split("\n"), 1):
        code, problems = con.tcl_line(raw, SDC_SUBSTITUTIONS)    # where Tcl reads # as a comment
        out += [{"rule": "FDA-CON-6", "line": n, "text": raw.strip(), "message": m} for m in problems]
        if not code.strip():
            continue

        def add(msg: str, rule: str = "FDA-CON-6") -> None:
            out.append({"rule": rule, "line": n, "text": raw.strip(), "message": msg})

        m = re.match(r"\s*set\s+(\w+)\s+\[\s*(get_\w+|all_\w+)\b", code)
        if m:
            known.add(m.group(1))
        elif re.match(r"\s*set\s", code):
            add("'set' is only allowed as: set NAME [get_ports|get_registers|... ...]")
        if code.rstrip().endswith("\\"):
            add("line continuation is not allowed (one command per line)")
        for stmt in (x for x in code.split(";") if x.strip()):
            first = stmt.split()[0]
            if first == "set_property":
                add("set_property is an XDC command: Quartus does not read it. Pins and I/O standards come from the board's pin list by port name; "
                    "an SDC holds timing only", "FDA-SDC-1")
            elif first not in SDC_COMMANDS:
                add(f"command {first!r} is not in the SDC allow-list")
        for sub in re.findall(r"\[\s*([A-Za-z_][\w:]*)", re.sub(r"\{[^}]*\}", "", code)):
            if sub not in SDC_SUBSTITUTIONS:
                add(f"substitution [{sub} ...] is not in the SDC allow-list")
        bare = re.sub(r"(?<![\w-])-source\b", "", re.sub(r"\{[^}]*\}", "", code))
        if any(u not in known for u in re.findall(r"\$(\w+)", bare)) or re.search(r"\$[{(]|\b(exec|source|eval)\b", bare):
            add("variable use or exec/source/eval outside braces is not allowed")
        if re.search(r"\{[^}]*\[\s*(exec|source|eval|open|file)\b", code):
            add("a command substitution inside braces is not allowed")
    return out


BLOCKING = ("FDA-SDC-1", "FDA-SDC-2", "FDA-SDC-3", "FDA-CON-1", "FDA-CON-6", "FDA-CON-7")


def build_blockers(design: Path, constraint_files: list[Path], board_dir: Path) -> list[dict[str, Any]]:
    """What makes a build, or an earlier build's reports, worthless as evidence: an XDC, a command outside the allow-list, or a board clock that is missing,
    has the wrong period or has no uncertainty (setup and hold would then be judged against the wrong clock)."""
    out = xdc_findings(design, constraint_files)
    text = "\n".join(f.read_text(errors="replace") for f in constraint_files if f.suffix == ".sdc")
    return out + [x for x in check_sdc_safety(text) + check_sdc(text, board_dir, connector_ports.of_design(design, board_dir)) if x["rule"] in BLOCKING]


# ---- the design as a whole --------------------------------------------------------------------------------------------------

def xdc_findings(design: Path, constraint_files: list[Path]) -> list[dict[str, Any]]:
    """``FDA-SDC-1`` for every .xdc of the design: beside it, or listed in build.yaml."""
    files = dict.fromkeys([*sorted(Path(design).glob("*.xdc")), *(f for f in constraint_files if f.suffix.lower() == ".xdc")])
    return [{"file": f.name, "rule": "FDA-SDC-1", "line": 0, "text": "", "message": f"{f.name} is a Vivado constraint file and this board is built by Quartus, which does "
             "not read XDC. Delete it and constrain the design in design.sdc (board_constraints writes it)"} for f in files]


def top_findings(board_dir: Path, top: str, ports: list[tuple[str, str]] | None, sdc_text: str | None, spec_ports: list[str],
                 other_module_ports: set[str] | None = None, tied: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """The top module against the board, the spec and the SDC. ``ports``: ``flow.quartus.project.top_ports``'s list (None: no source yet, nothing to check)."""
    if ports is None:
        return []
    pins = qp.board_pins(Path(board_dir).name)
    out: list[dict[str, Any]] = []

    def add(rule: str, msg: str) -> None:
        out.append({"file": "rtl", "rule": rule, "line": 0, "text": f"module {top}", "message": msg})

    unknown = [p for _, p in ports if qp.board_port(p, pins, tied) is None]
    for b in dict.fromkeys(p.split("[")[0] for p in unknown):
        add("FDA-CON-7", f"top port {b} ({', '.join(p for p in unknown if p.split('[')[0] == b)[:80]}) is not in the board's pin list and spec.yaml ties it to no connector pin (board_pin_role), so it would get no pin. The board's ports: "
                         f"{', '.join(sorted({x.split('[')[0] for x in pins}))}")
    where: dict[str, list[str]] = {}
    for _, p in ports:
        if b := qp.board_port(p, pins, tied):
            where.setdefault(b, []).append(p)
    for b, ps in where.items():
        if len(ps) > 1:
            add("FDA-CON-7", f"top ports {' and '.join(ps)} are the same board port {b}: one pin cannot serve two ports")
    have = {p.split("[")[0] for _, p in ports}
    elsewhere = {con._base(p) for p in other_module_ports or ()}
    for s in dict.fromkeys(spec_ports):
        same = have | {qp.board_port(p, pins, tied) for _, p in ports}
        if s not in same and s not in elsewhere and re.split(r"[:.\s]+", s.strip())[-1] not in elsewhere:
            add("FDA-CON-8", f"spec.yaml declares port {s}, but the top module {top} has no port {s}. Every port the spec declares must exist on the top, even "
                             f"when the design does not use it: declare it, never delete it, and {con.UNUSED_SINK}." + con.own_name_hint(s, tied))
    if sdc_text is None:
        return out
    covered = {"input": set(), "output": set()}
    for raw in sdc_text.splitlines():
        code = raw.split("#", 1)[0]
        m = re.search(r"\b(create_clock|set_input_delay|set_output_delay)\b", code)
        if m:
            covered["output" if m.group(1) == "set_output_delay" else "input"].update(ports_in(code))
    miss: dict[str, tuple[str, list[str]]] = {}
    for d, p in ports:
        if p in unknown:
            continue
        for side in (("input", "output") if d == "inout" else (d,)):
            if not any(_hits(c, p) for c in covered[side]):
                miss.setdefault(p.split("[")[0], (side, []))[1].append(p)
    for b, (side, bits) in miss.items():
        add("FDA-CON-14", f"top port {b} ({len(bits)} bit) has no constraint in design.sdc: a clock needs create_clock, any other {side} port set_{side}_delay (for a slow or "
                          "asynchronous port also the commented set_false_path; board_constraints writes all three for the board's slow ports)")
    return out
