"""The portable-RTL checks (brief 268): can this block be taken into a system that is not an FPGA?

Two checks share this module, both by code, with no model:

``portable`` (source and elaboration, rule family HDL-PORT-01 to HDL-PORT-05)
    A text scan of every HDL file (SystemVerilog and VHDL; comments, strings and ``ifndef SYNTHESIS`` regions
    blanked first (a ``translate_off`` region is read: xvlog compiles it, brief 323)) for what ties a design to one vendor: primitives, XPM macros and vendor packages (PORT-PRIM), synthesis attributes
    (PORT-ATTR), initial values and ``initial`` blocks (PORT-INIT), simulation-only constructs (PORT-SIMONLY), tri-states (PORT-TRISTATE)
    and an override of a setting the portable target implies that gives no reason (PORT-OVERRIDE). Then an elaboration by Yosys with the
    ``slang`` (SystemVerilog) or ``ghdl`` (VHDL) front end, read through the netlist: a state register with no reset (PORT-RST: a register
    on a feedback cycle through its own data inputs; a pipeline or capture register with no feedback is data, not state), a reset style
    that disagrees with ``rtl.reset_style`` (PORT-RSTSTYLE), a memory outside a module named ``<name>_mem`` (PORT-MEM), a direct register-to-register path between two clocks
    outside a module named ``<name>_sync`` (PORT-SYNC), and a clock made in logic (PORT-CLKGATE).

``portable_synth`` (Yosys generic synthesis, rule HDL-PORT-06)
    ``synth -top <top>`` with no FPGA technology mapping, then ``check -assert``: it fails on a latch, a cell that did not map, a
    multiple driver, a combinational loop, ``$initstate`` and a module the open tools do not know (a vendor primitive). Cell counts per
    module and a gate-equivalent estimate are recorded; memories inside ``<name>_mem`` wrappers are counted apart, since an integrator
    replaces them with a compiled macro.

The findings are blocking when ``rtl.target`` is ``portable`` (flow/portable_setting.py) and advisory otherwise; ``applies`` keeps both checks out of
an ``all`` run on an FPGA design, so a default run is unchanged, and a run by name gives the advisory view.

Limits (stated in docs/portable.md): the scan is a text scan and the netlist rules are structural; "feedback register" is the stand-in for "state
register"; a reset signal's style is judged from its name when it comes from outside the module; the gate-equivalent figure uses fixed illustrative weights, not a
library. This is open-tool evidence, not ASIC sign-off.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

import yaml

try:
    from flow import portable_setting as PS
    from flow import sources as SRC
    from flow import standards_check as S
    from flow.checks import elab
except ImportError:                                  # run as a script from flow/
    import portable_setting as PS                    # type: ignore[no-redef]
    import sources as SRC                            # type: ignore[no-redef]
    import standards_check as S                      # type: ignore[no-redef]
    from checks import elab                          # type: ignore[no-redef]

CODES = ("PORT-PRIM", "PORT-ATTR", "PORT-INIT", "PORT-SIMONLY", "PORT-TRISTATE", "PORT-OVERRIDE",
         "PORT-RST", "PORT-RSTSTYLE", "PORT-MEM", "PORT-SYNC", "PORT-CLKGATE")
SYNTH_CODES = ("PORT-SYNTH-NOTRUN", "PORT-SYNTH-UNKNOWN", "PORT-SYNTH-LATCH", "PORT-SYNTH-UNMAPPED", "PORT-SYNTH-CHECK", "PORT-SYNTH-INITSTATE")
#: code -> (rule, the one-line fix shown with the finding)
FIX = {
    "PORT-PRIM": ("HDL-PORT-01", "write the function behaviourally (a memory as an array, a synchroniser as two registers, a clock buffer as nothing) and put a "
                                 "memory or synchroniser in its own <name>_mem / <name>_sync module; no vendor instance or package in synthesisable RTL"),
    "PORT-ATTR": ("HDL-PORT-01", "remove the synthesis attribute: it means something to one tool only; say the same thing in the RTL's structure (a clock enable, "
                                "a wrapper module) and leave placement and mapping to the integrator's flow"),
    "PORT-INIT": ("HDL-PORT-02", "remove the initial value or block; give every state register a reset (power-up state is not portable); "
                                "$readmem of a ROM image is allowed"),
    "PORT-SIMONLY": ("HDL-PORT-02", "put simulation-only code (delays, $display, $random, file access) inside `ifndef SYNTHESIS ... `endif or in the testbench"),
    "PORT-TRISTATE": ("HDL-PORT-05", "no tri-state or inout inside the block: split the pin into input, output and output-enable at the block boundary "
                                    "and let the pad ring (the integrator) own the tri-state"),
    "PORT-OVERRIDE": ("HDL-PORT-02", "record the reason in rtl.overrides (architecture.yaml or spec.yaml): a setting the portable target implies is changed only "
                                    "with a sentence saying why"),
    "PORT-RST": ("HDL-PORT-03", "give the register a reset (or restructure so it is data, not state: fed only by other registers and inputs, no feedback)"),
    "PORT-RSTSTYLE": ("HDL-PORT-03", "use the reset style the design chose (rtl.reset_style): synchronous resets, or asynchronous assert with synchronous release "
                                    "through one reset-synchroniser module"),
    "PORT-MEM": ("HDL-PORT-04", "move the memory into a module named <name>_mem with documented ports, so an integrator can replace it with a compiled macro"),
    "PORT-SYNC": ("HDL-PORT-04", "pass the value through a module named <name>_sync (two registers or a handshake), so an integrator can replace it with a library cell"),
    "PORT-CLKGATE": ("HDL-PORT-04", "do not make a clock in logic: use a clock enable on the one clock; a clock gate is an integrator's cell"),
    "PORT-SYNTH-NOTRUN": ("HDL-PORT-06", "install the OSS CAD Suite (FDA_OSS_CAD or ~/.local/opt/oss-cad-suite) or read the reason; the part is not checked"),
    "PORT-SYNTH-UNKNOWN": ("HDL-PORT-06", "the open tools do not know this module: a vendor primitive (see PORT-PRIM), or a file missing from the source list"),
    "PORT-SYNTH-LATCH": ("HDL-PORT-06", "assign every output of a combinational block on every path; a latch is level-sensitive storage"),
    "PORT-SYNTH-UNMAPPED": ("HDL-PORT-06", "a cell stayed a vendor or tool primitive after generic synthesis: write the function in plain RTL"),
    "PORT-SYNTH-CHECK": ("HDL-PORT-06", "Yosys rejected the design or `check -assert` found a multiple driver, loop or undriven signal: fix what it names (two common causes: an asynchronous-reset block written `if (!rst_n || flush)`, so test the reset first and the synchronous flush after; and a hierarchical reference such as u_x.sig, so use a real port)"),
    "PORT-SYNTH-INITSTATE": ("HDL-PORT-06", "$initstate is a formal-verification construct: keep it in the verification bench, outside the synthesised block"),
}
RULE_OF = {c: v[0] for c, v in FIX.items()}

# ---- the text scan ---------------------------------------------------------------------------------------------
#: modules a vendor or tool supplies (instances of these tie a design to a vendor); AMD's own list (elab.UNISIM) plus flip-flop and latch primitives,
#: Intel/Altera megafunctions and Lattice/Microchip primitives that appear in published RTL
VENDOR = re.compile(r"^(" + elab.UNISIM.pattern[2:-2] + r"|FD(?:[CPRS]|CPE|RE|SE|CE|PE)?(?:_1)?|LD(?:[CP]|CPE|CE|PE)?(?:_1)?|IDDR\w*|ODDR\w*|"
                    r"IBUF\w*|OBUF\w*|altsyncram|altpll|altdpram|alt_\w+|lpm_\w+|scfifo|dcfifo|altera_\w+|SB_\w+|sky130_\w+|gf180mcu_\w+|"
                    r"TRELLIS_\w+|EHXPLL\w*|PDP\w*|DP16KD|CCU2C|GTP\w*|BUFGCE\w*)$")
_INSTANCE = re.compile(r"(?m)(?<![\w$.`])([A-Za-z_]\w*)\s*(?:#\s*\(|\s+[A-Za-z_]\w*\s*(?:\[[^\]\n]*\]\s*)?\()")
_VENDOR_PKG_SV = re.compile(r"\bimport\s+(?:unisim|xpm|xilinx|altera|intel|lpm|altera_mf)\w*\s*::|`include\s+\"[^\"]*(?:xilinx|unisim|xpm|altera)[^\"]*\"", re.I)
_VENDOR_LIB_VHDL = re.compile(r"(?im)(?:^|;)\s*(?:library|use)\s+(?:unisim|xpm|altera|altera_mf|lpm|altera_primitives|machxo\w*)\b")
_ATTR_SV = re.compile(r"\(\*\s*(?!\))(?=[A-Za-z_\\])")
_ATTR_VHDL = re.compile(r"(?im)^\s*attribute\s+\w+\s+of\s+[\w, ]+\s*:\s*\w+\s+is\b")
_PRAGMA = re.compile(r"(?i)//\s*(?:synthesis|synopsys|pragma)\s+(?!translate_(?:on|off))(\w+)")
_SIMONLY_SV = re.compile(r"\$(?:display[bho]?|write[bho]?|strobe|monitor|finish|stop|random|urandom\w*|dist_\w+|fopen|fclose|fwrite|fdisplay|fscanf|time|stime|realtime|"
                         r"readmem\w*(?=\s*\(\s*\"?[^;]*\)\s*;)(?!x))")
_DELAY = re.compile(r"(?<![\w#])#\s*\d")
_TRISTATE_SV = re.compile(r"\binout\b|'[bBhHdDoO]?\s*[zZ]\b|\b\d+\s*'[bBhH]\s*[zZ_]*[zZ][zZ_0-9a-fA-F]*|\bz\b\s*[;,)]")
_TRISTATE_VHDL = re.compile(r"(?i)'Z'|\binout\b|\"Z+\"")
_VHDL_SIG_INIT = re.compile(r"(?im)^\s*(?:signal|variable)\s+[\w, ]+:\s*[^;:=]+:=")


def _sim_only_lines(raw: str) -> set[int]:
    """Lines inside ``ifndef SYNTHESIS`` (or the ``else`` branch of ``ifdef SYNTHESIS``), as flow/standards_check.py reads them."""
    out: set[int] = set()
    stack: list[tuple[str, bool]] = []
    for i, line in enumerate(raw.splitlines(), 1):
        m = re.match(r"\s*`(ifndef|ifdef|elsif|else|endif)\b\s*(\w*)", line)
        if m:
            d, name = m.groups()
            if d in ("ifndef", "ifdef"):
                stack.append(("sim", d == "ifndef") if name in ("SYNTHESIS", "SYNTH") else ("other", False))
            elif d in ("else", "elsif") and stack:
                kind, g = stack[-1]
                stack[-1] = (kind, (not g) if kind == "sim" else False)
            elif d == "endif" and stack:
                stack.pop()
        if any(g for _k, g in stack):
            out.add(i)
    return out


def _line(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def _finding(code: str, file: str, line: int, message: str, blocking: bool, count: int = 1) -> dict[str, Any]:
    rule, fix = FIX[code]
    where = f"{file}:{line}" if line else file
    return {"tool": "portable", "code": code, "rule": rule, "severity": "error" if blocking else "advisory", "where": where,
            "file": file, "line": line, "key": f"portable:{code} {where}", "message": message, "fix": fix, "blocking": blocking, "count": count}


def _off(fname: str, raw: str) -> str:
    """``S.drop_translate_off`` for the file ``fname``; brief 320: in an agent run a region in a file the agent wrote hides nothing (flow/waiver_trust.py)."""
    try:
        from flow import waiver_trust
    except ImportError:
        import waiver_trust
    return waiver_trust.drop_translate_off_for(fname, raw, S.drop_translate_off)


def scan_text(raw: str, fname: str, lang: str, blocking: bool) -> list[dict[str, Any]]:
    """Findings of one file's text (the portable-RTL scan)."""
    out: list[dict[str, Any]] = []
    if lang == "vhdl":
        text = SRC.strip_comments(_off(fname, raw.replace("--pragma", "-- pragma")), "vhdl")
        text = re.sub(r'"[^"\n]*"', lambda m: '"' + " " * (len(m.group(0)) - 2) + '"' if not re.fullmatch(r'"[Zz]+"', m.group(0)) else m.group(0), text)
        for m in _VENDOR_LIB_VHDL.finditer(text):
            out.append(_finding("PORT-PRIM", fname, _line(text, m.start()), f"vendor library in VHDL ({m.group(0).strip()})", blocking))
        for m in re.finditer(r"(?i)\b(?:entity\s+)?(?:work\.)?\b(" + VENDOR.pattern[2:-2] + r")\b\s*(?:generic|port)\s+map", text):
            out.append(_finding("PORT-PRIM", fname, _line(text, m.start()), f"instance of vendor primitive {m.group(1)}", blocking))
        for m in _ATTR_VHDL.finditer(text):
            out.append(_finding("PORT-ATTR", fname, _line(text, m.start()), f"synthesis attribute ({m.group(0).strip()[:60]})", blocking))
        for m in _VHDL_SIG_INIT.finditer(text):
            out.append(_finding("PORT-INIT", fname, _line(text, m.start()), f"initial value on a signal or variable ({m.group(0).strip()[:60]})", blocking))
        for m in _TRISTATE_VHDL.finditer(text):
            out.append(_finding("PORT-TRISTATE", fname, _line(text, m.start()), f"tri-state or inout ({m.group(0).strip()})", blocking))
        for m in re.finditer(r"(?i)\bafter\s+\d+\s*(?:ns|ps|us|ms|fs)\b|\bassert\b[^;]*\bseverity\s+failure\b|\bstd\.env\b|\btextio\b", text):
            out.append(_finding("PORT-SIMONLY", fname, _line(text, m.start()), f"simulation-only construct ({m.group(0).strip()[:50]})", blocking))
        return out
    sim = _sim_only_lines(raw)
    pragmas = [(m.start(), m.group(1)) for m in _PRAGMA.finditer(_off(fname, raw))]
    text, _ = S.strip_comments(_off(fname, raw))

    def keep(pos: int) -> bool:
        return _line(text, pos) not in sim
    for pos, name in pragmas:
        if _line(raw, pos) not in sim:
            out.append(_finding("PORT-ATTR", fname, _line(raw, pos), f"synthesis pragma comment ({name}): read by one tool only", blocking))
    for m in _INSTANCE.finditer(text):
        n = m.group(1)
        if keep(m.start()) and VENDOR.match(n) and n not in ("if", "for"):
            out.append(_finding("PORT-PRIM", fname, _line(text, m.start()), f"instance of vendor primitive or macro {n}", blocking))
    for m in _VENDOR_PKG_SV.finditer(raw):
        out.append(_finding("PORT-PRIM", fname, _line(raw, m.start()), f"vendor package or include ({m.group(0).strip()[:60]})", blocking))
    for m in _ATTR_SV.finditer(text):
        if keep(m.start()):
            nm = re.match(r"\(\*\s*(\w+)", text[m.start():])
            out.append(_finding("PORT-ATTR", fname, _line(text, m.start()), f"synthesis attribute ({nm.group(1) if nm else '?'}): read by one tool only", blocking))
    # initial values: declarations with an initial value, and initial blocks other than ROM image loading
    for pos, name in S.register_initial_values(text):
        if keep(pos):
            out.append(_finding("PORT-INIT", fname, _line(text, pos), f"initial value on {name} (power-up state is not portable)", blocking))
    for m in re.finditer(r"\binitial\b", text):
        if not keep(m.start()):
            continue
        j = m.end()
        while j < len(text) and text[j].isspace():
            j += 1
        if text.startswith("begin", j):
            depth, k = 0, j
            for t in re.finditer(r"\b(begin|end)\b", text[j:]):
                depth += 1 if t.group(1) == "begin" else -1
                k = j + t.end()
                if depth == 0:
                    break
            block = text[j:k]
        else:
            k = text.find(";", j) + 1
            block = text[j:k]
        stmts = [s.strip() for s in re.sub(r"\b(begin|end)\b", ";", block).split(";") if s.strip()]
        if stmts and all(re.match(r"\$readmem[hb]\b", s) for s in stmts):
            continue
        out.append(_finding("PORT-INIT", fname, _line(text, m.start()), "initial block outside `ifndef SYNTHESIS (power-up state and simulation setup are not portable)", blocking))
    for m in _SIMONLY_SV.finditer(text):
        if keep(m.start()) and not re.match(r"\$readmem", m.group(0)):
            out.append(_finding("PORT-SIMONLY", fname, _line(text, m.start()), f"simulation-only system task {m.group(0)} outside `ifndef SYNTHESIS", blocking))
    for m in _DELAY.finditer(text):
        if keep(m.start()):
            out.append(_finding("PORT-SIMONLY", fname, _line(text, m.start()), "delay (#) outside `ifndef SYNTHESIS", blocking))
    for m in _TRISTATE_SV.finditer(text):
        if keep(m.start()):
            out.append(_finding("PORT-TRISTATE", fname, _line(text, m.start()), f"tri-state or inout ({m.group(0).strip()[:30]})", blocking))
    return out


