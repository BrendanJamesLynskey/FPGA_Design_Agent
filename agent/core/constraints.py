"""A deterministic constraints checker for ``design.xdc`` against the board's files.

Rules (raw findings, rule id plus the offending line; no fix hints):

- ``FDA-CON-1`` a ``create_clock`` on a port that is not the board's dedicated clock input
  (``boards/<board>/board.yaml`` ``clock.port``). A button or switch used as a clock is the hazard the
  Packt/Bruno Ch. 4 demo shows on purpose (``create_clock`` on BTNC); see
  ``research/books_assessment_2026-10-31.md``. Brief 465: a clock that comes in from outside is accepted when the request itself names the port, spec.yaml
  declares it as a clock, and design.xdc places it on a clock-capable pin of a Pmod connector (``connector_clock_pins``, read from the board's master XDC).
- ``FDA-CON-2`` ``CLOCK_DEDICATED_ROUTE FALSE``: it turns off the check that a clock input sits on a
  clock-capable pin.
- ``FDA-CON-3`` a PACKAGE_PIN or IOSTANDARD that differs from the board's master XDC for the same port.
- ``FDA-CON-4`` two ports on one package pin, or a pin the master XDC does not use. (Ports may have the design's
  own names: the pin and I/O standard are checked against the master by PIN, 05c2.)
- ``FDA-CON-5`` a ``set_false_path`` or ``set_clock_groups -asynchronous`` with no comment in the eight lines above
  (waivers carry a reason, UG949 ch. 5/6). Brief 20 extends it to ``set_multicycle_path`` (the comment must name the
  enable that makes the path multi-cycle: a word such as enable, en, CE, "1 in N", "every N") and to
  ``set_max_delay -datapath_only`` (the comment must name the synchroniser or crossing structure: sync, synchroniser,
  ASYNC_REG, Gray, handshake, FIFO, XPM).
- Brief 493, over ``FDA-CON-3``, ``-7`` and ``-8``: a signal on a connector keeps its own name (``spi_cs_n``) on the top when spec.yaml ties the port to a connector pin
  (``flow/connector_ports.py``) and design.xdc puts it on exactly that pin. Another pin is ``FDA-CON-3``; a pin used twice is ``FDA-CON-4``; a near miss of a board name, a
  signal tied to no pin and a renamed fixed peripheral (LED, switch, display) stay ``FDA-CON-7``.
- ``FDA-CON-10`` (brief 20) a ``set_multicycle_path N -setup`` with no ``set_multicycle_path N-1 -hold`` on the same
  ``-from``/``-through``/``-to`` (any ``-start``/``-end`` choice): the hold check then moves N-1 cycles with the
  capture edge (UG903 ch. 5; brief 20 E2 measured it: Vivado raises only XDCH-1, a Warning, and hold fails by 4.7 ns at
  200 MHz). Allowed only
  when a comment above says the hold check stays at its default on purpose ("hold" with "default", "intentional" or
  "on purpose").
- ``FDA-CON-11`` (brief 20 part B, ``flow/io_check.py`` static rules) an input or output delay that is invented: a
  non-zero delay on a port the board lists as slow or asynchronous (``board.yaml`` ``slow_ports``: buttons, switches,
  LEDs, the USB-UART; these take a 0 ns placeholder and a commented false path), or a non-zero delay with no comment
  above naming the data-sheet terms it comes from (tCO, tSU, tH, trace, skew, data valid). Brief 20 part A's agent
  runs gave such ports made-up delays and, once, negative output delays to pass timing.
- ``FDA-CON-12`` (brief 20 part B) ``-min`` larger than ``-max`` on the same ports, clock and edge (Vivado says
  nothing: fixture I3), or a delay that a later line replaces because that line has no ``-add_delay`` (fixture I5b: a DDR
  input's falling-edge lines without it left the rising edge untimed).
- ``FDA-CON-13`` (brief 20 part B) a delay relative to a clock defined later in the file: Vivado drops the delay
  (CRITICAL WARNING 12-4739, fixture V4).
- ``FDA-CON-16`` (brief 250) a ``create_clock`` on a register's ``Q`` pin: a clock made in fabric from another clock (a divider, a
  toggle flop) is a generated clock of its source, ``create_generated_clock -source``, not a new master clock. A master clock there
  starts a new, unrelated clock domain and loses the source clock's latency (Bhasker and Chadha 2009, section 7.3). The outputs of
  hard blocks that have no source clock in the design (a BSCAN's ``INTERNAL_TCK``, a PS8's ``pl_clk0``) are not register pins and pass.
- ``FDA-CON-17`` (brief 250) a ``set_false_path`` whose comment gives, as the reason, that the path is sampled at a known time ("every
  8 clocks", "stable for 16 cycles", "one in 4"): that is a multicycle path, which keeps the path constrained and optimised; a false path
  removes it from timing altogether (section 8.4, section 10.11). Only register-to-register lines (``get_cells``/``get_pins``, no
  ``get_ports``): a slow port's commented false path is the house rule (FDA-CON-11). Reasons that make a false path right (a synchroniser, a
  static or asynchronous input) are left alone.
- ``FDA-CON-18`` (brief 250) a ``set_multicycle_path`` from one clock to another of a different period (both ``create_clock`` periods stated
  in the file) that says neither ``-start`` nor ``-end``: the cycle count is then taken on the default clock of the option (capture for
  setup, launch for hold), which for a fast-to-slow or slow-to-fast path moves the check by a different time (section 8.8; brief 20 E8b
  measured 15 ns where 10 ns was meant).
- ``FDA-CON-8`` (``check_top_ports``) a port that ``spec.yaml`` declares is not a port of the top module. The hidden
  bench of a task is written against the spec's ports, so a port the design "does not need" must still exist.
  Brief 309: a spec port that matches one board port by a unique **normalised** name (case, underscores and hyphens ignored, a bus index dropped: ``clk25``
  for ``clk_25``) counts as that board port for FDA-CON-7 and FDA-CON-8, so the XDC and the top may use either name; ``match_board_ports`` returns the mapping
  (recorded by the ``check_constraints`` tool in ``build/constraints_port_map.json``) and, for a name that matches several board ports, the candidates
  (the finding then names them and no match is made).
  Brief 319: a spec port with no such match that is the **only clock-role port** of the spec (a single-bit input named in ``clocks:``, or whose ``board_pin_role`` says
  clock) counts as the board's one clock port (``board.yaml`` ``clock.port``) when that board port is not itself a spec port; with two clock-role ports no guess is made.
- ``FDA-CON-9`` (``check_top_ports``) the board's USB-UART is a pair (``board.yaml`` ``uart``): when the design uses the
  test shell, or uses either UART pin, the top has both, and design.xdc constrains both. Brief 08a: ``c14_nexys_tiny_cnn``
  run 1 left ``UART_TXD_IN`` out because the design only sends, and the bench, which drives it, scored 0 of 5.

  Brief 455: a port name the **request itself** writes as code and spec.yaml declares is accepted by FDA-CON-7 as it stands, unless it is a near miss of a board name
  (``requested_port_names``): the customer's bench is written against it, and FDA-CON-3 and FDA-CON-4 still check its pin and I/O standard.
- ``FDA-CON-20`` (brief 358, ``flow/pin_groups.py``) a board pin group (a multi-bit port, or an ordered group of ``board.yaml`` ``resources``) that spec.yaml
  declares at the board's width and the top declares narrower. Wording never fails a design; everything else is advice, or a question to the Clarifier
  (docs/board_pin_groups.md).

Goal kind "block for a shell" (brief 235; ``Config.block_shell``, the ``.block_for_shell`` marker in the design): the design is a block inside
a supplied shell, not a board top, so the board-top rules above do not apply. ``check_block_xdc`` and ``check_block_ports`` replace them:

- ``FDA-BLK-1`` a pin, an I/O standard or any port reference in the XDC: a block has no board pins (the shell has them).
- ``FDA-BLK-2`` ``create_clock`` or ``create_generated_clock``: the shell owns the clock (the block gets it on its ``clk`` port).
- ``FDA-BLK-3`` any other timing command (delays, waivers, clock groups, max delay): the shell's constraints own every crossing.
- ``FDA-BLK-4`` a port of the shell interface (``boards/<board>/shell/shell.yaml``) missing on the top module.
- ``FDA-BLK-5`` a shell port with the wrong direction or width.
- ``FDA-BLK-6`` a top port the shell does not connect (it would float).
An empty or absent ``design.xdc`` passes.

The master-XDC parser is ``tools/inventory_check.py``'s.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

from flow import connector_ports, spec_read
from tools.inventory_check import board_gt_pins, parse_gt_pins, parse_xdc  # noqa: F401  (brief 336)

#: brief 420: the one text on an unused input, in every message that asks for a port the design may not use; what it says is what the write tool accepts
UNUSED_SINK = ("read an input or bits that are unused on purpose in a named sink (SystemVerilog: `wire unused_ok = &{1'b0, <the unused signals or bits>};`, with a "
               "comment saying why; Verilator does not report a signal whose name holds `unused`). That is code, not a waiver; a `verilator lint_off` comment is a "
               "waiver, and the write is refused")

_CLOCK = re.compile(r"create_clock\b.*?get_ports\s*\{?\s*([^\s}\]]+)", re.I)
_DEDICATED = re.compile(r"CLOCK_DEDICATED_ROUTE\s+(FALSE|0)", re.I)
_WAIVER = re.compile(r"\b(set_false_path|set_clock_groups\b.*-asynchronous)", re.I)
_MULTICYCLE = re.compile(r"\bset_multicycle_path\b", re.I)
_DATAPATH_ONLY = re.compile(r"\bset_max_delay\b.*-datapath_only", re.I)
_ENABLE_WORDS = re.compile(r"\b(enable[sd]?|en|ce|clock[- ]enable|1[- ]in[- ]\d+|one (clock |cycle )?in \d+|every \d+|"
                           r"every (second|other|third|fourth|\w+th)( \w+)? (clock|cycle|edge)s?)\b|_en\b|\ben_", re.I)
_SYNC_WORDS = re.compile(r"(sync|synchroni[sz]|async_reg|gray|handshake|fifo|xpm|crossing)", re.I)
_HOLD_WAIVER = re.compile(r"hold\b.*\b(default|intentional|on purpose)|\b(default|intentional|on purpose)\b.*\bhold", re.I)


_CLOCK_ON_Q = re.compile(r"\bcreate_clock\b.*\bget_pins\b.*/Q\s*[\]}\s]", re.I)
_FALSE_PATH = re.compile(r"\bset_false_path\b", re.I)
_SAMPLED_REASON = re.compile(r"\bevery \d+ (clock|cycle)s?\b|\b(stable|settled?|steady) for \d+|\b(one|1) in \d+\b|\bmulti-?cycle\b|"
                             r"\bsampled? (it )?(only )?(once )?every\b", re.I)
_FALSE_PATH_OK_REASON = re.compile(r"sync|gray|handshake|fifo|xpm|crossing|asynchronous|\basync\b|\bstatic\b|button|switch|reset|debounc|"
                                   r"external|\bpin\b|\bport\b|\bled\b", re.I)
_CREATE_CLOCK = re.compile(r"\bcreate_clock\b", re.I)

# Brief 336: dedicated transceiver pins (MGTREFCLK, GTH RX/TX): parse_gt_pins and board_gt_pins live in tools/inventory_check.py (shared with flow/architecture.py).
_PLACED = re.compile(r"set_property\s+(?:-dict\s*\{\s*)?PACKAGE_PIN\s+(\w+)([^}\]]*)\}?\s*\[get_ports\s*\{?\s*((?:[^\s{}\[\]]|\[\d+\])+)\s*\}?\s*\]", re.I)


def placed_pins(xdc_text: str) -> dict[str, tuple[str, str, int]]:
    """``{port: (pin, the rest of the property list, line)}`` for every PACKAGE_PIN line of a design's XDC, with or without an IOSTANDARD."""
    out: dict[str, tuple[str, str, int]] = {}
    for n, line in enumerate(xdc_text.splitlines(), 1):
        m = _PLACED.search(line.split("#", 1)[0])
        if m:
            out[m.group(3)] = (m.group(1), m.group(2), n)
    return out


