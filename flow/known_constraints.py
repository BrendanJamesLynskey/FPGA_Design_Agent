"""Brief 230: every top port and every clock-generating primitive is accounted for BEFORE synthesis, and the flow writes the
constraints it already knows.

The post-synthesis gate (``flow/gates.py``, Vivado ``check_timing``) finds an unconstrained port or an unclocked register pin only
after a full synthesis; the Vivado run then optimised the miss unconstrained. This module reads the same facts from the files
(top module ports, spec.yaml, board.yaml, the RTL's primitive instances, the XDC text) and answers in seconds:

1. ``port_classes``: each top port gets one class (clock, reset, timed input, timed output, slow or asynchronous, transceiver
   serial pad, transceiver reference clock, forwarded clock, ...) and says whether the XDC covers it. A port nothing covers is
   ``FDA-CON-14``.
2. ``block_findings``: each clock-generating or hard-IP primitive instantiated in the RTL (``HARD_BLOCKS``) either has an automatic
   derivation or an XDC line; one without is ``FDA-CON-15`` with the exact line to add. A ``clock_pin`` or ``clock_object`` of
   ``architecture.yaml`` the flow cannot use is ``FDA-CON-19`` (brief 319).
3. ``known_pre_xdc`` / ``known_post_xdc``: what the flow already knows and writes itself (``<build>/known_pre.xdc`` before the design's XDC, ``known_post.xdc`` after it): the false
   paths of the board's ``slow_ports`` (and the spec's ``async: true`` ports) and each supplied or primitive block's own clock
   (the BSCANE2 TCK inside ``jtag_bus``; the USR_ACCESSE2 configuration clock). The model writes only the timed-interface
   delays and the design's own exceptions.
4. ``explain_unconstrained``: for a post-synthesis ``check_timing`` list, each endpoint with its class and the line to add.

Everything here is deterministic text processing; nothing calls a model or Vivado. What Vivado itself reports on an elaborated
design is measured in ``results/230_constraints_complete`` and recorded in ``HARD_BLOCKS``' ``evidence`` fields.
"""

from __future__ import annotations

import fnmatch
import re
from pathlib import Path
from typing import Any

import yaml

# ---- hard blocks: what each needs, who supplies it, and how we know ------------------------------------------------------------------
#: ``prims``: primitive or module names that identify the block in the RTL. ``kind``: what the block adds to the timing
#: picture. ``line``: the XDC the flow writes (``{i}`` = hierarchical instance path) or None. ``evidence``: ``measured`` (a result
#: file) or ``document`` (read in the AMD guide only; not measured by us).
HARD_BLOCKS: dict[str, dict[str, Any]] = {
    "bscane2": {
        "prims": ["BSCANE2"], "kind": "clock source",
        "needs": "a create_clock on the TCK output (INTERNAL_TCK pin), at most 30 MHz on the JTAG cable; its crossings go through xpm_cdc macros, which carry their own constraints",
        "supplier": "flow (known_pre.xdc) for jtag_bus; the design for its own BSCANE2",
        "line": "create_clock -name jtag_tck -period 33.333 [get_pins {i}/INTERNAL_TCK]",
        "evidence": "measured (Vivado 2026.1, xck26): results/230_constraints_complete/elab_probe: the fixture's TCK registers are unclocked in report_clocks at elaboration and in check_timing no_clock after synthesis; 224 p5 run 1 listed 193 u_jtag registers; designs/b96_kr260_10g/design.xdc uses this line and closes",
    },
    "usr_accesse2": {
        "prims": ["USR_ACCESSE2"], "kind": "clock source (configuration clock)",
        "needs": "a clock on the CCLK pin (the primitive is a clocked cell with an internal clock); the DATA word is constant after configuration, but whether paths from the clock need a cut depends on where DATA goes (an xpm_cdc macro already cuts them: a second false path is reported EXC-IGNORED, measured), so the crossing is the design's",
        "supplier": "flow (known_pre.xdc)",
        "line": "create_clock -name usr_cclk -period 10.000 [get_pins {i}/CCLK]",
        "evidence": "measured (Vivado 2026.1, xck26): after synthesis check_timing no_clock lists u_usr/CCLK (fixture and 224 p5 run 1); at elaboration the CCLK pin is NOT among the registers' clock pins, so only the static primitive check sees it; 209 and 224 designs that closed define a clock on CCLK",
    },
    "startupe3": {
        "prims": ["STARTUPE3", "STARTUPE2"], "kind": "dedicated pins",
        "needs": "nothing for the USRCCLKO/USRDONE pins in fabric timing unless the design drives the flash clock (then a create_generated_clock on USRCCLKO is the design's, brief 20 handling)",
        "supplier": "document only",
        "line": None, "evidence": "document: UG570 (configuration), UG949; not measured",
    },
    "icape": {
        "prims": ["ICAPE3", "ICAPE2"], "kind": "clocked by the design",
        "needs": "its CLK is an ordinary fabric clock (no extra constraint); the configuration port is not a package pin",
        "supplier": "document only", "line": None, "evidence": "document: UG570; not measured",
    },
    "sysmon": {
        "prims": ["SYSMONE1", "SYSMONE4", "XADC"], "kind": "analog inputs and a DCLK",
        "needs": "DCLK is an ordinary fabric clock (1 to 5.2 MHz ADC clock after the internal divider); VP/VN and VAUXP/N are dedicated analog pins: no XDC delay, no I/O standard",
        "supplier": "document only", "line": None, "evidence": "document: UG580, DS925 table 127; not measured",
    },
    "bufgce_div": {
        "prims": ["BUFGCE_DIV"], "kind": "derived clock",
        "needs": "Vivado derives the divided clock from the input clock automatically when the input has a clock; a divider fed by an unclocked pin leaves the output unclocked",
        "supplier": "Vivado (automatic derivation)", "line": None,
        "evidence": "measured (Vivado 2026.1, xck26): the fixture's BUFGCE_DIV output is an auto-derived generated clock (P,G,A, divide by 2) in report_clocks at elaboration and after synthesis, with no constraint of ours",
    },
    "mmcm_pll": {
        "prims": ["MMCME2_ADV", "MMCME3_ADV", "MMCME4_ADV", "PLLE2_ADV", "PLLE3_ADV", "PLLE4_ADV", "MMCME2_BASE", "PLLE2_BASE"],
        "kind": "derived clock",
        "needs": "outputs are derived automatically from the input clock (create_clock on the input only); feedback needs nothing",
        "supplier": "Vivado (automatic derivation)", "line": None,
        "evidence": "measured (Vivado 2026.1, xck26): the fixture's MMCME4_ADV CLKOUT0 and CLKFBOUT are auto-derived (P,G,A) at elaboration and after synthesis; so are clk_u and fb in designs/b96_kr260_10g",
    },
    "gt_channel": {
        "prims": ["GTHE4_CHANNEL", "GTHE3_CHANNEL", "GTYE4_CHANNEL", "GTYE3_CHANNEL", "GTPE2_CHANNEL", "GTXE2_CHANNEL", "GTHE4_COMMON", "GTHE3_COMMON"],
        "kind": "transceiver (serial pads, reference clock, user clocks)",
        "needs": "TXP/TXN/RXP/RXN go to the GT pads: no fabric timing and no XDC delay (placement is the GT site, LOC on the channel); the reference clock port needs a create_clock at its frequency; TXOUTCLK/RXOUTCLK are derived by Vivado through the PLL and the BUFG_GT dividers from that reference clock",
        "supplier": "the design (create_clock on the reference clock port); the board file lists the lane pins and the frequency",
        "line": None,
        "evidence": "measured (Vivado 2026.1, xck26, designs/b96_kr260_10g): after synthesis check_timing is zero in every check, with the four serial pad ports in the top and only the reference clock constrained; the channel and QPLL clocks (TXOUTCLK, RXOUTCLK, QPLL0OUTCLK) are auto-derived (P,G,A) in report_clocks, at elaboration as well",
    },
    "gt_refclk": {
        "prims": ["IBUFDS_GTE4", "IBUFDS_GTE3", "IBUFDS_GTE2", "IBUFDS_GTE5", "IBUFDS_GTHE2"],
        "kind": "transceiver reference clock input",
        "needs": "PACKAGE_PIN on both pins of the pair (the board lane's MGTREFCLK pins) and a create_clock on the P pin at the reference frequency (the N pin takes none)",
        "supplier": "flow (known_pre.xdc) when the board file lists exactly one lane with a reference clock and the design names neither; otherwise the design",
        "line": None, "evidence": "measured (Vivado 2026.1, xck26): 224 p5 run 1 replay: a reference clock with a create_clock but no PACKAGE_PIN on its ports left AVAL-324 (hard block needs LOC), AVAL-326, NSTD-1 and UCIO-1 open; designs/b96_kr260_10g/design.xdc places Y6/Y5 and clocks the P port. The flow now writes the board's pins and frequency",
    },
    "ps8": {
        "prims": ["zynq_ultra_ps_e", "PS8", "zynq_ultra_ps_e_0"],
        "kind": "processor system (Zynq UltraScale+ PS)",
        "needs": "MIO and PS DDR pins are fixed by the PS and take no XDC; PL clocks pl_clk0..3 take their period from the PS IP's own constraints; EMIO routed to PL pins is ordinary fabric I/O and gets an ordinary class; PS-PL AXI crossings follow the IP's clocks",
        "supplier": "the AMD IP (its own XDC, generated with the IP)",
        "line": None, "evidence": "measured (Vivado 2026.1, xck26, designs/b191_ps_axi_lat elaborated): report_clocks lists the PS IP's own pl_clk0 clocks with no XDC of ours for them, and the PS has no top ports (MIO and DDR are fixed by the PS); EMIO through PL pins is not in that design (not measured)",
    },
    "ip_with_xdc": {
        "prims": ["ddr4", "mig", "pcie", "cmac", "xxv_ethernet", "xdma", "axi_ethernet", "gig_ethernet_pcs_pma"],
        "kind": "AMD IP that ships its own XDC (memory controller, PCIe, CMAC, other GT-based IP)",
        "needs": "the IP's pins, clocks and exceptions come from the XDC it generates; our XDC must not duplicate or override them, and the build must read it",
        "supplier": "the AMD IP (ip_tcl generates it with its constraints)",
        "line": None, "evidence": "document: PG150, PG213, PG203; not measured (no such design in this repository)",
    },
}

