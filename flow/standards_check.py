#!/usr/bin/env python3
"""Design-standards checker (brief 05d, Taylor addition 3): docs/design_standards.md v1.0, rule by rule.

    python3 flow/standards_check.py designs/<name> [--variant base] [--json OUT] [--set rtl.initial_values=allow|warn|deny]

Every rule has an id, a stage (``rtl`` runs on the sources, ``post_synth`` on the Vivado reports) and a status:

    pass         checked, no finding
    fail         checked, findings listed (file, line, message)
    warn         checked, findings listed as warnings; they do not fail the check (only STD-INIT-01 with
                 ``rtl.initial_values: warn``)
    not_judged   a rule that reads a report this board's vendor flow does not write (brief 352: Quartus); neither a pass nor a failure
    not_run      a checkable rule whose tool is missing here (Verilator, Yosys) or whose report is absent;
                 counts as a failure (an unchecked rule is not a pass)
    review_only  cannot be checked by a program; listed so the human reviewer sees it

Exit status 0 only if no checkable rule failed or went unchecked. A finding may be waived on its line (or the line
above) by ``// std-waive: <RULE> <reason>``; a waiver without a reason is itself a finding (STD-WAIVE-01).

The static rules read the SystemVerilog with a small scanner (comments and strings removed, modules, ports, always
blocks, assigns, instances), not a full parser; the latch and loop rules use Verilator's warnings and Yosys's
``proc`` and ``check``. Raw findings only: no fix hints (the harness stays neutral).
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

try:
    from flow import architecture as arch_mod
except ImportError:                     # run as a script: flow/ itself is on sys.path
    import architecture as arch_mod     # type: ignore[no-redef]

try:
    from flow import srcorder
except ImportError:
    import srcorder                     # type: ignore[no-redef]

try:
    from flow import spec_read
except ImportError:
    import spec_read                    # type: ignore[no-redef]

try:
    from flow import vhdl
except ImportError:
    import vhdl                         # type: ignore[no-redef]

try:
    from flow import pulse_spacing
except ImportError:
    import pulse_spacing                # type: ignore[no-redef]

try:
    from flow import config_apply
except ImportError:
    import config_apply                 # type: ignore[no-redef]

ROOT = Path(__file__).resolve().parents[1]
#: brief 337B3: the module a top instantiates for the supplied soft processor (flow/softcpu)
SOC_MODULE = "fda_mbv_soc"
VERSION = "1.9"           # 1.9 (brief 356): STD-SHELL-01 (a parameter of the test shell used by the design); 1.8 (brief 330): STD-CLK-05 uses the architecture clock domain's gt_refclk field before the name-and-frequency guess; 1.7 (brief 329): STD-CLK-05 (a transceiver reference-clock pin enters through IBUFDS_GTE*), STD-CLK-01 accepts IBUFDS_GTE2/3/4/5; 1.6 (brief 271): STD-CLK-04 (a module output port driven by a register on a gated clock, advisory); 1.5 (brief 252): STD-CDC-03 (configuration applied at a defined point, advisory), STD-CDC-04 (closest spacing of pulses); 1.4 (brief 246): STD-COMB-01, STD-STUB-01 (advisory), STD-RST-01 skips simulation stubs; 1.3 (brief 246): STD-RST-01 honours a recorded async-reset waiver, STD-RST-02; 1.2 (brief 231): STD-INIT-02, the setting rtl.reset_model
#: brief 205 (owner decision 38): initial values in RTL are a setting. ``deny`` fails an initial block or a register
#: initial value; ``warn`` reports it without failing; ``allow`` (the default) passes power-up values and still flags an
#: initial block that does more. ROM initialisation (``$readmemh`` / ``$readmemb``) passes in every mode.
INITIAL_VALUES_MODES = ("allow", "warn", "deny")
DEFAULT_INITIAL_VALUES = "allow"
SETTING_INITIAL_VALUES = "rtl.initial_values"
#: brief 231 (owner, 2026-11-26): the reset model. ``reset`` (the default): a reset input returns the design to its start state while
#: it runs; a register may carry an initial value only where it has no reset, and control state (an FSM, a valid flag) keeps its
#: reset. ``reprogram``: every reset reconfigures the FPGA, so the initial values ARE the reset values and control state may rely on
#: them; a control register with neither an initial value nor a reset is then the finding.
RESET_MODELS = ("reset", "reprogram")
DEFAULT_RESET_MODEL = "reset"
SETTING_RESET_MODEL = "rtl.reset_model"

#: id -> (stage, title, how it is checked)
RULES: dict[str, tuple[str, str, str]] = {
    "STD-ARCH-00": ("rtl", "architecture.yaml exists and has the shape the checker reads",
                    "flow/architecture.py check_architecture"),
    "STD-CLK-01": ("rtl", "no derived or gated clocks: every clock a register uses is a clock input, an alias of one, "
                          "or the output of a clock-network primitive (MMCM, PLL, BUFG)",
                   "static scan: edge signals of every always block against ports, assigns and instance outputs; "
                   "clock-gating primitives (BUFGCE, BUFGMUX, BUFHCE) refused; a BUFGMUX_CTRL, or a BUFGCTRL with two "
                   "clock inputs, only when declared in architecture.yaml clock_muxes (brief 208)"),
    "STD-CLK-05": ("rtl", "a top-level port on a transceiver reference-clock pin (MGTREFCLK*) of the board, or declared gt_refclk: true on its architecture clock domain, enters "
                          "the design through the IBUFDS_GTE* buffer of the family, never a plain IBUFDS or IBUF (briefs 329, 330)",
                   "board pin data (flow/gt_parts, boards/<board>/board.yaml gt refclk) against the design's XDC pins; the clock domain's gt_refclk field; without either, the "
                   "architecture clock domain of the board's reference-clock frequency on a port named like a reference clock; the input buffer found by following the port through the RTL"),
    "STD-CLK-04": ("rtl", "advisory: a module output port is driven by a register on the free-running clock, not on a gated clock (a clock-buffer gate such as BUFGCE or "
                          "BUFGCTRL, a gate cell, or a clock made in logic); a gated clock lags the free-running clock behind its global buffer, so a path from a gated-clock "
                          "register into the parent's clock domain loses that insertion delay (brief 271)",
                   "static scan: nets that carry a gated clock in a module (outputs of gating primitives, of gate modules, logic-gated clocks), the registers they clock "
                   "(through child modules), and the output ports those registers reach; // std-waive: STD-CLK-04 <reason>"),
    "STD-CLK-02": ("rtl", "every clock of the top module is declared in architecture.yaml clock_domains",
                   "static scan against architecture.yaml"),
    "STD-CLK-03": ("post_synth", "every clock source in the synthesised design's clock network is a declared domain",
                   "clock-net scan of report_clock_networks (clock_networks_synth.rpt) against architecture.yaml"),
    "STD-RST-01": ("rtl", "synchronous reset: a reset is not in a sensitivity list (the bank's reset-strategy skill: "
                          "follow the spec; FPGA default synchronous), except in a declared reset synchroniser",
                   "static scan of sensitivity lists; architecture.yaml reset.synchronisers or a waiver"),
    "STD-RST-02": ("rtl", "a reset input that arrives asynchronously from the board (spec.yaml reset.asynchronous_input: true) is taken by a reset "
                          "synchroniser (asynchronous assert, synchronous de-assert: xpm_cdc_async_rst, or a module in architecture.yaml reset.synchronisers) "
                          "at the top boundary and reaches no register or other instance directly",
                   "static scan of the top module's port uses and instances (brief 246)"),
    "STD-COMB-01": ("rtl", "a combinational block is always_comb (or an assign), never `always @(*)` or `always @*` (brief 235: a time-0 X in simulation, because the "
                           "implicit sensitivity list does not run at time 0 when no input changes); simulation stubs (rtl/*sim_stubs*.sv, `ifndef SYNTHESIS`) are not checked",
                    "static scan of the design's own rtl/*.sv|*.v; // std-waive: STD-COMB-01 <reason>"),
    "STD-STUB-01": ("rtl", "advisory: a module named like a Xilinx primitive or XPM macro is defined only inside `ifndef SYNTHESIS` (the house convention is rtl/xilinx_sim_stubs.sv), "
                           "so synthesis uses the real primitive",
                    "static scan of module names against the primitive list; warning only (brief 246)"),
    "STD-SHELL-01": ("rtl", "a parameter of the test shell sets the shell only: TIMEOUT_CYCLES (how long its serial link waits for the next byte) is never a limit of the design, "
                            "which needs a parameter of its own; advisory for the shell's other parameters, and when the request asks for the use",
                     "static scan of the module that instantiates fpga_shell (flow/shell_params.py, brief 356)"),
    "STD-LATCH-01": ("rtl", "no latches", "Verilator -Wall LATCH warnings; Yosys proc (a $dlatch cell)"),
    "STD-LOOP-01": ("rtl", "no combinational loops", "Verilator UNOPTFLAT warnings; Yosys check (logic loop)"),
    "STD-INIT-01": ("rtl", "initial values in synthesisable RTL follow the setting rtl.initial_values (allow, the default: power-up "
                           "values pass, an initial block that does more is flagged; warn: reported, not failed; deny: no initial "
                           "blocks or register initial values); ROM initialisation ($readmemh/$readmemb) passes in every mode",
                    "static scan; // synthesis translate_off regions are read too (xvlog compiles them, brief 323)"),
    "STD-INIT-02": ("rtl", "a register never has both a reset and a different initial value; with the reset model reset (the default) control "
                           "state (an FSM, a valid flag) keeps its reset, with the model reprogram (every reset reconfigures the FPGA) "
                           "control state has an initial value or a reset",
                    "static scan of declarations and clocked blocks; // std-waive: STD-INIT-02 <reason>"),
    "STD-CDC-01": ("rtl", "every clock-domain crossing is a named CDC primitive from the bank, listed in "
                          "architecture.yaml crossings, and instantiated; no module mixes two clocks outside one",
                   "architecture.yaml crossings against the instances in the RTL; static scan of clocks per module"),
    "STD-CDC-03": ("rtl", "a multi-bit configuration value that crosses into the design takes effect at a defined point (an explicit commit, a frame boundary, or stated static or immediate), "
                          "never on whatever clock the handshake finishes; advisory (brief 252)",
                   "architecture.yaml crossings ``applied`` block against the RTL assignment from the staged value under its qualifier (flow/config_apply.py)"),
    "STD-CDC-04": ("rtl", "a pulse crossing (xpm_cdc_pulse or a toggle synchroniser) states the closest spacing of its source pulses and the spacing is at least "
                          "the minimum from the two clock periods (pulse width + 2 x the larger period, AMD UG974); an unknown spacing needs a counter or FIFO crossing; "
                          "a pulse crossing with no spacing stated is advisory (brief 252)",
                   "architecture.yaml crossings and clock_domains, spec.yaml pulse_spacing (flow/pulse_spacing.py)"),
    "STD-CDC-02": ("post_synth", "report_cdc on the synthesised netlist has no Critical row",
                   "Vivado report_cdc (cdc_synth.rpt), gate post_synth_cdc_no_critical"),
    "STD-METH-01": ("post_synth", "report_methodology on the synthesised netlist has no Critical Warning",
                    "Vivado report_methodology, gate post_synth_methodology_no_critical"),
    "STD-AXI-01": ("rtl", "a new block interface is AXI4-Lite or AXI4-Stream with AMBA port names (prefix_awvalid, "
                          "prefix_tdata ...) and the right direction",
                   "architecture.yaml interfaces against the module's ports"),
    "STD-AXI-02": ("rtl", "ports named like an AXI interface belong to a declared interface",
                   "port-name pattern scan"),
    "STD-WAIVE-01": ("rtl", "every waiver states a reason", "static scan of std-waive comments"),
    "STD-REV-01": ("review", "a multi-bit crossing uses Gray code, a handshake or an asynchronous FIFO, never a bit-by-bit "
                             "synchroniser", "review only: the data type of a crossing is not in the netlist"),
    "STD-REV-02": ("review", "AXI protocol semantics: valid is not withdrawn before ready, no combinational "
                             "ready-to-valid loop", "review only (a formal property is the way to check it)"),
    "STD-REV-03": ("review", "reset values and enables follow the spec and the bank's reset-strategy skill",
                   "review only"),
}
#: brief 329 (A): IBUFDS_GTE2/3/4/5, the transceiver reference-clock buffers, are clock sources like IBUFDS: their O and ODIV2 outputs are clocks (ODIV2 normally goes
#: to a BUFG_GT). 326's p6 r4 stopped at stage 2 because the rule did not know them (see results/326_p5r4_p6r4_rerun).
GT_BUFFER = re.compile(r"^IBUFDS_GTE[2345]$")
CLOCK_PRIMS = re.compile(r"^(MMCM\w*|PLL\w*|BUFG(?!CE|MUX)\w*|BUFH|BUFR|BUFIO|IBUFDS?|IBUF|IBUFDS_GTE[2345]|BUFGCTRL|BUFGMUX_CTRL|DCM\w*)$")
#: brief 329 (B): the plain input buffers a transceiver reference-clock pin cannot use (IBUFDS_GTE* is the only buffer that can take it)
PLAIN_INPUT_BUFFER = re.compile(r"^(IBUFDS(?!_GTE)\w*|IBUF(?!DS)\w*|IBUFG\w*)$")
GATING_PRIMS = re.compile(r"^(BUFGCE\w*|BUFGMUX\w*|BUFHCE|BUFMRCE)$")
#: brief 208: the clock-mux primitives a design may use when architecture.yaml declares the instance in ``clock_muxes``
MUX_PRIMS = re.compile(r"^(BUFGMUX_CTRL|BUFGCTRL)$")
_CONST = re.compile(r"^\s*(\d*'[sS]?[bBhHdD][0-9a-fA-F_xXzZ]+|'[01xXzZ]|[01]|)\s*$")
#: a clock-buffer primitive instantiated with positional connections (the instance parser reads named connections only)
_POSITIONAL_CLK = re.compile(r"\b(BUFGMUX\w*|BUFGCTRL|BUFGCE\w*|BUFHCE|BUFMRCE)\b\s*(?:#\s*\([^;]*?\)\s*)?([A-Za-z_]\w*)\s*\(\s*(?![.)])")
#: brief 246: the user's confirmation that internal registers use an asynchronous reset must be emphatic: the words "confirm ... asynchronous reset"
ASYNC_CONFIRM = re.compile(r"(?is)\bconfirm(?:ed|s)?\b.{0,60}?\basync(?:hronous)?\b.{0,25}?\breset\b")
#: brief 352: a rule's words on a board Quartus builds, where the title names AMD primitives; None: the rule cannot arise there and is not shown to a role
QUARTUS_TITLES: dict[str, str | None] = {
    "STD-CLK-01": "no derived or gated clocks: every clock a register uses is a clock input, an alias of one, or the output of a PLL",
    "STD-CLK-05": None, "STD-CLK-04": None, "STD-STUB-01": None,
    "STD-RST-02": "a reset input that arrives asynchronously from the board (spec.yaml reset.asynchronous_input: true) is taken by a reset synchroniser "
                  "(asynchronous assert, synchronous de-assert: a module in architecture.yaml reset.synchronisers) at the top boundary and reaches no register or "
                  "other instance directly",
    "STD-CDC-04": "a pulse crossing (pulse_cdc or a toggle synchroniser) states the closest spacing of its source pulses and the spacing is at least the minimum "
                  "from the two clock periods (pulse width + 2 x the larger period); an unknown spacing needs a counter or FIFO crossing",
}
#: brief 246: names of Xilinx primitives and XPM macros a design's own RTL should not define outside `ifndef SYNTHESIS`
PRIMITIVE_NAMES = re.compile(r"^(xpm_\w+|BSCANE2|USR_ACCESSE2|STARTUPE[23]|ICAPE[23]|XADC|SYSMON\w*|IBUF\w*|OBUF\w*|IOBUF\w*|BUFG\w*|BUFH\w*|BUFR|BUFIO|MMCM\w*|PLL\w*|"
                             r"FD[CPRSE]E?|FDRE|FDSE|FDCE|FDPE|LUT[1-6]|CARRY[48]|DSP48\w*|RAMB\w*|URAM\w*|SRL\w+|IDDR\w*|ODDR\w*|IDELAY\w*|ODELAY\w*|ISERDES\w*|OSERDES\w*|"
                             r"IDELAYCTRL|GT[HXPY]E?\d\w*|IBUFDS\w*|OBUFDS\w*|FIFO18E\d|FIFO36E\d|MUXF[789]|DCM\w*|PS7|PS8|ICAP\w*)$")
_WAIVE = re.compile(r"//\s*std-waive:\s*(STD-[A-Z]+-\d+)\s*(.*)")
_KEYWORDS = {"if", "else", "begin", "end", "case", "casez", "casex", "endcase", "for", "while", "assign", "always",
             "always_ff", "always_comb", "always_latch", "initial", "module", "endmodule", "generate", "endgenerate",
             "function", "endfunction", "task", "endtask", "parameter", "localparam", "wire", "reg", "logic", "input",
             "output", "inout", "genvar", "integer", "int", "typedef", "enum", "struct", "return", "default", "posedge",
             "negedge", "or", "and", "not", "import", "package", "interface", "modport", "bit", "byte", "shortint",
             "longint", "signed", "unsigned", "var", "automatic", "static", "assert", "assume", "cover", "property",
             "sequence", "disable", "fork", "join"}


@dataclass
class Finding:
    file: str
    line: int
    message: str

    def as_dict(self) -> dict[str, Any]:
        return {"file": self.file, "line": self.line, "message": self.message}


@dataclass
class Module:
    name: str
    file: str
    line: int
    body: str                               # comment-free text, line structure kept
    body_line0: int                         # line number of the first body character
    ports: dict[str, dict[str, Any]] = field(default_factory=dict)      # name -> {dir, width}
    always: list[dict[str, Any]] = field(default_factory=list)
    assigns: dict[str, tuple[str, int]] = field(default_factory=dict)  # lhs identifier -> (rhs text, line)
    instances: list[dict[str, Any]] = field(default_factory=list)


# ---- scanner ---------------------------------------------------------------------------------------------
def strip_comments(text: str) -> tuple[str, dict[int, tuple[str, str]]]:
    """Comments and strings blanked (newlines kept, so line numbers match); waivers by line number."""
    waivers: dict[int, tuple[str, str]] = {}
    for i, line in enumerate(text.splitlines(), 1):
        m = _WAIVE.search(line)
        if m:
            waivers[i] = (m.group(1), m.group(2).strip())
    out, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if text.startswith("//", i):
            j = text.find("\n", i)
            j = n if j < 0 else j
            out.append(" " * (j - i))
            i = j
        elif text.startswith("/*", i):
            j = text.find("*/", i + 2)
            j = n if j < 0 else j + 2
            out.append(re.sub(r"[^\n]", " ", text[i:j]))
            i = j
        elif c == '"':
            j = i + 1
            while j < n and text[j] != '"':
                j += 2 if text[j] == "\\" else 1
            out.append('"' + " " * (j - i - 1) + '"')
            i = j + 1
        else:
            out.append(c)
            i += 1
    return "".join(out), waivers


def drop_translate_off(raw: str) -> str:
    """Brief 323: returns ``raw`` unchanged. ``// synthesis translate_off`` ... ``translate_on`` (also ``pragma``, ``synopsys``) used to be removed here, but xvlog
    (Vivado 2026.1, measured: results/323_mux_cascade_baselines_evidence/README.md) compiles the lines inside, with a syntax error in each of the three forms
    reported, so the scans read them too. Sim-only code belongs in a ``*sim_stubs*`` file or under ``ifndef SYNTHESIS``."""
    return raw


def _drop_translate_off_regions(raw: str) -> str:
    """The earlier behaviour (kept for reference and tests of the pragma text): the regions removed, newlines kept."""
    out, off = [], False
    for line in raw.splitlines():
        low = line.lower()
        if re.search(r"//\s*(synopsys|synthesis|pragma)\s+translate_off", low):
            off = True
        out.append("" if off else line)
        if re.search(r"//\s*(synopsys|synthesis|pragma)\s+translate_on", low):
            off = False
    return "\n".join(out)


def _balanced(text: str, i: int, open_c: str = "(", close_c: str = ")") -> int:
    """Index just past the group opening at ``text[i]``."""
    depth = 0
    for j in range(i, len(text)):
        if text[j] == open_c:
            depth += 1
        elif text[j] == close_c:
            depth -= 1
            if depth == 0:
                return j + 1
    return len(text)


def _split_top(text: str) -> list[str]:
    parts, depth, cur = [], 0, []
    for c in text:
        if c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
        if c == "," and depth == 0:
            parts.append("".join(cur))
            cur = []
        else:
            cur.append(c)
    if "".join(cur).strip():
        parts.append("".join(cur))
    return parts


def _line_of(text: str, pos: int, line0: int = 1) -> int:
    return line0 + text.count("\n", 0, pos)


def _parse_ports(header: str, body: str) -> dict[str, dict[str, Any]]:
    ports: dict[str, dict[str, Any]] = {}
    direction = None
    for item in _split_top(header):
        it = re.sub(r"\s+", " ", item.strip())
        if not it:
            continue
        m = re.match(r"(input|output|inout)\b", it)
        if m:
            direction = m.group(1)
        if direction is None:
            continue
        it = it.split("=")[0]
        width = " ".join(re.findall(r"\[[^\]]*\]", it)[:1])
        name = re.findall(r"[A-Za-z_]\w*", re.sub(r"\[[^\]]*\]", " ", it))
        if name:
            ports[name[-1]] = {"dir": direction, "width": width}
    for m in re.finditer(r"\b(input|output|inout)\b([^;]*);", body):          # non-ANSI declarations in the body
        for item in _split_top(m.group(2)):
            nm = re.findall(r"[A-Za-z_]\w*", re.sub(r"\[[^\]]*\]", " ", item))
            if nm and nm[-1] not in _KEYWORDS:
                ports.setdefault(nm[-1], {"dir": m.group(1), "width": " ".join(re.findall(r"\[[^\]]*\]", item)[:1])})
    return ports


def parse_modules(text: str, fname: str) -> list[Module]:
    clean, _ = strip_comments(text)
    mods = []
    for m in re.finditer(r"\bmodule\s+(?:automatic\s+|static\s+)?([A-Za-z_]\w*)", clean):
        i = m.end()
        j = i
        while j < len(clean) and clean[j].isspace():
            j += 1
        if clean[j:j + 1] == "#":                               # parameter port list
            k = clean.find("(", j)
            j = _balanced(clean, k) if k >= 0 else j
            while j < len(clean) and clean[j].isspace():
                j += 1
        header = ""
        if clean[j:j + 1] == "(":
            e = _balanced(clean, j)
            header = clean[j + 1:e - 1]
            j = e
        semi = clean.find(";", j)
        end = clean.find("endmodule", semi if semi >= 0 else j)
        body_start = (semi + 1) if semi >= 0 else j
        body = clean[body_start:end if end >= 0 else len(clean)]
        mod = Module(m.group(1), fname, _line_of(clean, m.start()), body, _line_of(clean, body_start))
        mod.ports = _parse_ports(header, body)
        _scan_body(mod)
        mods.append(mod)
    return mods


def _idents(expr: str) -> list[str]:
    return [x for x in re.findall(r"(?<![\w'$.])[A-Za-z_]\w*", expr) if x not in _KEYWORDS]


def _scan_body(mod: Module) -> None:
    b, l0 = mod.body, mod.body_line0
    for m in re.finditer(r"\balways(_ff|_comb|_latch)?\b\s*(@\s*(\*|\([^)]*\))?)?", b):
        kind = m.group(1) or ""
        sens = (m.group(3) or m.group(2) or "").strip()
        edges = [(e, s) for e, s in re.findall(r"\b(posedge|negedge)\s+([A-Za-z_][\w.]*)", sens)]
        mod.always.append({"kind": kind, "sens": sens, "edges": edges, "line": _line_of(b, m.start(), l0)})
    for m in re.finditer(r"\bassign\b\s+([^;=]+?)\s*=\s*([^;]+);", b):
        for lhs in _idents(m.group(1)):
            mod.assigns[lhs] = (m.group(2).strip(), _line_of(b, m.start(), l0))
    for m in re.finditer(r"\b(?:wire|logic)\b(?:\s*\[[^\]]*\])?\s+([A-Za-z_]\w*)\s*=\s*([^;]+);", b):   # wire x = expr;
        mod.assigns.setdefault(m.group(1), (m.group(2).strip(), _line_of(b, m.start(), l0)))
    for m in re.finditer(r"(?<![\w.])([A-Za-z_]\w*)\s*(?:#\s*\()?", b):
        typ = m.group(1)
        if typ in _KEYWORDS:
            continue
        j = m.end()
        if b[m.start():m.end()].rstrip().endswith("("):                # parameter override list
            j = _balanced(b, b.rfind("(", m.start(), m.end()))
        mm = re.match(r"\s*([A-Za-z_]\w*)\s*\(\s*(\.|\))", b[j:])
        if not mm and not b[m.start():m.end()].rstrip().endswith("("):
            mm = None
        if not mm or mm.group(1) in _KEYWORDS:
            continue
        k = j + b[j:].find("(", mm.start())
        e = _balanced(b, k)
        conns, star = {}, False
        for c in _split_top(re.sub(r"`(?:(?:ifdef|ifndef|elsif)\s+\w+|(?:else|endif)\b)", ",", b[k + 1:e - 1])):      # both branches of a conditional are read
            cm = re.match(r"\s*\.\s*([A-Za-z_]\w*)\s*(?:\((.*)\)\s*)?$", c, re.S)
            if cm:                                   # brief 465: ``.clk`` is ``.clk(clk)``
                to = cm.group(1) if cm.group(2) is None else cm.group(2).strip()
                if not re.fullmatch(r"\w+", conns.get(cm.group(1), "x")):
                    continue                         # another branch leaves it open or gives an expression: that one is judged
                conns[cm.group(1)] = to
            star = star or re.fullmatch(r"\s*\.\s*\*\s*", c) is not None
        mod.instances.append({"type": typ, "name": mm.group(1), "conns": conns, "line": _line_of(b, m.start(), l0), **({"star": True} if star else {})})


def expand_star(mod: Module, by_name: dict[str, Module]) -> None:
    """Brief 465: ``.*`` connects every port of the child that is not connected by name to the parent's signal of the same name. A name the parent
    does not have stays unconnected, and so do the ports of a module whose source is not here (a vendor primitive)."""
    for inst in mod.instances:
        child = by_name.get(inst["type"])
        if inst.get("star") and child is not None:
            for p in child.ports:
                if p not in inst["conns"] and (p in mod.ports or re.search(rf"(?<![\w.$]){re.escape(p)}\b", mod.body)):
                    inst["conns"][p] = p


#: system functions that are constants or pure maths, so an initial block that uses them still only computes power-up values
_PURE_SYS = {"readmemh", "readmemb", "clog2", "bits", "signed", "unsigned", "size", "high", "low", "left", "right", "itor",
             "rtoi", "realtobits", "bitstoreal", "sin", "cos", "tan", "asin", "acos", "atan", "atan2", "sinh", "cosh", "tanh",
             "sqrt", "exp", "ln", "log10", "pow", "floor", "ceil"}


def initial_block_extras(block: str) -> list[str]:
    """What an initial block does beyond giving registers and memories power-up values (empty: nothing more).

    Allowed: assignments of constants or constant expressions, ``for`` loops that fill a memory, ``$readmem`` and pure
    maths functions. Flagged: delays, event or level waits, loops other than ``for``, ``if`` / ``case`` sequencing, ``fork``,
    and system tasks such as ``$display``, ``$finish`` or ``$random`` (comments and strings are already blanked)."""
    out: list[str] = []
    if re.search(r"#\s*[\w(]", block):
        out.append("a delay")
    if re.search(r"(?<![\w$])@", block) or re.search(r"\bwait\b", block):
        out.append("an event or level wait")
    for kw, label in (("forever", "forever"), ("repeat", "repeat"), ("while", "while"), ("do", "do-while"),
                      ("fork", "fork"), ("if", "if"), ("case", "case"), ("casez", "case"), ("casex", "case")):
        if re.search(rf"\b{kw}\b", block):
            lab = f"a {label} statement" if label not in ("if", "case") else f"conditional {label} sequencing"
            if lab not in out:
                out.append(lab)
    tasks = sorted({n for n in re.findall(r"\$(\w+)", block) if n not in _PURE_SYS})
    if tasks:
        out.append("system task " + ", ".join("$" + n for n in tasks))
    return out


_REG_DECL_INIT = re.compile(r"(?m)^[ \t]*(?:output[ \t]+)?(?:var[ \t]+)?(?:reg|logic|bit|byte|shortint|int|longint|integer)\b"
                            r"(?:[ \t]+(?:signed|unsigned))?(?:[ \t]*\[[^\]\n]*\])*[ \t]+(\w+)(?:[ \t]*\[[^\]\n]*\])*[ \t]*=(?!=)[^;]*;")


def register_initial_values(text: str) -> list[tuple[int, str]]:
    """Declarations of a register or memory with an initial value (``logic q = 1'b0;``) at module scope: position and
    name. Declarations inside functions, tasks and begin/end blocks are local variables, not power-up state."""
    body = re.sub(r"\b(function|task)\b.*?\bend\1\b", lambda m: re.sub(r"[^\n]", " ", m.group(0)), text, flags=re.S)
    out = []
    for m in _REG_DECL_INIT.finditer(body):
        before = body[:m.start()]
        if len(re.findall(r"\bbegin\b", before)) - len(re.findall(r"\bend\b", before)) > 0:
            continue
        out.append((m.start(1), m.group(1)))
    return out


_CONTROL = re.compile(r"(?i)(?:^|_)(?:state|fsm|valid|vld|busy|full|empty|pending|active|armed|running|done|flag)(?:$|_|\d)")


def _is_control(name: str) -> bool:
    """Control state by name: an FSM state register or a valid, busy, full, empty, pending, active, armed, running, done or flag bit."""
    return bool(_CONTROL.search(name))


def _always_segments(body: str) -> list[tuple[int, str]]:
    """The module body cut at each ``always``: (position, text up to the next always or the end)."""
    starts = [m.start() for m in re.finditer(r"\balways(?:_ff|_comb|_latch)?\b", body)]
    return [(p, body[p:(starts[i + 1] if i + 1 < len(starts) else len(body))]) for i, p in enumerate(starts)]


def _reset_branch(seg: str) -> str | None:
    """The text of the first ``if (rst)`` / ``if (!rst_n)`` branch of a clocked block (a begin..end or one statement)."""
    m = re.search(r"\bif\s*\(\s*[!~]?\s*\w*(?:rst|reset)\w*\s*(?:==\s*1'b[01]\s*)?\)\s*", seg, re.I)
    if not m:
        return None
    j = m.end()
    if seg.startswith("begin", j):
        depth = 0
        for t in re.finditer(r"\b(begin|end)\b", seg[j:]):
            depth += 1 if t.group(1) == "begin" else -1
            if depth == 0:
                return seg[j:j + t.end()]
        return seg[j:]
    k = seg.find(";", j)
    return seg[j:k + 1] if k >= 0 else seg[j:]


def _const(expr: str) -> tuple[str, int] | None:
    """A literal as (kind, value): ``'0``, ``'1``, ``4'b0101``, ``8'hFF``, ``0``, ``{N{1'b0}}`` (value 0); None for anything else."""
    e = expr.strip()
    m = re.fullmatch(r"\{[^{}]+\{\s*(.+?)\s*\}\s*\}", e)
    if m:
        inner = _const(m.group(1))
        return inner if inner and inner[1] == 0 else None
    if e == "'0":
        return ("num", 0)
    if e == "'1":
        return ("ones", 1)
    m = re.fullmatch(r"(\d*)'[sS]?([bBdDhHoO])([0-9a-fA-F_]+)", e)
    if m:
        base = {"b": 2, "d": 10, "h": 16, "o": 8}[m.group(2).lower()]
        try:
            v = int(m.group(3).replace("_", ""), base)
        except ValueError:
            return None
        if v > 0 and m.group(1) and v == (1 << int(m.group(1))) - 1:
            return ("ones", 1)
        return ("num", v)
    if re.fullmatch(r"\d+", e):
        return ("num", int(e))
    return None


# ---- the rules -------------------------------------------------------------------------------------------
def _leaf_name(ref: Any) -> str:
    """Brief 325: the instance name of a declared instance written as a path: ``u_mux``, ``g_mux[0].u_mux`` (a generate label joined with a dot, as Vivado names it)
    and ``u_clk/g_mux[0].u_mux`` all name the instance ``u_mux``. The rule reads one module at a time, so the leaf is what it can compare."""
    return re.split(r"[./]", str(ref).strip())[-1]


class Check:
    def __init__(self, design: Path, root: Path = ROOT, variant: str = "base", stage: str | None = None,
                 settings: dict[str, str] | None = None):
        self.design, self.root, self.variant = design.resolve(), root, variant
        self.findings: dict[str, list[Finding]] = {r: [] for r in RULES}
        self.warnings: dict[str, list[Finding]] = {r: [] for r in RULES}
        self.notes: dict[str, str] = {}
        self.not_run: dict[str, str] = {}
        self.not_judged: dict[str, str] = {}
        self.arch = arch_mod.load(self.design) if (self.design / "architecture.yaml").is_file() else {}
        # brief 386: a library block copied in by --reuse on is library code, which these rules do not judge when a build takes it from ip_lib
        self.library_copies: set[str] = set()
        if (self.design / "build" / "reuse" / "reuse.json").is_file():
            if str(ROOT) not in sys.path:
                sys.path.insert(0, str(ROOT))
            from flow.reuse import genuine_copies
            self.library_copies = genuine_copies(self.design)
        self.library_findings: list[dict] = []
        self.rtl_files = sorted(glob.glob(str(self.design / "rtl" / "*.sv")) + glob.glob(str(self.design / "rtl" / "*.v")))
        self.vhdl_error: str | None = None
        self.initial_values, self.initial_values_source = self.resolve_initial_values(settings or {})
        self.reset_model, self.reset_model_source = self.resolve_reset_model(settings or {})
        if vhdl.design_language(self.design) == "vhdl":   # brief 55: the rules read the GHDL netlist of the VHDL
            self.rtl_files = self._vhdl_netlist()
        self.waivers: dict[str, dict[int, tuple[str, str]]] = {}
        self.texts: dict[str, str] = {}
        self.modules: list[Module] = []
        for f in self.rtl_files:
            text = Path(f).read_text(errors="replace")
            self.texts[f] = text
            _, self.waivers[f] = strip_comments(text)
            self.modules += parse_modules(drop_translate_off(text) if False else text, f)
        self.lib: dict[str, Module] = {}
        for f in sorted(glob.glob(str(self.root / "shell" / "rtl" / "*.sv"))):
            for m in parse_modules(Path(f).read_text(errors="replace"), f):
                self.lib[m.name] = m
        self.supplied: set[str] = set()      # brief 239: modules of the design's supplied, read-only data/ files (for example jtag_bus)
        for f in sorted(glob.glob(str(self.design / "data" / "*.sv")) + glob.glob(str(self.design / "data" / "*.v"))):
            self.supplied |= {m.name for m in parse_modules(Path(f).read_text(errors="replace"), f)}
        self.by_name = {**self.lib, **{m.name: m for m in self.modules}}
        for m in self.modules:
            expand_star(m, self.by_name)
        # brief 337B3: build.yaml `soc:`: the supplied processor system (a black box with no source) synchronises its own reset (ext_resetn) and serial input
        try:
            self.soc = "soc" in (yaml.safe_load((self.design / "build.yaml").read_text()) or {})
        except (OSError, yaml.YAMLError, TypeError):
            self.soc = False

    def _gates_initial_values(self) -> Any:
        try:
            data = yaml.safe_load((self.root / "flow" / "gates.yaml").read_text()) or {}
            return (data.get("rtl") or {}).get("initial_values")
        except (OSError, yaml.YAMLError, AttributeError):
            return None

    def _portable_initial_values(self, settings: dict[str, str]) -> str | None:
        """brief 268: ``rtl.target: portable`` implies ``deny``; an explicit ``architecture.yaml`` / ``--set`` value above it is the recorded override."""
        try:
            from flow import portable_setting
        except ImportError:
            import portable_setting                 # type: ignore[no-redef]
        return "deny" if portable_setting.resolve(self.design, settings, self.root)["target"] == "portable" else None

    def resolve_initial_values(self, settings: dict[str, str]) -> tuple[str, str]:
        """The effective ``rtl.initial_values`` and where it came from: the run's ``--set`` > the design's
        ``architecture.yaml`` (``rtl: {initial_values: ...}``) > the flow default in ``flow/gates.yaml`` > ``allow``."""
        cands: list[tuple[str, Any]] = [("--set", settings.get(SETTING_INITIAL_VALUES)),
                                         ("architecture.yaml", (self.arch.get("rtl") or {}).get("initial_values")
                                          if isinstance(self.arch.get("rtl"), dict) else None),
                                         ("rtl.target: portable", self._portable_initial_values(settings)),
                                         ("flow/gates.yaml", self._gates_initial_values())]
        for src, v in cands:
            if v is not None:
                if str(v) not in INITIAL_VALUES_MODES:
                    raise ValueError(f"{SETTING_INITIAL_VALUES} is {v!r} (from {src}); it must be one of "
                                     f"{', '.join(INITIAL_VALUES_MODES)}")
                return str(v), src
        return DEFAULT_INITIAL_VALUES, "default"

    def resolve_reset_model(self, settings: dict[str, str]) -> tuple[str, str]:
        """The effective ``rtl.reset_model`` and where it came from: the run's ``--set`` > the design's ``architecture.yaml``
        (``rtl: {reset_model: ...}``) > ``spec.yaml`` (``reset: {model: ...}``) > the flow default in ``flow/gates.yaml`` > ``reset``."""
        rtl = self.arch.get("rtl") if isinstance(self.arch.get("rtl"), dict) else {}
        spec_reset = None
        try:
            sp = yaml.safe_load((self.design / "spec.yaml").read_text()) if (self.design / "spec.yaml").is_file() else None
            spec_reset = spec_read.reset(sp).model
        except (OSError, yaml.YAMLError):
            pass
        cands: list[tuple[str, Any]] = [("--set", settings.get(SETTING_RESET_MODEL)), ("architecture.yaml", rtl.get("reset_model")),
                                         ("spec.yaml", spec_reset), ("flow/gates.yaml", self._gates_rtl_value("reset_model"))]
        for src, v in cands:
            if v is not None:
                if str(v) not in RESET_MODELS:
                    raise ValueError(f"{SETTING_RESET_MODEL} is {v!r} (from {src}); it must be one of {', '.join(RESET_MODELS)}")
                return str(v), src
        return DEFAULT_RESET_MODEL, "default"

    def _gates_rtl_value(self, key: str) -> Any:
        try:
            return (arch_mod.gates_config().get("rtl") or {}).get(key)
        except (OSError, yaml.YAMLError, AttributeError):
            return None

    def _vhdl_netlist(self) -> list[str]:
        """Brief 55: the design's VHDL as one Verilog netlist (GHDL synthesis, hierarchy kept, generics at their
        defaults), which the static rules read like SystemVerilog. GHDL turns every VHDL signal initial value into an
        ``initial`` assignment; those are configuration INIT values (VHDL has no initial blocks), so they are removed
        before STD-INIT-01 looks. On a GHDL failure the RTL rules report it as not run."""
        vh = sorted(p for p in (self.design / "rtl").glob("*") if vhdl.is_vhdl(p))
        top = self.top()
        if not vh or not top:
            return []
        try:
            net = vhdl.to_verilog(vh, vhdl.top_entity(vh, top), {}, self.design / "build" / "vhdl_std")
        except RuntimeError as e:
            self.vhdl_error = str(e)[:300]
            return []
        text = re.sub(r"^\s*initial\s*\n\s*[^;]*;\n", "", net.read_text(), flags=re.M)
        # a VHDL signal with an initial value comes out as `reg x; always @* x = y; // (isignal)`: a plain alias, so it is
        # written as `wire x; assign x = y;`, which the clock and reset rules follow (a clock alias is not a derived clock)
        alias = re.findall(r"^\s*always @\*\s*\n\s*(\w+) = ([^;]+); // \(isignal\)", text, flags=re.M)
        text = re.sub(r"^(\s*)always @\*\s*\n\s*(\w+) = ([^;]+); // \(isignal\)", r"\1assign \2 = \3;", text, flags=re.M)
        for name, _ in alias:
            text = re.sub(rf"^(\s*)reg((?:\s*\[[^\]]*\])?\s+{re.escape(name)};)", r"\1wire\2", text, flags=re.M)
        out = net.with_name(f"{top}_standards.v")
        out.write_text(text)
        self.notes["vhdl"] = f"VHDL design: the rules read the GHDL netlist {out.name}; line numbers are the netlist's"
        return [str(out)]

    # -- helpers
    def rel(self, f: str) -> str:
        try:
            return str(Path(f).resolve().relative_to(self.design))
        except ValueError:
            return Path(f).name

    def add(self, rule: str, mod_or_file: Module | str, line: int, message: str, warn: bool = False) -> None:
        f = mod_or_file.file if isinstance(mod_or_file, Module) else mod_or_file
        if self.library_copies and str(Path(f).resolve()) in self.library_copies:      # brief 386: listed in the result, not judged
            self.library_findings.append({"id": rule, "file": self.rel(f), "line": line, "message": message})
            return
        w = self.waivers.get(f, {})
        for ln in (line, line - 1):
            if ln in w and w[ln][0] == rule and w[ln][1]:
                return
        (self.warnings if warn else self.findings)[rule].append(Finding(self.rel(f), line, message))

    def top(self) -> str | None:
        try:
            return yaml.safe_load((self.design / "build.yaml").read_text()).get("top")
        except (OSError, AttributeError, yaml.YAMLError):
            return None

    def resolve_alias(self, mod: Module, sig: str, depth: int = 0) -> str:
        """Follow ``assign a = b;`` where b is a plain identifier, and the output of a declared clock gate to its input clock."""
        sig = sig.split(".")[0]
        if sig in mod.assigns and depth < 8:
            rhs = mod.assigns[sig][0]
            if re.fullmatch(r"\s*[A-Za-z_]\w*\s*", rhs):
                return self.resolve_alias(mod, rhs.strip(), depth + 1)
        if depth < 8:
            for inst in mod.instances:
                if self.declared_gate(mod.name, inst) and (inst["conns"].get("O") or "").strip() == sig:
                    src = (inst["conns"].get("I") or "").strip()
                    if re.fullmatch(r"[A-Za-z_]\w*", src):
                        return self.resolve_alias(mod, src, depth + 1)
        return sig

    def declared_gate(self, module: str, inst: dict) -> dict | None:
        """Brief 266: the ``clock_gates`` entry of architecture.yaml for this BUFGCE or BUFHCE instance (same primitive, CE connected), or
        a ``// std-waive: STD-CLK-01 <reason>`` on or above the instance line (the reason names the requirement that allows the gate), else None."""
        if not re.fullmatch(r"BUFGCE|BUFHCE", inst["type"]) or not (inst["conns"].get("CE") or "").strip():
            return None
        mod = self.by_name.get(module)
        w = self.waivers.get(mod.file, {}) if mod else {}
        for ln in (inst["line"], inst["line"] - 1):
            if ln in w and w[ln][0] == "STD-CLK-01" and w[ln][1]:
                return {"instance": inst["name"], "primitive": inst["type"], "reason": w[ln][1], "enable": inst["conns"].get("CE"), "via": "waiver"}
        for g in self.arch.get("clock_gates") or []:
            if isinstance(g, dict) and _leaf_name(g.get("instance")) == inst["name"] and str(g.get("module") or module) == module \
                    and str(g.get("primitive")) == inst["type"] and g.get("reason") and g.get("enable"):
                return g
        return None

    def clock_ports(self, mod: Module, memo: dict[str, set[str]] | None = None) -> set[str]:
        """Input ports of ``mod`` its registers (or children) use as a clock."""
        memo = memo if memo is not None else {}
        if mod.name in memo:
            return memo[mod.name]
        memo[mod.name] = set()
        out = set()
        for a in mod.always:
            if a["edges"]:
                s = self.resolve_alias(mod, a["edges"][0][1])
                if mod.ports.get(s, {}).get("dir") == "input":
                    out.add(s)
        for inst in mod.instances:
            child = self.by_name.get(inst["type"])
            cps = self.clock_ports(child, memo) if child else {p for p in inst["conns"] if re.search(r"clk|clock", p, re.I)}
            for p in cps:
                expr = inst["conns"].get(p)
                if expr and re.fullmatch(r"[A-Za-z_]\w*", expr):
                    s = self.resolve_alias(mod, expr)
                    if mod.ports.get(s, {}).get("dir") == "input":
                        out.add(s)
        memo[mod.name] = out
        return out

    # -- rules
    def rule_arch(self) -> None:
        p = self.design / "architecture.yaml"
        if not p.is_file():
            self.add("STD-ARCH-00", str(p), 1, "architecture.yaml does not exist")
            return
        try:
            data = yaml.safe_load(p.read_text())
        except yaml.YAMLError as e:
            self.add("STD-ARCH-00", str(p), 1, f"not valid YAML: {' '.join(str(e).split())}")
            return
        for e in arch_mod.check_architecture(data):
            self.add("STD-ARCH-00", str(p), 1, e)

    def rule_clocks(self) -> None:
        declared = arch_mod.declared_clocks(self.arch)
        # brief 208: declared clock muxes, keyed by (module, instance); a declaration without 'module' matches the instance
        # name in any module
        decls = [m for m in self.arch.get("clock_muxes") or [] if isinstance(m, dict) and m.get("instance")]
        dom_clock = {str(d.get("name")): str(d.get("clock")) for d in self.arch.get("clock_domains") or [] if isinstance(d, dict)}

        def declaration(module: str, inst: str) -> dict | None:
            for m in decls:
                if _leaf_name(m["instance"]) == inst and str(m.get("module") or module) == module:      # brief 325: the spelling the flow writes (g_mux[0].u_mux) names the same instance
                    return m
            return None
        memo: dict[str, set[str]] = {}
        for mod in self.modules:
            for a in mod.always:
                if not a["edges"]:
                    continue
                sig = a["edges"][0][1]
                root = self.resolve_alias(mod, sig)
                if mod.ports.get(root, {}).get("dir") == "input":
                    continue
                drv = self._driver(mod, root)
                if drv == "clock-primitive":
                    continue
                self.add("STD-CLK-01", mod, a["line"],
                         f"module {mod.name}: clock {sig} is driven inside the module ({drv}): a derived or gated "
                         f"clock; use a clock enable on the declared clock"
                         + (" (or, when the specification allows a gated clock, for example for a power goal: declare the BUFGCE in "
                            "architecture.yaml clock_gates: {instance, primitive, enable, reason}, or put '// std-waive: STD-CLK-01 <the "
                            "requirement that allows it>' on the instance line)" if re.search(r"BUFGCE|BUFHCE", drv) else ""))
            for pm in _POSITIONAL_CLK.finditer(mod.body):
                self.add("STD-CLK-01", mod, _line_of(mod.body, pm.start(), mod.body_line0),
                         f"instance {pm.group(2)} ({pm.group(1)}): a clock-buffer primitive connected by position; connect "
                         f"it by port name (.I0(...), .S(...)) so the clock rules can read it")
            for inst in mod.instances:
                if MUX_PRIMS.match(inst["type"]):
                    # brief 208: a clock mux (two clock inputs connected) is allowed only when declared; a BUFGCTRL with one
                    # input tied off is a plain buffer
                    ins = [inst["conns"].get(p, "") for p in ("I0", "I1")]
                    if inst["type"] == "BUFGMUX_CTRL" or all(not _CONST.match(x or "") for x in ins):
                        dm = declaration(mod.name, inst["name"])
                        if dm is None:
                            self.add("STD-CLK-01", mod, inst["line"],
                                     f"instance {inst['name']} ({inst['type']}) in {mod.name}: a clock mux not declared in "
                                     f"architecture.yaml clock_muxes (declare it with its inputs, condition and reason, or use "
                                     f"a clock enable)")
                        elif str(dm.get("primitive")) != inst["type"]:
                            self.add("STD-CLK-01", mod, inst["line"],
                                     f"instance {inst['name']} is a {inst['type']}; architecture.yaml clock_muxes declares a "
                                     f"{dm.get('primitive')}")
                        else:
                            # where the inputs are clocks named in clock_domains, they must be the declared input domains
                            want = {dom_clock.get(str(d)) for d in dm.get("inputs") or []}
                            got = {self.resolve_alias(mod, x) for x in ins if x and re.fullmatch(r"[A-Za-z_]\w*", x)}
                            known = {g for g in got if g in dom_clock.values()}
                            if known and not known <= want:
                                self.add("STD-CLK-01", mod, inst["line"],
                                         f"instance {inst['name']}: inputs {', '.join(sorted(known))} are not the declared input "
                                         f"domains' clocks ({', '.join(sorted(w for w in want if w))})")
                    continue
                if GATING_PRIMS.match(inst["type"]) and self.declared_gate(mod.name, inst):
                    continue                    # brief 266: a gate the architecture declares (a requirement allows it): its output is its input's domain
                if GATING_PRIMS.match(inst["type"]):
                    why = (" (it switches on its CE pins: use BUFGMUX_CTRL, declared in architecture.yaml clock_muxes)"
                           if inst["type"].startswith("BUFGMUX") else "; use a clock enable instead"
                           + (" (or, when the specification allows a gated clock, for example for a power goal, declare it in architecture.yaml "
                              "clock_gates: {instance, primitive, enable, reason}, or put '// std-waive: STD-CLK-01 <the requirement that allows it>' on the instance line)" if re.fullmatch(r"BUFGCE|BUFHCE", inst["type"]) else ""))
                    self.add("STD-CLK-01", mod, inst["line"], f"module {mod.name}: {inst['type']} gates a clock{why}")
                    continue
                child = self.by_name.get(inst["type"])
                cps = self.clock_ports(child, memo) if child else set()
                for p in cps:
                    expr = inst["conns"].get(p, "")
                    if not re.fullmatch(r"[A-Za-z_]\w*", expr or ""):
                        self.add("STD-CLK-01", mod, inst["line"], f"instance {inst['name']} ({inst['type']}): clock port "
                                                                  f"{p} is connected to an expression ({expr or 'nothing'}): a derived clock")
                        continue
                    root = self.resolve_alias(mod, expr)
                    if mod.ports.get(root, {}).get("dir") == "input" or self._driver(mod, root) == "clock-primitive":
                        continue
                    self.add("STD-CLK-01", mod, inst["line"], f"instance {inst['name']} ({inst['type']}): clock port {p} is "
                                                              f"connected to {expr}, which is driven inside {mod.name} "
                                                              f"({self._driver(mod, root)}): a derived clock")
        top = self.top()
        tm = next((m for m in self.modules if m.name == top), None)
        if tm is not None:
            for p in sorted(self.clock_ports(tm, memo)):
                if declared and p not in declared:
                    self.add("STD-CLK-02", tm, tm.line, f"top clock input {p} is not a clock in architecture.yaml "
                                                         f"clock_domains (declared: {', '.join(sorted(declared)) or 'none'})")
                elif not declared:
                    self.add("STD-CLK-02", tm, tm.line, f"top clock input {p}: architecture.yaml declares no clock domain")

    # -- brief 329 (B): a reference-clock pin needs the GT reference-clock buffer
    def _gt_buffer_for(self, part: str) -> str:
        """The IBUFDS_GTE* primitive of the part's family (UG476 for 7 series, UG576 for UltraScale and UltraScale+, UG1285 for Versal); the generic name when unsure."""
        p = part.lower().split("-")[0]
        if p.startswith("xc7"):
            return "IBUFDS_GTE2"
        if p.startswith(("xczu", "xck26", "xcau", "xcvu", "xcku")):
            return "IBUFDS_GTE4" if p.startswith(("xczu", "xck26", "xcau")) or p.endswith("p") else "IBUFDS_GTE3"
        if p.startswith("xcv"):
            return "IBUFDS_GTE5"
        return "IBUFDS_GTE*"

    def _port_sinks(self, mod: Module, sig: str, depth: int = 0) -> list[tuple[Module, dict]]:
        """The leaf instances a port's net reaches: input-buffer primitives are leaves (a design's simulation stub of one is not followed), other modules of the design are entered by port name."""
        out: list[tuple[Module, dict]] = []
        for inst in mod.instances:
            for p, expr in inst["conns"].items():
                if not re.fullmatch(rf"\s*{re.escape(sig)}\s*(\[[^\]]*\])?\s*", expr or ""):
                    continue
                child = self.by_name.get(inst["type"])
                if child is not None and depth < 4 and p in child.ports and not re.match(r"^IBUF", inst["type"]):
                    out += self._port_sinks(child, p, depth + 1)
                else:
                    out.append((mod, inst))
        return out

    def rule_gt_refclk(self) -> None:
        """STD-CLK-05 (brief 329). 326's p6 r4 swapped IBUFDS_GTE4 for a plain IBUFDS to get past STD-CLK-01; the part cannot place that on the SFP reference pins. A
        standards finding must not be answerable with a change the board cannot take. Evidence that a port is on a reference-clock pin: its XDC PACKAGE_PIN is an MGTREFCLK
        pin of the part (flow/gt_parts) or the board's declared reference-clock pins; else the architecture clock domain on the port says ``gt_refclk: true`` (brief 330; ``false``
        switches the guess off for that port); else, with no XDC yet, a clock domain on the port at the board's reference-clock frequency (within 0.5 %) with a port or domain
        name containing gt, mgt or refclk. A part or board with no such pins is not checked."""
        cfg: dict[str, Any] = {}
        try:
            cfg = yaml.safe_load((self.design / "build.yaml").read_text()) or {}
        except (OSError, yaml.YAMLError):
            pass
        part = str(cfg.get("part") or "")
        top = self.top()
        tm = next((m for m in self.modules if m.name == top), None)
        if not part or tm is None:
            return
        try:
            from flow import gt_data, gt_gates
        except ImportError:                                  # run as a script
            import gt_data, gt_gates                         # type: ignore[no-redef]  # noqa: E401
        board = cfg.get("board")
        if not board:
            try:
                from flow import prepare as _prep
                board = _prep.board_for(cfg)
            except Exception:                                # noqa: BLE001 (no board is a "not checked", never a crash)
                board = None
        ref_pins: dict[str, str] = {}                        # package pin -> function name, from the part's pin table
        pd = gt_data.load_part(part)
        for pin, v in ((pd or {}).get("pins") or {}).items():
            if re.match(r"MGTREFCLK[01][PN]", str(v.get("func", ""))):
                ref_pins[pin] = v["func"]
        mhz: list[float] = []
        gts: dict[str, Any] = {}
        if board:
            try:
                gts = (yaml.safe_load((ROOT / "boards" / str(board) / "board.yaml").read_text()) or {}).get("gt") or {}
            except (OSError, yaml.YAMLError):
                gts = {}
        for g in gts.values():
            rc = (g or {}).get("refclk") or {}
            for k in ("p", "n"):
                if rc.get(k):
                    ref_pins.setdefault(str(rc[k]), f"{board} board reference clock")
            if rc.get("mhz"):
                mhz.append(float(rc["mhz"]))
        if not ref_pins:
            return
        xdc_text = ""
        for pat in cfg.get("constraints") or []:
            for f in sorted(glob.glob(str(self.root / pat))):
                xdc_text += Path(f).read_text(errors="replace") + "\n"
        if not xdc_text and (self.design / "design.xdc").is_file():
            xdc_text = (self.design / "design.xdc").read_text(errors="replace")
        pins, _ = gt_gates.xdc_facts(xdc_text)
        domains = [d for d in self.arch.get("clock_domains") or [] if isinstance(d, dict)]
        declared = {str(d.get("clock")): d["gt_refclk"] for d in domains if isinstance(d.get("gt_refclk"), bool)}     # brief 330
        dom_name = {str(d.get("clock")): d.get("name") for d in domains}
        need = self._gt_buffer_for(part)
        hits: dict[tuple[str, str], tuple[Module, dict, list[str]]] = {}          # (module, instance) -> the ports that reach it, one finding per instance
        for port, info in tm.ports.items():
            if info.get("dir") != "input":
                continue
            pin = pins.get(port)
            why = ""
            if pin in ref_pins:
                why = f"is placed on {pin} ({ref_pins[pin]}), a transceiver reference-clock pin"
            elif declared.get(port) is True:                 # brief 330: the Architect said so (before the name-and-frequency guess)
                why = (f"is declared a transceiver reference clock (architecture.yaml clock domain {dom_name[port]} declares gt_refclk: true"
                       f"{'' if pin is None else f'; the XDC places it on {pin}'})")
            elif declared.get(port) is False:                # declared not a reference clock: the heuristic is not applied
                continue
            elif pin is None and mhz:
                for d in domains:
                    if str(d.get("clock")) == port and re.search(r"gt|refclk", f"{port} {d.get('name')}", re.I) and d.get("freq_mhz") \
                            and any(abs(float(d["freq_mhz"]) - m) <= 0.005 * m for m in mhz):
                        why = (f"carries the {board} board's transceiver reference clock (architecture.yaml clock domain {d.get('name')}, {d['freq_mhz']} MHz; "
                               f"no XDC pin yet to say otherwise)")
                        break
            if not why:
                continue
            for mod, inst in self._port_sinks(tm, port):
                if PLAIN_INPUT_BUFFER.match(inst["type"]):
                    hits.setdefault((mod.name, inst["name"]), (mod, inst, []))[2].append(f"{port} {why}")
        for mod, inst, ports in hits.values():
            self.add("STD-CLK-05", mod, inst["line"],
                     f"top-level port {'; and port '.join(ports)}: it must enter the design through {need}, not {inst['type']} ({inst['name']}): a plain input buffer "
                     f"cannot take a reference-clock pin, so a change from {need} to {inst['type']} is not an answer to a clock-source finding "
                     f"(the {need} O and ODIV2 outputs are clock sources for STD-CLK-01)")

    def _driver(self, mod: Module, sig: str) -> str:
        if sig in mod.assigns:
            return f"assign {sig} = {mod.assigns[sig][0][:60]}"
        for inst in mod.instances:
            for port, expr in inst["conns"].items():
                if re.fullmatch(rf"\s*{re.escape(sig)}\s*(\[[^\]]*\])?\s*", expr or ""):
                    child = self.by_name.get(inst["type"])
                    is_out = (child.ports.get(port, {}).get("dir") == "output") if child else bool(
                        re.match(r"(CLKOUT|CLKFBOUT|O|Q|CLK_OUT)", port))
                    if is_out and CLOCK_PRIMS.match(inst["type"]):
                        return "clock-primitive"
                    if is_out:
                        return f"output {port} of {inst['type']} {inst['name']}"
        for a in mod.always:
            if re.search(rf"\b{re.escape(sig)}\b\s*<=", mod.body):
                return f"register {sig} assigned in always block"
        return "driver not found"

    def _spec_reset(self) -> dict[str, Any]:
        """The ``reset`` mapping of spec.yaml (empty when there is none)."""
        try:
            sp = yaml.safe_load((self.design / "spec.yaml").read_text()) if (self.design / "spec.yaml").is_file() else None
        except (OSError, yaml.YAMLError):
            return {}
        r = sp.get("reset") if isinstance(sp, dict) else None
        return r if isinstance(r, dict) else {}

    def _async_waived_registers(self) -> set[str]:
        """Registers whose asynchronous reset the user confirmed emphatically (brief 246, house rule 2026-11-27): spec.yaml ``reset.async_waivers``,
        each ``{registers: [...], confirmation: "<the user's words, verbatim>"}``. A waiver whose confirmation is not emphatic, or that names no
        register, is not honoured."""
        regs: set[str] = set()
        for w in self._spec_reset().get("async_waivers") or []:
            if isinstance(w, dict) and ASYNC_CONFIRM.search(str(w.get("confirmation", ""))):
                regs |= {str(r) for r in w.get("registers") or [] if str(r).strip()}
        return regs

    def guarded_lines(self, f: str) -> set[int]:
        """Line numbers inside ``ifndef SYNTHESIS`` (or the ``else`` branch of ``ifdef SYNTHESIS``): simulation-only code, the house convention for
        a design's own stand-ins of vendor primitives (rtl/xilinx_sim_stubs.sv; brief 246). Other conditionals nest without changing the state."""
        out: set[int] = set()
        stack: list[tuple[str, bool]] = []         # (kind: 'sim' for a SYNTHESIS conditional, 'other'; whether this branch is simulation-only)
        for i, line in enumerate(self.texts.get(f, "").splitlines(), 1):
            m = re.match(r"\s*`(ifndef|ifdef|elsif|else|endif)\b\s*(\w*)", line)
            if m:
                d, name = m.groups()
                if d in ("ifndef", "ifdef"):
                    stack.append(("sim", d == "ifndef") if name == "SYNTHESIS" else ("other", False))
                elif d in ("else", "elsif") and stack:
                    kind, g = stack[-1]
                    stack[-1] = (kind, (not g) if kind == "sim" else False)
                elif d == "endif" and stack:
                    stack.pop()
            if any(g for _k, g in stack):
                out.add(i)
        return out

    def is_stub_file(self, f: str) -> bool:
        return "sim_stubs" in Path(f).name

    def drop_off(self, f: str, text: str) -> str:
        """``drop_translate_off`` for the design's own file ``f``; brief 320: in an agent run the lines of a ``translate_off`` region in a file the agent wrote
        are scanned, not skipped (flow/waiver_trust.py)."""
        try:
            from flow import waiver_trust
        except ImportError:
            import waiver_trust
        return waiver_trust.drop_translate_off_for(f, text, drop_translate_off) if f in self.rtl_files else drop_translate_off(text)

    def rule_comb(self) -> None:
        """STD-COMB-01 (brief 246, from brief 235): ``always @(*)`` / ``always @*`` in the design's own RTL. Library, vendor and shell code is not in
        ``rtl_files`` and is not scanned; simulation stubs and ``ifndef SYNTHESIS`` regions are skipped."""
        for f in self.rtl_files:
            if self.is_stub_file(f):
                continue
            guarded = self.guarded_lines(f)
            text, _ = strip_comments(self.drop_off(f, self.texts[f]))
            for m in re.finditer(r"\balways\s*@\s*(?:\(\s*\*\s*\)|\*)(?!\w)", text):
                ln = text.count("\n", 0, m.start()) + 1
                if ln not in guarded:
                    self.add("STD-COMB-01", f, ln, "`always @(*)`: write a combinational block as always_comb (the implicit sensitivity list does not run at time 0, "
                                                  "which left a signal at X in simulation: brief 235)")

    def rule_stubs(self) -> None:
        """STD-STUB-01 (advisory, brief 246): a module named like a Xilinx primitive or XPM macro that is not inside ``ifndef SYNTHESIS``."""
        for mod in self.modules:
            if mod.file in self.rtl_files and PRIMITIVE_NAMES.match(mod.name) and mod.line not in self.guarded_lines(mod.file):
                self.add("STD-STUB-01", mod, mod.line, f"module {mod.name} is named like a Xilinx primitive and is not inside `ifndef SYNTHESIS`: in synthesis it "
                                                       "would shadow the real primitive. Put simulation stand-ins in rtl/xilinx_sim_stubs.sv between `ifndef SYNTHESIS` and `endif`",
                         warn=True)

    def rule_shell_params(self) -> None:
        """STD-SHELL-01 (brief 356): a bench shortens the shell's timeout to speed up the serial link, so a limit of the design taken from it changes with the bench."""
        try:
            from flow import shell_params       # here, not at the top: that module uses this one's scanner
        except ImportError:
            import shell_params                 # type: ignore[no-redef]
        for f in self.rtl_files:
            if self.is_stub_file(f):
                continue
            for u in shell_params.findings(self.texts[f], f):
                p = u.shell_parameter
                also = f" ({u.name} here)" if u.name != p else ""
                who = shell_params.asked_for(self.design, p) if p in shell_params.FAULT else ""
                msg = f"{p}{also} belongs to the test shell ({shell_params.SHELL_PARAMETERS[p]}) and is used by the design: `{u.text[:120]}`. "
                if p not in shell_params.FAULT:
                    msg += "Advice: give the design a parameter of its own if it needs this value."
                elif who:
                    msg += f"Not a failure: {who} names it for this."
                else:
                    msg += "Add a parameter of its own for the design's limit and set it to the figure in spec.yaml; if the specification states no limit, take it out."
                self.add("STD-SHELL-01", f, u.line, msg, warn=p not in shell_params.FAULT or bool(who))

    # -- brief 271: STD-CLK-04, outputs on a gated clock (advisory)
    _GATE_OUT_PRIMS = re.compile(r"^(BUFGCE\w*|BUFGMUX\w*|BUFGCTRL|BUFHCE|BUFMRCE)$")

    def _plain(self, mod: Module, sig: str) -> str:
        """Follow ``assign a = b;`` aliases (not through a clock gate: the point is to keep the gated name)."""
        for _ in range(8):
            rhs = mod.assigns.get(sig, ("", 0))[0]
            if re.fullmatch(r"\s*[A-Za-z_]\w*\s*", rhs):
                sig = rhs.strip()
            else:
                break
        return sig

    def _gated_nets(self, mod: Module, seen: tuple[str, ...] = ()) -> set[str]:
        """Names in ``mod`` that carry a gated clock: the O output of a clock-buffer gate, an output port of a design module that carries one
        (a gate cell), and a name assigned from logic that some register uses as its clock (a clock gated in logic)."""
        if mod.name in seen:
            return set()
        out: set[str] = set()
        for inst in mod.instances:
            o = (inst["conns"].get("O") or "").strip()
            if self._GATE_OUT_PRIMS.match(inst["type"]) and re.fullmatch(r"[A-Za-z_]\w*", o):
                out.add(o)
                continue
            child = self.by_name.get(inst["type"])
            if child is not None:
                for p in self._gated_nets(child, seen + (mod.name,)) & {k for k, v in child.ports.items() if v.get("dir") == "output"}:
                    e = (inst["conns"].get(p) or "").strip()
                    if re.fullmatch(r"[A-Za-z_]\w*", e):
                        out.add(e)
        used = {a["edges"][0][1] for a in mod.always if a["edges"]}
        for lhs, (rhs, _) in mod.assigns.items():
            if lhs in used and not re.fullmatch(r"\s*[A-Za-z_]\w*\s*", rhs) and re.search(r"[&|^~?]", rhs) and not mod.ports.get(lhs, {}).get("dir") == "input":
                out.add(lhs)
        changed = True
        while changed:
            changed = False
            for lhs in mod.assigns:
                if lhs not in out and self._plain(mod, lhs) in out:
                    out.add(lhs)
                    changed = True
        return out

    @staticmethod
    def _always_targets(mod: Module, a: dict) -> set[str]:
        """Names assigned with ``<=`` in one always block (the statement after the sensitivity list: a begin...end block or one statement)."""
        b = mod.body
        starts = [m.start() for m in re.finditer(r"\balways(_ff|_comb|_latch)?\b", b)]
        pos = next((x for x in starts if _line_of(b, x, mod.body_line0) == a["line"]), None)
        if pos is None:
            return set()
        m = re.compile(r"\balways(?:_ff|_comb|_latch)?\b\s*(?:@\s*(?:\*|\([^)]*\)))?\s*").match(b, pos)
        i = m.end() if m else pos
        if b[i:i + 5] == "begin" and not b[i + 5:i + 6].isalnum():
            depth, j = 0, i
            for t in re.finditer(r"\b(begin|end)\b", b[i:]):
                depth += 1 if t.group(1) == "begin" else -1
                if depth == 0:
                    j = i + t.end()
                    break
            else:
                j = len(b)
            text = b[i:j]
        else:
            k = b.find(";", i)
            text = b[i:(k + 1) if k >= 0 else len(b)]
        return {t.group(1) for t in re.finditer(r"(?:^|[;)]|\bbegin\b|\belse\b)\s*([A-Za-z_]\w*)\s*(?:\[[^\]]*\]\s*)*<=", text)}

    def _regs_on(self, mod: Module, clocks: set[str], seen: tuple[str, ...] = ()) -> set[str]:
        """Names in ``mod`` driven by a register clocked by one of ``clocks`` (names in ``mod``), through child modules and aliases."""
        if mod.name in seen:
            return set()
        clocks = set(clocks)
        out: set[str] = set()
        for a in mod.always:
            if a["edges"] and self._plain(mod, a["edges"][0][1]) in clocks:
                out |= self._always_targets(mod, a)
        for inst in mod.instances:
            child = self.by_name.get(inst["type"])
            if child is None:
                continue
            ins = set()
            for p, e in inst["conns"].items():
                e = (e or "").strip()
                if child.ports.get(p, {}).get("dir") == "input" and re.fullmatch(r"[A-Za-z_]\w*", e) and self._plain(mod, e) in clocks:
                    ins.add(p)
            if not ins:
                continue
            for p in self._regs_on(child, ins, seen + (mod.name,)) & {k for k, v in child.ports.items() if v.get("dir") == "output"}:
                e = (inst["conns"].get(p) or "").strip()
                if re.fullmatch(r"[A-Za-z_]\w*", e):
                    out.add(e)
        changed = True
        while changed:
            changed = False
            for lhs in mod.assigns:
                if lhs not in out and self._plain(mod, lhs) in out:
                    out.add(lhs)
                    changed = True
        return out

    def rule_gated_outputs(self) -> None:
        """STD-CLK-04 (advisory, brief 271): an output port of a module that holds a clock gate is driven by a register on the gated clock. In a real design the
        gate sits behind the free-running clock's global buffer, so the gated clock arrives about 2 ns later (measured, brief 271); a path from such a register into
        the parent's logic, on the free-running clock, loses that time. Re-register the port on the free-running clock (a clock enable is fine)."""
        for mod in self.modules:
            if mod.file not in self.rtl_files:
                continue
            gated = self._gated_nets(mod)
            if not gated:
                continue
            regs = self._regs_on(mod, gated)
            for port in sorted(p for p, v in mod.ports.items() if v.get("dir") == "output"):
                if port in regs or self._plain(mod, port) in regs:
                    root = self._plain(mod, port)
                    line = next((a["line"] for a in mod.always if a["edges"] and self._plain(mod, a["edges"][0][1]) in gated and root in self._always_targets(mod, a)), 0) or \
                        next((i["line"] for i in mod.instances if self.by_name.get(i["type"]) is not None
                              and any(re.fullmatch(rf"\s*{re.escape(root)}\s*", e or "") for e in i["conns"].values())), mod.line)
                    self.add("STD-CLK-04", mod, line,
                             f"module {mod.name}: output port {port} is driven by a register on a gated clock ({', '.join(sorted(gated))}); a gated clock lags the free-running clock "
                             f"behind its global buffer, so a path from {port} into the parent's clock domain loses that time. Drive {port} from a flip-flop on the free-running "
                             "clock, with no logic between the flip-flop and the port (a clock enable is allowed)", warn=True)

    def rule_reset(self) -> None:
        syn = set((self.arch.get("reset") or {}).get("synchronisers") or [])
        waived = self._async_waived_registers()
        for mod in self.modules:
            stub_lines = self.guarded_lines(mod.file) if mod.file in self.texts else set()
            for a in mod.always:
                if len(a["edges"]) > 1 and mod.name not in syn:
                    if a["line"] in stub_lines or self.is_stub_file(mod.file):      # brief 246: a simulation stub (ifndef SYNTHESIS) is not synthesised
                        continue
                    hit = sorted(r for r in waived if re.search(rf"\b{re.escape(r)}\b\s*<=", mod.body))
                    if hit:                  # the user's recorded, emphatic confirmation waives STD-RST-01 for these registers
                        self.notes["async_reset_waivers"] = (self.notes.get("async_reset_waivers", "") + f"{mod.name}: {', '.join(hit)}; ")
                        continue
                    extra = ", ".join(f"{e} {s}" for e, s in a["edges"][1:])
                    self.add("STD-RST-01", mod, a["line"], f"module {mod.name}: {extra} in the sensitivity list of a "
                                                           f"sequential block: an asynchronous reset")

    def rule_reset_boundary(self) -> None:
        """STD-RST-02 (brief 246, owner 2026-11-27): a board reset that arrives asynchronously is accepted and synchronised at the boundary.
        Applies when spec.yaml says ``reset.asynchronous_input: true``: the top module's reset port goes to a synchroniser instance
        (xpm_cdc_async_rst, a module in architecture.yaml reset.synchronisers, or one named like a reset synchroniser) and to nothing else."""
        sr = self._spec_reset()
        port = str(sr.get("port") or "").strip()
        if not sr.get("asynchronous_input") or not port or port.lower() in ("none", "n/a"):
            return
        top = self.by_name.get(self.top() or "")
        if top is None:
            return
        syn = set((self.arch.get("reset") or {}).get("synchronisers") or [])
        is_sync = lambda t: t in syn or t.lower().startswith("xpm_cdc_async_rst") or bool(re.search(r"(?i)(rst|reset)_?sync|arst|async_?rst", t))
        use = re.compile(rf"(?<![\w.]){re.escape(port)}(?!\w)")
        taken = False
        for inst in top.instances:
            if any(use.search(e or "") for e in inst["conns"].values()):
                # brief 337B3: the supplied processor's ext_resetn is synchronised inside it (docs/softcpu.md); the wiring check forbids logic in between
                soc_rst = self.soc and inst["type"] == SOC_MODULE and all(k == "ext_resetn" and e.strip() == port for k, e in inst["conns"].items() if use.search(e or ""))
                if is_sync(inst["type"]) or soc_rst:
                    taken = True
                else:
                    self.add("STD-RST-02", top, inst["line"], f"reset input {port} is asynchronous (spec.yaml) but goes straight to {inst['type']} {inst['name']}: "
                                                             "take it through a reset synchroniser (asynchronous assert, synchronous de-assert) at the boundary")
        for a in top.always:
            if any(use.search(sg) for _e, sg in a["edges"]):
                self.add("STD-RST-02", top, a["line"], f"reset input {port} is asynchronous (spec.yaml) but is used directly in a sensitivity list")
        for lhs, (rhs, ln) in top.assigns.items():
            if use.search(rhs):
                self.add("STD-RST-02", top, ln, f"reset input {port} is asynchronous (spec.yaml) but is used directly in the assign of {lhs}")
        if re.search(rf"\bif\s*\(\s*!?\s*{re.escape(port)}\s*\)", top.body):
            self.add("STD-RST-02", top, top.line, f"reset input {port} is asynchronous (spec.yaml) but a register of {top.name} tests it directly")
        if not taken and not self.findings["STD-RST-02"]:
            self.add("STD-RST-02", top, top.line, f"reset input {port} is asynchronous (spec.yaml) but no reset synchroniser takes it at the boundary")

    def rule_init(self) -> None:
        """STD-INIT-01 under ``rtl.initial_values`` (brief 205). Initial values are a power-up state, not a reset: the
        reset rules are unchanged and a design with a reset still gets its state from the reset."""
        mode = self.initial_values
        self.notes["initial_values"] = f"{SETTING_INITIAL_VALUES} = {mode} ({self.initial_values_source})"
        for f in self.rtl_files:
            text, _ = strip_comments(self.drop_off(f, self.texts[f]))
            for m in re.finditer(r"\binitial\b", text):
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
                    continue                                         # ROM initialisation
                line = _line_of(text, m.start())
                if mode == "allow":
                    extra = initial_block_extras(block)
                    if extra:
                        self.add("STD-INIT-01", f, line, "initial block in synthesisable RTL does more than set power-up "
                                                         f"values ({', '.join(extra)}); with rtl.initial_values: allow only "
                                                         "constant assignments to registers and memories pass")
                else:
                    self.add("STD-INIT-01", f, line, f"initial block in synthesisable RTL (rtl.initial_values: {mode}: only "
                                                     "$readmemh/$readmemb ROM initialisation passes)", warn=mode == "warn")
            if mode != "allow":
                for pos, name in register_initial_values(text):
                    self.add("STD-INIT-01", f, _line_of(text, pos), f"initial value on {name} (rtl.initial_values: {mode}; "
                                                                      "set start values with the reset)", warn=mode == "warn")

    def rule_init_reset(self) -> None:
        """STD-INIT-02 (brief 231, owner 2026-11-26): initial values and resets agree. A register with a reset and a DIFFERENT initial
        value has two start states, one at configuration and one at reset. Under ``rtl.reset_model: reset`` (default) control state
        (an FSM, a valid flag) with an initial value and no reset is flagged, since a running reset cannot restore it; under
        ``reprogram`` (every reset reconfigures the device) the initial value is the reset value, and a control register with neither
        is flagged. Registers are read from declarations (``logic q = 1'b0;``) and clocked blocks; a value that is not a literal
        (a parameter, a function call) is not compared. ``rtl.initial_values: deny`` already flags every initial value."""
        model = self.reset_model
        self.notes["reset_model"] = f"{SETTING_RESET_MODEL} = {model} ({self.reset_model_source})"
        if self.initial_values == "deny":
            return
        for mod in self.modules:
            if mod.file not in self.rtl_files:
                continue
            body = self.drop_off(mod.file, mod.body)
            inits = {}
            for m in _REG_DECL_INIT.finditer(body):
                if len(re.findall(r"\bbegin\b", body[:m.start()])) - len(re.findall(r"\bend\b", body[:m.start()])) > 0:
                    continue
                inits[m.group(1)] = (m.start(1), body[body.index("=", m.end(1)) + 1:m.end()].rstrip(";").strip())
            segs = _always_segments(body)
            clocked = [(pos, seg) for pos, seg in segs if re.match(r"always(_ff)?\b\s*@\s*\(", seg)]
            reset_val: dict[str, str] = {}
            driven: set[str] = set()
            for _pos, seg in clocked:
                branch = _reset_branch(seg)
                for m in re.finditer(r"(?<![\w.])([A-Za-z_]\w*)\s*(?:\[[^\]]*\]\s*)*<=\s*([^;]+);", seg):
                    driven.add(m.group(1))
                if branch:
                    for m in re.finditer(r"(?<![\w.])([A-Za-z_]\w*)\s*(?:\[[^\]]*\]\s*)*<=\s*([^;]+);", branch):
                        reset_val.setdefault(m.group(1), m.group(2).strip())
            for name, (pos, init) in inits.items():
                line = _line_of(body, pos, mod.body_line0)
                if name in reset_val:
                    a, b = _const(init), _const(reset_val[name])
                    if a is not None and b is not None and a != b:
                        self.add("STD-INIT-02", mod, line, f"{name} has the initial value {init} and the reset value {reset_val[name]}: "
                                                           "two start states. Make them agree, or drop the one that is not needed")
                elif name in driven and model == "reset" and _is_control(name):
                    self.add("STD-INIT-02", mod, line, f"control register {name} has an initial value and no reset: a reset while the design "
                                                       "runs cannot restore it. Reset it, or set rtl.reset_model to reprogram if every "
                                                       "reset of this design reconfigures the FPGA")
            if model == "reprogram":
                for m in re.finditer(r"(?m)^[ \t]*(?:reg|logic)\b(?:[ \t]+(?:signed|unsigned))?(?:[ \t]*\[[^\]\n]*\])*[ \t]+([^;=\n]+?)[ \t]*;", body):
                    for nm in [re.sub(r"\[.*", "", x).strip() for x in m.group(1).split(",")]:
                        if nm and nm in driven and nm not in inits and nm not in reset_val and _is_control(nm):
                            self.add("STD-INIT-02", mod, _line_of(body, m.start(1), mod.body_line0),
                                     f"control register {nm} has neither an initial value nor a reset (rtl.reset_model: reprogram: the "
                                     "initial values are the reset values)")

    def rule_cdc(self) -> None:
        a = self.arch
        doms = [d for d in a.get("clock_domains") or [] if isinstance(d, dict)]
        xs = [x for x in a.get("crossings") or [] if isinstance(x, dict)]
        af = str(self.design / "architecture.yaml")
        names = {m.name for m in self.modules} | set(self.lib)
        types = {i["type"] for m in self.modules for i in m.instances}
        if len(doms) > 1 and not xs:
            self.add("STD-CDC-01", af, 1, f"{len(doms)} clock domains are declared and no crossing is listed")
        prim_modules = set()
        for i, x in enumerate(xs):
            prim = str(x.get("primitive", ""))
            where = x.get("inline_in")
            prim_modules.add(prim)
            if where:
                prim_modules.add(str(where))
            inside_soc = self.soc and str(where) == SOC_MODULE and str(x.get("from")) == "async"     # brief 337B3: only an asynchronous pin; the system has one clock
            if where and str(where) not in self.by_name and str(where) not in self.supplied and not inside_soc:   # the design's own modules, the shell's and the supplied data/ files
                self.add("STD-CDC-01", af, 1, f"crossings[{i}]: inline_in {where} is not a module of this design or the shell")
            elif not where and prim not in types and prim.lower() not in {t.lower() for t in types}:
                self.add("STD-CDC-01", af, 1, f"crossings[{i}]: primitive {prim} is listed but not instantiated in the RTL")
        for mod in self.modules:
            clocks = {self.resolve_alias(mod, e[0][1]) for a_ in mod.always for e in [a_["edges"]] if e}
            if len(clocks) > 1 and mod.name not in prim_modules:
                self.add("STD-CDC-01", mod, mod.line, f"module {mod.name} uses clocks {', '.join(sorted(clocks))}: a "
                                                      f"crossing that is not through a listed CDC primitive")

    def rule_config_apply(self) -> None:
        """Brief 252: flow/config_apply.py. Advisory: every finding is a warning."""
        af = str(self.design / "architecture.yaml")
        for f in config_apply.evaluate(self.arch, self.texts):
            self.add("STD-CDC-03", af, 1, f"crossings[{f['crossing']}] ({f['signal']}): {f['text']}", warn=True)

    def rule_pulse_spacing(self) -> None:
        """Brief 252: flow/pulse_spacing.py on architecture.yaml (and the spec's ``pulse_spacing`` answer). fail: unknown or too short; warn: not stated, tight, no clock."""
        af = str(self.design / "architecture.yaml")
        spec: dict[str, Any] = {}
        try:
            sp = self.design / "spec.yaml"
            loaded = yaml.safe_load(sp.read_text()) if sp.is_file() else {}
            spec = loaded if isinstance(loaded, dict) else {}
        except (OSError, yaml.YAMLError):
            spec = {}
        for f in pulse_spacing.evaluate(self.arch, spec):
            self.add("STD-CDC-04", af, 1, f"crossings[{f['crossing']}] ({f['signal']}): {f['text']}", warn=f["level"] == "warn")

    def rule_axi(self) -> None:
        a = self.arch
        top = self.top()
        declared_prefix = set()
        lite = ["awaddr", "awvalid", "awready", "wdata", "wstrb", "wvalid", "wready", "bresp", "bvalid", "bready",
                "araddr", "arvalid", "arready", "rdata", "rresp", "rvalid", "rready"]
        stream = ["tdata", "tvalid", "tready"]
        out_s = {"awready", "wready", "bresp", "bvalid", "arready", "rdata", "rresp", "rvalid"}   # slave drives these
        for i, f in enumerate(a.get("interfaces") or []):
            if not isinstance(f, dict) or not str(f.get("protocol", "")).startswith("axi4"):
                continue
            pre = str(f.get("prefix", ""))
            declared_prefix.add(pre)
            modname = f.get("module") or top
            mod = next((m for m in self.modules if m.name == modname), None)
            if mod is None:
                self.add("STD-AXI-01", str(self.design / "architecture.yaml"), 1,
                         f"interface {f.get('name')}: module {modname} not found in the design RTL")
                continue
            ports = {k.lower(): v for k, v in mod.ports.items()}
            slave = pre.lower().startswith("s_")
            master = pre.lower().startswith("m_")
            need = lite if f["protocol"] == "axi4-lite" else stream
            for sig in need:
                nm = f"{pre}_{sig}".lower()
                if nm not in ports:
                    self.add("STD-AXI-01", mod, mod.line, f"interface {f.get('name')} ({f['protocol']}): port "
                                                          f"{pre}_{sig} is missing from {mod.name}")
                    continue
                d = ports[nm]["dir"]
                if f["protocol"] == "axi4-lite" and (slave or master):
                    want = ("output" if sig in out_s else "input") if slave else ("input" if sig in out_s else "output")
                else:
                    want = ("output" if sig == "tready" else "input") if slave else (
                        ("input" if sig == "tready" else "output") if master else d)
                if d != want:
                    self.add("STD-AXI-01", mod, mod.line, f"interface {f.get('name')}: port {pre}_{sig} is {d}, "
                                                          f"expected {want} for a {'slave' if slave else 'master'}")
        pat = re.compile(r"^(?P<p>[sm]_axis?\w*?)_(aw|w|b|ar|r)(addr|valid|ready|data|strb|resp|prot|last)$|"
                         r"^(?P<q>\w*?)_(tdata|tvalid|tready|tlast|tkeep)$", re.I)
        for mod in self.modules:
            for name in mod.ports:
                m = pat.match(name)
                if not m:
                    continue
                pre = m.group("p") or m.group("q")
                if pre not in declared_prefix:
                    self.add("STD-AXI-02", mod, mod.line, f"port {name} of {mod.name} looks like an AXI port but "
                                                          f"prefix {pre} is not a declared interface")

    def rule_waivers(self) -> None:
        for f, ws in self.waivers.items():
            for ln, (rule, reason) in sorted(ws.items()):
                if not reason:
                    self.add("STD-WAIVE-01", f, ln, f"waiver of {rule} has no reason")

    # -- tools (latches, loops)
    def _env(self) -> dict[str, str]:
        """The tools.yaml-aware environment the core's runner uses; plain os.environ if the core cannot be imported
        (the lint job installs no Python packages)."""
        try:
            sys.path.insert(0, str(ROOT))
            from agent.core import runner as rn
            return rn.scrubbed_env()
        except Exception:                                     # noqa: BLE001
            return dict(os.environ)
        finally:
            if sys.path and sys.path[0] == str(ROOT):
                sys.path.pop(0)

    def _tool(self, name: str) -> str | None:
        return shutil.which(name, path=self._env().get("PATH", os.defpath))

    def _sources(self) -> list[str]:
        cfg = yaml.safe_load((self.design / "build.yaml").read_text()) if (self.design / "build.yaml").is_file() else {}
        noshell = srcorder.no_shell(self.design)         # 07a2-prep: a UART-subject design has no test shell
        srcs = sorted({p for pat in (cfg or {}).get("sources", []) for p in glob.glob(str(self.root / pat))}) or \
            ([] if noshell else sorted(glob.glob(str(self.root / "shell" / "rtl" / "*.sv")))) + self.rtl_files
        if any(vhdl.is_vhdl(s) for s in srcs):            # brief 55: the VHDL is read as its netlist (self.rtl_files)
            srcs = [s for s in srcs if not vhdl.is_vhdl(s)] + self.rtl_files
        if noshell:
            srcs = [str(p) for p in srcorder.drop_shell(srcs)]
        srcs = [str(p) for p in srcorder.order_sv(srcs)]     # 07a2-prep: packages and interfaces first, not name order
        return srcs + sorted(glob.glob(str(self.design / "lint" / "*.sv")))

    def rule_latch_loop(self) -> None:
        top = self.top()
        srcs = self._sources()
        if not top or not srcs:
            for r in ("STD-LATCH-01", "STD-LOOP-01"):
                self.not_run[r] = "no build.yaml top or sources to check"
            return
        # brief 337B3: in a --soc on run Verilator runs only in the sandbox. Brief 376: since brief 374 this whole check runs there, and then Verilator is
        # run directly (a second sandbox cannot be started from inside one, and ``agent``, which would start it, is not mounted)
        inside = os.environ.get("FDA_IN_SANDBOX") == "1" and Path("/.dockerenv").is_file()
        guarded = (self.design / ".soc_run").is_file() and not inside
        vl = "verilator" if guarded else self._tool("verilator")
        p = None
        if guarded:
            if str(ROOT) not in sys.path:
                sys.path.insert(0, str(ROOT))
            from flow.softcpu import agent as soc_agent
            try:
                p = soc_agent.host_tool(self.design, self.root, "standards", [vl, "--cc", "--Wall", "-Wno-fatal", "--Mdir", "/tmp/obj", "--top-module", top, *srcs], 600)
            except soc_agent.Refused as e:
                vl, why = None, str(e)
        elif vl:
            with tempfile.TemporaryDirectory() as td:
                import sys as _sys                       # run as a script, the repository is not on the path
                if (_repo := __file__.rsplit("/flow/", 1)[0]) not in _sys.path:
                    _sys.path.append(_repo)
                from flow import seal           # brief 395: reads the design's HDL, so it runs sealed
                p = seal.run([vl, "--cc", "--Wall", "-Wno-fatal", "--Mdir", td, "--top-module", top, *srcs], write=[td], read=[self.design],
                                   capture_output=True, text=True, env=self._env(), cwd=self.root, errors="replace")
        if p is not None:
            for m in re.finditer(r"%Warning-(LATCH|UNOPTFLAT|COMBDLY):\s*([^\n]*?):(\d+):(?:\d+:)?\s*([^\n]*)", p.stderr):
                kind, f, ln, msg = m.groups()
                if not str(Path(f if Path(f).is_absolute() else self.root / f).resolve()).startswith(str(self.design / "rtl")):
                    continue
                rule = {"LATCH": "STD-LATCH-01", "UNOPTFLAT": "STD-LOOP-01", "COMBDLY": None}[kind]
                if rule:
                    self.add(rule, str((self.root / f).resolve() if not Path(f).is_absolute() else f), int(ln),
                             f"Verilator {kind}: {msg.strip()[:200]}")
            if p.returncode not in (0, 1) and "%Error" in p.stderr:
                err = next((l for l in p.stderr.splitlines() if l.startswith("%Error")), "")
                for r in ("STD-LATCH-01", "STD-LOOP-01"):
                    self.not_run[r] = f"Verilator could not read the design: {err[:200]}"
        else:
            for r in ("STD-LATCH-01", "STD-LOOP-01"):
                self.not_run[r] = why if guarded else "Verilator not found (tools.yaml path)"
        ys = self._tool("yosys")
        if ys and not any(r in self.not_run for r in ("STD-LATCH-01",)):
            self._yosys(ys, top, srcs)

    def _yosys(self, ys: str, top: str, srcs: list[str]) -> None:
        with tempfile.TemporaryDirectory() as td:
            js = Path(td) / "d.json"
            cmd = f"read_verilog -sv {' '.join(srcs)}; hierarchy -top {top}; proc; check; write_json {js}"
            import sys as _sys                       # run as a script, the repository is not on the path
            if (_repo := __file__.rsplit("/flow/", 1)[0]) not in _sys.path:
                _sys.path.append(_repo)
            from flow import seal
            p = seal.run([ys, "-q", "-p", cmd], write=[td], read=[self.design], capture_output=True, text=True, env=self._env(), cwd=self.root,
                               errors="replace")
            self.notes["yosys"] = "ran" if p.returncode == 0 else f"could not read the design ({p.stderr.strip()[-120:]})"
            if p.returncode != 0 or not js.is_file():
                return                                       # Verilator already covered the rule; Yosys is a second reader
            data = json.loads(js.read_text())
            for mname, m in data.get("modules", {}).items():
                for cname, c in m.get("cells", {}).items():
                    if c.get("type") in ("$dlatch", "$adlatch", "$dlatchsr"):
                        self.findings["STD-LATCH-01"].append(Finding(f"yosys:{mname}", 0, f"Yosys proc inferred a latch ({cname})"))
            if re.search(r"found logic loop|Warning: found", p.stdout + p.stderr):
                for l in (p.stdout + p.stderr).splitlines():
                    if "logic loop" in l:
                        self.findings["STD-LOOP-01"].append(Finding("yosys", 0, "Yosys check: " + l.strip()[:200]))
                        break

    # -- post-synthesis rules from the Vivado reports
    def post_synth(self) -> None:
        bdir = self.design / "build" / self.variant
        gj = bdir / "gates.json"
        try:
            g = json.loads(gj.read_text()) if gj.is_file() else None
        except ValueError:
            g = None
        ps = ((g or {}).get("stages") or {}).get("post_synth") or {}
        if not ps.get("ran"):
            for r in ("STD-CLK-03", "STD-CDC-02", "STD-METH-01"):
                self.not_run[r] = f"no post-synthesis reports in build/{self.variant}"
            return
        if g.get("vendor") == "quartus":          # brief 352: these rules read Vivado reports; said by name, never counted as a pass
            for r in ("STD-CLK-03", "STD-CDC-02", "STD-METH-01"):
                self.not_judged[r] = "reads a Vivado report; this board is built by Quartus, which has no counterpart with this meaning"
            return
        gg = ps.get("gates") or {}
        if "post_synth_cdc_no_critical" not in gg:
            self.not_run["STD-CDC-02"] = "cdc_synth.rpt was not written (a build before brief 05d)"
        elif not gg["post_synth_cdc_no_critical"]:
            self.add("STD-CDC-02", str(bdir / "cdc_synth.rpt"), 1, "report_cdc has Critical rows: "
                     + ", ".join(f"{r.get('id', r.get('rule'))} x{r['count']}" for r in ((ps.get("cdc") or {}).get("rules") or [])
                                 if r.get("severity") == "Critical"))
        if gg.get("post_synth_methodology_no_critical") is False:
            self.add("STD-METH-01", str(bdir / "methodology_synth.rpt"), 1, "report_methodology has Critical Warnings: "
                     + ", ".join(f"{r.get('id', r.get('rule'))} x{r['count']}" for r in ((ps.get("methodology") or {}).get("rules") or [])
                                 if r.get("severity") == "Critical Warning"))
        cn = bdir / "clock_networks_synth.rpt"
        cn_mark = bdir / "clock_networks_synth.not_run.txt"
        if cn_mark.is_file():                  # brief 219 fix 2: the report crashed Vivado; a partial file is never read
            self.not_run["STD-CLK-03"] = cn_mark.read_text(errors="replace").strip()[:200]
        elif not cn.is_file():
            self.not_run["STD-CLK-03"] = "clock_networks_synth.rpt is absent"
        else:
            declared = arch_mod.declared_clocks(self.arch)
            text = cn.read_text(errors="replace")
            for m in re.finditer(r"^Clock\s+(\S+)[^\n]*\n(Port|Net|Pin)\s+(\S+)", text, re.M):
                src = m.group(3)
                if declared and src not in declared and m.group(1) not in declared:
                    self.add("STD-CLK-03", str(cn), _line_of(text, m.start()),
                             f"clock {m.group(1)} from {m.group(2).lower()} {src} is not a declared clock domain")

    def run(self, stages: tuple[str, ...] = ("rtl", "post_synth")) -> dict[str, Any]:
        if self.vhdl_error:
            for r, (st, _, _) in RULES.items():
                if st == "rtl" and r != "STD-ARCH-00":
                    self.not_run[r] = f"GHDL could not synthesise the VHDL for the checker: {self.vhdl_error}"
        self.rule_arch()
        if "rtl" in stages:
            self.rule_clocks()
            self.rule_gt_refclk()
            self.rule_reset()
            self.rule_reset_boundary()
            self.rule_comb()
            self.rule_stubs()
            self.rule_shell_params()
            self.rule_gated_outputs()
            self.rule_init()
            self.rule_init_reset()
            self.rule_cdc()
            self.rule_config_apply()
            self.rule_pulse_spacing()
            self.rule_axi()
            self.rule_waivers()
            self.rule_latch_loop()
        if "post_synth" in stages:
            self.post_synth()
        rules = []
        for rid, (stage, title, how) in RULES.items():
            if stage == "review":
                status = "review_only"
            elif stage not in stages:
                status = "not_run" if False else "skipped"
            elif rid in self.not_judged:
                status = "not_judged"
            elif rid in self.not_run and not self.findings[rid]:
                status = "not_run"
            else:
                status = "fail" if self.findings[rid] else ("warn" if self.warnings[rid] else "pass")
            rules.append({"id": rid, "stage": stage, "title": title, "how": how, "status": status,
                          "findings": [f.as_dict() for f in self.findings[rid]],
                          **({"warnings": [f.as_dict() for f in self.warnings[rid]]} if self.warnings[rid] else {}),
                          **({"why_not_run": self.not_run[rid]} if status == "not_run" else {}),
                          **({"why_not_run": self.not_judged[rid]} if status == "not_judged" else {})})
        checked = [r for r in rules if r["status"] in ("pass", "warn", "fail", "not_run")]
        by_stage = {s: all(r["status"] in ("pass", "warn") for r in checked if r["stage"] == s) for s in ("rtl", "post_synth")
                    if s in stages}
        return {"version": VERSION, "design": self.design.name, "variant": self.variant, "rules": rules,
                "settings": {SETTING_INITIAL_VALUES: self.initial_values, SETTING_RESET_MODEL: self.reset_model,
                     "source": {SETTING_INITIAL_VALUES: self.initial_values_source, SETTING_RESET_MODEL: self.reset_model_source}},
                "stages": by_stage, "notes": self.notes,
                "pass": all(r["status"] in ("pass", "warn") for r in checked)}


def evaluate(design: Path, root: Path = ROOT, variant: str = "base",
             stages: tuple[str, ...] = ("rtl", "post_synth"), settings: dict[str, str] | None = None) -> dict[str, Any]:
    check = Check(design, root, variant, settings=settings)
    res = check.run(stages)
    if check.library_findings:                       # brief 386: only a --reuse on design has copies
        res["library_copies_not_judged"] = check.library_findings
    return res


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("design", type=Path)
    ap.add_argument("--variant", default="base")
    ap.add_argument("--stage", choices=["rtl", "post_synth", "all"], default="all")
    ap.add_argument("--json", type=Path)
    ap.add_argument("--root", type=Path, default=ROOT)
    ap.add_argument("--set", action="append", default=[], metavar="NAME=VALUE",
                    help=f"a setting for this run (repeatable): {SETTING_INITIAL_VALUES}={'|'.join(INITIAL_VALUES_MODES)} or "
                         f"{SETTING_RESET_MODEL}={'|'.join(RESET_MODELS)}")
    a = ap.parse_args(argv)
    stages = ("rtl", "post_synth") if a.stage == "all" else (a.stage,)
    settings: dict[str, str] = {}
    for kv in a.set:
        name, eq, val = kv.partition("=")
        allowed = {SETTING_INITIAL_VALUES: INITIAL_VALUES_MODES, SETTING_RESET_MODEL: RESET_MODELS}
        if not eq or name not in allowed or val not in allowed[name]:
            ap.error(f"--set {kv!r}: expected {SETTING_INITIAL_VALUES}=<{'|'.join(INITIAL_VALUES_MODES)}> or "
                     f"{SETTING_RESET_MODEL}=<{'|'.join(RESET_MODELS)}>")
        settings[name] = val
    try:
        res = evaluate(a.design, a.root, a.variant, stages, settings)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:      # a failed gate, not a traceback
        res = {"version": VERSION, "design": a.design.name, "pass": False, "stages": {}, "rules": [{
            "id": "STD-ARCH-00", "stage": "rtl", "title": RULES["STD-ARCH-00"][1], "how": "", "status": "fail",
            "findings": [{"file": "", "line": 0, "message": f"the checker could not read the design: {type(e).__name__}: {e}"}]}]}
    for r in res["rules"]:
        tag = {"pass": "ok  ", "warn": "warn", "fail": "FAIL", "not_run": "NOT RUN", "not_judged": "not judged", "review_only": "review", "skipped": "-"}[r["status"]]
        print(f"{tag:7} {r['id']}: {r['title']}")
        for f in r["findings"]:
            print(f"          {f['file']}:{f['line']}: {f['message']}")
        for f in r.get("warnings", []):
            print(f"          warning {f['file']}:{f['line']}: {f['message']}")
        if r["status"] == "not_run":
            print(f"          not checked: {r.get('why_not_run')}")
    for f in res.get("library_copies_not_judged", []):
        print(f"not judged (copied library block) {f['id']}: {f['file']}:{f['line']}: {f['message']}")
    print(f"standards {VERSION}: {'PASS' if res['pass'] else 'FAIL'}")
    if a.json:
        a.json.parent.mkdir(parents=True, exist_ok=True)
        a.json.write_text(json.dumps(res, indent=1) + "\n")
    return 0 if res["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