def _clock_periods(lines: list[str]) -> dict[str, float]:
    """Period (ns) of each ``create_clock`` of the file that states one: by ``-name``, else by the port it is on."""
    out: dict[str, float] = {}
    for line in lines:
        code = line.split("#", 1)[0]
        if not _CREATE_CLOCK.search(code):
            continue
        p = re.search(r"-period\s+([0-9.]+)", code)
        nm = re.search(r"-name\s+\{?([\w.\[\]]+)\}?", code) or re.search(r"get_ports\s+\{?\s*([\w.\[\]]+)", code)
        if p and nm:
            out[nm.group(1)] = float(p.group(1))
    return out


def _comments_above(lines: list[str], n: int) -> list[str]:
    """The comment lines among the eight lines above line ``n`` (1-based)."""
    return [l for l in lines[max(0, n - 9):n - 1] if l.lstrip().startswith("#")]


def _mcp_key(code: str) -> tuple[str, int | None, str, str]:
    """(kind, N, edge, path) of a set_multicycle_path line: kind setup/hold, edge start/end (the default for the kind
    when not given), path = the -from/-through/-to text with whitespace normalised."""
    kind = "hold" if re.search(r"-hold\b", code) else "setup"
    edge = "start" if re.search(r"-start\b", code) else "end" if re.search(r"-end\b", code) else (
        "end" if kind == "setup" else "start")
    m = re.search(r"set_multicycle_path\s+(?:-\w+\s+)*?(\d+)\b", code)
    n = int(m.group(1)) if m else None
    rest = re.sub(r"-(setup|hold|start|end)\b", " ", code.split("set_multicycle_path", 1)[1])
    rest = re.sub(r"(?<![\w\[])\d+(?![\w\]])", " ", rest, count=1)
    return kind, n, edge, " ".join(rest.replace(";", " ").split())


# Buses whose bits benchmark specs name as scalar ports (JA1, QSPI_DQ0, ACL_INT1): Pmod and connector pins.
# LED, SW, AN, VGA_* and the like are written as the bus (``LED[0]``), never ``LED0``.
SCALAR_BUS_FAMILIES = re.compile(r"^(J[A-D]|XA_[NP]|QSPI_DQ|ACL_INT|ETH_RXD|ETH_TXD|SD_DAT)$")
_PORT_BASE = re.compile(r"^([A-Za-z_]\w*?)(?:\[(\d+)\])?$")