#: input port names that are resets and what the usual treatment is
_RESET_RX = re.compile(r"(^|_)(a?rst|reset|aresetn?|rstn|resetn|rst_n|reset_n)(_|$|\d)|^a?rst|^a?reset", re.I)
_REFCLK_PRIMS = set(HARD_BLOCKS["gt_refclk"]["prims"])
_GT_PRIMS = set(HARD_BLOCKS["gt_channel"]["prims"])
_GT_PAD_RX = re.compile(r"(^|_)(gt[hxyp]?_?)?(rx|tx)_?[pn]($|_|\d)|(^|_)(rx|tx)[pn]\d*$|^(gt[hxyp]?|mgt)_(rx|tx)", re.I)
_CMD = re.compile(r"^\s*(create_clock|create_generated_clock|set_input_delay|set_output_delay|set_false_path|set_max_delay|set_min_delay|"
                  r"set_clock_groups|set_multicycle_path|set_clock_latency|set_clock_uncertainty|set_case_analysis|set_disable_timing)\b", re.I)


# ---- the design's facts -------------------------------------------------------------------------------------------------------------
def _load_modules(design: Path, cfg: dict, root: Path) -> list[Any]:
    """The modules of the build's sources (SystemVerilog and Verilog; a VHDL entity gives no instances here)."""
    import glob
    try:
        from flow import srcorder
        from flow.standards_check import parse_modules
    except ImportError:                 # run as a script (flow/prepare.py): flow/ itself is on sys.path
        import srcorder  # type: ignore[no-redef]
        from standards_check import parse_modules  # type: ignore[no-redef]
    mods: list[Any] = []
    for pat in cfg.get("sources", []):
        for f in sorted(glob.glob(str(root / pat))):
            if srcorder.is_shell_source(f) or not f.lower().endswith((".sv", ".v", ".svh", ".vh")):
                continue
            try:
                text = Path(f).read_text(errors="replace")
                new = parse_modules(text, Path(f).name)
            except OSError:
                continue
            gen = generate_prefixes(text)
            for m in new:
                for inst in m.instances:
                    if inst.get("line") in gen:
                        inst["gen"] = gen[inst["line"]]
            mods += new
    return mods


_GEN_TOKEN = re.compile(r"\bfor\s*\(\s*(?:genvar\s+)?(\w+)\s*=\s*(\d+)\s*;\s*\1\s*(<=|<)\s*(\d+)|\bbegin\b(?:\s*:\s*(\w+))?|\bend\b(?!\w)")


def generate_prefixes(text: str) -> dict[int, list[str]]:
    """Brief 322: line number -> the generate-block prefixes Vivado puts before an instance defined on that line (``g_mux[0].``: the label of a labelled
    ``for`` generate block with its index, ``g_a.`` for a labelled ``if`` block), one per loop iteration (at most 64). Only lines inside a labelled block are listed.
    A loop bound that is not a number counts as one iteration (index 0). A scan of ``begin``/``end``, not a parser."""
    clean = re.sub(r"/\*.*?\*/", lambda m: re.sub(r"[^\n]", " ", m.group(0)), text, flags=re.S)
    clean = re.sub(r"//[^\n]*", "", clean)
    stack: list[tuple[str | None, int]] = []
    pending: int | None = None
    events: list[tuple[int, list[tuple[str | None, int]]]] = []
    for m in _GEN_TOKEN.finditer(clean):
        line = clean.count("\n", 0, m.start()) + 1
        tok = m.group(0)
        if m.group(1):
            lo, hi = int(m.group(2)), int(m.group(4)) + (1 if m.group(3) == "<=" else 0)
            pending = max(1, hi - lo)
            continue
        if tok.startswith("begin"):
            stack.append((m.group(5), pending if pending is not None else 0))
            pending = None
        else:
            if stack:
                stack.pop()
        events.append((line, list(stack)))
    out: dict[int, list[str]] = {}
    for n in range(1, clean.count("\n") + 2):
        st: list[tuple[str | None, int]] = []
        for line, state in events:
            if line < n:
                st = state
            else:
                break
        prefixes = [""]
        for label, count in st:
            if not label:
                continue
            prefixes = [f"{p}{label}[{i}]." if count else f"{p}{label}." for p in prefixes for i in range(max(count, 1))][:64]
        if prefixes != [""]:
            out[n] = prefixes
    return out


def hierarchy(mods: list[Any], top: str) -> dict[str, list[str]]:
    """Instance type -> hierarchical paths from the top (``u_jtag/u_bscan``), following instances of modules in ``mods``. A
    library primitive (not a module in ``mods``) is a leaf. Depth-limited (16) so a recursive description cannot loop."""
    by = {m.name: m for m in mods}
    out: dict[str, list[str]] = {}

    def walk(mod: Any, prefix: str, depth: int) -> None:
        for inst in mod.instances:
            for gen in inst.get("gen") or [""]:        # brief 322: inside a labelled generate block, Vivado's path carries the label
                path = f"{prefix}{gen}{inst['name']}"
                out.setdefault(inst["type"], []).append(path)
                if inst["type"] in by and depth < 16:
                    walk(by[inst["type"]], path + "/", depth + 1)

    if top in by:
        walk(by[top], "", 0)
    return out


def _bits(width: str) -> bool:
    return bool(width and width.strip())


def top_port_table(mods: list[Any], top: str) -> dict[str, dict[str, Any]]:
    """Top module ports: name -> {dir (input/output/inout), bus (bool)}."""
    for m in mods:
        if m.name == top:
            return {n: {"dir": p.get("dir") or "input", "bus": _bits(p.get("width", ""))} for n, p in m.ports.items()}
    return {}


def _port_patterns(arg: str) -> list[str]:
    """The names inside the first ``get_ports`` argument of an XDC line: braced lists, bare names, quoted names."""
    out: list[str] = []
    for m in re.finditer(r"get_ports\s+(?:-quiet\s+)?(?:\{([^}]*)\}|\"([^\"]*)\"|([^\s\]]+))", arg):
        out += (m.group(1) or m.group(2) or m.group(3) or "").split()
    return out


def _split_statements(line: str) -> list[str]:
    """Split on ``;`` outside braces and brackets."""
    out, depth, cur = [], 0, ""
    for ch in line:
        if ch in "{[":
            depth += 1
        elif ch in "}]":
            depth -= 1
        if ch == ";" and depth <= 0:
            out.append(cur)
            cur = ""
        else:
            cur += ch
    return out + [cur]


def _arg_after(stmt: str, pos: int) -> tuple[str, int]:
    """The Tcl word starting at ``pos`` (after whitespace): a balanced ``[...]`` or ``{...}``, or a bare token."""
    while pos < len(stmt) and stmt[pos].isspace():
        pos += 1
    if pos >= len(stmt):
        return "", pos
    opener = stmt[pos]
    if opener in "[{":
        close, depth, i = {"[": "]", "{": "}"}[opener], 0, pos
        while i < len(stmt):
            if stmt[i] == opener:
                depth += 1
            elif stmt[i] == close:
                depth -= 1
                if depth == 0:
                    return stmt[pos:i + 1], i + 1
            i += 1
        return stmt[pos:], len(stmt)
    j = pos
    while j < len(stmt) and not stmt[j].isspace():
        j += 1
    return stmt[pos:j], j


#: brief 379: ``set name [get_ports {...}]`` (one plain get_* call, no variable or nested command in it)
_SET_OBJECTS = re.compile(r"^\s*set\s+(\w+)\s+(\[\s*get_(?:ports|cells|pins|nets|clocks)\b[^\[\]$]*(?:(?:\{[^{}]*\}|\[[\d*:]+\])[^\[\]$]*)*\])\s*$")
_SET_OTHER = re.compile(r"^\s*(?:set|lappend|append|unset)\s+(\w+)\b")


def _expand(stmt: str, env: dict[str, str]) -> str:
    """``$name`` and ``${name}`` replaced by what a plain ``set`` gave them; any other variable stays."""
    return re.sub(r"\$(?:\{(\w+)\}|(\w+))", lambda m: env.get(m.group(1) or m.group(2), m.group(0)), stmt)


def _undecided(arg: str) -> bool:
    """A variable is left where the objects of a command are named, other than inside a get_cells/pins/nets/clocks query."""
    return "$" in re.sub(r"\[\s*get_(?:cells|pins|nets|clocks)\b(?:[^\[\]]|\[[^\[\]]*\])*\]", "", arg)


def xdc_commands(text: str, env: dict[str, str] | None = None) -> list[dict[str, Any]]:
    """Timing commands of an XDC text (continuation lines joined): command, the text, the port patterns each option names."""
    out: list[dict[str, Any]] = []
    env = {} if env is None else env
    cur = ""
    for raw in text.splitlines():
        line = raw.split("#", 1)[0]
        if cur:
            line = cur + " " + line.strip()
            cur = ""
        if line.rstrip().endswith("\\"):
            cur = line.rstrip()[:-1]
            continue
        for stmt in [x for x in _split_statements(line) if x.strip()]:
            sm = _SET_OBJECTS.match(stmt)
            if sm:
                env[sm.group(1)] = sm.group(2)
                continue
            om_set = _SET_OTHER.match(stmt)
            if om_set:
                env.pop(om_set.group(1), None)              # set to something this reader does not follow
            stmt = _expand(stmt, env)
            m = _CMD.match(stmt)
            if not m:
                continue
            opts: dict[str, list[str]] = {}
            unknown: set[str] = set()                        # "from"/"to"/"through"/"ports": named through a variable this reader cannot follow
            if any("$" in a for a in re.findall(r"get_ports\s+(?:-quiet\s+)?(\{[^}]*\}|\"[^\"]*\"|[^\]\s]+)", stmt)) or re.search(r"\s\$\{?\w+\}?\s*$", stmt):
                unknown.add("ports")
            for om in re.finditer(r"-(from|to|through)\b", stmt):
                arg, _ = _arg_after(stmt, om.end())
                if _undecided(arg):
                    unknown.add(om.group(1))
                lst = opts.setdefault(om.group(1), [])
                lst += _port_patterns(arg)
                if "all_inputs" in arg:
                    lst.append("@inputs")
                if "all_outputs" in arg:
                    lst.append("@outputs")
            out.append({"cmd": m.group(1).lower(), "text": stmt.strip(), "opts": opts, "ports": _port_patterns(stmt),
                        "all_in": "all_inputs" in stmt, "all_out": "all_outputs" in stmt, "unknown": unknown})
    return out