# ---- the netlist (elaborated by Yosys) -------------------------------------------------------------------------
_FF_NO_RESET = ("$dff", "$dffe")
_FF_SYNC = ("$sdff", "$sdffe", "$sdffce")
_FF_ASYNC = ("$adff", "$adffe", "$aldff", "$aldffe", "$dffsr", "$dffsre")
_STATE = _FF_NO_RESET + _FF_SYNC + _FF_ASYNC
_LATCH = ("$dlatch", "$adlatch", "$dlatchsr")
_RESET_NAME = re.compile(r"(?i)(?:^|_|\b)(?:rst|reset|arst|srst|clr|clear)(?:$|_|n\b|\b)")


def _base(name: str) -> str:
    return name.split("$", 1)[0].lstrip("\\")


def _src(attrs: dict[str, Any]) -> tuple[str, int]:
    s = str(attrs.get("src", "")).split("|")[0]
    m = re.match(r"^(.*?):(\d+)(?:\.\d+)?(?:-\d+(?:\.\d+)?)?$", s)
    return (m.group(1), int(m.group(2))) if m else (s, 0)


def _bits(c: dict[str, Any], port: str) -> list[Any]:
    return list(c["connections"].get(port, []))


def _module_findings(mname: str, mod: dict[str, Any], mods: dict[str, Any], blocking: bool, style: str, rel: Any) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    cells = mod["cells"]
    base = _base(mname)
    file0 = rel(_src(mod.get("attributes", {}))[0])
    # ---- drivers and register graph
    drv: dict[Any, str] = {}
    for cn, c in cells.items():
        pd = c.get("port_directions", {})
        for port, bits in c["connections"].items():
            if pd.get(port) == "output":
                for b in bits:
                    if isinstance(b, int):
                        drv[b] = cn
    ports_in = {b for p in mod["ports"].values() if p["direction"] != "output" for b in p["bits"] if isinstance(b, int)}
    names: dict[Any, str] = {}
    for n, v in mod.get("netnames", {}).items():
        if n.startswith("$"):
            continue
        for i, b in enumerate(v["bits"]):
            if isinstance(b, int) and (b not in names or len(n) < len(names[b].split("[")[0])):
                names[b] = n if len(v["bits"]) == 1 else f"{n}[{i}]"
    regs = {cn: c for cn, c in cells.items() if c["type"] in _STATE}

    def comb_leaves(start: list[Any]) -> set[Any]:
        """Bit ids of the registers' outputs (and ports) reached from ``start`` through combinational cells and instances."""
        seen: set[Any] = set()
        hit: set[Any] = set()
        stack = [b for b in start if isinstance(b, int)]
        while stack:
            b = stack.pop()
            if b in seen:
                continue
            seen.add(b)
            cn = drv.get(b)
            if cn is None:
                continue
            c = cells[cn]
            if c["type"] in _STATE or c["type"] in _LATCH:
                hit.add(b)
                continue
            pd = c.get("port_directions", {})
            for port, bits in c["connections"].items():
                if pd.get(port) == "input":
                    stack += [x for x in bits if isinstance(x, int)]
        return hit
    # register -> registers it reads (data inputs only: D, and the enable; the implicit hold is not a dependency)
    q_of = {cn: {b for b in _bits(c, "Q") if isinstance(b, int)} for cn, c in regs.items()}
    owner = {b: cn for cn, qs in q_of.items() for b in qs}
    deps: dict[str, set[str]] = {}
    for cn, c in regs.items():
        ins = _bits(c, "D") + (_bits(c, "EN") if "EN" in c["connections"] else [])
        deps[cn] = {owner[b] for b in comb_leaves(ins) if b in owner}
    # strongly connected components of the register graph (iterative Tarjan)
    index: dict[str, int] = {}
    low: dict[str, int] = {}
    onstack: set[str] = set()
    st: list[str] = []
    comp: dict[str, int] = {}
    counter = [0, 0]
    for root in list(deps):
        if root in index:
            continue
        work = [(root, iter(sorted(deps[root])))]
        index[root] = low[root] = counter[0]
        counter[0] += 1
        st.append(root)
        onstack.add(root)
        while work:
            v, it = work[-1]
            adv = False
            for w in it:
                if w not in index:
                    index[w] = low[w] = counter[0]
                    counter[0] += 1
                    st.append(w)
                    onstack.add(w)
                    work.append((w, iter(sorted(deps[w]))))
                    adv = True
                    break
                if w in onstack:
                    low[v] = min(low[v], index[w])
            if adv:
                continue
            work.pop()
            if work:
                low[work[-1][0]] = min(low[work[-1][0]], low[v])
            if low[v] == index[v]:
                while True:
                    w = st.pop()
                    onstack.discard(w)
                    comp[w] = counter[1]
                    if w == v:
                        break
                counter[1] += 1
    size: dict[int, int] = {}
    for w, k in comp.items():
        size[k] = size.get(k, 0) + 1

    def on_cycle(cn: str) -> bool:
        return size.get(comp.get(cn, -1), 0) > 1 or cn in deps.get(cn, ())

    def qname(cn: str) -> str:
        qs = _bits(regs[cn], "Q")
        return next((names[b] for b in qs if b in names), cn)

    def at(cn: str) -> tuple[str, int]:
        f, ln = _src(regs[cn].get("attributes", {}))
        return (rel(f) if f else file0), ln
    # PORT-RST: a no-reset register on a feedback cycle
    seen_q: set[str] = set()
    for cn, c in regs.items():
        if c["type"] in _FF_NO_RESET and on_cycle(cn):
            q = qname(cn)
            stem = re.sub(r"\[\d+\]$", "", q)
            if (base, stem) in seen_q:
                continue
            seen_q.add((base, stem))
            f, ln = at(cn)
            out.append(_finding("PORT-RST", f, ln, f"state register {stem} in {base} has no reset (its next value depends on its own value): "
                                                   "a portable block cannot rely on power-up state", blocking))
    # PORT-RSTSTYLE
    if style == "sync":
        done: set[str] = set()
        for cn, c in regs.items():
            if c["type"] in _FF_ASYNC and not base.endswith("_sync") and not base.endswith("_rst_sync") and "reset_sync" not in base:
                stem = re.sub(r"\[\d+\]$", "", qname(cn))
                if stem in done:
                    continue
                done.add(stem)
                f, ln = at(cn)
                out.append(_finding("PORT-RSTSTYLE", f, ln, f"register {stem} in {base} has an asynchronous reset but rtl.reset_style is sync "
                                                           "(asynchronous reset only in a reset or CDC synchroniser module)", blocking))
    else:
        done = set()
        for cn, c in regs.items():
            if c["type"] in _FF_SYNC and on_cycle(cn):
                rb = [b for b in _bits(c, "SRST") if isinstance(b, int)]
                rn = names.get(rb[0], "") if rb else ""
                if rn and _RESET_NAME.search(rn) and rb[0] in ports_in:
                    stem = re.sub(r"\[\d+\]$", "", qname(cn))
                    if stem in done:
                        continue
                    done.add(stem)
                    f, ln = at(cn)
                    out.append(_finding("PORT-RSTSTYLE", f, ln, f"state register {stem} in {base} has a synchronous reset ({rn}) but rtl.reset_style is "
                                                               "async_assert_sync_release (asynchronous assert, synchronous release)", blocking))
    # PORT-MEM: a memory in a module not named <name>_mem
    mem_cells = [c for c in cells.values() if c["type"] in ("$memwr_v2", "$memrd_v2", "$mem_v2", "$memwr", "$memrd", "$meminit_v2")]
    if mem_cells and not re.search(r"_mem$", base):
        ids = sorted({str(c["parameters"].get("MEMID", "")).lstrip("\\") for c in mem_cells} - {""})
        c0 = mem_cells[0]
        f, ln = _src(c0.get("attributes", {}))
        out.append(_finding("PORT-MEM", rel(f) if f else file0, ln, f"memory {', '.join(ids[:3]) or '(unnamed)'} is in module {base}, not behind a wrapper named <name>_mem "
                                                                  "(an integrator swaps a compiled SRAM macro for the wrapper)", blocking))
    # PORT-SYNC: a direct register-to-register path between two clocks, in a module not named <name>_sync
    clk_of: dict[str, Any] = {}
    for cn, c in regs.items():
        cb = [b for b in _bits(c, "CLK") if isinstance(b, int)]
        if cb:
            clk_of[cn] = cb[0]
    if not base.endswith("_sync") and len(set(clk_of.values())) > 1:
        for cn, c in regs.items():
            if cn not in clk_of:
                continue
            ins = _bits(c, "D") + (_bits(c, "EN") if "EN" in c["connections"] else []) + (_bits(c, "SRST") if "SRST" in c["connections"] else [])
            for src in sorted(deps_for := {owner[b] for b in comb_leaves(ins) if b in owner}):
                if src in clk_of and clk_of[src] != clk_of[cn]:
                    f, ln = at(cn)
                    out.append(_finding("PORT-SYNC", f, ln, f"{qname(src)} (clock {names.get(clk_of[src], '?')}) feeds register {qname(cn)} "
                                                             f"(clock {names.get(clk_of[cn], '?')}) in {base} without a module named <name>_sync "
                                                             "between them (an integrator swaps a library cell for the wrapper)", blocking))
                    break
    # PORT-CLKGATE: a register clocked by logic
    gated: set[str] = set()
    for cn, cb in clk_of.items():
        d = drv.get(cb)
        if d is not None and cells[d]["type"] not in _STATE and cells[d]["type"].startswith("$") and cells[d]["type"] not in ("$buf", "$pos", "$_BUF_"):
            n = names.get(cb, "?")
            if n in gated:
                continue
            gated.add(n)
            f, ln = at(cn)
            out.append(_finding("PORT-CLKGATE", f, ln, f"clock {n} in {base} is made by logic ({cells[d]['type']}): use a clock enable on the one clock", blocking))
        elif d is not None and cells[d]["type"] in _STATE:
            n = names.get(cb, "?")
            if n not in gated:
                gated.add(n)
                f, ln = at(cn)
                out.append(_finding("PORT-CLKGATE", f, ln, f"clock {n} in {base} is a register output (a divided clock): use a clock enable on the one clock", blocking))
    # PORT-TRISTATE: tri-state cells and inout ports
    for pn, p in mod["ports"].items():
        if p["direction"] == "inout":
            out.append(_finding("PORT-TRISTATE", file0, _src(mod.get("attributes", {}))[1], f"inout port {pn} on module {base}", blocking))
    for cn, c in cells.items():
        if c["type"] in ("$tribuf", "$_TBUF_"):
            f, ln = _src(c.get("attributes", {}))
            out.append(_finding("PORT-TRISTATE", rel(f) if f else file0, ln, f"tri-state buffer in {base}", blocking))
    return out