def _norm_port(name: str) -> str:
    """Brief 309: a port name as compared across the spec and the board file: case and underscores (and hyphens) ignored, a bus index dropped."""
    return re.sub(r"[_\-]", "", re.sub(r"\[\d+\]$", "", str(name).strip())).lower()


def match_board_ports(spec_ports: Any, master_ports: set[str], clock_ports: Any = None, board_clock: str | None = None) -> dict[str, dict[str, Any]]:
    """Brief 309 (307's p5 run 3: the spec said ``clk25``, the board file ``clk_25``, and checks FDA-CON-7 and FDA-CON-8 refused either name).

    A spec port that is not a master-XDC name (or a bus of one) is matched to a board port by its **normalised** name (case, underscores and hyphens
    ignored, a bus index dropped), and only when the match is **unique**. Returns ``{"mapped": {spec port: board port}, "ambiguous": {spec port: [board
    ports]}}``; a name with no normalised match is in neither (it is judged as before). Mapped names are recorded by the ``check_constraints`` tool in the
    run's ``build/constraints_port_map.json``; an ambiguous one stays an error that names its candidates.

    Brief 319 (310's p6 run 2: the spec's one clock port ``clk`` against the board's ``clk_25``, which no normalised name joins): a spec port that has no
    match by name and is the **only clock-role port** of the spec (``spec_clock_port_names``) is the board's single clock resource (``board_clock``,
    board.yaml ``clock.port``) when that board port is itself not a spec port and is in the master XDC. Two clock-role ports, or none, make no such guess."""
    bases = {re.sub(r"\[\d+\]$", "", p) for p in master_ports}
    by_norm: dict[str, list[str]] = {}
    for b in sorted(bases):
        by_norm.setdefault(_norm_port(b), []).append(b)
    mapped: dict[str, str] = {}
    ambiguous: dict[str, list[str]] = {}
    for sp in dict.fromkeys(_base(p) for p in spec_ports or []):
        if sp in master_ports or sp in bases:
            continue
        cands = by_norm.get(_norm_port(sp), [])
        if len(cands) == 1:
            mapped[sp] = cands[0]
        elif len(cands) > 1:
            ambiguous[sp] = cands
    only = list(dict.fromkeys(_base(p) for p in clock_ports or []))
    spec_names = {_base(p) for p in spec_ports or []}
    if (len(only) == 1 and board_clock and only[0] in spec_names and only[0] not in mapped and only[0] not in ambiguous
            and only[0] not in master_ports and only[0] not in bases and board_clock in bases and board_clock not in spec_names):
        mapped[only[0]] = board_clock
    return {"mapped": mapped, "ambiguous": ambiguous}


def requested_port_names(spec: Any, request: str) -> set[str]:
    """Brief 455: the ports whose names the customer fixed: declared in spec.yaml and written as code (`` `name` ``) in the request itself (``spec.md``). A name only the
    agent chose is not one, so a design for a request that leaves the names open still uses the board's."""
    return {n for n in spec_port_names(spec) if re.search(rf"`{re.escape(n)}(?=[`\[\s])", request or "")}


def port_name_problem(port: str, master_ports: set[str], aliases: dict[str, Any] | None = None, requested: Any = None) -> str | None:
    """None if ``port`` (as written in a ``get_ports``) is a master-XDC name, a bit of a master bus, or a
    benchmark-convention scalar of a connector bus; else the message naming the master-XDC form.

    ``aliases`` (brief 309): ``match_board_ports``'s result for the spec's ports. A port that is one of the spec's uniquely mapped names is the design's own name for
    that board port (the pin and the I/O standard are then checked by pin, as for any design name); an ambiguous one names its candidates.

    ``requested`` (brief 455): :func:`requested_port_names`. Such a port keeps the customer's name, unless it is a near miss of a board name (``LED0`` for ``LED[0]``, a
    difference of case only), which is still refused with the board's form."""
    if port in master_ports:
        return None
    if aliases:
        if port in aliases.get("mapped", {}):
            return None
        if port in aliases.get("ambiguous", {}):
            c = aliases["ambiguous"][port]
            return (f"port {port} (a name of the spec) matches more than one board port by name: {', '.join(c)}; the match is not made. Use the board's own "
                    f"name for the pin you mean ({c[0]} or {c[-1]}) and map the spec's port to it in the top")
    m = _PORT_BASE.match(port)
    bases = {re.sub(r"\[\d+\]$", "", p) for p in master_ports}
    if m and m.group(1) in bases:
        return None                                            # a bus name, or a bit of one, in the master's own form
    g = re.fullmatch(r"(\w*?[A-Za-z_])(\d+)", port)
    if g and f"{g.group(1)}[{g.group(2)}]" in master_ports:
        if SCALAR_BUS_FAMILIES.match(g.group(1)):
            return None
        return (f"port {port} is not a master-XDC port name; the master XDC has {g.group(1)}[{g.group(2)}], bit "
                f"{g.group(2)} of bus {g.group(1)}. Declare the top-level port as the bus {g.group(1)} and use "
                f"{g.group(1)}[{g.group(2)}]")
    near = sorted(b for b in bases if b.lower() == (m.group(1).lower() if m else port.lower()))
    hint = f" (the master XDC has {near[0]})" if near else ""
    if not near and (m.group(1) if m else port) in (requested or ()):
        return None
    return (f"port {port} is neither a master-XDC port name nor a bus of one{hint}. Top-level ports use the master "
            f"XDC's names (e.g. CLK100MHZ, BTNC, LED[0] of bus LED, SW[0] of bus SW)")


def connector_clock_pins(xdc_text: str) -> dict[str, str]:
    """Brief 465: ``{pin: master port}`` of the Pmod pins (JA, JB ..) that can take a clock: the P side of an MRCC or SRCC pair, as the site name in the
    master XDC's own comment says (``#IO_L13P_T2_MRCC_15``). Empty for a board whose master XDC does not say; buttons and switches are never in it."""
    row = re.compile(r"PACKAGE_PIN\s+(\w+).*get_ports\s*\{\s*(J[A-Z]{1,4}\[\d+\])\s*\}.*#\s*IO_L\d+P_\w*(?:MRCC|SRCC)", re.I)
    return {m.group(1): m.group(2) for m in map(row.search, xdc_text.splitlines()) if m}


def on_board_clocks(spec_clocks: Any, tied: dict[str, connector_ports.Pin] | None) -> list[str]:
    """Brief 493: the spec's clock-role ports without the ones that come in on a connector (an SPI clock), so that the only one left can be the board's clock (brief 319)."""
    off = {_base(p) for p in tied or {}}
    return [c for c in spec_clocks or [] if _base(c) not in off]