def _match(pattern: str, port: str) -> bool:
    """XDC port pattern against a top port name (a bus port matches ``name[*]``, ``name[0]`` or ``name``)."""
    return fnmatch.fnmatchcase(port, re.sub(r"\[[^\]]*\]$", "", pattern.strip()))


def covers(cmds: list[dict[str, Any]], port: str, direction: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """(strong, weak): the commands that cover ``port``. Strong: create_clock, set_input_delay (input), set_output_delay (output).
    Weak: a false path or max/min delay naming it (``-from`` for an input, ``-to`` for an output, ``-through`` either). A weak
    cover alone does not satisfy Vivado's check_timing: it lists the port as "no output delay but user has a false path
    constraint" and the post-synthesis gate counts it (measured: p5 arm run 1, led[0] and led[1])."""
    strong: list[dict[str, Any]] = []
    weak: list[dict[str, Any]] = []
    for c in cmds:
        cmd = c["cmd"]
        names = c["ports"]
        in_all = c["all_in"] and direction in ("input", "inout")
        out_all = c["all_out"] and direction in ("output", "inout")
        named = any(_match(p, port) for p in names)
        if cmd in ("create_clock", "create_generated_clock") and named:         # a forwarded clock output carries a generated clock (brief 20)
            strong.append(c)
        elif cmd == "set_input_delay" and direction in ("input", "inout") and (named or in_all):
            strong.append(c)
        elif cmd == "set_output_delay" and direction in ("output", "inout") and (named or out_all):
            strong.append(c)
        elif cmd in ("set_false_path", "set_max_delay", "set_min_delay", "set_disable_timing"):
            f = c["opts"].get("from", [])
            t = c["opts"].get("to", [])
            th = c["opts"].get("through", [])
            if direction in ("input", "inout") and (any(_match(p, port) for p in f + th) or ("@inputs" in f + th)):
                weak.append(c)
            elif direction in ("output", "inout") and (any(_match(p, port) for p in t + th) or ("@outputs" in t + th)):
                weak.append(c)
    return strong, weak


# ---- the context ---------------------------------------------------------------------------------------------------------------------
class Ctx:
    """Everything the checks read, loaded once: build.yaml's top and sources, the board file, the spec's async ports."""

    def __init__(self, design: Path, root: Path, board: str | None = None, cfg: dict | None = None):
        self.design, self.root = Path(design), Path(root)
        self.cfg = cfg if cfg is not None else (yaml.safe_load((self.design / "build.yaml").read_text()) if (self.design / "build.yaml").is_file() else {})
        self.top = str(self.cfg.get("top", ""))
        self.board_name = board or self.cfg.get("board") or self._board_from_spec_or_part()
        bf = self.root / "boards" / str(self.board_name) / "board.yaml" if self.board_name else None
        self.board: dict[str, Any] = (yaml.safe_load(bf.read_text()) or {}) if bf and bf.is_file() else {}
        self.mods = _load_modules(self.design, self.cfg, self.root)
        self.ports = top_port_table(self.mods, self.top)
        self.tree = hierarchy(self.mods, self.top)
        self.slow_rx = [re.compile(p) for p in (self.board.get("slow_ports") or [])]
        spec: dict[str, Any] = {}
        if (self.design / "spec.yaml").is_file():
            try:
                spec = yaml.safe_load((self.design / "spec.yaml").read_text()) or {}
            except yaml.YAMLError:
                spec = {}
        self.spec = spec if isinstance(spec, dict) else {}
        self.async_ports: dict[str, str] = {}      # port -> reason ("" when the spec gives none)
        for p in self.spec.get("ports") or []:
            if isinstance(p, dict) and p.get("async") and p.get("name"):
                self.async_ports[str(p["name"])] = str(p.get("reason") or p.get("async_reason") or p.get("why") or "")

    def _board_from_spec_or_part(self) -> str | None:
        """build.yaml often has no ``board``: take spec.yaml's, else the one board whose part matches build.yaml's."""
        try:
            spec = yaml.safe_load((self.design / "spec.yaml").read_text()) if (self.design / "spec.yaml").is_file() else None
        except yaml.YAMLError:
            spec = None
        if isinstance(spec, dict) and spec.get("board") and (self.root / "boards" / str(spec["board"]) / "board.yaml").is_file():
            return str(spec["board"])
        hits = [b.parent.name for b in sorted((self.root / "boards").glob("*/board.yaml"))
                if (yaml.safe_load(b.read_text()) or {}).get("part") == self.cfg.get("part")]
        return hits[0] if len(hits) == 1 else None

    def board_slow(self, port: str) -> bool:
        return any(r.fullmatch(port) or r.fullmatch(f"{port}[0]") for r in self.slow_rx)

    def instances_of(self, prims: list[str]) -> list[tuple[str, str]]:
        """(type, hierarchical path) of every instance of a listed primitive or module."""
        want = {p.lower() for p in prims}
        return [(t, p) for t, paths in self.tree.items() if t.lower() in want for p in paths]

    def refclk_pairs(self) -> list[dict[str, Any]]:
        """Top-level differential reference-clock pairs: (P port, N port) wired to an ``IBUFDS_GTE*`` (its ``I`` and ``IB``), with the
        board's pins and frequency when the board file lists exactly one transceiver lane with a reference clock."""
        lanes = [v for v in ((self.board.get("gt") or {}).values()) if isinstance(v, dict) and isinstance(v.get("refclk"), dict)]
        out = []
        for m in self.mods:
            if m.name != self.top:
                continue
            for inst in m.instances:
                if inst["type"] in _REFCLK_PRIMS:
                    c = inst["conns"] or {}
                    pp = re.findall(r"[A-Za-z_]\w*", str(c.get("I", "")))
                    nn = re.findall(r"[A-Za-z_]\w*", str(c.get("IB", "")))
                    if pp and nn and pp[0] in self.ports and nn[0] in self.ports:
                        row: dict[str, Any] = {"p": pp[0], "n": nn[0], "inst": inst["name"], "pins": None, "mhz": None}
                        if len(lanes) == 1:
                            rc = lanes[0]["refclk"]
                            if rc.get("p") and rc.get("n"):
                                row["pins"] = (str(rc["p"]), str(rc["n"]))
                            row["mhz"] = rc.get("mhz")
                        out.append(row)
        return out

    def top_connections(self, prims: set[str]) -> dict[str, str]:
        """Top port -> primitive type for ports wired straight into an instance of ``prims`` in the top module."""
        out: dict[str, str] = {}
        for m in self.mods:
            if m.name != self.top:
                continue
            for inst in m.instances:
                if inst["type"] in prims:
                    for expr in (inst["conns"] or {}).values():
                        for ident in re.findall(r"[A-Za-z_]\w*", str(expr)):
                            if ident in self.ports:
                                out[ident] = inst["type"]
        return out


def constraint_text(design: Path, cfg: dict, root: Path) -> list[tuple[str, str]]:
    """(file name, text) of the design's XDC files from build.yaml ``constraints``."""
    import glob
    out = []
    for pat in cfg.get("constraints", []):
        for f in sorted(glob.glob(str(root / pat))):
            try:
                out.append((Path(f).name, Path(f).read_text(errors="replace")))
            except OSError:
                pass
    return out


# ---- classification ------------------------------------------------------------------------------------------------------------------
def classify(ctx: Ctx, port: str, info: dict[str, Any], clock_ports: set[str], gt_pads: set[str], gt_refs: dict[str, str], fwd_ports: set[str] = frozenset()) -> tuple[str, str]:
    """(class, why) of one top port. Classes: clock, fwd_clock, gt_refclk, gt_serial, reset, slow, async, input, output."""
    d = info["dir"]
    if port in gt_refs:
        return "gt_refclk", f"feeds {gt_refs[port]}"
    if port in clock_ports:
        return "clock", "create_clock names it"
    if port in fwd_ports:
        return "fwd_clock", "create_generated_clock names it (a forwarded clock, brief 20)"
    if port in gt_pads:
        return "gt_serial", "wired to a transceiver channel's serial pad"
    if _GT_PAD_RX.search(port) and not ctx.board_slow(port):
        return "gt_serial", "name is a transceiver serial pad (rx/tx p/n)"
    if port in ctx.async_ports:
        return "async", ctx.async_ports[port] or "spec.yaml marks the port async: true (no reason given)"
    if ctx.board_slow(port):
        return "slow", "board.yaml slow_ports"
    if d in ("input", "inout") and _RESET_RX.search(port):
        return "reset", "name is a reset"
    return ("input" if d == "input" else "output" if d == "output" else "inout"), "timed data"


def port_classes(ctx: Ctx, xdc: list[tuple[str, str]]) -> list[dict[str, Any]]:
    """One row per top port: name, dir, class, why, covered (the commands that cover it), and what to add when it is not."""
    cmds: list[dict[str, Any]] = []
    for _, t in xdc:
        cmds += xdc_commands(t)
    clock_ports = {p for p in ctx.ports for c in cmds if c["cmd"] == "create_clock" and any(_match(x, p) for x in c["ports"])}
    fwd_ports = {p for p in ctx.ports for c in cmds if c["cmd"] == "create_generated_clock" and any(_match(x, p) for x in c["ports"])}
    gt_pads = set(ctx.top_connections(_GT_PRIMS))
    gt_refs = ctx.top_connections(_REFCLK_PRIMS)
    rows = []
    for port, info in ctx.ports.items():
        cls, why = classify(ctx, port, info, clock_ports, gt_pads, gt_refs, fwd_ports)
        strong, weak = covers(cmds, port, info["dir"])
        ref = f"{port}[*]" if info["bus"] else port
        rows.append({"port": port, "dir": info["dir"], "class": cls, "why": why, "covered": bool(strong) or cls == "gt_serial",
                     "false_path_only": bool(weak) and not strong, "by": [h["text"][:90] for h in (strong or weak)[:2]], "ref": ref})
    # a differential refclk: the N port takes no clock of its own when the P port has one
    byname = {r["port"]: r for r in rows}
    for r in rows:
        if r["class"] == "gt_refclk" and not r["covered"]:
            m = re.match(r"(.*?)(_?)n$", r["port"], re.I)
            peer = (m.group(1) + m.group(2) + ("p" if r["port"][-1] == "n" else "P")) if m else None
            if peer and peer in byname and byname[peer]["covered"] and byname[peer]["class"] == "gt_refclk":
                r["covered"] = True
                r["by"] = [f"the P port {peer} has the clock"]
    return rows


def _fix_for(row: dict[str, Any], ctx: Ctx) -> str:
    port, ref, cls, d = row["port"], row["ref"], row["class"], row["dir"]
    gp = f"[get_ports {{{ref}}}]"
    if cls == "gt_refclk":
        mhz = None
        for lane in ((ctx.board.get("gt") or {}).values()):
            mhz = ((lane or {}).get("refclk") or {}).get("mhz") or mhz
        per = f"{1000.0 / float(mhz):.3f}" if mhz else "<period from the board file or the spec>"
        return f"create_clock -name {port.rsplit('_', 1)[0] if port.lower().endswith(('_p', '_n')) else port} -period {per} [get_ports {{{port}}}]   (the transceiver reference clock: constrained on its top-level port, the P pin, which board_constraints places on the board's MGTREFCLK pin; never on the IBUFDS_GTE buffer's input pin)"
    if cls == "clock":
        return f"create_clock -name {port} -period <period> {gp}"
    if cls in ("slow", "async"):
        reason = "board.yaml slow_ports" if cls == "slow" else (row["why"] or "state the reason")
        side, dl = ("-from", "set_input_delay") if d == "input" else ("-to", "set_output_delay")
        return (f"# {reason}: no timing relation to any clock\n{dl} -clock <board clock> 0.000 {gp}\nset_false_path {side} {gp}"
                f"   (the flow writes both itself: known_post.xdc)")
    if row.get("false_path_only"):
        if d != "output":           # brief 519: a placeholder would hide a pin that is read without a synchroniser
            return (f"nothing to the XDC while {port} has no timing relation to any clock: declare it in spec.yaml (async: true, with the reason) and let one synchroniser alone read it; "
                    f"if it answers a clock, replace the false path by set_input_delay -max and -min on {gp}, with the data-sheet terms in a comment above them")
        dl = "set_output_delay"
        return (f"{dl} -clock <clk> 0.000 {gp} next to the existing false path, as a placeholder (check_timing still lists a port "
                f"that has a false path and no delay); a real delay only with the data-sheet terms in a comment above it")
    if cls == "reset":
        return (f"# asynchronous reset into a synchroniser (state which): set_false_path -from {gp}\n"
                f"   or, if the reset is synchronous and timed: set_input_delay -clock <clk> -max <tCO_max+trace> {gp} and -min <tCO_min+trace>, with the clock's own way over the board (docs/debug_playbook.md, IO-VALUE)")
    if d == "input":
        return f"set_input_delay -clock <clk> -max <tCO_max+trace_max> {gp}; set_input_delay -clock <clk> -min <tCO_min+trace_min> {gp}   (numbers from the interface's data sheet; take the clock's trace off both if the device sends the clock, add it to both if this FPGA does)"
    if d == "output":
        return f"set_output_delay -clock <clk> -max <tSU+trace_max> {gp}; set_output_delay -clock <clk> -min <-tH+trace_min> {gp}   (numbers from the interface's data sheet; add the clock's trace to both if the device sends the clock, take it off both if this FPGA does), or set_false_path -to {gp} with the reason if the output is quasi-static"
    return f"set_input_delay and set_output_delay on {gp}, or a commented set_false_path"


def block_findings(ctx: Ctx, xdc: list[tuple[str, str]]) -> list[dict[str, Any]]:
    """FDA-CON-15: a clock-generating primitive with no clock and no automatic derivation, from the RTL's instances."""
    text = "\n".join(t for _, t in xdc)
    known = known_items(ctx)
    out = []
    for item in known["blocks"]:
        if item["line"] is None:
            continue
        clk = item["clock"]
        if re.search(rf"create_clock[^\n]*{re.escape(item['pin'])}", text) or re.search(rf"create_clock[^\n]*-name\s+{clk}\b", text) \
                or item["written_by_flow"]:
            continue
        out.append({"file": "rtl", "rule": "FDA-CON-15", "line": 0, "text": f"{item['type']} {item['path']}",
                    "message": f"{item['type']} instance {item['path']} is a clock source Vivado cannot derive: {item['needs']}. Add: {item['line']}"})
    return out


# ---- what the flow writes ------------------------------------------------------------------------------------------------------------
def known_items(ctx: Ctx) -> dict[str, list[dict[str, Any]]]:
    """The constraints the flow knows without a model: ``blocks`` (a primitive's clock) and ``slow`` (false paths)."""
    blocks: list[dict[str, Any]] = []
    for key in ("bscane2", "usr_accesse2"):
        hb = HARD_BLOCKS[key]
        for typ, path in ctx.instances_of(hb["prims"]):
            pin = f"{path}/{'INTERNAL_TCK' if key == 'bscane2' else 'CCLK'}"
            blocks.append({"type": typ, "path": path, "pin": pin, "clock": "jtag_tck" if key == "bscane2" else "usr_cclk",
                           "line": hb["line"].replace("{i}", path), "needs": hb["needs"], "written_by_flow": True, "key": key})
    # only the first instance of each kind gets the named clock (a second one would need its own name and period: left to the design)
    seen: set[str] = set()
    uniq = []
    for b in blocks:
        if b["key"] in seen:
            b["clock"] = f"{b['clock']}_{len([x for x in uniq if x['key'] == b['key']])}"
            b["line"] = re.sub(r"-name \S+", f"-name {b['clock']}", b["line"])
        seen.add(b["key"])
        uniq.append(b)
    slow = []
    for port, info in ctx.ports.items():
        if info["dir"] not in ("input", "output", "inout"):
            continue
        reason = None
        if ctx.board_slow(port):
            reason = "board.yaml slow_ports: user I/O with no timing relation to any clock"
        elif port in ctx.async_ports:
            reason = "spec.yaml async: true" + (f": {ctx.async_ports[port]}" if ctx.async_ports[port] else " (no reason given: add one to the spec)")
        if reason:
            slow.append({"port": port, "dir": info["dir"], "ref": f"{port}[*]" if info["bus"] else port, "reason": reason})
    return {"blocks": uniq, "slow": slow}


def known_pre_xdc(ctx: Ctx, xdc: list[tuple[str, str]] | None = None) -> str:
    """The text of ``<build>/known_pre.xdc``, read before the design's XDC: the clocks of primitives Vivado cannot derive (empty
    string when there are none). A create_clock of the design's own on the same pin replaces ours."""
    k = known_items(ctx)
    text = "\n".join(t for _, t in (xdc or []))
    # a clock the design's XDC already defines on that pin is the design's: write nothing for it (a second create_clock would replace it,
    # and the false path below names OUR clock)
    k["blocks"] = [b for b in k["blocks"] if not re.search(rf"create_clock[^\n]*{re.escape(b['pin'])}", text)]
    lines: list[str] = []
    refs = []
    if len(ctx.refclk_pairs()) == 1:        # one reference clock, one board lane: the board file's pins and frequency are the facts; several: the design says
        r = ctx.refclk_pairs()[0]
        has_pin = lambda port: re.search(rf"PACKAGE_PIN[^\n]*\b{re.escape(port)}\b", text) is not None          # noqa: E731
        has_clk = re.search(rf"create_clock[^\n]*\b{re.escape(r['p'])}\b", text) is not None
        if r["pins"] and not (has_pin(r["p"]) or has_pin(r["n"])):
            refs.append(f"# {r['p']}/{r['n']}: the transceiver reference clock pair of the board lane (board.yaml gt refclk p/n): placement")
            refs.append(f"set_property PACKAGE_PIN {r['pins'][0]} [get_ports {{{r['p']}}}]")
            refs.append(f"set_property PACKAGE_PIN {r['pins'][1]} [get_ports {{{r['n']}}}]")
        if r["mhz"] and not has_clk:
            refs.append(f"# {r['p']}: reference clock {r['mhz']} MHz (board.yaml gt refclk mhz)")
            refs.append(f"create_clock -name {re.sub(r'_[pP]$', '', r['p'])} -period {1000.0 / float(r['mhz']):.3f} [get_ports {{{r['p']}}}]")
    bf = ctx.board.get("clock") or {}
    bc = board_clock_port(ctx, xdc) if bf.get("freq_mhz") else None
    if bc and not re.search(rf"create_clock[^\n]*\b{re.escape(bc)}\b", text):
        refs.append(f"# {bc}: the board's clock input (board.yaml clock: pin {bf.get('pin')}, {bf['freq_mhz']} MHz)")
        refs.append(f"create_clock -name {bc} -period {1000.0 / float(bf['freq_mhz']):.3f} [get_ports {{{bc}}}]")
    if refs:
        lines.append("# Clock inputs the board file defines (flow/known_constraints.py, brief 230): the board clock, and the transceiver reference clock's pins and frequency.")
        lines += refs
    if k["blocks"]:
        lines.append("# Clocks of the primitives in this design that Vivado cannot derive (flow/known_constraints.py, brief 230).")
        lines.append("# Read before design.xdc: a create_clock of your own on the same pin replaces these.")
    for b in k["blocks"]:
        lines.append(f"# {b['type']} {b['path']}: {b['needs']}")
        lines.append(b["line"])
    return "\n".join(lines) + "\n" if lines else ""


def board_clock_port(ctx: Ctx, xdc: list[tuple[str, str]]) -> str | None:
    """The top port that carries the board's clock: the port whose PACKAGE_PIN is board.yaml's clock pin, else the first top input
    with a create_clock that is not a transceiver reference clock."""
    text = "\n".join(t for _, t in xdc)
    pin = str((ctx.board.get("clock") or {}).get("pin") or "").strip()
    if pin:
        for m in re.finditer(r"PACKAGE_PIN\s+(\w+)[^\n]*?get_ports\s+\{?\s*([A-Za-z_]\w*)", text):
            if m.group(1) == pin and m.group(2) in ctx.ports:
                return m.group(2)
    refs = ctx.top_connections(_REFCLK_PRIMS)
    for c in xdc_commands(text):
        if c["cmd"] == "create_clock":
            for p in c["ports"]:
                base = re.sub(r"\[[^\]]*\]$", "", p)
                if base in ctx.ports and base not in refs:
                    return base
    return None


def _known_slow_xdc(ctx: Ctx, xdc: list[tuple[str, str]]) -> str:
    """The slow-port part of ``<build>/known_post.xdc``, read after the design's XDC: for each slow or asynchronous port the design's XDC does
    not already cover, the 0 ns placeholder delay (Vivado's check_timing lists a port with only a false path as having no delay) and
    the commented false path, as flow/io_check.py FDA-CON-11 requires and designs/b96_kr260_10g does by hand."""
    k = known_items(ctx)
    if not k["slow"]:
        return ""
    cmds: list[dict[str, Any]] = []
    env: dict[str, str] = {}                                  # brief 379: Tcl variables carry across the XDC files, in read order
    for _, t in xdc:
        cmds += xdc_commands(t, env)
    clk = board_clock_port(ctx, xdc)
    lines = ["# False paths and 0 ns placeholder delays of ports with no timing relation to any clock (board slow_ports, or the spec's async: true).",
             "# flow/known_constraints.py, brief 230. Read after design.xdc; a port the design's XDC already constrains is left alone.",
             "# One command per kind: Vivado reports a false path whose every object carries no path (a constant output) as EXC-IGNORED, so the",
             "# ports are listed together and one live port keeps the command in use."]
    delays: dict[str, list[str]] = {"set_input_delay": [], "set_output_delay": []}
    fps: dict[str, list[str]] = {"-from": [], "-to": []}
    unsure: list[str] = []
    for s in k["slow"]:
        sides = [("set_input_delay", "-from"), ("set_output_delay", "-to")] if s["dir"] == "inout" else \
            [("set_input_delay", "-from") if s["dir"] == "input" else ("set_output_delay", "-to")]
        wrote = False
        for dl, side in sides:
            has_delay = any(c["cmd"] == dl and any(_match(p, s["port"]) for p in c["ports"]) for c in cmds)
            has_fp = bool([c for c in cmds if c["cmd"] == "set_false_path" and any(_match(p, s["port"]) for p in c["opts"].get(side[1:], []))])
            # brief 379: a command of the design that names its objects through an unread variable may already constrain this port: write nothing
            unsure_dl = not has_delay and any(c["cmd"] == dl and "ports" in c["unknown"] for c in cmds)
            unsure_fp = not has_fp and any(c["cmd"] == "set_false_path" and c["unknown"] & {side[1:], "through"} for c in cmds)
            if unsure_dl or unsure_fp:
                what = " and ".join(w for w, u in (("placeholder delay", unsure_dl), ("false path", unsure_fp)) if u)
                unsure.append(f"# NOT decided for {s['port']}: no {what} written, the design's XDC names objects through a Tcl variable the flow cannot read "
                              f"(write get_ports with the names, or constrain {s['port']} in design.xdc)")
                has_delay, has_fp = has_delay or unsure_dl, has_fp or unsure_fp
            if has_delay and has_fp:
                continue
            if not wrote:
                lines.append(f"# {s['port']}: {s['reason']}")
                wrote = True
            if not has_delay and clk:
                delays[dl].append(s["ref"])
            elif not has_delay:
                lines.append(f"# no board clock port found in the design's XDC: no placeholder delay written for {s['port']}")
            if not has_fp:
                fps[side].append(s["ref"])
    for dl, refs in delays.items():
        if refs:
            lines.append(f"{dl} -clock [get_clocks -of_objects [get_ports {{{clk}}}]] 0.000 [get_ports {{{' '.join(refs)}}}]")
    for side, refs in fps.items():
        if refs:
            lines.append(f"set_false_path {side} [get_ports {{{' '.join(refs)}}}]")
    wrote_any = any(delays.values()) or any(fps.values()) or bool(unsure)
    lines += unsure
    return "\n".join(lines) + "\n" if wrote_any else ""


def _fp_cannot_reach(stmt: str, ports: list[str]) -> bool:
    """True when one of the design's own ``set_false_path`` lines cannot cover a path from ``ports`` (input ports) to a register, as far as its text shows: it ends at
    ports, or it starts at named other ports or at cells or pins. Anything else (a variable, a clock, ``-through``, only a ``-to`` pin) is not shown, so False."""
    if "$" in stmt or re.search(r"-(?:rise_|fall_)?through\b|-(?:rise|fall)_(?:from|to)\b", stmt):
        return False
    args = {om.group(1): _arg_after(stmt, om.end())[0] for om in re.finditer(r"-(from|to)\b", stmt)}
    if re.fullmatch(r"\[\s*get_ports\b.*\]", args.get("to", ""), re.S):
        return True
    frm = args.get("from", "")
    if re.fullmatch(r"\[\s*get_(?:cells|pins)\b.*\]", frm, re.S):
        return True
    m = re.fullmatch(r"\[\s*get_ports\s+(?:-quiet\s+)?(\{[^{}]*\}|[^\s\[\]{}\"-][^\s{}\"]*)\s*\]", frm, re.S)
    if not m:
        return False
    named = m.group(1).strip("{}").split()
    return bool(named) and not any(_match(n, _base(p)) for n in named for p in ports)


def _base(ref: str) -> str:
    return re.sub(r"\[[^\]]*\]$", "", ref)


def flow_false_from(post: str, xdc: list[tuple[str, str]]) -> list[str]:
    """Brief 355: the input ports ``known_post.xdc`` (``post``, its text) false-paths, for ``flow/xpm_cdc.tcl``: a synchroniser first stage fed only by them needs no
    second false path, and one written anyway is reported as ignored. Empty when the design's own XDC has a false path that could reach the same registers, or cannot be
    read as text (``_fp_cannot_reach``): the rule is then written as before, and the exception gate records an overlap with the design's own false path as information (brief 493)."""
    ports = [p for m in re.finditer(r"(?m)^set_false_path -from \[get_ports \{([^}]*)\}\]\s*$", post) for p in m.group(1).split()]
    if not ports:
        return []
    for _, text in xdc:
        code = re.sub(r"(?m)(^|\s)#.*$", "", text)
        cmds = [c for c in xdc_commands(text) if c["cmd"] == "set_false_path"]
        if len(re.findall(r"\bset_false_path\b", code)) != len(cmds) or re.search(r"(?m)^\s*(?:source|read_xdc)\b", code):
            return []                                     # inside a loop or a sourced file: not readable as one command per line
        if not all(_fp_cannot_reach(c["text"], ports) for c in cmds):
            return []
    return ports


# ---- clock groups from the declared clock relations (brief 242) ----------------------------------------------------------------------------
#: ``kind`` of a clock relation -> the set_clock_groups option; ``related`` (the same MMCM's outputs) is never written
#: crossing primitives whose macro (or hand-built structure) bounds the data path with ``set_max_delay -datapath_only``: a clock group would override
#: that bound (TIMING-24, EXC-IGNORED, CDC U5; measured on 224's p5 replay), so for such a pair the flow bounds the clock pair instead of grouping it
BOUNDED_CROSSINGS = ("xpm_cdc_gray", "xpm_cdc_handshake", "xpm_fifo_async", "gray_pointer", "handshake_cdc", "async_fifo")
#: brief 504: crossings declared once, from the sender to the receiver, that also carry a signal back (an acknowledge, a read pointer)
TWO_WAY_CROSSINGS = ("ts_cross", "xpm_cdc_handshake", "xpm_fifo_async", "handshake_cdc", "async_fifo")
GROUP_KINDS = {"async": "-asynchronous", "asynchronous": "-asynchronous", "exclusive": "-physically_exclusive",
               "physically_exclusive": "-physically_exclusive", "logically_exclusive": "-logically_exclusive", "related": None}


def _arch(ctx: Ctx) -> dict[str, Any]:
    try:
        from flow import architecture
    except ImportError:                 # run as a script: flow/ itself is on sys.path
        import architecture  # type: ignore[no-redef]
    try:
        return architecture.load(ctx.design)
    except Exception:                   # noqa: BLE001  an unreadable architecture.yaml is the architecture check's finding, not ours
        return {}


def clock_relations(ctx: Ctx) -> list[dict[str, Any]]:
    """The declared relation of each clock pair: ``clock_relations`` of architecture.yaml, else of spec.yaml (an entry there wins), then every pair of domains with a declared crossing (``async``, derived), each ``{between: [a, b], kind:
    async|related|exclusive, reason, no_crossings}``; a pair of ``clock_muxes`` inputs (brief 208) with no explicit relation is ``exclusive``."""
    arch = _arch(ctx)
    raw = arch.get("clock_relations") or ctx.spec.get("clock_relations") or []
    rels = [dict(r) for r in raw if isinstance(r, dict)]
    seen = {frozenset(map(str, r.get("between") or [])) for r in rels}
    for x in arch.get("crossings") or []:       # a declared crossing between two domains is the architect saying they are asynchronous (related clocks need none)
        if isinstance(x, dict) and x.get("from") and x.get("to") and "async" not in (x["from"], x["to"]) and x["from"] != x["to"]:
            pair = frozenset((str(x["from"]), str(x["to"])))
            if pair not in seen:
                seen.add(pair)
                rels.append({"between": [str(x["from"]), str(x["to"])], "kind": "async", "derived": True,
                             "reason": f"a crossing {x['from']} -> {x['to']} through {x.get('primitive')} is declared in architecture.yaml (state clock_relations to say otherwise, e.g. related)"})
    for root in mux_roots(arch):
        ins = mux_leaves(arch, root)
        for i, a in enumerate(ins):
            for b in ins[i + 1:]:
                if frozenset((a, b)) not in seen:
                    rels.append({"between": [a, b], "kind": "exclusive", "reason": f"inputs of clock mux {root.get('instance')} (architecture.yaml clock_muxes)",
                                 "derived": True})
    return rels


def _muxes(arch: dict[str, Any]) -> list[dict[str, Any]]:
    return [m for m in arch.get("clock_muxes") or [] if isinstance(m, dict)]


def mux_roots(arch: dict[str, Any]) -> list[dict[str, Any]]:
    """Brief 323: the declared clock muxes whose output is not the input of another declared mux (a cascade of two-input stages, UG949's form for a wider mux, ends in one)."""
    ms = _muxes(arch)
    return [m for m in ms if not any(o is not m and str(m.get("output")) in {str(x) for x in o.get("inputs") or []} for o in ms)]


def mux_stage_of(arch: dict[str, Any], domain: str, below: dict[str, Any]) -> dict[str, Any] | None:
    """The declared mux that makes ``domain`` and feeds ``below``, if any."""
    return next((m for m in _muxes(arch) if m is not below and str(m.get("output")) == domain and domain in {str(x) for x in below.get("inputs") or []}), None)


def mux_leaves(arch: dict[str, Any], root: dict[str, Any], _seen: tuple[int, ...] = ()) -> list[str]:
    """Brief 323: the source clock domains of a mux or cascade (a stage's output that feeds the next stage is not a source), in input order."""
    if id(root) in _seen:
        return []
    out: list[str] = []
    for x in (str(i) for i in root.get("inputs") or []):
        st = mux_stage_of(arch, x, root)
        out.extend(mux_leaves(arch, st, _seen + (id(root),)) if st else [x])
    return out


def mux_domains(arch: dict[str, Any], root: dict[str, Any]) -> set[str]:
    """Every clock domain of a cascade a relation may name: its sources and the outputs of its inner stages."""
    inner = {str(m.get("output")) for m in mux_stages(arch, root) if m is not root}
    return set(mux_leaves(arch, root)) | inner


def mux_stages(arch: dict[str, Any], root: dict[str, Any], _seen: tuple[int, ...] = ()) -> list[dict[str, Any]]:
    """The stages of a cascade, the first stage first, ``root`` last."""
    if id(root) in _seen:
        return []
    out: list[dict[str, Any]] = []
    for x in (str(i) for i in root.get("inputs") or []):
        st = mux_stage_of(arch, x, root)
        if st:
            out.extend(mux_stages(arch, st, _seen + (id(root),)))
    return out + [root]


def _arch_mod() -> Any:
    try:
        from flow import architecture
    except ImportError:                 # run as a script: flow/ itself is on sys.path
        import architecture  # type: ignore[no-redef]
    return architecture


def clock_object_problem(obj: Any) -> str | None:
    """Brief 319: ``None`` when ``obj`` is a clock object the flow may write into an XDC (``flow.architecture.clock_object_problem``), else why not."""
    return _arch_mod().clock_object_problem(obj)


def resolve_instance(ctx: Ctx, ref: str) -> tuple[str | None, str | None, str]:
    """Brief 319: ``(hierarchical path, library type, why)`` of the instance that ``ref`` names: its full path from the top (``u_clk/u_mux``) or its last name
    (``u_mux``), when exactly one instance of the RTL matches. ``why`` says what is wrong when none or several do."""
    ref = str(ref).strip().strip("/")
    # brief 325: a generate label and the instance under it are joined by "." in Vivado's name (``u_clk_rd_buf.u_bufg_gt``), a module instance and what is inside
    # it by "/"; 324's p5 r3 wrote the label with a slash and was told there was no such instance. Either separator matches, and the path written is Vivado's.
    want = [t for t in re.split(r"[./]", ref) if t]
    paths = sorted({(path, typ) for typ, ps in ctx.tree.items() for path in ps})
    hits = [(p, t) for p, t in paths if (toks := [x for x in re.split(r"[./]", p) if x])[-len(want):] == want and len(want) <= len(toks)]
    exact = [h for h in hits if [x for x in re.split(r"[./]", h[0]) if x] == want]
    hits = exact or hits
    if not hits:
        near = sorted({p for p, _t in paths if want and want[-1] in re.split(r"[./]", p)})[:4]
        return None, None, (f"no instance {ref} in the RTL under {ctx.top or 'the top'}"
                            + (f" (instances named {want[-1]}: {', '.join(near)}; a generate label is joined to its instance with a dot)" if near else ""))
    if len(hits) > 1:
        return None, None, f"{ref} names {len(hits)} instances ({', '.join(h[0] for h in hits[:4])}): give the full path from the top"
    return hits[0][0], hits[0][1], ""


def _pin_object(ctx: Ctx, ref: str) -> tuple[str | None, str]:
    """Brief 319: (Tcl clock object, why not) of ``<instance>/<pin>``: the clocks on an output pin of a clock-making primitive of the RTL."""
    inst, _, pin = str(ref).strip().rpartition("/")
    if not inst:
        return None, f"clock_pin {ref}: write <instance path>/<output pin>"
    path, typ, why = resolve_instance(ctx, inst)
    if path is None:
        return None, f"clock_pin {ref}: {why}"
    if not _arch_mod().clock_output_pin_ok(str(typ), pin):
        return None, f"clock_pin {ref}: {pin} is not a clock output pin of {typ} (a BUFGCTRL or BUFG_GT: O; an MMCM: CLKOUT0..6, CLKFBOUT; a PLL: CLKOUT0..5, CLKFBOUT)"
    return f"[get_clocks -of_objects [get_pins {{{path}/{pin}}}]]", ""


def _domain_clock_object(ctx: Ctx, dom: dict[str, Any], arch: dict[str, Any]) -> tuple[str | None, str]:
    """Brief 319: (Tcl object, why not) of a clock domain whose clock the flow cannot derive a name for: the domain's ``clock_object`` (one safe ``get_clocks``
    expression) or its ``clock_pin`` (``<instance>/<output pin>`` of a BUFGCTRL, MMCM, PLL or BUFG_GT). ``(None, "")``: nothing declared."""
    if dom.get("clock_object") is not None:
        why = clock_object_problem(dom["clock_object"])
        return (None, f"clock_object of {dom.get('name')}: {why}") if why else (str(dom["clock_object"]).strip(), "")
    if dom.get("clock_pin") is not None:
        return _pin_object(ctx, str(dom["clock_pin"]))
    return None, ""


def _mux_output_object(ctx: Ctx, dom: dict[str, Any], arch: dict[str, Any]) -> tuple[str | None, str]:
    """Brief 319: the clocks on the O pin of the declared clock mux (``clock_muxes``) whose ``output`` is this domain: the flow names it, nothing is declared. Used last:
    a clock the design created by name, or by a declared object, is that one."""
    for m in arch.get("clock_muxes") or []:
        if isinstance(m, dict) and str(m.get("output")) == str(dom.get("name")) and m.get("instance"):
            return _pin_object(ctx, f"{m['instance']}/O")
    return None, ""


def clock_object_findings(ctx: Ctx) -> list[dict[str, Any]]:
    """Brief 319, FDA-CON-19: a ``clock_object`` or ``clock_pin`` of ``architecture.yaml`` that the flow cannot use (unsafe text, an instance that is not in the RTL, a pin
    that is not an output of that primitive). Nothing is written for the clock until it is fixed; the finding names what to change."""
    arch = _arch(ctx)
    out = []
    for dom in arch.get("clock_domains") or []:
        if isinstance(dom, dict) and (dom.get("clock_object") is not None or dom.get("clock_pin") is not None):
            obj, why = _domain_clock_object(ctx, dom, arch)
            if obj is None and why and (ctx.tree or dom.get("clock_object") is not None):
                out.append({"file": "architecture.yaml", "rule": "FDA-CON-19", "line": 0, "text": f"clock domain {dom.get('name')}", "message": why})
    return out


def _mux_plan(ctx: Ctx, mux: dict[str, Any], pair: list[str], dn: list[str], opt: str, row: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
    """Brief 319, brief 208's rule: the inputs of a declared clock mux are not grouped on their source clocks (that hides the crossing taken when the other input is
    selected: CLKMUX-SRC-GROUPED). UG949's template instead: one generated clock per input on the mux output (``-source`` the input pin, the second added with its
    master clock), and an exclusive group over the generated clocks only (``results/208/xdc/arm_gen_phys.xdc``, measured). (written entry, why not).

    Brief 323: ``mux`` is the last stage of a cascade of two-input stages (a stage whose output domain is an input of the next, UG949's form for a wider mux). Each stage
    gets generated clocks on its output, one per clock on its inputs (a stage fed by an earlier stage takes that stage's generated clocks as masters, each added with
    ``-add``); the group is over the last stage's generated clocks only."""
    arch = _arch(ctx)
    stages = mux_stages(arch, mux)
    for st in stages:
        ins = [str(x) for x in st.get("inputs") or []]
        if len(ins) != 2 or st.get("primitive") not in ("BUFGCTRL", "BUFGMUX_CTRL"):
            return None, (f"the clock mux {st.get('instance')} has {len(ins)} inputs: the flow writes the generated clocks of a two-input BUFGCTRL or BUFGMUX_CTRL only, "
                          "or of a cascade of them (brief 323: declare each two-input stage in clock_muxes, the output domain of one stage an input of the next, UG949's form); "
                          "give the architecture two-input stages, or constrain the wider mux's clocks in design.xdc")
    gens: dict[str, list[str]] = {}                       # a stage's output domain -> the names of the generated clocks on it
    lines: list[str] = []
    for st in stages:
        path, _typ, why = resolve_instance(ctx, str(st["instance"]))
        if path is None:
            return None, f"the clock mux {st['instance']}: {why}"
        name = re.sub(r"\W+", "_", f"fda_{path}")
        o = f"[get_pins {{{path}/O}}]"
        mine: list[str] = []
        for j, dom in enumerate(str(x) for x in st["inputs"]):
            pin = f"[get_pins {{{path}/I{j}}}]"
            masters = gens.get(dom)                      # the generated clocks of the stage that feeds this input, or None for a source clock
            for k, m in enumerate(masters or [None]):
                g = f"{name}_i{j}" + (f"_{k}" if masters and len(masters) > 1 else "")
                mc = f"[get_clocks {m}]" if m else f"[get_clocks -of_objects {pin}]"
                master = f" -master_clock {mc}" if (mine or masters) else ""
                add = " -add" if master else ""               # Vivado 12-672: -master_clock needs -add, even on the first clock of an output (measured, brief 323)
                lines.append(f"create_generated_clock -name {g} -divide_by 1{add}{master} -source {pin} {o}")
                mine.append(g)
        gens[str(st["output"])] = mine
    last = gens[str(mux["output"])]
    base = re.sub(r"\W+", "_", f"fda_{resolve_instance(ctx, str(mux['instance']))[0]}")
    lines.append(f"set_clock_groups {opt} -name {base}_{'logical' if 'logically' in opt else 'physical'} " + " ".join(f"-group [get_clocks {g}]" for g in last))
    return {**row, "mode": "mux", "line": "\n".join(lines)}, ""


def _clock_object(ctx: Ctx, name: str, text: str, doms: list[dict[str, Any]]) -> tuple[str | None, str]:
    """(Tcl object for the clock, or None) of a domain or clock name: a top port that carries a create_clock, or a create_clock -name."""
    dom = next((d for d in doms if str(d.get("name")) == name or str(d.get("clock")) == name), None)
    if dom:       # a clock the flow cannot derive a name for (a GT's TXUSRCLK2, a mux, MMCM or BUFG_GT output): the design states it (brief 319: validated, or by pin, or a mux's output)
        obj, _why = _domain_clock_object(ctx, dom, _arch(ctx))
        if obj:
            return obj, str(dom.get("clock") or name)
    cand = [name] + ([str(dom["clock"])] if dom and dom.get("clock") else []) + ([str(dom["name"])] if dom else [])
    clean = re.sub(r"(?m)#.*$", "", text)
    named = set(re.findall(r"create_clock\b[^\n;]*?-name\s+\{?([\w.\[\]]+)", clean))
    for c in cand:
        base = re.sub(r"\[[^\]]*\]$", "", c)
        if base in ctx.ports and re.search(rf"create_clock\b[^\n;]*get_ports\s+\{{?\s*{re.escape(base)}\b", clean):
            return f"[get_clocks -of_objects [get_ports {{{base}}}]]", c
        if c in named:
            return f"[get_clocks {c}]", c
    if dom:                                   # brief 319: the output of a declared clock mux needs no declaration: the clocks on its O pin
        obj, _why = _mux_output_object(ctx, dom, _arch(ctx))
        if obj:
            return obj, str(dom.get("clock") or name)
    return None, cand[-1] if cand else name


def _vivado_names(obj: str | None, text: str) -> set[str]:
    """Brief 319: the Vivado clock names an object stands for, read from the ``create_clock -name`` lines of the XDC text: ``[get_clocks N]`` is N, and
    ``[get_clocks -of_objects [get_ports {p}]]`` is the name of the create_clock on port p. A pin object (a mux, MMCM or BUFG_GT output) has none the text can show."""
    if not obj:
        return set()
    m = re.fullmatch(r"\[get_clocks\s+\{?([\w.\[\]]+)\}?\]", obj.strip())
    if m:
        return {m.group(1)}
    m = re.fullmatch(r"\[get_clocks\s+-of_objects\s+\[get_ports\s+\{?\s*([\w.\[\]]+)\s*\}?\]\]", obj.strip())
    if not m:
        return set()
    port = m.group(1)
    clean = re.sub(r"(?m)#.*$", "", text)
    out: set[str] = set()
    for cm in re.finditer(r"create_clock\b[^\n;]*", clean):
        line = cm.group(0)
        n = re.search(r"-name\s+\{?([\w.\[\]]+)", line)
        if n and re.search(rf"get_ports\s+\{{?\s*{re.escape(port)}\b", line):
            out.add(n.group(1))
    return out


def _group_separates(group_text: str, a: set[str], b: set[str]) -> bool:
    """Brief 319: one ``set_clock_groups`` whose groups put a clock of ``a`` and a clock of ``b`` into different groups: the design already cuts the pair."""
    groups = re.split(r"\s-group\b", " " + re.sub(r"\s+", " ", group_text))[1:]
    words = [set(re.findall(r"\w[\w.]*", g)) for g in groups]
    ina = [i for i, w in enumerate(words) if w & a]
    inb = [i for i, w in enumerate(words) if w & b]
    return any(i != j for i in ina for j in inb)


def clock_group_plan(ctx: Ctx, xdc: list[tuple[str, str]]) -> dict[str, list[dict[str, Any]]]:
    """What the flow writes for the declared clock relations, and what it refuses. ``written``: one set_clock_groups per async or exclusive pair;
    ``refused``: a pair whose crossing is not through a recognised synchroniser (a clock group would hide a real bug), whose clock the flow cannot
    name, or whose kind is unknown; ``skipped``: ``related`` pairs and pairs the design's own XDC already groups. The design's own constraint wins."""
    try:
        from flow.architecture import CDC_PRIMITIVES
    except ImportError:
        from architecture import CDC_PRIMITIVES  # type: ignore[no-redef]
    plan: dict[str, list[dict[str, Any]]] = {"written": [], "refused": [], "skipped": []}
    done_muxes: set[int] = set()                  # brief 323: cascades already written
    rels = clock_relations(ctx)
    if not rels:
        return plan
    arch = _arch(ctx)
    doms = [d for d in arch.get("clock_domains") or [] if isinstance(d, dict)]
    text = "\n".join(t for _, t in xdc) + "\n" + known_pre_xdc(ctx, xdc)
    own = [re.sub(r"\s+", " ", c["text"]) for _, t in xdc for c in xdc_commands(t) if c["cmd"] == "set_clock_groups"]
    types = {t.lower() for t in ctx.tree} | {str(i["type"]).lower() for m in ctx.mods for i in m.instances}
    modnames = {m.name for m in ctx.mods}
    for r in rels:
        pair = [str(x) for x in (r.get("between") or [])]
        kind = str(r.get("kind", "")).lower()
        row = {"between": pair, "kind": kind, "reason": str(r.get("reason") or "")}
        if len(pair) != 2 or kind not in GROUP_KINDS:
            plan["refused"].append({**row, "why": f"clock_relations entry needs between: [a, b] and kind in {', '.join(sorted(GROUP_KINDS))}"})
            continue
        if kind == "related":
            plan["skipped"].append({**row, "why": "related clocks (one MMCM's outputs) are timed together: no group is ever written"})
            continue
        objs = [_clock_object(ctx, n, text, doms) for n in pair]
        names = {n for n in pair} | {o[1] for o in objs}
        if any(re.search(rf"\b{re.escape(n)}\b", c) for c in own for n in names):
            plan["skipped"].append({**row, "why": "the design's own XDC already has a set_clock_groups naming one of these clocks (the design's constraint wins)"})
            continue
        if kind in ("exclusive", "physically_exclusive", "logically_exclusive"):      # brief 319 (208): the inputs of a declared mux: generated clocks on its output, never a group on the sources
            dn_ = [next((str(d["name"]) for d in doms if n in (str(d.get("name")), str(d.get("clock")))), n) for n in pair]
            mx = [m for m in mux_roots(arch) if set(dn_) <= mux_domains(arch, m)]
            if mx:
                if id(mx[0]) in done_muxes:                  # brief 323: one block for a cascade, however many pairs of its inputs are related
                    plan["skipped"].append({**row, "why": f"covered by the generated clocks and group written for the clock mux {mx[0].get('instance')}"})
                    continue
                got, why = _mux_plan(ctx, mx[0], pair, dn_, GROUP_KINDS[kind], row)
                if got:
                    done_muxes.add(id(mx[0]))
                    plan["written"].append(got)
                else:
                    plan["refused"].append({**row, "why": why})
                continue
        va, vb = _vivado_names(objs[0][0], text) | {pair[0]}, _vivado_names(objs[1][0], text) | {pair[1]}      # brief 319: by the clocks' Vivado names too
        if any(_group_separates(c, va, vb) for c in own):
            plan["skipped"].append({**row, "why": "the design's own set_clock_groups already puts these two clocks in different groups: the flow writes nothing beside it (a bound or a "
                                                  "group under the design's group is listed as ignored, and the gate would fail on a row nothing in design.xdc can change)"})
            continue
        bad = [n for n, o in zip(pair, objs) if o[0] is None]
        if bad and r.get("derived"):
            plan["skipped"].append({**row, "why": f"derived from a declared crossing; the flow cannot name the Vivado clock of {', '.join(bad)}: nothing written"})
            continue
        if bad:
            plan["refused"].append({**row, "why": f"the flow cannot name the Vivado clock of {', '.join(bad)} (no create_clock -name of that name, and it is not a top port with a create_clock): "
                                                  "constrain it in design.xdc, give the clock domain's `clock:` as the port name, or its `clock_object:` (a Tcl object, for example [get_clocks -of_objects [get_pins u_gt/TXOUTCLK]])"})
            continue
        dn = [next((str(d["name"]) for d in doms if n in (str(d.get("name")), str(d.get("clock")))), n) for n in pair]
        xs: list[dict[str, Any]] = []
        if kind in ("exclusive", "physically_exclusive", "logically_exclusive"):
            muxes = [m for m in arch.get("clock_muxes") or [] if isinstance(m, dict) and set(dn) <= {str(x) for x in m.get("inputs") or []}]
            if not muxes:
                plan["refused"].append({**row, "why": "exclusive clocks must be the inputs of one declared clock mux (architecture.yaml clock_muxes, brief 208): "
                                                      "two clocks that can run together are not exclusive"})
                continue
        else:
            xs = [x for x in arch.get("crossings") or [] if isinstance(x, dict) and {str(x.get("from")), str(x.get("to"))} == set(dn)]
            if not xs and not r.get("no_crossings"):
                plan["refused"].append({**row, "why": f"no crossing between {dn[0]} and {dn[1]} is declared in architecture.yaml crossings: a group would hide any crossing "
                                                      "the design has. Declare each crossing with its synchroniser, or set no_crossings: true on the relation if there is none"})
                continue
            bad_x = []
            for x in xs:
                prim, inl = str(x.get("primitive", "")), x.get("inline_in")
                recognised = prim in CDC_PRIMITIVES and (prim.lower() in types or (inl is not None and str(inl) in modnames))
                if not recognised:
                    bad_x.append(f"{x.get('from')} -> {x.get('to')} ({x.get('signal') or 'no signal named'}): primitive {prim or 'none'} "
                                 + ("is not a bank CDC primitive" if prim not in CDC_PRIMITIVES else "is declared but not instantiated in the RTL"))
            if bad_x:
                plan["refused"].append({**row, "why": "an unsynchronised crossing: " + "; ".join(bad_x) + ". A clock group would hide it", "crossings": bad_x})
                continue
        opt = GROUP_KINDS[kind]
        if opt == "-asynchronous" and r.get("no_crossings") and not xs:
            plan["skipped"].append({**row, "why": "declared no crossing between them: a group would cut no path (Vivado lists it as EXC-IGNORED, Non-existent path)"})
            continue
        if opt == "-asynchronous" and any(str(x.get("primitive")) in BOUNDED_CROSSINGS for x in xs):
            # the pair crosses buses through macros that carry their own set_max_delay -datapath_only: a group would override those bounds (TIMING-24, EXC-IGNORED,
            # CDC U5; measured on 224's p5), so the pair is bounded instead, in both directions, the faster clock's period. Whether a direction has a path the
            # macros do not cover (a FIFO's RAM read, an array of single-bit synchronisers) is not readable from the files: where the macros cover it all, Vivado
            # lists our line as EXC-IGNORED "Totally overridden ... FP/DPO", which flow/exceptions_check.py reports as information (EXC-IGNORED-FLOW-PAIR-BOUND).
            # brief 395 (361 p6 r3): a pin can carry several clocks, and then get_property gives a list that min() refuses; -min gives the least of them
            per = f"[expr {{min([get_property -min PERIOD {objs[0][0]}], [get_property -min PERIOD {objs[1][0]}])}}]"
            # brief 504: a design may cross one way only, and a macro declared one way (a FIFO) still has paths both ways, so the text of the architecture cannot say which
            # line covers nothing. Both are written, so a crossing nobody declared is bounded too; which way the architecture declares goes on record, and
            # flow/exceptions_check.py reports a line Vivado calls "Non-existent path" (a declared one as a warning)
            ways = []
            for i, j in ((0, 1), (1, 0)):
                decl = [f"{x.get('signal') or 'a signal with no name'} through {x.get('primitive')}" for x in xs
                        if (str(x.get("from")), str(x.get("to"))) == (dn[i], dn[j]) or (str(x.get("primitive")) in TWO_WAY_CROSSINGS and (str(x.get("to")), str(x.get("from"))) == (dn[i], dn[j]))]
                ways.append({"from": pair[i], "to": pair[j], "declared": decl, "line": f"set_max_delay -datapath_only -from {objs[i][0]} -to {objs[j][0]} {per}"})
            plan["written"].append({**row, "mode": "bound", "line": "\n".join(w["line"] for w in ways), "directions": ways})
            continue
        gname = re.sub(r"\W+", "_", f"fda_{kind}_{pair[0]}_{pair[1]}")
        plan["written"].append({**row, "line": f"set_clock_groups {opt} -name {gname} -group {objs[0][0]} -group {objs[1][0]}"})
    return plan


def known_post_xdc(ctx: Ctx, xdc: list[tuple[str, str]]) -> str:
    """The text of ``<build>/known_post.xdc``, read after the design's XDC: the slow-port part (placeholder delays and false paths) and the
    clock groups of the declared clock relations (brief 242). Empty string when there is nothing to say."""
    slow = _known_slow_xdc(ctx, xdc)
    plan = clock_group_plan(ctx, xdc)
    lines: list[str] = []
    if plan["written"] or plan["refused"]:
        lines.append("# Clock groups from the declared clock relations (architecture.yaml clock_relations, or spec.yaml; flow/known_constraints.py, brief 242).")
    for w in plan["written"]:
        lines.append(f"# {w['between'][0]} / {w['between'][1]}: {w['kind']}" + (f": {w['reason']}" if w["reason"] else "")
                     + (" (bounded, not grouped: a crossing macro carries set_max_delay -datapath_only, which a clock group would override)" if w.get("mode") == "bound" else "")
                     + (" (generated clocks on the mux output, grouped there: a group on the source clocks would hide the crossing taken when the other input is selected, brief 208)" if w.get("mode") == "mux" else ""))
        lines.append(w["line"])
    for f in plan["refused"]:
        lines.append(f"# NOT written for {f['between'][0]} / {f['between'][1]} ({f['kind']}): {f['why']}")
    return slow + ("\n".join(lines) + "\n" if lines else "")


# ---- the pre-synthesis findings --------------------------------------------------------------------------------------------------------
def findings(design: Path, root: Path, cfg: dict | None = None, board: str | None = None, extra_xdc: bool = True) -> list[dict[str, Any]]:
    """FDA-CON-14 (a top port no constraint covers) and FDA-CON-15 (a clock source nothing clocks), before synthesis. Empty while
    the top module's source does not exist yet or the build has no XDC yet."""
    ctx = Ctx(design, root, board=board, cfg=cfg)
    if not ctx.ports:
        return []
    xdc = constraint_text(ctx.design, ctx.cfg, ctx.root)
    if not xdc:
        return []
    uncertain = any(re.search(r"\bforeach\b|\bfor\b\s*\{|\$\w", re.sub(r"(?m)#.*$", "", t)) for _, t in xdc)
    kx = (known_pre_xdc(ctx, xdc) + known_post_xdc(ctx, xdc)) if extra_xdc else ""
    rows = port_classes(ctx, xdc + ([("known.xdc", kx)] if kx else []))
    out = []
    for r in ([] if uncertain else rows):       # an XDC that builds its port lists in Tcl (variables, loops) cannot be read as text: no port finding
        if r["covered"]:
            continue
        out.append({"file": "rtl", "rule": "FDA-CON-14", "line": 0, "text": f"port {r['port']} ({r['dir']}, class {r['class']})",
                    "message": f"top port {r['port']} is a {r['class']} port ({r['why']}) and no constraint covers it. Every top port needs one "
                               f"class and a line before synthesis. Add: {_fix_for(r, ctx)}"})
    out += block_findings(ctx, xdc)
    out += clock_object_findings(ctx)
    return out


def info_lines(ctx: Ctx, xdc: list[tuple[str, str]] | None = None) -> list[str]:
    """What the flow writes itself, for the tool outputs: one line per primitive clock, one line for the slow-port constraints."""
    xdc = xdc if xdc is not None else constraint_text(ctx.design, ctx.cfg, ctx.root)
    out = [f"written by the flow (known_pre.xdc, before design.xdc): {ln}" for ln in known_pre_xdc(ctx, xdc).splitlines() if ln and not ln.startswith("#")]
    ports = re.findall(r"(?m)^# (\S+): ", _known_slow_xdc(ctx, xdc))
    if ports:
        out.append(f"written by the flow (known_post.xdc, after design.xdc): a 0 ns placeholder delay and a false path on {', '.join(ports)} "
                   f"(board slow_ports or spec async: true: no timing relation to any clock)")
    plan = clock_group_plan(ctx, xdc)
    for w in plan["written"]:
        out.append(f"written by the flow (known_post.xdc): {w['line']}  (declared {w['kind']}: {w['reason'] or 'no reason given'})")
    out += [ln[2:] for ln in _known_slow_xdc(ctx, xdc).splitlines() if ln.startswith("# NOT decided")]
    for f in plan["refused"]:
        out.append(f"clock group NOT written for {f['between'][0]} / {f['between'][1]} ({f['kind']}): {f['why']}")
    return out


# ---- the repair note -----------------------------------------------------------------------------------------------------------------
def explain_unconstrained(ports: dict[str, list[str]], ctx: Ctx) -> list[str]:
    """For a post-synthesis check_timing list (``parse_check_timing_ports``): each endpoint group with its class and the line to
    add, or the question when the class is unknown. Replaces the raw report in the repair note."""
    k = known_items(ctx)
    block_by_prefix = {b["path"]: b for b in k["blocks"]}
    rows = {r["port"]: r for r in port_classes(ctx, constraint_text(ctx.design, ctx.cfg, ctx.root))} if ctx.ports else {}
    lines: list[str] = []

    def base(n: str) -> str:
        return re.sub(r"\[[^\]]*\]$", "", n)

    # unclocked register pins, grouped by the instance path they sit under
    groups: dict[str, list[str]] = {}
    for name in ports.get("no_clock", []) + ports.get("unconstrained_internal_endpoints", []):
        groups.setdefault(name.split("/")[0] if "/" in name else name, []).append(name)
    for head, names in groups.items():
        owner = None
        for path, b in block_by_prefix.items():
            if head == path.split("/")[0]:
                owner = b
        if owner:
            lines.append(f"{len(names)} pin(s) under {head} (e.g. {names[0]}): {owner['type']} {owner['path']} has no clock. "
                         f"Cause: {owner['needs']}. Line: {owner['line']}")
            continue
        jt = next((b for b in k["blocks"] if b["key"] == "bscane2"), None)
        if jt and head.split("/")[0] == jt["path"].split("/")[0]:
            lines.append(f"{len(names)} pin(s) under {head} (e.g. {names[0]}): registers in the JTAG TCK domain. Line: {jt['line']}")
            continue
        lines.append(f"{len(names)} pin(s) under {head} (e.g. {names[0]}): no clock reaches them and the class of their clock source is unknown. "
                     f"Question: which port, primitive or generated clock should clock {head}? Constrain that source (create_clock on its port or pin; "
                     f"a generated clock needs create_generated_clock with -source).")
    for key, what in (("no_input_delay", "input"), ("no_output_delay", "output")):
        by_base: dict[str, list[str]] = {}
        for n in ports.get(key, []):
            by_base.setdefault(base(n), []).append(n)
        for b, names in by_base.items():
            r = rows.get(b)
            shown = names[0] if len(names) == 1 else f"{b} ({len(names)} bits: {', '.join(names[:4])}{', ...' if len(names) > 4 else ''})"
            if r is None:
                lines.append(f"{what} port {shown}: not a top port of the RTL I can read; question: what drives or loads it?")
            else:
                lines.append(f"{what} port {shown}: class {r['class']} ({r['why']}). Add: {_fix_for(r, ctx)}")
    return lines