def netlist_findings(el: Any, blocking: bool, style: str, rel: Any) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for mname, mod in el.sync_modules.items():
        if "blackbox" in mod.get("attributes", {}):
            continue
        out += _module_findings(mname, mod, el.sync_modules, blocking, style, rel)
    return out


# ---- the sources of a design ------------------------------------------------------------------------------------
def design_sources(design: Path, root: Path) -> tuple[list[Path], str | None]:
    """(the design's own HDL files, the top). A library block's ``ip.yaml`` names its files and top; a design's ``rtl/`` folder holds its own files
    (not the shell, not other blocks): what is scanned is what the design wrote."""
    top = None
    files: list[Path] = []
    ipy = design / "ip.yaml"
    if ipy.is_file():
        try:
            d = yaml.safe_load(ipy.read_text()) or {}
            files = [design / str(f) for f in d.get("rtl") or [] if (design / str(f)).is_file()]
            top = str(d.get("top") or "") or None
        except (OSError, yaml.YAMLError):
            pass
    if not files:
        files = SRC.design_rtl(design)
    try:
        top = top or str((yaml.safe_load((design / "build.yaml").read_text()) or {}).get("top") or "") or None
    except (OSError, yaml.YAMLError):
        pass
    return files, top


def scan(design: Path, files: list[Path] | None = None, top: str | None = None, root: Path = PS.ROOT, settings: dict[str, str] | None = None,
         netlist: bool = True, parts: dict[str, str] | None = None, ip_names: set[str] | None = None, defines: list[str] | None = None) -> list[dict[str, Any]]:
    """The portable scan of a design folder: text findings, override findings and (when Yosys is found) netlist findings."""
    parts = parts if parts is not None else {}
    design = Path(design)
    st = PS.resolve(design, settings, root)
    blocking = st["target"] == "portable"
    if files is None:
        files, top2 = design_sources(design, root)
        top = top or top2
    files = [Path(f) for f in files]

    def rel(f: str) -> str:
        try:
            return str(Path(os.path.normpath(Path(f) if Path(f).is_absolute() else Path.cwd() / f)).relative_to(design.resolve()))
        except ValueError:
            return Path(f).name
    out: list[dict[str, Any]] = []
    for e in st["errors"]:
        out.append(_finding("PORT-OVERRIDE", "spec.yaml", 0, e, blocking))
    for name, val in (("initial_values", None),):          # an explicit initial_values other than deny under portable needs a recorded reason
        if blocking:
            arch = PS._rtl(PS._yaml(design / "architecture.yaml"))
            v = arch.get(name)
            if v is not None and str(v) != "deny" and not st["overrides"].get(name):
                out.append(_finding("PORT-OVERRIDE", "architecture.yaml", 0, f"rtl.{name} is {v} under rtl.target: portable and no reason is recorded in rtl.overrides.{name}", blocking))
    n_files = 0
    for f in files:
        lang = SRC.language(f)
        if lang not in ("sv", "vhdl"):
            continue
        try:
            raw = f.read_text(errors="replace")
        except OSError:
            continue
        n_files += 1
        out += scan_text(raw, rel(str(f)), lang, blocking)
    parts["source"] = "ran" if n_files else "not run: no HDL source files"
    if not netlist:
        parts["netlist"] = "not run: skipped by the caller"
        return out
    t = elab.find_tool()
    if t is None:
        parts["netlist"] = "not run: yosys (OSS CAD Suite) not found; set FDA_OSS_CAD or install it under ~/.local/opt/oss-cad-suite"
        return out
    sv, vh, hdr, _other = elab.classify(files)
    work = elab.workdir()
    problems: list[str] = []
    try:
        els = []
        vh_tops = {m for m in elab._vhdl_entities(vh)} if vh else set()
        if sv:
            els.append(elab.run_sv(sv, hdr, top if top and top not in vh_tops else None, defines or [], work, cwd=root, ip_names=set(ip_names or ()) | vh_tops))
        if vh:
            els.append(elab.run_vhdl(vh, top, work, cwd=root))
        for el in els:
            problems += el.errors[:2]
            if el.ok:
                out += netlist_findings(el, blocking, st["reset_style"], rel)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    parts["netlist"] = ("not run: " + "; ".join(problems[:3])) if problems else "ran"
    return out