def tied_port_problem(port: str, pin: str, tie: connector_ports.Pin, by_pin: dict[str, str], requested: Any = None) -> tuple[str, str] | None:
    """Brief 493: ``(rule, message)`` for a port with a name of its own that spec.yaml ties to a connector pin, or None when design.xdc puts it on exactly that pin."""
    near = None if _base(port) in (requested or ()) else connector_ports.near_board_name(port, set(by_pin.values()))
    if near:
        return "FDA-CON-7", (f"port {port} is a near miss of the board's own port name {near} and would be read as it. Name it for the signal it carries, or use {tie.port}, the "
                             f"board's name for the pin spec.yaml ties it to")
    if pin != tie.pin:
        return "FDA-CON-3", (f"{port} on {pin}{f' ({by_pin[pin]})' if pin in by_pin else ''}, but spec.yaml ties {port} to {tie.port}, which is {tie.pin}")
    return None


def check_xdc(xdc_text: str, board_dir: Path, spec_ports: Any = None, spec_clocks: Any = None, requested: Any = None,
              tied: dict[str, connector_ports.Pin] | None = None) -> list[dict[str, Any]]:
    """``spec_ports`` (brief 309): the spec's port names; one that matches a board port by a unique normalised name (``match_board_ports``) may be the
    design's own name for it in the XDC. ``spec_clocks`` (brief 319): the spec's clock-role ports (``spec_clock_port_names``); the only one is the board's clock.
    ``requested`` (brief 455): the port names the request fixes (``requested_port_names``); they are the design's own names, checked by pin.
    ``tied`` (brief 493): the ports spec.yaml ties to a connector pin (``flow.connector_ports``); each keeps its own name on exactly that pin."""
    board = yaml.safe_load((board_dir / "board.yaml").read_text())
    master, _ = parse_xdc((board_dir / board["master_xdc"]).read_text())
    clock_port = board["clock"]["port"]
    by_pin: dict[str, str] = {pin: port for port, (pin, _s) in master.items()}
    mine, _ = parse_xdc(xdc_text)
    pin_std = {pin: std for pin, std in master.values()}
    clock_pin = board["clock"]["pin"]
    my_clock_ports = {p for p, (pin, _s) in mine.items() if pin == clock_pin}   # the design's name for the clock pin
    gtb = board_gt_pins(board_dir)                                              # brief 336
    placed = placed_pins(xdc_text)
    outside = {_base(p) for p in spec_clocks or []} & set(requested or ())      # brief 465: clocks the customer brings, by the request's own names
    clock_pins = connector_clock_pins((board_dir / board["master_xdc"]).read_text()) if outside else {}
    out: list[dict[str, Any]] = []
    lines = xdc_text.splitlines()

    def add(rule: str, n: int, msg: str) -> None:
        out.append({"rule": rule, "line": n, "text": lines[n - 1].strip(), "message": msg})

    for n, line in enumerate(lines, 1):
        code = line.split("#", 1)[0]
        if not code.strip():
            continue
        m = _CLOCK.search(code)
        if m and m.group(1) in outside and (placed.get(m.group(1)) or ("",))[0] in clock_pins:
            pass                                                # brief 465
        elif m and m.group(1) != clock_port and m.group(1) not in my_clock_ports and (placed.get(m.group(1)) or ("",))[0] not in gtb["refclk_p"]:
            why = ""
            if m.group(1) in outside and clock_pins:
                why = f". A clock from outside comes in on a clock-capable connector pin: {', '.join(f'{pin} ({port})' for pin, port in sorted(clock_pins.items()))}"
            if gtb["refclk_p"]:                                 # brief 336: a transceiver reference clock is constrained on its port
                why = (f". A transceiver reference clock is constrained on its top-level port, placed on the board's MGTREFCLK P pin "
                       f"({', '.join(sorted(gtb['refclk_p']))}; board resource {next((k for k in gtb['ports'] if gtb['ports'][k]['pin'] in gtb['refclk_p']), 'sfp_mgt_refclk_p')} "
                       f"in board_constraints): create_clock -period <period> [get_ports <that port>]. Never constrain the IBUFDS_GTE buffer's input pin "
                       f"(Vivado reports an invalid primary clock there)")
            add("FDA-CON-1", n, f"create_clock on port {m.group(1)}, which is not the board's clock input {clock_port}" + why)
        if _DEDICATED.search(code):
            add("FDA-CON-2", n, "CLOCK_DEDICATED_ROUTE FALSE disables the dedicated clock-route check")
        if _WAIVER.search(code) and not _comments_above(lines, n):
            add("FDA-CON-5", n, "timing waiver without a comment line above it")
        if _MULTICYCLE.search(code) and not any(_ENABLE_WORDS.search(c) for c in _comments_above(lines, n)):
            add("FDA-CON-5", n, "multicycle path without a comment above it that names the enable making the path "
                                "multi-cycle")
        if _DATAPATH_ONLY.search(code) and not any(_SYNC_WORDS.search(c) for c in _comments_above(lines, n)):
            add("FDA-CON-5", n, "set_max_delay -datapath_only without a comment above it that names the synchroniser or "
                                "crossing it bounds")
    for port, (pin, rest, n) in placed.items():            # brief 336: a dedicated transceiver pin takes no I/O standard, and a board port name keeps its pin
        if pin in gtb["all"] and re.search(r"\bIOSTANDARD\b", rest, re.I):
            add("FDA-CON-3", n, f"{port} is on {pin}, a dedicated transceiver pin (MGTREFCLK or GTH RX/TX): it takes PACKAGE_PIN and no IOSTANDARD (UG576)")
        if port in gtb["ports"] and pin != gtb["ports"][port]["pin"]:
            add("FDA-CON-3", n, f"{port} on {pin}, the board's pin file has {gtb['ports'][port]['pin']} (dedicated transceiver pin, quad {gtb['ports'][port]['quad']})")
    out += _multicycle_pairs(lines)
    out += _sta_book_findings(lines)
    out += io_delay_findings(xdc_text, board)
    seen: dict[str, str] = {}
    master_ports = set(master)
    aliases = match_board_ports(spec_ports, master_ports, on_board_clocks(spec_clocks, tied), clock_port) if spec_ports else None
    for port, (pin, std) in mine.items():
        n = next((i for i, l in enumerate(lines, 1) if f"{{ {port} }}" in l or f"{{{port}}}" in l), 1)
        problem = port_name_problem(port, master_ports, aliases, requested)
        tie = (tied or {}).get(port)
        if tie and port_name_problem(port, master_ports) is not None:          # brief 493: a name of its own, tied to a connector pin
            if wrong := tied_port_problem(port, pin, tie, by_pin, requested):
                add(wrong[0], n, wrong[1])
        elif problem:
            if _base(port) in {_base(p) for p in spec_ports or []} and _base(port) not in (aliases or {}).get("ambiguous", {}):
                problem += (". A signal on a connector keeps the name spec.yaml gives it when its ports entry there says which connector pin it is on "
                            "(board_pin_role: the connector's port in the master XDC); this one's entry names no such pin, or more than one")
            add("FDA-CON-7", n, problem)
        if port in master:                                     # the master's own name: pin and standard must match
            if pin != master[port][0]:
                add("FDA-CON-3", n, f"{port} on {pin}, the board's master XDC has {master[port][0]}")
            if std != master[port][1]:
                add("FDA-CON-3", n, f"{port} is {std}, the board's master XDC has {master[port][1]}")
        elif pin not in pin_std:                               # the design's own name: the pin must exist on the board
            add("FDA-CON-4", n, f"{port} on {pin}, which is not a pin the master XDC uses")
        elif std != pin_std[pin]:
            add("FDA-CON-3", n, f"{port} on {pin} is {std}, the board's master XDC has {pin_std[pin]} for that pin")
        if pin in seen and seen[pin] != port:
            add("FDA-CON-4", n, f"{port} on {pin}, which port {seen[pin]} already uses")
        seen.setdefault(pin, port)
    return out