# ---- generic synthesis ---------------------------------------------------------------------------------------------
#: illustrative gate-equivalent weights (NAND2 = 1.0; ratios of a typical standard-cell library's 2-input cell areas, rounded). They make cell counts comparable
#: between runs; they are not any library's figure and no sign-off number.
GE = {"$_NOT_": 0.67, "$_AND_": 1.33, "$_NAND_": 1.0, "$_OR_": 1.33, "$_NOR_": 1.0, "$_XOR_": 2.33, "$_XNOR_": 2.33, "$_ANDNOT_": 1.33, "$_ORNOT_": 1.33,
      "$_MUX_": 2.33, "$_NMUX_": 2.33, "$_AOI3_": 1.33, "$_OAI3_": 1.33, "$_AOI4_": 1.67, "$_OAI4_": 1.67, "$_BUF_": 0.0,
      "$_DFF_P_": 5.33, "$_DFF_N_": 5.33, "$_DFFE_PP_": 6.67, "$_DFFE_PN_": 6.67, "$_SDFF_PP0_": 6.0, "$_SDFF_PP1_": 6.0, "$_SDFFE_PP0P_": 7.33, "$_SDFFE_PP1P_": 7.33,
      "$_DFF_PN0_": 6.67, "$_DFF_PP0_": 6.67, "$_DFF_PN1_": 6.67, "$_DFF_PP1_": 6.67, "$_DLATCH_P_": 3.33, "$_DLATCH_N_": 3.33}


def _ge(cell: str, n: int) -> float:
    w = GE.get(cell)
    if w is None:
        w = 6.67 if cell.startswith(("$_SDFF", "$_DFF", "$_ADFF", "$_ALDFF")) else 7.33 if "DFFE" in cell else 2.0
    return w * n


def _yosys(script: str, cwd: Path, timeout: int) -> tuple[int, str]:
    t = elab.find_tool()
    assert t
    try:
        import sys as _sys                       # run as a script, the repository is not on the path
        if (_repo := __file__.rsplit("/flow/", 1)[0]) not in _sys.path:
            _sys.path.append(_repo)
        from agent.core import seal
        r = seal.run([t[0], "-q", "-p", script], write=[cwd, *seal.scratch_in(script)], read=seal.named_in(script), cwd=cwd, capture_output=True, text=True, timeout=timeout, env=t[1])
    except subprocess.TimeoutExpired:
        return 1, f"yosys timed out after {timeout} s"
    return r.returncode, r.stdout + r.stderr


def _stat_modules(path: Path) -> dict[str, dict[str, Any]]:
    """``{module: {"cells": {type: n}, "memory_bits": n}}`` from a ``stat -json`` file; module names without the leading backslash."""
    try:
        d = json.loads(path.read_text())
    except (OSError, ValueError):
        return {}
    return {m.lstrip("\\"): {"cells": {k: int(n) for k, n in (v.get("num_cells_by_type") or v.get("cells") or {}).items()},
                              "memory_bits": int(v.get("num_memory_bits") or 0)} for m, v in (d.get("modules") or {}).items()}