_IO_RULE = {"IO-INVENTED": "FDA-CON-11", "IO-NO-FORMULA": "FDA-CON-11", "IO-MIN-GT-MAX": "FDA-CON-12", "IO-REPLACED": "FDA-CON-12",
            "IO-CLOCK-ORDER": "FDA-CON-13"}


def io_delay_findings(xdc_text: str, board: dict) -> list[dict[str, Any]]:
    """FDA-CON-11/-12/-13: flow/io_check.py's XDC-only rules, under this checker's rule ids."""
    from flow.io_check import static_findings
    out = []
    for f in static_findings([("design.xdc", xdc_text)], board.get("slow_ports")):
        rule = _IO_RULE.get(f["rule"])
        if rule:
            out.append({"rule": rule, "line": f["line"] or 1, "text": f["text"] or "",
                        "message": f"{f['rule']}: {f['message']}"})
    return out


def _multicycle_pairs(lines: list[str]) -> list[dict[str, Any]]:
    """FDA-CON-10: every ``-setup N`` multicycle has a ``-hold N-1`` on the same path (or a comment
    above saying the hold check stays at its default on purpose)."""
    setups, holds = [], set()
    for n, line in enumerate(lines, 1):
        code = line.split("#", 1)[0]
        if not _MULTICYCLE.search(code):
            continue
        kind, k, edge, path = _mcp_key(code)
        if kind == "hold":
            holds.add((k, path))
        else:
            setups.append((n, k, edge, path))
    out = []
    for n, k, edge, path in setups:
        if k is None or k < 2 or (k - 1, path) in holds:
            continue
        if any(_HOLD_WAIVER.search(c) for c in _comments_above(lines, n)):
            continue
        out.append({"rule": "FDA-CON-10", "line": n, "text": lines[n - 1].strip(),
                    "message": f"set_multicycle_path {k} -setup has no set_multicycle_path {k - 1} -hold on the same path: the "
                               f"hold check moves {k - 1} cycles later with the capture edge"})
    return out


def _sta_book_findings(lines: list[str]) -> list[dict[str, Any]]:
    """FDA-CON-16, -17 and -18 (brief 250), see the module docstring."""
    out: list[dict[str, Any]] = []
    periods = _clock_periods(lines)
    for n, line in enumerate(lines, 1):
        code = line.split("#", 1)[0]
        if not code.strip():
            continue
        if _CLOCK_ON_Q.search(code):
            out.append({"rule": "FDA-CON-16", "line": n, "text": line.strip(),
                        "message": "create_clock on a register's Q pin: a clock made in fabric from another clock is a generated clock of its "
                                   "source (create_generated_clock -source ... -divide_by N), not a new master clock"})
        if _FALSE_PATH.search(code):
            above = _comments_above(lines, n)
            why = " ".join(above)
            reg_to_reg = re.search(r"get_cells|get_pins", code) and not re.search(r"get_ports|\$", code)   # a port false path is the house slow-port rule
            if reg_to_reg and _SAMPLED_REASON.search(why) and not _FALSE_PATH_OK_REASON.search(why):
                out.append({"rule": "FDA-CON-17", "line": n, "text": line.strip(),
                            "message": "set_false_path whose comment says the path is sampled at a known time: that is a multicycle path "
                                       "(set_multicycle_path N -setup and N-1 -hold), which keeps the path timed; a false path removes it"})
        if _MULTICYCLE.search(code) and not re.search(r"-(start|end)\b", code):
            fr = re.search(r"-from\s+\[get_clocks\s+\{?([\w.\[\]]+)\}?\]", code)
            to = re.search(r"-to\s+\[get_clocks\s+\{?([\w.\[\]]+)\}?\]", code)
            if fr and to and fr.group(1) in periods and to.group(1) in periods and periods[fr.group(1)] != periods[to.group(1)]:
                out.append({"rule": "FDA-CON-18", "line": n, "text": line.strip(),
                            "message": f"set_multicycle_path from {fr.group(1)} ({periods[fr.group(1)]:g} ns) to {to.group(1)} "
                                       f"({periods[to.group(1)]:g} ns): the clocks differ in period, so state -start or -end (the clock whose "
                                       "cycles are counted)"})
    return out


def _base(name: str) -> str:
    return re.sub(r"\[[^\]]*\]$", "", str(name).strip())


def _internal(entry: Any) -> bool:
    """Brief 239: a spec port entry whose direction is ``internal`` is a signal between two blocks (for example the register bus
    between the supplied ``jtag_bus`` and the core), not a pin of the top module, so FDA-CON-8 does not ask the top to have it."""
    return spec_read.direction(entry) == "internal"


def spec_port_names(spec: Any) -> list[str]:
    """Port names of a spec.yaml (``ports:`` as a list of mappings with ``name``, or a mapping name -> ...), without the entries
    declared ``direction: internal`` (brief 239: 20 of the 36 stage-2 runs of briefs 213 and 227 were held at lint by FDA-CON-8
    for the internal register bus of the supplied ``jtag_bus``; the Designer cannot, and should not, add those to the top)."""
    ports = (spec or {}).get("ports") if isinstance(spec, dict) else None
    if isinstance(ports, dict):
        return [_base(k) for k, v in ports.items() if not _internal(v)]
    return [_base(p["name"]) for p in ports or [] if isinstance(p, dict) and p.get("name") and not _internal(p)]


_CLOCK_ROLE = re.compile(r"\b(clock|clk)\b", re.I)


def spec_clock_port_names(spec: Any) -> list[str]:
    """Brief 319: the clock-role ports of a spec.yaml, from the same ``ports:`` list as :func:`spec_port_names`: a single-bit input that the spec also names in its
    ``clocks:`` list, or whose ``board_pin_role``/``role`` says clock ("C3 25 MHz clock"). A transceiver reference pair named by a role such as
    "SFP+ MGTREFCLK0 P" is not one (the word clock is absent); a pair whose role says "reference clock" is, and then there are two, so none is taken as the only one."""
    if not isinstance(spec, dict):
        return []
    ports = spec.get("ports")
    entries = [(k, v) for k, v in ports.items()] if isinstance(ports, dict) else [(p.get("name"), p) for p in ports or [] if isinstance(p, dict)]
    clocks = {_base(c[k]) for c in spec_read.clock_entries(spec) for k in ("name", "port")}
    out: list[str] = []
    for name, entry in entries:
        if not name or _internal(entry) or not isinstance(entry, dict):
            continue
        if spec_read.direction(entry) != "in":
            continue
        if str(entry.get("width", 1)) not in ("1", "None", ""):
            continue
        role = " ".join(str(entry.get(k) or "") for k in ("board_pin_role", "role"))
        if _base(name) in clocks or _CLOCK_ROLE.search(role):
            out.append(_base(name))
    return out