def _pre_modules(path: Path) -> dict[str, dict[str, Any]]:
    """Memory bits and cell counts per module from the netlist written after ``memory -nomap`` (``$mem_v2`` width times size)."""
    try:
        d = json.loads(path.read_text())
    except (OSError, ValueError):
        return {}

    def num(v: Any) -> int:
        return int(v, 2) if isinstance(v, str) else int(v or 0)
    out: dict[str, dict[str, Any]] = {}
    for m, v in (d.get("modules") or {}).items():
        cells: dict[str, int] = {}
        bits = 0
        for c in (v.get("cells") or {}).values():
            cells[c["type"]] = cells.get(c["type"], 0) + 1
            if c["type"] in ("$mem_v2", "$mem"):
                bits += num(c["parameters"].get("WIDTH")) * num(c["parameters"].get("SIZE"))
        out[m.lstrip("\\")] = {"cells": cells, "memory_bits": bits}
    return out


def _expand(mods: dict[str, dict[str, Any]], top: str) -> tuple[dict[str, int], dict[str, dict[str, int]], int]:
    """Cell counts of the whole design (each module's cells times its instances), the same per ``_mem`` wrapper instance set, and the memory bits."""
    tops = [m for m in mods if _base(m) == top] or list(mods)[:1]
    memo: dict[str, dict[str, int]] = {}

    def total(m: str, stack: tuple[str, ...] = ()) -> dict[str, int]:
        if m in memo:
            return memo[m]
        out: dict[str, int] = {}
        for c, n in mods[m]["cells"].items():
            if c in mods and c not in stack:
                for k, v in total(c, stack + (m,)).items():
                    out[k] = out.get(k, 0) + v * n
            else:
                out[c] = out.get(c, 0) + n
        memo[m] = out
        return out
    whole = total(tops[0]) if tops else {}
    per_wrapper: dict[str, dict[str, int]] = {}
    mem_bits = 0

    def count_inst(m: str, mult: int, stack: tuple[str, ...] = ()) -> None:
        nonlocal mem_bits
        for c, n in mods[m]["cells"].items():
            if c in mods and c not in stack:
                if re.search(r"_mem(\$|$)", _base(c)) or re.search(r"_mem$", c.split("$")[0]):
                    for k, v in total(c).items():
                        if k.startswith("$_"):
                            per_wrapper.setdefault(c.split("$")[0], {}).setdefault(k, 0)
                            per_wrapper[c.split("$")[0]][k] += v * n * mult
                count_inst(c, mult * n, stack + (m,))
    if tops:
        count_inst(tops[0], 1)
    return whole, per_wrapper, mem_bits


def generic_synth(files: list[Path], top: str | None, root: Path = PS.ROOT, defines: list[str] | None = None, timeout: int = 600) -> dict[str, Any]:
    """Generic synthesis of the design with Yosys, no technology mapping. ``{status: pass|fail|not_run, findings, cells, ge, memories, why}``."""
    res: dict[str, Any] = {"status": "not_run", "findings": [], "cells": {}, "ge": 0.0, "memories": {}, "why": ""}

    def nr(why: str) -> dict[str, Any]:
        res["why"] = why
        return res
    if elab.find_tool() is None:
        return nr("yosys (OSS CAD Suite) not found; set FDA_OSS_CAD or install it under ~/.local/opt/oss-cad-suite")
    sv, vh, hdr, _o = elab.classify([Path(f) for f in files])
    if not (sv or vh):
        return nr("no HDL source files")
    if not top:
        return nr("no top module named (build.yaml top or ip.yaml top)")
    if sv and vh:
        return nr("a mixed SystemVerilog and VHDL design: generic synthesis reads one language per run (not checked)")
    work = Path(tempfile.mkdtemp(prefix="fda_portable_"))
    try:
        pre, post = work / "pre.json", work / "post.json"
        if sv:
            incs = sorted({str(f.resolve().parent) for f in sv + hdr})
            args = ["read_slang", "--best-effort-hierarchy", "--single-unit", "--allow-use-before-declare", "--top", top]
            args += [f"-D {d}" for d in (defines or [])] + [f"-I {i}" for i in incs]
            read = "plugin -i slang; " + " ".join(args) + " " + " ".join(str(f.resolve()) for f in sv)
        else:
            if not (elab.find_tool() and (Path(elab.find_tool()[0]).parent.parent / "share" / "yosys" / "plugins" / "ghdl.so").is_file()):
                return nr("the GHDL plugin of Yosys is not installed: VHDL is not checked by generic synthesis")
            read = "plugin -i ghdl; ghdl --std=08 -fsynopsys " + " ".join(str(f.resolve()) for f in vh) + f" -e {top}"
        script = (f"{read}; hierarchy -check -top {top}; proc; opt_clean; memory -nomap; write_json {pre}; "
                  f"synth -top {top}; check -assert; tee -q -o {post} stat -top {top} -json")
        rc, log = _yosys(script, work, timeout)
        msgs = [ln.strip() for ln in log.splitlines() if "ERROR" in ln or "rror:" in ln or "Warning:" in ln or "WARNING" in ln]
        unknown = re.findall(r"(?:Module `?\\?|unknown module '|module ')([\w$.\\]+)(?:' referenced| is not part of the design|' is not|')", log)
        res["log_tail"] = [ln for ln in log.splitlines() if ln.strip()][-6:]
        pre_m, post_m = _pre_modules(pre), _stat_modules(post)
        if rc != 0 and not post_m:
            u = sorted(set(re.findall(r"(?:Module|module) `?\\?([\w$.]+)'? (?:referenced|is not part)", log)) |
                       set(re.findall(r"unknown module '([^']+)'", log)))
            if u:
                for n in u[:6]:
                    res["findings"].append({"code": "PORT-SYNTH-UNKNOWN", "message": f"module {n} is not known to Yosys: a vendor primitive or a missing file"})
            else:
                res["findings"].append({"code": "PORT-SYNTH-CHECK", "message": "; ".join(msgs[:3]) or "generic synthesis stopped: " + " | ".join(res["log_tail"][-2:])[:300]})
            res["status"] = "fail"
            return res
        if rc != 0:
            res["findings"].append({"code": "PORT-SYNTH-CHECK", "message": "check -assert: " + "; ".join(msgs[:4])[:400]})
        total, wrappers, _ = _expand(post_m, top)
        res["cells"] = {c: n for c, n in sorted(total.items())}
        res["ge"] = round(sum(_ge(c, n) for c, n in total.items() if c.startswith("$_")), 1)
        for w, cells in sorted(wrappers.items()):
            res["memories"][w] = {"cells": dict(sorted(cells.items())), "ge_as_flops": round(sum(_ge(c, n) for c, n in cells.items()), 1)}
        wrap_ge = sum(v["ge_as_flops"] for v in res["memories"].values())
        res["ge_outside_mem_wrappers"] = round(res["ge"] - wrap_ge, 1)
        res["memory_bits_before_mapping"] = sum(v["memory_bits"] for v in pre_m.values())
        leftovers = sorted(c for c in total if not c.startswith("$_") and c != "$scopeinfo")
        lat = sorted(c for c in total if "LATCH" in c and c.startswith("$_"))
        if lat:
            res["findings"].append({"code": "PORT-SYNTH-LATCH", "message": f"generic synthesis built {sum(total[c] for c in lat)} latch cell(s) ({', '.join(lat)})"})
        if leftovers:
            res["findings"].append({"code": "PORT-SYNTH-UNMAPPED", "message": "cells that did not map to generic gates: " + ", ".join(f"{c} x{total[c]}" for c in leftovers[:5])})
        n_init = sum(m["cells"].get("$initstate", 0) for m in list(pre_m.values()) + list(post_m.values()))
        if n_init:
            res["findings"].append({"code": "PORT-SYNTH-INITSTATE", "message": f"{n_init} $initstate cell(s) in the netlist"})
        res["status"] = "fail" if res["findings"] else "pass"
        res["yosys"] = elab.version()
        return res
    finally:
        shutil.rmtree(work, ignore_errors=True)