def own_name_hint(name: str, tied: dict[str, connector_ports.Pin] | None) -> str:
    """Brief 493: what to do when the top calls a tied signal by the board's name for its pin."""
    pins = [t for p, t in (tied or {}).items() if _base(p) == name]
    return (f" It is on a connector ({', '.join(t.port for t in pins)}), so it keeps its own name: call the top's port {name}, and put it on "
            f"{', '.join(t.pin for t in pins)} in the constraints") if pins else ""


def check_top_ports(top: str, top_ports: set[str] | None, spec_ports: list[str], xdc_ports: set[str] | None,
                    board_dir: Path, shell: bool, other_module_ports: set[str] | None = None, spec_clocks: Any = None,
                    tied: dict[str, connector_ports.Pin] | None = None) -> list[dict[str, Any]]:
    """FDA-CON-8 and FDA-CON-9. ``top_ports`` is None when the top module's source does not exist yet (nothing to
    check); ``xdc_ports`` None when there is no design.xdc. Findings have ``file`` "rtl" and line 0.

    ``other_module_ports`` (brief 254): the ports of the design's other modules. A design that splits a register core from its top (a task that says "the bench drives
    the core") has a spec whose ``ports:`` lists the core's bus ports beside the board's ports; the Clarifier writes them as ``input``/``output``, not ``internal``
    (its prompt never mentions ``internal``), and the top does not have them. A spec port that is not on the top but is a port of another module of the design is
    that case, so FDA-CON-8 does not ask the top to have it; a port found nowhere is still reported. A name written with a module prefix ("core: h_we",
    "core.h_we": brief 254's arm S-pre, brief 253's r5) counts by its last word."""
    if top_ports is None:
        return []
    have = {_base(p) for p in top_ports}
    elsewhere = {_base(p) for p in (other_module_ports or ())}
    out: list[dict[str, Any]] = []
    # brief 309: a spec port that maps uniquely to a board port by a normalised name is on the top when the top has either name
    try:
        _b = yaml.safe_load((board_dir / "board.yaml").read_text())
        from tools.inventory_check import parse_xdc as _parse
        mapped = match_board_ports(spec_ports, set(_parse((board_dir / _b["master_xdc"]).read_text())[0]), on_board_clocks(spec_clocks, tied), (_b.get("clock") or {}).get("port"))["mapped"]
    except (OSError, KeyError, TypeError, ValueError, yaml.YAMLError):
        mapped = {}

    def add(rule: str, msg: str) -> None:
        out.append({"file": "rtl", "rule": rule, "line": 0, "text": f"module {top}", "message": msg})

    for name in dict.fromkeys(spec_ports):
        if name not in have and name not in elsewhere and re.split(r"[:.\s]+", name.strip())[-1] not in elsewhere and mapped.get(name) not in have:
            add("FDA-CON-8", f"spec.yaml declares port {name}, but the top module {top} has no port {name}. Every port "
                f"the spec declares must exist on the top, even when the design does not use it: declare it, never "
                f"delete it, and {UNUSED_SINK}." + own_name_hint(name, tied))
    board = yaml.safe_load((board_dir / "board.yaml").read_text())
    uart = [board["uart"][k]["port"] for k in ("fpga_rx", "fpga_tx") if k in (board.get("uart") or {})]
    if len(uart) == 2:
        used = shell or any(u in have for u in uart) or any(u in set(spec_ports) for u in uart)
        if used:
            for u in uart:
                other = next(x for x in uart if x != u)
                why = ("the design uses the test shell, which drives both UART pins" if shell else
                       f"the design uses the board's USB-UART ({other} is on the top)")
                if u not in have:
                    add("FDA-CON-9", f"{why}, so the top module {top} must declare the port {u} (the USB-UART is a pair; "
                        f"the bench drives {uart[0]} and reads {uart[1]}). Declare {u} even if the design never uses it, "
                        f"and {UNUSED_SINK}.")
                elif xdc_ports is not None and u not in {_base(p) for p in xdc_ports}:
                    add("FDA-CON-9", f"the top declares {u} but design.xdc does not constrain it: add board resource "
                        f"{'uart_rx' if u == uart[0] else 'uart_tx'} -> {u} to the board_constraints map.")
    return out


# --- goal kind "block for a shell" (brief 235) -----------------------------------------------------------------

_BLK_CLOCK = re.compile(r"\bcreate_(generated_)?clock\b")
_BLK_PIN = re.compile(r"\b(PACKAGE_PIN|IOSTANDARD|IOB|DRIVE|SLEW|PULLTYPE)\b|\bget_ports\b", re.I)
_BLK_TIMING = re.compile(r"\b(set_input_delay|set_output_delay|set_false_path|set_clock_groups|set_max_delay|set_min_delay|set_multicycle_path|"
                         r"set_clock_latency|set_clock_uncertainty|set_input_jitter|set_system_jitter|set_data_check|set_bus_skew)\b")


def load_shell_interface(board_dir: Path, name: str = "shell.yaml") -> dict[str, Any]:
    """The shell-interface file of a board (``boards/<board>/shell/<name>``)."""
    f = board_dir / "shell" / Path(name).name
    if not f.is_file():
        raise FileNotFoundError(f"{f} does not exist: this board has no supplied shell to build a block for")
    return yaml.safe_load(f.read_text()) or {}


def check_block_xdc(xdc_text: str) -> list[dict[str, Any]]:
    """FDA-BLK-1 / -2 / -3 over a block's ``design.xdc`` (empty text: no findings)."""
    out: list[dict[str, Any]] = []
    lines = xdc_text.splitlines()
    for n, line in enumerate(lines, 1):
        code = line.split("#", 1)[0]
        if not code.strip():
            continue
        def add(rule: str, msg: str) -> None:
            out.append({"rule": rule, "line": n, "text": line.strip(), "message": msg})
        if _BLK_CLOCK.search(code):
            add("FDA-BLK-2", "create_clock in a block: the shell owns the clock; the block receives it on its clk port and has no clock of its own to define")
        elif _BLK_PIN.search(code):
            add("FDA-BLK-1", "a pin, I/O standard or port reference in a block's constraints: the block is not the board's top and has no pins; the shell "
                             "has them. Leave design.xdc empty")
        elif _BLK_TIMING.search(code):
            add("FDA-BLK-3", "a timing command in a block's constraints: the shell's constraints own the clock crossings and the I/O delays; "
                             "a block states none")
        if _DEDICATED.search(code):
            add("FDA-CON-2", "CLOCK_DEDICATED_ROUTE FALSE disables the dedicated clock-route check")
    return out


def _width_of(w: str) -> int | None:
    w = (w or "").strip()
    if not w:
        return 1
    m = re.fullmatch(r"\[\s*(\d+)\s*:\s*(\d+)\s*\]", w)
    return abs(int(m.group(1)) - int(m.group(2))) + 1 if m else None


def check_block_ports(top: str, top_ports: dict[str, dict[str, Any]] | None, shell: dict[str, Any]) -> list[dict[str, Any]]:
    """FDA-BLK-4 / -5 / -6: the top module against the shell interface. ``top_ports`` is name -> {dir, width} (None while the top's source does not
    exist yet: nothing to check). Findings have ``file`` "rtl" and line 0."""
    if top_ports is None:
        return []
    out: list[dict[str, Any]] = []

    def add(rule: str, msg: str) -> None:
        out.append({"file": "rtl", "rule": rule, "line": 0, "text": f"module {top}", "message": msg})

    want = {p["name"]: p for p in shell.get("ports") or []}
    have = {_base(k): v for k, v in top_ports.items()}
    sname = shell.get("shell", "the shell")
    for name, p in want.items():
        if name not in have:
            add("FDA-BLK-4", f"the top module {top} has no port {name} ({p['dir']}, {p['width']} bit): the shell {sname} connects it by name. Declare it, "
                f"never delete it, and {UNUSED_SINK}.")
            continue
        h = have[name]
        if h.get("dir") and h["dir"] != p["dir"]:
            add("FDA-BLK-5", f"port {name} of {top} is an {h['dir']}, the shell {sname} drives it as an {p['dir']}")
        hw = _width_of(h.get("width", ""))
        if hw is not None and hw != int(p["width"]):
            add("FDA-BLK-5", f"port {name} of {top} is {hw} bit wide, the shell {sname} connects {p['width']} bit")
    for name in have:
        if name not in want:
            add("FDA-BLK-6", f"port {name} of {top} is not in the shell interface of {sname}: the shell does not connect it, so it would float. "
                f"The block's ports are exactly: {', '.join(want)}")
    return out


# --- the XDC command allow-list (the agent never sends free-form Tcl) -------------------------------------------

XDC_COMMANDS = {
    "set_property", "create_clock", "create_generated_clock", "set_input_delay", "set_output_delay", "set_false_path",
    "set_clock_groups", "set_multicycle_path", "set_max_delay", "set_min_delay", "set_clock_latency",
    "set_clock_uncertainty", "set_input_jitter", "set_system_jitter", "set_case_analysis", "set_disable_timing",
    "set_bus_skew", "set_max_time_borrow", "group_path", "set_clock_sense", "set_data_check", "set_load",
    "set_switching_activity", "set_operating_conditions", "current_design", "create_pblock", "add_cells_to_pblock",
    "resize_pblock", "set_input_transition", "set_propagated_clock", "set",
}
XDC_SUBSTITUTIONS = {"get_ports", "get_pins", "get_cells", "get_clocks", "get_nets", "all_inputs", "all_outputs",
                     "all_clocks", "all_registers", "get_pblocks", "get_property", "current_design"}


_OTHER_BREAKS = "\x0b\x0c\x1c\x1d\x1e\x85\u2028\u2029"      # str.splitlines() ends a line at these; Tcl does not


def tcl_line(line: str, substitutions: set[str]) -> tuple[str, list[str]]:
    """One line of a constraint file as Tcl reads it: ``(code, problems)``, ``code`` being the line without its comment. ``#`` is a comment
    only where a command starts: at the start of the line, or directly after a ``;`` outside braces, brackets and quotes. A ``#`` anywhere
    else is refused, as is a brace, bracket or quote left open at the end of the line, and a ``[`` that runs a command not in
    ``substitutions`` (a bus index such as ``led[0]`` is accepted)."""
    bad: list[str] = []
    if any(c in line for c in _OTHER_BREAKS):
        bad.append("a control character that is not a plain line end")
    if line.lstrip().startswith("#"):
        return "", bad
    if "{*}" in line:
        bad.append("{*} is not allowed")
    stack: list[str] = []
    last, i, n = "", 0, len(line)          # last: the latest character that is not white space
    while i < n:
        c, top = line[i], stack[-1] if stack else ""
        word_start = i == 0 or line[i - 1] in " \t;["
        closed = False
        if c == "\\":
            last, i = "x", i + 2
            continue
        if c == "#":
            if not stack and last in ("", ";"):
                return line[:i], bad
            bad.append("a # inside a command is not a comment in Tcl: put the comment on its own line above the command, or after a semicolon")
            return line, bad
        if top == "{":
            if c == "{":
                stack.append("{")
            elif c == "}":
                stack.pop()
                closed = not stack or stack[-1] != "{"
        elif c == "[":
            m = re.match(r"\[[ \t]*(?:(\w+)(?=[ \t\]])|(?:\d+|\*)(?=\]))", line[i:])
            if not m or (m.group(1) and m.group(1) not in substitutions and not m.group(1).isdigit()):
                bad.append("a [...] substitution that is not in the allow-list")
            stack.append("[")
        elif top == '"':
            if c == '"':
                stack.pop()
                closed = True
        elif c == "]" and top == "[":
            stack.pop()
        elif word_start and c in '{"':
            stack.append(c)
        if closed and i + 1 < n and line[i + 1] not in " \t;]\r":
            bad.append("text directly after a closing brace or quote")
        last = c if c not in " \t" else last
        i += 1
    if stack:
        bad.append("a brace, bracket or quote is not closed on its line (one command per line)")
    return line, bad


def check_xdc_safety(text: str) -> list[dict[str, Any]]:
    """``FDA-CON-6``: a command, or a ``[...]`` substitution, outside the allow-list. Vivado evaluates an XDC as
    Tcl, so ``exec``, ``source``, ``file`` and friends in it are code, not constraints."""
    out: list[dict[str, Any]] = []
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    var_names: set[str] = set()                     # `set NAME [get_ports ...]`: the only variables allowed
    for n, raw in enumerate(lines, 1):
        code, problems = tcl_line(raw, XDC_SUBSTITUTIONS)
        out += [{"rule": "FDA-CON-6", "line": n, "text": raw.strip(), "message": m} for m in problems]
        if not code.strip():
            continue
        mset = re.match(r"\s*set\s+(\w+)\s+\[\s*(get_\w+|all_\w+)\b", code)
        if mset:
            var_names.add(mset.group(1))
        elif re.match(r"\s*set\s", code) and not re.match(r"\s*set_\w", code):
            out.append({"rule": "FDA-CON-6", "line": n, "text": raw.strip(),
                        "message": "'set' is only allowed as: set NAME [get_ports|get_pins|... ...]"})
        if code.rstrip().endswith("\\"):
            out.append({"rule": "FDA-CON-6", "line": n, "text": raw.strip(),
                        "message": "line continuation is not allowed (one command per line)"})
        for stmt in [x for x in code.split(";") if x.strip()]:
            first = stmt.split()[0]
            if first not in XDC_COMMANDS:
                out.append({"rule": "FDA-CON-6", "line": n, "text": raw.strip(),
                            "message": f"command {first!r} is not in the XDC allow-list"})
        for sub in re.findall(r"\[\s*([A-Za-z_][\w:]*)", code):
            if sub not in XDC_SUBSTITUTIONS:
                out.append({"rule": "FDA-CON-6", "line": n, "text": raw.strip(),
                            "message": f"substitution [{sub} ...] is not in the XDC allow-list"})
        unbraced = re.sub(r"\{[^}]*\}", "", code)
        if re.match(r"\s*create_generated_clock\b", code):          # brief 334: its -source option (the UG949 p.174 clock-mux template) is not the Tcl command source
            unbraced = re.sub(r"(?<![\w-])-source\b", "", unbraced)
        used = re.findall(r"\$(\w+)", unbraced)
        if any(u not in var_names for u in used) or re.search(r"\$[{(]|\bexec\b|\bsource\b|\beval\b", unbraced):
            out.append({"rule": "FDA-CON-6", "line": n, "text": raw.strip(),
                        "message": "variable use or exec/source/eval outside braces is not allowed"})
    return out


# --- constraints from board resource names (05c2, fix 2) --------------------------------------------------------
#
# Principle: pin numbers are a fact about the board, not something a model should recall. The model says which board
# RESOURCE each of its ports uses (``clk100``, ``led[0:15]``, ``sw[0:15]``, ``seg``, ``an``); the tool writes the
# constraint lines from the board's master XDC, so a pin or I/O standard can never be misremembered. The model still
# chooses its own port names. ``check_constraints`` remains the gate over whatever ends up in design.xdc.

_RES_REF = re.compile(r"^([a-z][a-z0-9_]*)(?:\[(\d+)(?::(\d+))?\])?$")
_PORT_REF = re.compile(r"^([A-Za-z_][A-Za-z0-9_]{0,63})(?:\[(\d+)\])?$")


def resource_catalogue(board_dir: Path) -> dict[str, dict[int, str]]:
    """``{resource: {index: master-XDC port}}``. Every master port is a resource (a bus ``SW[0..15]`` is ``sw``, a
    scalar ``BTNC`` is ``btnc`` with index 0); ``board.yaml``'s ``resources:`` adds named aliases and ordered buses."""
    board = yaml.safe_load((board_dir / "board.yaml").read_text())
    master, _ = parse_xdc((board_dir / board["master_xdc"]).read_text())
    cat: dict[str, dict[int, str]] = {}
    for port in [*master, *board_gt_pins(board_dir)["ports"]]:             # brief 336: the dedicated transceiver pins are resources too
        m = re.match(r"^([A-Za-z0-9_]+)(?:\[(\d+)\])?$", port)
        cat.setdefault(m.group(1).lower(), {})[int(m.group(2) or 0)] = port
    for name, target in (board.get("resources") or {}).items():
        ports = target if isinstance(target, list) else [target]
        cat[name] = {i: p for i, p in enumerate(ports) if p in master}
    return cat


def describe_catalogue(cat: dict[str, dict[int, str]]) -> str:
    out = []
    for n in sorted(cat):
        idx = sorted(cat[n])
        out.append(n if idx == [0] and len(idx) == 1 else
                   f"{n}[{idx[0]}:{idx[-1]}]" + ("" if idx == list(range(idx[0], idx[-1] + 1)) else " (gaps)"))
    return ", ".join(out)


def generate_xdc(board_dir: Path, mapping: list[dict[str, str]]) -> dict[str, Any]:
    """The constraint file for ``mapping`` = ``[{resource, port}]``: ``resource`` is ``name``, ``name[i]`` or
    ``name[a:b]``; ``port`` is the design's port name (a bus for a range, scalar for one element), or ``name[i]`` to
    put one resource element on bit ``i`` of a bus. Returns ``{ok, xdc, ports: {port: width}, errors}``."""
    board = yaml.safe_load((board_dir / "board.yaml").read_text())
    master, _ = parse_xdc((board_dir / board["master_xdc"]).read_text())
    gt = board_gt_pins(board_dir)["ports"]
    cat = resource_catalogue(board_dir)
    errors: list[str] = []
    bits: dict[tuple[str, int | None], str] = {}              # (design port, bit or None) -> master port
    used: dict[str, str] = {}                                 # master port -> design port
    for e in mapping:
        res, port = str(e.get("resource", "")), str(e.get("port", ""))
        m, pm = _RES_REF.match(res.strip().lower()), _PORT_REF.match(port.strip())
        if not m:
            errors.append(f"resource {res!r}: write it as name, name[i] or name[a:b] (lower case)")
            continue
        if not pm:
            errors.append(f"port {port!r}: not a plain port name (letters, digits, underscore; optional [bit])")
            continue
        name, a, b = m.group(1), m.group(2), m.group(3)
        if name not in cat:
            errors.append(f"unknown resource {name!r}; this board's resources: {describe_catalogue(cat)}")
            continue
        have = cat[name]
        if a is None:
            want = sorted(have)
        else:
            lo, hi = sorted((int(a), int(b if b is not None else a)))
            want = list(range(lo, hi + 1))
        missing = [i for i in want if i not in have]
        if missing:
            errors.append(f"resource {res}: {name} has no element {missing[0]} (it has {sorted(have)})")
            continue
        pname, pbit = pm.group(1), (int(pm.group(2)) if pm.group(2) is not None else None)
        if len(want) > 1 and pbit is not None:
            errors.append(f"port {port!r}: a {len(want)}-element resource {res} maps to a whole bus, give the bus name")
            continue
        for k, i in enumerate(want):                                  # (a resource's elements are master ports or dedicated transceiver pins)
            key = (pname, pbit if len(want) == 1 and pbit is not None else (k if len(want) > 1 or (b is not None) else None))
            if key in bits:
                errors.append(f"port {pname}{'' if key[1] is None else f'[{key[1]}]'} is mapped twice")
                continue
            mp = have[i]
            if mp in used:
                errors.append(f"resource element {mp} is used by both port {used[mp]} and port {pname}")
                continue
            bits[key], used[mp] = mp, f"{pname}{'' if key[1] is None else f'[{key[1]}]'}"
    # a port is either scalar or a bus 0..n-1 with no gaps
    widths: dict[str, int] = {}
    for pname in sorted({p for p, _ in bits}):
        idx = sorted(i for p, i in bits if p == pname)
        if idx == [None]:
            widths[pname] = 1
        elif None in idx:
            errors.append(f"port {pname} is used both as a scalar and as a bus")
        elif idx != list(range(len(idx))):
            errors.append(f"port {pname}: bus bits {idx} are not 0..{len(idx) - 1} without gaps")
        else:
            widths[pname] = len(idx)
    if errors:
        return {"ok": False, "errors": errors, "xdc": "", "ports": {}}
    lines = ["## design.xdc: generated by the core's board_constraints tool from the board's master XDC",
             f"## ({board['master_xdc']}). Pins and I/O standards are the board's; do not edit pin numbers.", ""]
    clock_port = board["clock"]["port"]
    period = 1000.0 / float(board["clock"]["freq_mhz"])
    for (pname, bit), mp in sorted(bits.items(), key=lambda kv: (kv[0][0], -1 if kv[0][1] is None else kv[0][1])):
        ref = pname if bit is None else f"{pname}[{bit}]"
        if mp in gt:                                          # brief 336: PACKAGE_PIN only; the clock's frequency is the design's to state
            lines.append(f"set_property -dict {{ PACKAGE_PIN {gt[mp]['pin']:<4} }} [get_ports {{ {ref} }}];  # {mp} (dedicated transceiver pin, quad {gt[mp]['quad']}, no I/O standard)")
            continue
        pin, std = master[mp]
        lines.append(f"set_property -dict {{ PACKAGE_PIN {pin:<4} IOSTANDARD {std} }} [get_ports {{ {ref} }}];"
                     f"  # {mp}")
        if mp == clock_port:
            lines.append(f"create_clock -add -name sys_clk_pin -period {period:.2f} -waveform {{0 {period / 2:g}}} "
                         f"[get_ports {{ {ref} }}];")
    return {"ok": True, "xdc": "\n".join(lines) + "\n", "ports": widths, "errors": []}
