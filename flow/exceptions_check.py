#!/usr/bin/env python3
"""The timing-exception check of the flow gates (brief 20): is every exception in the XDC applied, used, and not one
that Vivado's methodology checks call wrong?

    python3 flow/exceptions_check.py <build dir> [--stage synth|route]

Reads, for one stage (``synth`` after synthesis, ``route`` after routing), the reports ``flow/build.tcl`` writes:

    exceptions_<stage>.rpt           report_exceptions            every exception, by position
    exceptions_ignored_<stage>.rpt   report_exceptions -ignored   exceptions Vivado drops (overridden, no path)
    exceptions_coverage_<stage>.rpt  report_exceptions -coverage  the endpoints each exception covers
    methodology_<stage>.rpt          report_methodology           (methodology_synth.rpt / methodology.rpt)

``mcp_paths_<stage>.txt`` (flow/mcp_paths.tcl: each multicycle exception's registers and their clock enables), and the build
log (``vivado.log``) for constraint messages raised while reading the XDC. It fails on:

    EXC-IGNORED     an exception in report_exceptions -ignored (overridden by a higher-priority one, or no path)
    EXC-NO-PATH     an exception that covers no endpoint (report_exceptions -coverage: Endpoints 0)
    (exceptions of AMD's debug cores are not failures: EXC-IGNORED-DEBUG-IP below, brief 45)
    EXC-XDC-MSG     a CRITICAL WARNING or ERROR from the LAST read of an XDC exception line (an empty object list drops the
                    exception: brief 20 E6, Vivado 12-4739). Vivado reads an XDC file more than once; an earlier read that found nothing
                    is information only when the last one is clean (EXC-XDC-EARLY-READ, brief 531: see ``split_by_last_read``)
    XDC-LINE-MSG    the same for a line that is no timing exception (a delay, a clock, a property): no exception was dropped, the line
                    itself did nothing, or came too late for synthesis (brief 531)
    TIMING-29/46/47 the methodology rules for an inconsistent multicycle pair, a multicycle with tied CE pins, and a
                    false path / clock group / datapath-only max delay between synchronous clocks (Warnings in
                    Vivado 2026.1; gate failures here)
    TIMING-24       a datapath-only max delay overridden (by a clock group: brief 20 E7; also EXC-IGNORED)
    EXC-MCP-ENABLE  a multicycle exception whose registers do not share a clock enable (mcp_paths_<stage>.txt from
                    flow/mcp_paths.tcl): on one clock, every register it names must have a CE that is not tied and one
                    register must be in the fan-in of all those CEs; between clocks, the registers on the faster clock
                    must have such a CE (UG903's slow-to-fast case), and -start/-end must count the faster
                    clock's edges (brief 20 E8b: -start on a 100 -> 200 MHz path gave 15 ns, not 10). Vivado 2026.1 raised no TIMING-46 for a
                    multicycle on tied-CE registers (brief 20 E3, after synthesis and after routing)
    XDCH-1          a -setup multicycle with no -hold multicycle (a Warning; brief 20 E2 measured it, and the hold check
                    then fails by about N-1 periods)

EXC-XDC-RTL-DIFFINBUF (information only, brief 98): Vivado 12-1411 from ``synth_design -rtl`` on a differential input of an UltraScale+ part
(the RTL view's DIFFINBUF cell cannot take the port's LOC); the real synthesis prints nothing, so only a message that does not recur
after it is counted here.

EXC-XDC-DEBUG-HUB (information only, ILA builds only, brief 48): CRITICAL WARNINGs printed by the debug hub IP's own xsdbm_*.xdc script.

EXC-IGNORED-DEBUG-IP (information only, listed under ``info``, never a failure): an ignored exception (its coverage-0 entry follows it) that is
not one of ours and names only debug-core cells. The ILA core's own scoped constraints (brief 45, measured on
t1_dimmer_counter: 15 "Non-existent path" rows after routing) take positions after every XDC file of ours, and every
cell pattern in them is inside ``*ila_core_inst/...``. Both must hold: the Position is beyond the last timing command
of our XDC files, and every ``NAME =~`` pattern of the From/Through/To text names a debug core (``DEBUG_CORE_TOKENS``).
A row at one of our positions fails as before whatever its text; a row beyond them that names anything else fails.

EXC-IGNORED-FLOW-SLOW-PORT (information only, brief 379): the flow's own slow-port false path (known_post.xdc) reported "Non-existent path": every port it
names is constant or unconnected, and no edit of the design's XDC removes the flow's line. The entry names the ports (flow/gates.py also records it as a
warning). The same line in the design's XDC, and any other ignored row of known_post.xdc, still fails.

EXC-IGNORED-FLOW-PAIR-NO-PATH (information only, brief 504): the flow bounds a pair of asynchronous clocks both ways (known_post.xdc), because the architecture's text cannot
say which way has paths (a FIFO declared one way has them both ways). In a design that crosses one way the other line covers nothing, and no edit of the design removes it.
The entry says whether architecture.yaml declares a crossing that way; flow/gates.py also records a declared one, or an unknown one, as a warning. The design's own line fails.

EXC-IGNORED-XPM-SCOPED (information only, brief 140): when Vivado applies AMD's own scoped XPM constraint files (measured in dbg_xvc, a build with a Debug
Bridge, an ILA and a PS8: "Project 1-1714: 48 XPM XDC files have been applied"), one row per XPM instance appears after our XDC files, and an instance
whose first stage has no path, or whose paths our own XDC already covers with an exception (``set_false_path -from`` the SFP input ports), shows as
ignored: AMD's redundant row, not a lost constraint. Classified only when the row is exactly one of AMD's XPM templates (``XPM_SCOPED``, taken from
data/ip/xpm/xpm_cdc/tcl/*.tcl), its Position is beyond our XDC files, and its status is "Non-existent path" or "Totally overridden path by <row>"
with that row not itself ignored (an exception does cover the endpoints). The flow's own copy of these rules (flow/xpm_cdc.tcl) is not applied beside
AMD's, so it can no longer override them. An ignored AMD row of any other status, or any row with other text, fails as before.

EXC-IGNORED-CE-SYNC (information only, brief 465): the same for the library's own synchroniser ce_sync: the build writes a false path to its first stage,
and a design whose XDC has a false path from the input port already covers it. No edit of the design removes the library's row. Only a row with exactly
that text, beyond our XDC files, whose paths are all taken by false paths that are not themselves ignored; its multicycle rows fail as before.

EXC-IGNORED-FLOW-XPM-FIRST-STAGE (information only, brief 493): the same for the flow's own copy of AMD's rule for the first stage of an XPM synchroniser
(flow/xpm_cdc.tcl writes ``set_false_path -to`` the first stages, as xpm_cdc_single and xpm_cdc_array_single do). ``set_false_path -from [get_ports ...]`` on an
asynchronous input is what UG949 recommends (v2025.2, p. 178), and UG974 (v2026.1, p. 7) needs no other constraint on a macro whose SRC_INPUT_REG is 0, so a
design that writes it is right and the flow's copy is the redundant one. Until brief 493 this row failed the design. Only a row beyond our XDC files that
names nothing but first-stage data pins, and whose paths are all taken by false paths that are not themselves ignored: a clock group over it, the
same line in the design's XDC, and any other status still fail.

Each failure names the exception's XDC file and line where it can be found: report_exceptions numbers exceptions by
``Position``, the order in which timing constraints were read (``xdc_positions``, checked against the fixtures of
brief 20), and the log names file and line for its messages. Raw tool text only, no fix hints.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

# Timing constraint commands: each takes the next report_exceptions Position when read (Vivado 2026.1, measured on the
# brief 20 fixtures: create_clock and create_generated_clock take positions too). Physical (set_property) lines do not.
TIMING_COMMANDS = ("create_clock", "create_generated_clock", "set_input_delay", "set_output_delay", "set_false_path",
                   "set_multicycle_path", "set_max_delay", "set_min_delay", "set_clock_groups", "set_clock_latency",
                   "set_clock_uncertainty", "set_input_jitter", "set_system_jitter", "set_case_analysis",
                   "set_disable_timing", "set_bus_skew", "set_max_time_borrow", "group_path", "set_clock_sense",
                   "set_data_check", "set_external_delay", "set_propagated_clock")
EXCEPTION_COMMANDS = ("set_false_path", "set_multicycle_path", "set_max_delay", "set_min_delay", "set_clock_groups")
# Cell-name fragments of AMD's debug cores. ILA/dbg_hub measured (brief 45); VIO taken from the core's naming, not measured.
DEBUG_CORE_TOKENS = ("ila_core_inst", "u_ila_", "dbg_hub", "ltlib_v", "u_vio", "vio_inst",
                     "sync_reg1_reg")   # brief 140: the Debug Bridge's axi_jtag.xdc (set_false_path -to *sync_reg1_reg*: no such cell in this configuration; measured on dbg_xvc)
# brief 140: AMD's scoped XPM constraint rows (From, Through, To with whitespace removed), as the report prints them
XPM_SCOPED = {
    ("*", "*", "[get_cells{syncstages_ff_reg[0]}]"),                    # xpm_cdc_single, xpm_cdc_sync_rst
    ("*", "*", "[get_cells{syncstages_ff_reg[0][*]}]"),                 # xpm_cdc_array_single
    ("[get_cellssrc_hsdata_ff_reg*]", "*", "[get_cellsdest_hsdata_ff_reg*]"),        # xpm_cdc_handshake
    ("[get_cellssrc_gray_ff_reg*]", "*", "[get_cells{dest_graysync_ff_reg[0]*}]"),   # xpm_cdc_gray
}
_OVERRIDDEN = re.compile(r"Totally overridden path by \w+ (\d+)")
# brief 56A: cells inside AMD's UltraScale Transceivers Wizard (gtwizard_ultrascale 1.7): its reset helper and bit synchronisers.
# The wizard's own scoped XDC has a false path to the reset synchronisers' first flops whose pattern does not resolve in a
# global-synthesis build ("Invalid endpoint"); its Position is numbered from 1 in the IP's own file, so it collides with ours.
GT_WIZARD_TOKENS = ("reset_synchronizer", "bit_synchronizer", "gtwiz_reset_inst", "gtwizard_ultrascale")
METHODOLOGY_RULES = ("TIMING-24", "TIMING-29", "TIMING-46", "TIMING-47", "XDCH-1")


_STATUS = re.compile(r"(?:(?:Totally|Partially) overridden|Non-existent|Invalid)\b.*")


def _table(text: str) -> list[dict[str, str]]:
    """The rows of a report_exceptions table: the header line starting ``Position`` and its dashed rule give the
    column spans; a row is a line whose first column is a number."""
    lines = text.splitlines()
    for i, line in enumerate(lines[:-1]):
        if line.startswith("Position") and set(lines[i + 1].strip()) <= {"-", " "} and lines[i + 1].strip():
            rule = lines[i + 1]
            spans = [(m.start(), m.end()) for m in re.finditer(r"-+", rule)]
            names = [line[a:b + 1].strip() or line[a:].split()[0] for a, b in spans]
            rows = []
            for row in lines[i + 2:]:
                if not row.strip():
                    if rows and not row:             # the empty line after the table; a line of spaces is inside a wrapped cell (brief 493)
                        break
                    continue
                if not re.match(r"\d+\s", row):
                    if rows and row.startswith(" "):      # a wrapped continuation: append to the last row's columns
                        for (a, b), n in zip(spans, names):
                            extra = row[a:b + 1].strip()
                            if extra:
                                rows[-1][n] = (rows[-1][n] + " " + extra).strip()
                        continue
                    break
                cells = []
                for k, (a, b) in enumerate(spans):
                    end = spans[k + 1][0] if k + 1 < len(spans) else len(row)
                    cells.append(row[a:end].strip())
                got = dict(zip(names, cells))
                m = _STATUS.search(row)
                if m and "Status" in got and not _STATUS.match(got["Status"]):          # brief 493: a list of pins printed over several lines pushes the last columns left
                    to, setup, hold = (re.split(r"\s{2,}", row[spans[names.index("To")][0]:m.start()].rstrip()) + ["", ""])[:3]
                    got.update({"To": to, "Setup": setup, "Hold": hold, "Status": m.group().strip()})
                rows.append(got)
            return rows
    return []


def parse_exceptions(text: str) -> list[dict[str, Any]]:
    """report_exceptions (plain or -ignored): Position, From, Through, To, Setup, Hold, Status."""
    if "Exceptions Report" not in text:
        raise ValueError("not a report_exceptions report")
    return [{**r, "position": int(r["Position"])} for r in _table(text)]


def parse_coverage(text: str) -> list[dict[str, Any]]:
    """report_exceptions -coverage: Position, Type, Setup, Hold, From, Through, To, Endpoints and the percentages."""
    if "Exceptions Report" not in text:
        raise ValueError("not a report_exceptions -coverage report")
    out = []
    for r in _table(text):
        ep = r.get("Endpoints", "")
        out.append({**r, "position": int(r["Position"]), "endpoints": int(ep) if ep.isdigit() else None})
    return out


def xdc_positions(xdc_files: list[Path]) -> dict[int, dict[str, Any]]:
    """Position -> {file, line, text}: the timing constraint commands of the XDC files, in read order."""
    out: dict[int, dict[str, Any]] = {}
    pos = 0
    for f in xdc_files:
        try:
            lines = Path(f).read_text(errors="replace").splitlines()
        except OSError:
            continue
        for n, raw in enumerate(lines, 1):
            code = raw.split("#", 1)[0]
            for stmt in (s.strip() for s in code.split(";")):
                if stmt and stmt.split()[0] in TIMING_COMMANDS:
                    pos += 1
                    out[pos] = {"file": Path(f).name, "line": n, "text": raw.strip()}
    return out


def _name_patterns(row: dict[str, Any]) -> list[str]:
    """The ``NAME =~ <pattern>`` patterns of a report_exceptions row's From, Through and To text (whitespace removed:
    the table wraps long cell names anywhere)."""
    out: list[str] = []
    for col in ("From", "Through", "To"):
        text = re.sub(r"\s+", "", row.get(col, ""))
        out += [a or b for a, b in re.findall(r'NAME=~(?:"([^"]*)"|([^}]+))', text)]
    return out


def is_debug_ip_exception(row: dict[str, Any], last_own_position: int) -> bool:
    """Brief 45: an exception from an AMD debug core's scoped constraints, not from our XDC: its Position is after
    the last timing command of our XDC files, and every cell pattern it names is inside a debug core. A row with no
    ``NAME =~`` pattern (a port list, ``*``) is never classified here."""
    if row["position"] <= last_own_position:
        return False
    pats = _name_patterns(row)
    return bool(pats) and all(any(t in p for t in DEBUG_CORE_TOKENS) for p in pats)


def is_xpm_scoped_exception(row: dict[str, Any], last_own_position: int, ignored_positions: set[int]) -> bool:
    """Brief 140: an ignored row that is one of AMD's XPM scoped templates (``XPM_SCOPED``) beyond our XDC files, ignored because its
    instance has no path or because another effective exception covers it (see the module docstring)."""
    if row["position"] <= last_own_position:
        return False
    key = tuple(re.sub(r"\s+", "", row.get(c, "")) for c in ("From", "Through", "To"))
    if key not in XPM_SCOPED:
        return False
    st = (row.get("Status") or "").strip()
    if st == "Non-existent path":
        return True
    m = _OVERRIDDEN.match(st)
    return bool(m) and int(m.group(1)) not in ignored_positions


_CE_SYNC_FIRST = re.compile(r"\[get_pins-quiet-of_objects(?:\[list)?(?:[^\s{}\[\]]|[{}]|\[\d+\])*gen_stage\[0\]\.g_first\.st_reg\[\d+\][{}\]]*-filter\{REF_PIN_NAME==D\}\]")


def is_ce_sync_first_stage(row: dict[str, Any], last_own_position: int, ignored_positions: set[int]) -> bool:
    """Brief 465: an ignored row that is the library's own false path to the first stage of a ce_sync (written after synthesis by
    ip_lib/ce_sync/constraints/ce_sync.tcl, so beyond our XDC files), every path of which other false paths, themselves not ignored, already take."""
    if row["position"] <= last_own_position or (row.get("Setup"), row.get("Hold")) != ("false", "false"):
        return False
    frm, thr, to = (re.sub(r"\s+", "", row.get(c, "")) for c in ("From", "Through", "To"))
    cells = re.findall(r"gen_stage\[(\d+)\]\.(\w+)\.st_reg", to)
    if (frm, thr) != ("*", "*") or not _CE_SYNC_FIRST.fullmatch(to) or set(cells) != {("0", "g_first")}:
        return False
    m = re.fullmatch(r"Totally overridden path by (FP \d+(?:\s+-\s+FP \d+)*)", (row.get("Status") or "").strip())
    return bool(m) and not {int(n) for n in re.findall(r"\d+", m.group(1))} & ignored_positions


def is_flow_xpm_first_stage(row: dict[str, Any], last_own_position: int, ignored_positions: set[int]) -> bool:
    """Brief 493: an ignored row that is the flow's own copy of AMD's false path to the first stage of the XPM synchronisers (flow/xpm_cdc.tcl, applied after every XDC
    file), every path of which other false paths, themselves not ignored, already take. A clock group or a delay bound over it, or the same line in an XDC file, is not this."""
    if row["position"] <= last_own_position or (row.get("Setup"), row.get("Hold")) != ("false", "false"):
        return False
    frm, thr, to = (re.sub(r"[\s\\]+", "", row.get(c, "")) for c in ("From", "Through", "To"))
    m = re.fullmatch(r"\[get_pins(?:\[list((?:\{[^{}]+\})+)\]|(\{[^{}]+\}))\]", to)
    pins = re.findall(r"\{([^{}]+)\}", (m.group(1) or m.group(2))) if m else []
    if (frm, thr) != ("*", "*") or not pins or not all(re.fullmatch(r"\S*\bsyncstages_ff_reg\[0\](?:\[\d+\])?/D", p) for p in pins):
        return False
    st = re.fullmatch(r"Totally overridden path by (FP \d+(?:\s+-\s+FP \d+)*)", (row.get("Status") or "").strip())
    return bool(st) and not {int(n) for n in re.findall(r"\d+", st.group(1))} & ignored_positions


def _norm_obj(text: str) -> str:
    """A clock object as the report prints it and as the XDC writes it, compared: whitespace and braces removed."""
    return re.sub(r"[\s{}]", "", text or "")


def _bracketed(text: str, start: int) -> str | None:
    """The balanced ``[...]`` that begins at ``text[start]`` (after blanks), or None."""
    i = start
    while i < len(text) and text[i] in " \t":
        i += 1
    if i >= len(text) or text[i] != "[":
        return None
    depth = 0
    for j in range(i, len(text)):
        depth += (text[j] == "[") - (text[j] == "]")
        if depth == 0:
            return text[i:j + 1]
    return None


def datapath_bound_keys(xdc_text: str) -> set[tuple[str, str]]:
    """Brief 319: the ``(from, to)`` clock objects, normalised, of every ``set_max_delay`` with a clock object after both ``-from`` and ``-to`` in an XDC text
    (the flow's own ``known_post.xdc`` bounds, or the design's lines). What a ``report_exceptions`` row says (From, To) is compared with these, so a row is known
    by what it says, not by the Position it was numbered at (the Position is this module's reconstruction of Vivado's numbering, ``xdc_positions``; no mismatch was
    measured, a Tcl ``foreach`` in an XDC is refused by Vivado, Designutils 20-1307, but a rule that does not depend on it cannot be moved by one)."""
    out: set[tuple[str, str]] = set()
    for raw in xdc_text.splitlines():
        code = raw.split("#", 1)[0].strip()
        if not code.startswith("set_max_delay"):
            continue
        a, b = re.search(r"-from\s", code), re.search(r"-to\s", code)
        if not (a and b):
            continue
        fr, to = _bracketed(code, a.end()), _bracketed(code, b.end())
        if fr and to:
            out.add((_norm_obj(fr), _norm_obj(to)))
    return out


def is_flow_pair_bound(row: dict[str, Any], loc: dict[str, Any], flow_keys: set[tuple[str, str]] | None = None,
                       design_keys: set[tuple[str, str]] | None = None) -> bool:
    """Brief 242: an ignored row that is the flow's own clock-pair ``set_max_delay -datapath_only`` (known_post.xdc), totally overridden by false-path or
    max-delay rows only (``FP n`` / ``DPO n``, the XPM macros' own bounds, which then cover every path of that direction). Never one overridden by a clock group,
    and never a line of the design's own XDC.

    Brief 319 (310's p5 run 3 failed this gate on exactly such rows): with ``flow_keys`` (the ``(from, to)`` of the bound lines of ``known_post.xdc``, see
    :func:`datapath_bound_keys`) the row is recognised by its From and To text, never by its Position; a pair that the design's own XDC also bounds
    (``design_keys``) is not excused, because the row can no longer be told from the design's. Without ``flow_keys`` the Position's file and line decide, as in brief 242."""
    m = re.match(r"Totally overridden path by (.*)$", (row.get("Status") or "").strip())
    if not (m and all(re.fullmatch(r"(FP|DPO) \d+", t.strip()) for t in re.split(r"\s+-\s+", m.group(1).strip()))):
        return False
    if flow_keys is not None:
        key = (_norm_obj(row.get("From", "")), _norm_obj(row.get("To", "")))
        return key in flow_keys and key not in (design_keys or set()) and _norm_obj(row.get("Through", "")) in ("*", "")
    return loc.get("file") == "known_post.xdc" and (loc.get("text") or "").lstrip().startswith("set_max_delay")


def flow_bound_directions(build_dir: Path) -> dict[tuple[str, str], dict[str, Any]]:
    """Brief 504: ``(from, to)`` clock objects, normalised, of each clock-pair bound the flow wrote -> its entry in ``clock_groups.json`` (flow/known_constraints.py):
    the two domains and the crossings the architecture declares that way. Empty for a build made before the record had them."""
    try:
        plan = json.loads((Path(build_dir) / "clock_groups.json").read_text())
    except (OSError, ValueError):
        return {}
    out: dict[tuple[str, str], dict[str, Any]] = {}
    for w in (w for row in plan.get("written") or [] for w in row.get("directions") or []):
        for k in datapath_bound_keys(w.get("line") or ""):           # two domains can share one clock: what any of them declares counts
            was = out.get(k)
            out[k] = w if was is None or (w["declared"] and not was["declared"]) else {**was, "declared": was["declared"] + [x for x in w["declared"] if x not in was["declared"]]}
    return out


def _flow_wrote_every_bound(row: dict[str, Any], flow_xdc: str, rows: list[dict[str, Any]]) -> bool:
    """Brief 504: Vivado's report (``rows``: used and ignored) has no more clock-pair bounds with this row's From and To than the flow wrote lines. A design can write the
    same line through Tcl variables: its text does not show the clocks, and Vivado prints them resolved."""
    def key(r: dict[str, Any]) -> tuple[str, str] | None:
        bound = (r.get("Setup") or "").startswith("max_dpo=") and _norm_obj(r.get("Through", "")) in ("*", "")
        return (_norm_obj(r.get("From", "")), _norm_obj(r.get("To", ""))) if bound else None

    k = key(row)
    wrote = sum(k in datapath_bound_keys(line) for line in flow_xdc.splitlines())
    return k is not None and 0 < wrote and len({r["position"] for r in rows if key(r) == k}) <= wrote


def is_flow_bound_no_path(row: dict[str, Any], flow_xdc: str, design_keys: set[tuple[str, str]], rows: list[dict[str, Any]]) -> bool:
    """Brief 504: an ignored row that is the flow's own clock-pair bound (known_post.xdc) in a direction with no path at all: a design that crosses one way only.
    Known by what it says, like :func:`is_flow_pair_bound`, and only when it can be nobody else's: a bound (not a false path between the same clocks), a pair the design's
    XDC does not bound in the same words, and :func:`_flow_wrote_every_bound`."""
    return ((row.get("Status") or "").strip() == "Non-existent path" and (_norm_obj(row.get("From", "")), _norm_obj(row.get("To", ""))) not in design_keys
            and _flow_wrote_every_bound(row, flow_xdc, rows))


_FLOW_SLOW_LINE = re.compile(r"^set_false_path -(from|to) (\[get_ports \{.*\}\])$")


def flow_slow_no_path_ports(row: dict[str, Any], loc: dict[str, Any], design_texts: list[str]) -> list[str]:
    """Brief 379: the ports of an ignored row that is the flow's own slow-port false path (known_post.xdc) with status "Non-existent path": every
    port it names is constant or unconnected, which no edit of the design's XDC changes. Empty for any other row, and when the design's XDC has
    the same line (then the row is the design's to fix)."""
    m = _FLOW_SLOW_LINE.match((loc.get("text") or "").strip())
    if loc.get("file") != "known_post.xdc" or not m or (row.get("Status") or "").strip() != "Non-existent path":
        return []
    col, other = ("From", "To") if m.group(1) == "from" else ("To", "From")
    if _norm_obj(row.get(col, "")) != _norm_obj(m.group(2)) or _norm_obj(row.get(other, "")) not in ("*", "") or _norm_obj(row.get("Through", "")) not in ("*", ""):
        return []
    for text in design_texts:
        for line in text.splitlines():
            if _norm_obj(line.split("#", 1)[0]) == _norm_obj(m.group(0)):
                return []
    return m.group(2)[len("[get_ports {"):-len("}]")].split()


def is_gt_wizard_exception(row: dict[str, Any]) -> bool:
    """Brief 56A: an ignored exception from the GT Wizard's own scoped constraints: every ``NAME =~`` pattern of its From,
    Through and To text names a wizard internal (GT_WIZARD_TOKENS). Not decided by Position (it collides with ours); a row
    with no ``NAME =~`` pattern is never classified here."""
    pats = _name_patterns(row)
    return bool(pats) and all(any(t in p for t in GT_WIZARD_TOKENS) for p in pats)


# "CRITICAL WARNING: [Vivado 12-4739] set_multicycle_path:No valid object(s) found for '-to [get_cells p_rgx[*]]'.
#  [/path/tex_e6.xdc:3]"
_LOG_MSG = re.compile(r"^(CRITICAL WARNING|ERROR): \[([^\]]+)\] (.*?)\s*\[([^\[\]]+\.xdc):(\d+)\]\s*$", re.M)


def is_debug_hub_message(m: dict[str, Any]) -> bool:
    """A message from the debug hub IP's own constraint script: an xsdbm_*.xdc file inside a dbg_hub directory under .Xil."""
    path = m.get("path") or ""
    return bool(re.fullmatch(r"xsdbm_\w+\.xdc", m["file"])) and "/.Xil/" in path and "/dbg_hub" in path


_RTL_ONLY_LOC = re.compile(r"Cannot set LOC property of ports, \S*DIFFINBUF_INST\. Illegal to place instance \S*DIFFINBUF_INST on site")


def is_rtl_diffinbuf_message(m: dict[str, Any], log_text: str) -> bool:
    """Brief 98: on an UltraScale+ part ``synth_design -rtl`` expands an IBUFDS into a DIFFINBUF cell and tries to put the port's
    PACKAGE_PIN on it, which Vivado 2026.1 refuses (Vivado 12-1411, "site type HPIOB_M does not match the cell type DIFFINBUF").
    The real ``synth_design`` that follows does not print it and places the pin (the routed I/O report has it). It is a tool message
    of the RTL elaboration, not an XDC fault, but only when it is printed before the real synthesis starts and never again after."""
    if m["id"] != "Vivado 12-1411" or not _RTL_ONLY_LOC.search(m["message"]):
        return False
    cut = re.search(r"^Command: synth_design (?!-rtl)", log_text, re.M)
    if cut is None:
        return False
    after = xdc_messages(log_text[cut.start():])
    return not any(a["id"] == m["id"] and a["file"] == m["file"] and a["line"] == m["line"] for a in after)


def xdc_messages(log_text: str) -> list[dict[str, Any]]:
    """CRITICAL WARNING / ERROR messages the log ties to an XDC line (file and line as Vivado prints them)."""
    out, seen = [], set()
    for sev, mid, msg, f, n in _LOG_MSG.findall(log_text):
        key = (mid, f, int(n))
        if key not in seen:                     # Vivado repeats a message (the log and the end-of-command summary)
            seen.add(key)
            out.append({"severity": sev, "id": mid, "message": msg, "file": Path(f).name, "line": int(n), "path": f})
    return out


#: brief 531. The commands that are timing exceptions (only of these may it be said that "the exception was dropped"), and the properties that only placement and
#: routing use. Anything else that synthesis could not find (a clock, a delay, a DONT_TOUCH) came too late: synthesis ran without it.
EXCEPTION_COMMANDS = ("set_false_path", "set_max_delay", "set_min_delay", "set_multicycle_path", "set_clock_groups", "set_bus_skew", "set_disable_timing")
PLACE_AND_ROUTE_PROPERTIES = frozenset({"CLOCK_DEDICATED_ROUTE", "LOC", "BEL", "PACKAGE_PIN", "IOSTANDARD"})
_READ = re.compile(r"^(Finished )?Parsing XDC File \[([^\]]+)\]([^\n]*)$", re.M)
_ANY_LINE_MSG = re.compile(r"^(?:WARNING|CRITICAL WARNING|ERROR): \[[^\]]+\] .*?\[([^\[\]]+\.xdc):(\d+)\]\s*$", re.M)


def xdc_line_commands(text: str | None) -> list[str]:
    """The commands on one XDC line, comments dropped."""
    return [c.strip() for c in re.split(r"(?:^|\s)#", text or "", maxsplit=1)[0].split(";") if c.strip()]


def is_exception_line(text: str | None) -> bool:
    """True when the line has a timing exception, and when its text is not known."""
    cmds = xdc_line_commands(text)
    return not cmds or any(c.split()[0] in EXCEPTION_COMMANDS for c in cmds)


def settled_by_last_read(text: str | None) -> bool:
    """True when nothing was lost if only the last read of this line found its objects: every command on it is a timing exception, or sets nothing but properties
    that placement and routing alone use. A command this cannot read is not settled."""
    cmds = xdc_line_commands(text)
    for c in cmds:
        w = c.split()
        if w[0] in EXCEPTION_COMMANDS:
            continue
        if w[0] != "set_property" or len(w) < 3:
            return False
        if w[1] == "-dict":
            m = re.match(r"set_property\s+-dict\s+\{([^{}]*)\}", c)
            names = m.group(1).split()[::2] if m else []
        else:
            names = [] if w[1].startswith(("-", "{", "[", "$")) else [w[1]]
        if not names or not {n.upper() for n in names} <= PLACE_AND_ROUTE_PROPERTIES:
            return False
    return bool(cmds)


def last_reads(log_text: str) -> dict[str, int]:
    """XDC file (full path) -> where its last read starts in the log, for the files of which that can be told: read more than once, the last time to the end and
    after the real synthesis started. A file read for several cells counts from the earliest of their last reads. Empty when Vivado says that it stops printing
    a message (Common 17-14), since a silent read then shows nothing."""
    cut = re.search(r"^Command: synth_design (?!-rtl)", log_text, re.M)
    if cut is None or "[Common 17-14]" in log_text:
        return {}
    starts: dict[tuple[str, str], list[int]] = {}
    ends: dict[tuple[str, str], int] = {}
    for m in _READ.finditer(log_text):
        key = (m.group(2), m.group(3).strip())
        if m.group(1):
            ends[key] = m.start()
        else:
            starts.setdefault(key, []).append(m.start())
    out: dict[str, int] = {}
    bad: set[str] = set()
    for key, at in starts.items():
        if len(at) < 2 or at[-1] < cut.start() or ends.get(key, -1) < at[-1]:
            bad.add(key[0])
        out[key[0]] = min(out.get(key[0], at[-1]), at[-1])
    return {f: n for f, n in out.items() if f not in bad}


def split_by_last_read(msgs: list[dict[str, Any]], log_text: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Brief 531: (the messages whose line still has one at the last read of its file, those whose line only an earlier read complained of). Vivado reads an XDC file
    for elaboration, before synthesis and on the synthesised netlist; a net that an input buffer makes exists only at the last. Any warning on the line in the
    last read, a plain one too, keeps the message, and so does a log that does not show the reads."""
    last = last_reads(log_text)
    late = {(f, int(n)) for m in _ANY_LINE_MSG.finditer(log_text) for f, n in [m.groups()] if f not in last or m.start() >= last[f]}
    standing = [m for m in msgs if m["path"] not in last or (m["path"], m["line"]) in late]
    return standing, [m for m in msgs if m not in standing]


def _rule_rows(methodology_text: str) -> list[dict[str, Any]]:
    """TIMING-29/46/47 detail entries of a report_methodology report (rule, severity, the detail text)."""
    out = []
    for rule in METHODOLOGY_RULES:
        for m in re.finditer(rf"^({rule})#(\d+)\s+(\w[\w ]*?)\s*\n(.*?)(?=^\S+#\d+\s|\Z)", methodology_text, re.M | re.S):
            body = " ".join(l.strip() for l in m.group(4).splitlines() if l.strip() and not set(l.strip()) <= {"-"})
            loc = re.search(r"(\S+\.xdc) \(Line: (\d+)\)", body)
            pos = re.search(r"constraint position (\d+)", body)
            out.append({"rule": rule, "index": int(m.group(2)), "severity": m.group(3).strip(), "detail": body[:600],
                        "position": int(pos.group(1)) if pos else None,
                        "file": Path(loc.group(1)).name if loc else None, "line": int(loc.group(2)) if loc else None})
    return out


def parse_mcp_dump(text: str) -> dict[str, Any]:
    """flow/mcp_paths.tcl's dump: clocks, multicycle exceptions, and the clock and CE cone of each register they name."""
    if "# end" not in text:
        raise ValueError("mcp_paths dump truncated (no '# end')")
    out: dict[str, Any] = {"clocks": {}, "exceptions": {}, "errors": []}
    for line in text.splitlines():
        f = line.split("|")
        if f[0] == "CLOCK" and len(f) >= 3:
            out["clocks"][f[1]] = float(f[2])
        elif f[0] == "EXC" and len(f) >= 7:
            out["exceptions"][int(f[1])] = {"kind": f[2], "n": int(f[3]), "edge": f[4], "from": f[5], "to": f[6],
                                            "cells": {"from": [], "to": []}, "other": []}
        elif f[0] == "CELL" and len(f) >= 7:
            e = out["exceptions"].get(int(f[1]))
            if e is None:
                continue
            if f[3].startswith("<"):
                e["other"].append(f"{f[2]} {f[3]}")
            else:
                e["cells"][f[2]].append({"cell": f[3], "clock": f[4], "tied": f[5], "fanin": [x for x in f[6].split(",") if x],
                                         "dfanin": [x for x in (f[7] if len(f) > 7 else "").split(",") if x]})
        elif f[0] == "NONSEQ" and len(f) >= 4:
            e = out["exceptions"].get(int(f[1]))
            if e is not None:
                e["nonseq"] = e.get("nonseq", 0) + int(f[3])
        elif f[0] == "ERROR":
            out["errors"].append(line)
    return out


def enable_problems(dump: dict[str, Any], limit: int = 20) -> list[dict[str, Any]]:
    """EXC-MCP-ENABLE findings, one per multicycle exception at most: its registers do not share a real clock enable, or
    (between clocks) the register on the faster clock has none, or -start/-end counts the slower clock."""
    out = []
    clocks = dump["clocks"]
    for err in dump.get("errors", [])[:3]:          # a check that could not run fails, it is not skipped
        out.append({"position": None, "exception": "dump", "why": f"flow/mcp_paths.tcl could not evaluate: {err[:200]}"})
    for pos, e in sorted(dump["exceptions"].items()):
        cells = e["cells"]["from"] + e["cells"]["to"]
        if not cells:
            continue
        per = {c["clock"]: clocks.get(c["clock"]) for c in cells if c["clock"]}
        why = None
        if len(per) <= 1:
            # the enable: a register in the CE cone of every register that has a real CE. A register whose CE is tied
            # passes only if that enable is in its D cone (synthesis may fold an enable into the D logic).
            common = None
            for c in cells:
                if c["tied"] == "0":
                    common = set(c["fanin"]) if common is None else common & set(c["fanin"])
            common = common or set()
            bad = sorted({c["cell"] for c in cells if c["tied"] != "0" and not (common & set(c["dfanin"]))})
            if not common:
                why = (f"no register among the {len({c['cell'] for c in cells})} named ones loads on a clock enable shared "
                       f"by the others (CE tied, absent, or no common register in the CE cones)")
            elif bad:
                why = (f"{len(bad)} of {len({c['cell'] for c in cells})} named registers load on every clock (CE tied or "
                       f"absent and the enable {sorted(common)[0]} is not in their D cone), e.g. {', '.join(bad[:4])}")
        else:
            fast = min(per, key=lambda k: per[k] or 1e9)
            bad = sorted({c["cell"] for c in cells if c["clock"] == fast and c["tied"] != "0" and not c["dfanin"]})
            src = {c["clock"] for c in e["cells"]["from"]}
            dst = {c["clock"] for c in e["cells"]["to"]}
            ps = max((clocks.get(k) or 0) for k in src) if src else None
            pe = max((clocks.get(k) or 0) for k in dst) if dst else None
            if bad:
                why = f"registers on the faster clock {fast} load on every clock, e.g. {', '.join(bad[:4])}"
            elif e["kind"] == "setup" and ps and pe and ps != pe and ((e["edge"] == "start") == (ps > pe)):
                why = (f"-{e['edge']} counts periods of the slower clock ({max(ps, pe):g} ns); UG903 counts the faster "
                       f"clock's edges (-end slow to fast, -start fast to slow)")
        if why:
            out.append({"position": pos, "exception": f"{e['kind']} {e['n']} -{e['edge']}", "why": why})
            if len(out) >= limit:
                break
    return out


# --- TIMING-47 waivers (a design's waivers.yaml; reviewed with the design) ---------------------------------------------------
# Vivado's TIMING-47 flags any false path between synchronous clocks. The one legitimate use in this flow is a DDR I/O
# constraint that keeps only the intended edge pairs: an edge-qualified -setup or -hold exception between a virtual clock
# and the port clock it models (inputs), or between a core clock and a generated clock forwarded on an output port
# (outputs). A waiver names the exact XDC line and how many TIMING-47 instances it accounts for; anything else, a
# whole-clock false path, set_clock_groups, or a count that differs, still fails. The gate then reports "waived".
_EDGE_FROM = re.compile(r"-(rise|fall)_from\b")
_EDGE_TO = re.compile(r"-(rise|fall)_to\b")
_CLK_ARG = re.compile(r"-(?:rise_|fall_)?(from|to)\s+\[get_clocks\s+(?:-quiet\s+)?\{?([\w/\[\]*.]+)\}?\]")


def waiver_shape_problem(text: str) -> str | None:
    """Why an XDC line cannot be waived (None if its shape is allowed)."""
    t = " ".join(text.split())
    if not t.startswith("set_false_path"):
        return "only set_false_path lines can be waived (never set_clock_groups or a max delay)"
    if not re.search(r"\s-(setup|hold)\b", t):
        return "the exception must name -setup or -hold"
    if not (_EDGE_FROM.search(t) and _EDGE_TO.search(t)):
        return "the exception must name both edges (-rise_from/-fall_from and -rise_to/-fall_to)"
    if re.search(r"-through\b|get_cells|get_pins|get_ports|get_nets", t):
        return "the exception must be between two clocks only"
    return None


def waiver_clock_problem(text: str, clocks: dict[str, dict[str, Any]], ports: dict[str, str]) -> str | None:
    """The clocks of a waived line must be (a) a virtual clock to a clock created on an input port, or (b) a non-virtual
    clock to a generated clock whose source is an output port. ``clocks``: name -> {virtual, generated, source};
    ``ports``: port -> direction (flow/io_paths.tcl's dump)."""
    arg = {k: v for k, v in _CLK_ARG.findall(" ".join(text.split()))}
    fc, tc = arg.get("from"), arg.get("to")
    if fc not in clocks or tc not in clocks:
        return f"clocks {fc!r} and {tc!r} must both be defined clocks"
    f, t = clocks[fc], clocks[tc]
    if f["virtual"] and not t["virtual"] and not t["generated"] and ports.get(t["source"]) == "in":
        return None
    if not f["virtual"] and t["generated"] and ports.get(t["source"]) == "out":
        return None
    return (f"{fc} -> {tc} is neither a virtual clock to an input-port clock nor a core clock to a clock forwarded on "
            f"an output port")


def load_waivers(design_dir: Path | None) -> tuple[list[dict[str, Any]], str | None]:
    """The TIMING-47 waivers of a design (``waivers.yaml``: ``timing_47: [{text, count, reason}]``)."""
    if design_dir is None or not (Path(design_dir) / "waivers.yaml").is_file():
        return [], None
    import yaml
    try:
        y = yaml.safe_load((Path(design_dir) / "waivers.yaml").read_text()) or {}
    except yaml.YAMLError as e:
        return [], f"waivers.yaml: {e}"
    w = y.get("timing_47") or []
    if not isinstance(w, list) or not all(isinstance(x, dict) and x.get("text") and isinstance(x.get("count"), int)
                                          and x.get("reason") for x in w):
        return [], "waivers.yaml: timing_47 entries need text, count (an integer) and reason"
    return w, None


def apply_waivers(fails: list[dict[str, Any]], waivers: list[dict[str, Any]], clocks: dict[str, dict[str, Any]] | None,
                  ports: dict[str, str] | None) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Split the failures into (still failing, waived). A TIMING-47 is waived only by an entry whose text is the
    flagged line, whose shape and clocks are allowed, and whose count equals the number of TIMING-47 on that line."""
    norm = lambda x: " ".join((x or "").split())
    t47 = [f for f in fails if f["rule"] == "TIMING-47"]
    rest = [f for f in fails if f["rule"] != "TIMING-47"]
    waived: list[dict[str, Any]] = []
    for w in waivers:
        mine = [f for f in t47 if norm(f.get("text")) == norm(w["text"])]
        why = waiver_shape_problem(w["text"])
        if why is None and clocks is not None:
            why = waiver_clock_problem(w["text"], clocks, ports or {})
        if why is None and clocks is None:
            why = "no clock dump (io_paths) to check the waiver's clocks against"
        if why is None and len(mine) != int(w["count"]):
            why = f"waiver count {w['count']}, Vivado flagged {len(mine)} on this line"
        if why:
            rest.append({"rule": "EXC-WAIVER", "position": None, "file": None, "line": None, "text": w["text"],
                         "vivado": {"message": why}})
            continue
        waived += [{**f, "waiver": w["reason"]} for f in mine]
        t47 = [f for f in t47 if f not in mine]
    return rest + t47, waived


def evaluate(build_dir: Path, stage: str = "synth", xdc_files: list[Path] | None = None,
             mcp_dump: Path | None = None) -> dict[str, Any]:
    """The exception check for one stage of a build. Missing reports raise FileNotFoundError (the caller decides
    whether a missing report fails: flow/gates.py fails it for a strict build)."""
    d = Path(build_dir)
    meth_name = "methodology_synth.rpt" if stage == "synth" else "methodology.rpt"
    exc = parse_exceptions((d / f"exceptions_{stage}.rpt").read_text(errors="replace"))
    ign = parse_exceptions((d / f"exceptions_ignored_{stage}.rpt").read_text(errors="replace"))
    cov = parse_coverage((d / f"exceptions_coverage_{stage}.rpt").read_text(errors="replace"))
    meth = (d / meth_name).read_text(errors="replace") if (d / meth_name).exists() else ""
    if xdc_files is None:
        prep = json.loads((d / "prepare.json").read_text()) if (d / "prepare.json").exists() else {}
        root = Path(__file__).resolve().parents[1]
        xdc_files = [root / x for x in prep.get("files") or [] if str(x).endswith(".xdc")]   # flow/prepare.py: read order
    # brief 242: the flow's own files are read too (known_pre.xdc before the design's XDC, known_post.xdc after it, as flow/prepare.py lists them), so a
    # Position inside them maps to its file and line
    xdc_files = ([d / "known_pre.xdc"] if (d / "known_pre.xdc").is_file() else []) + list(xdc_files) + ([d / "known_post.xdc"] if (d / "known_post.xdc").is_file() else [])
    where = xdc_positions(xdc_files)
    log = d / "vivado.log"
    msgs = xdc_messages(log.read_text(errors="replace")) if log.exists() else []
    fails: list[dict[str, Any]] = []

    def at(pos: int) -> dict[str, Any]:
        return where.get(pos, {"file": None, "line": None, "text": None})

    ign_all = ign
    last_own = max(where) if where else 0
    info: list[dict[str, Any]] = []
    debug_ip: set[int] = set()
    for r in ign:
        if is_debug_ip_exception(r, last_own) and r["position"] not in debug_ip:
            debug_ip.add(r["position"])
            info.append({"rule": "EXC-IGNORED-DEBUG-IP", "position": r["position"], "status": r.get("Status"),
                         "vivado": {k: v for k, v in r.items() if k in ("From", "Through", "To", "Setup", "Hold")}})
    ign = [r for r in ign if r["position"] not in debug_ip]
    ign_pos = {r["position"] for r in ign}
    xpm_rows = [r for r in ign if is_xpm_scoped_exception(r, last_own, ign_pos)]
    for r in xpm_rows:
        info.append({"rule": "EXC-IGNORED-XPM-SCOPED", "position": r["position"], "status": r.get("Status"),
                     "vivado": {k: v for k, v in r.items() if k in ("From", "Through", "To", "Setup", "Hold")}})
    ign = [r for r in ign if r not in xpm_rows]
    ce_rows = [r for r in ign if is_ce_sync_first_stage(r, last_own, ign_pos)]
    for r in ce_rows:
        info.append({"rule": "EXC-IGNORED-CE-SYNC", "position": r["position"], "status": r.get("Status"),
                     "note": "the library's false path to the first stage of a ce_sync: other false paths already take all of it, so the crossing is excepted either way",
                     "vivado": {k: v for k, v in r.items() if k in ("From", "Through", "To", "Setup", "Hold")}})
    ign = [r for r in ign if r not in ce_rows]
    first_rows = [r for r in ign if is_flow_xpm_first_stage(r, last_own, ign_pos)]
    for r in first_rows:
        info.append({"rule": "EXC-IGNORED-FLOW-XPM-FIRST-STAGE", "position": r["position"], "status": r.get("Status"),
                     "note": "the flow's false path to the first stage of the XPM synchronisers: other false paths already take all of it, so the crossing is excepted either way",
                     "vivado": {k: v for k, v in r.items() if k in ("From", "Through", "To", "Setup", "Hold")}})
    ign = [r for r in ign if r not in first_rows]
    debug_ip |= {r["position"] for r in first_rows}
    debug_ip |= {r["position"] for r in ce_rows}
    debug_ip |= {r["position"] for r in xpm_rows}      # their coverage-0 entries are excused with the debug-core ones (same set below)
    has_wiz = any("gtwizard_ultrascale" in x.read_text(errors="replace")[:20000] for x in sorted((d / "ip").glob("*/*.xci"))) if (d / "ip").is_dir() else False
    gt_rows = [r for r in ign if has_wiz and is_gt_wizard_exception(r)]       # only in a build that has a GT Wizard core
    for r in gt_rows:
        info.append({"rule": "EXC-IGNORED-GT-WIZARD", "position": r["position"], "status": r.get("Status"),
                     "vivado": {k: v for k, v in r.items() if k in ("From", "Through", "To", "Setup", "Hold")}})
    ign_gt = [r for r in ign if r not in gt_rows]
    post = d / "known_post.xdc"
    post_text = post.read_text(errors="replace") if post.is_file() else ""
    flow_keys = datapath_bound_keys(post_text)
    design_keys: set[tuple[str, str]] = set()
    for f in xdc_files:
        if Path(f).name not in ("known_pre.xdc", "known_post.xdc"):
            try:
                design_keys |= datapath_bound_keys(Path(f).read_text(errors="replace"))
            except OSError:
                pass
    pair_rows = [r for r in ign_gt if is_flow_pair_bound(r, at(r["position"]), flow_keys, design_keys) and _flow_wrote_every_bound(r, post_text, exc + ign_all)]
    for r in pair_rows:
        info.append({"rule": "EXC-IGNORED-FLOW-PAIR-BOUND", "position": r["position"], "status": r.get("Status"), "file": at(r["position"])["file"], "line": at(r["position"])["line"],
                     "vivado": {k: v for k, v in r.items() if k in ("From", "Through", "To", "Setup", "Hold")}})
    ign_gt = [r for r in ign_gt if r not in pair_rows]
    debug_ip |= {r["position"] for r in pair_rows}
    ways = flow_bound_directions(d)
    none_rows = [r for r in ign_gt if is_flow_bound_no_path(r, post_text, design_keys, exc + ign_all)]
    for r in none_rows:
        w = ways.get((_norm_obj(r.get("From", "")), _norm_obj(r.get("To", ""))))
        way = f"from {w['from']} to {w['to']}" if w else f"from {r.get('From')} to {r.get('To')}"
        if w and not w["declared"]:
            note = f"the netlist has no path {way}, and architecture.yaml declares no crossing that way: the flow's bound covers nothing"
        elif w:
            note = (f"architecture.yaml declares a crossing {way} ({'; '.join(w['declared'])}) and the netlist has no path that way: it was never connected, or it was optimised "
                    "away because nothing uses its result. Correct the design, or the declaration")
        else:
            note = f"the netlist has no path {way}; this build has no record of which crossings architecture.yaml declares. If one should be there, it was optimised away"
        info.append({"rule": "EXC-IGNORED-FLOW-PAIR-NO-PATH", "position": r["position"], "status": r.get("Status"), "file": at(r["position"])["file"], "line": at(r["position"])["line"],
                     "declared": w["declared"] if w else None, "note": note,
                     "vivado": {k: v for k, v in r.items() if k in ("From", "Through", "To", "Setup", "Hold")}})
    ign_gt = [r for r in ign_gt if r not in none_rows]
    debug_ip |= {r["position"] for r in none_rows}
    design_texts = [Path(f).read_text(errors="replace") for f in xdc_files if Path(f).name not in ("known_pre.xdc", "known_post.xdc") and Path(f).is_file()]
    slow_rows = [(r, p) for r in ign_gt if (p := flow_slow_no_path_ports(r, at(r["position"]), design_texts))]
    for r, ports in slow_rows:
        info.append({"rule": "EXC-IGNORED-FLOW-SLOW-PORT", "position": r["position"], "status": r.get("Status"), "file": at(r["position"])["file"],
                     "line": at(r["position"])["line"], "ports": ports,
                     "note": f"no timing path to or from {' '.join(ports)}: constant or unconnected. If one of these should be live, it was optimised away"})
    ign_gt = [r for r in ign_gt if r not in [x for x, _ in slow_rows]]
    debug_ip |= {r["position"] for r, _ in slow_rows}      # and their coverage-0 entries
    for r in ign_gt:
        fails.append({"rule": "EXC-IGNORED", "position": r["position"], **at(r["position"]),
                      "vivado": {k: v for k, v in r.items() if k not in ("position",)}})
    ignored = {r["position"] for r in ign_gt} | debug_ip
    # a wizard row's Position is numbered in the IP's own file and collides with ours: its exception covers no path, which is the
    # wizard's own business unless OUR line at that position is itself a path exception (then the coverage check still applies)
    _exc_cmd = ("set_false_path", "set_max_delay", "set_min_delay", "set_multicycle_path", "set_clock_groups")
    ignored |= {r["position"] for r in gt_rows if not (at(r["position"])["text"] or "").lstrip().startswith(_exc_cmd)}
    for r in cov:
        if r["endpoints"] == 0 and r["position"] not in ignored:
            fails.append({"rule": "EXC-NO-PATH", "position": r["position"], **at(r["position"]),
                          "vivado": {k: v for k, v in r.items() if k not in ("position", "endpoints")}})
    by_name = {Path(f).name: Path(f) for f in xdc_files}

    def line_text(f: str | None, n: int | None) -> str | None:
        try:
            return by_name[f].read_text(errors="replace").splitlines()[n - 1].strip() if f in by_name and n else None
        except (OSError, IndexError):
            return None

    def message_text(m: dict[str, Any]) -> str | None:
        """The whole command (over its continued lines) at a message's line; None when two files of that name were read and the path does not say which is meant."""
        same = [Path(f) for f in xdc_files if Path(f).name == m["file"]]
        exact = [f for f in same if str(f.resolve()) == m["path"]]
        if not exact and (len(same) != 1 or len({x["path"] for x in msgs if x["file"] == m["file"]}) != 1):
            return None
        try:
            lines = (exact or same)[0].read_text(errors="replace").splitlines()
            a = b = m["line"] - 1
            while a > 0 and lines[a - 1].rstrip().endswith("\\"):
                a -= 1
            while lines[b].rstrip().endswith("\\") and b + 1 < len(lines):
                b += 1
            return " ".join(ln.strip().rstrip("\\").strip() for ln in lines[a:b + 1])
        except (OSError, IndexError):
            return None

    # brief 48: on Vivado 2026.1 an ILA put in as IP makes the debug hub's own constraint script (xsdbm_cc_late_late.xdc, in the
    # hub IP's generated directory under .Xil/.../dbg_hub...) print CRITICAL WARNINGs (Common 17-55, 17-1548: a clock lookup
    # comes back empty). They are not ours: ILA builds only (probe_map.txt is written only by them), and only a message whose
    # file is an xsdbm_*.xdc inside a dbg_hub IP directory. Counted as info EXC-XDC-DEBUG-HUB; any other message still fails.
    hub = [m for m in msgs if is_debug_hub_message(m)] if (d / "probe_map.txt").exists() else []
    if hub:
        info.append({"rule": "EXC-XDC-DEBUG-HUB", "count": len(hub),
                     "vivado": {"files": sorted({m["file"] for m in hub}), "ids": sorted({m["id"] for m in hub})}})
    msgs = [m for m in msgs if m not in hub]
    rtl_loc = [m for m in msgs if is_rtl_diffinbuf_message(m, log.read_text(errors="replace"))] if log.exists() else []
    if rtl_loc:
        info.append({"rule": "EXC-XDC-RTL-DIFFINBUF", "count": len(rtl_loc),
                     "vivado": {"lines": sorted({f"{m['file']}:{m['line']}" for m in rtl_loc}), "ids": ["Vivado 12-1411"]}})
    msgs = [m for m in msgs if m not in rtl_loc]
    standing, early = split_by_last_read(msgs, log.read_text(errors="replace")) if msgs else ([], [])
    for m in msgs:
        text = message_text(m)
        said = m["message"]
        if m in early:
            if settled_by_last_read(text):
                info.append({"rule": "EXC-XDC-EARLY-READ", "file": m["file"], "line": m["line"], "text": text,
                             "note": "an earlier read of this line found no object; the last read, on the synthesised netlist, did, so the line is applied",
                             "vivado": {"id": m["id"], "message": m["message"]}})
                continue
            said += " (at the reads before and during synthesis; the last read found the object, after synthesis had run without this line)"
        fails.append({"rule": "EXC-XDC-MSG" if is_exception_line(text) else "XDC-LINE-MSG", "position": None, "file": m["file"], "line": m["line"],
                      "text": text, "vivado": {"severity": m["severity"], "id": m["id"], "message": said}})
    dump_p = mcp_dump or d / f"mcp_paths_{stage}.txt"
    if dump_p.exists():
        try:
            for f in enable_problems(parse_mcp_dump(dump_p.read_text(errors="replace"))):
                w = at(f["position"]) if f["position"] else {"file": None, "line": None, "text": None}
                fails.append({"rule": "EXC-MCP-ENABLE", "position": f["position"], "file": w["file"], "line": w["line"],
                              "text": w["text"], "vivado": {"message": f"multicycle {f['exception']}: {f['why']}"}})
        except ValueError as e:
            fails.append({"rule": "EXC-MCP-ENABLE", "position": None, "file": None, "line": None, "text": None,
                          "vivado": {"message": str(e)}})
    for r in _rule_rows(meth):
        if r["file"] is None and r["position"] is not None:        # TIMING-47 names a position, XDCH-1 a file and line
            r.update({k: at(r["position"])[k] for k in ("file", "line")})
        fails.append({"rule": r["rule"], "position": r["position"], "file": r["file"], "line": r["line"],
                      "text": line_text(r["file"], r["line"]),
                      "vivado": {"severity": r["severity"], "detail": r["detail"]}})
    # TIMING-47 waivers: the design's waivers.yaml, checked against the clock dump of the same stage
    root = Path(__file__).resolve().parents[1]
    prep_d = json.loads((d / "prepare.json").read_text()) if (d / "prepare.json").exists() else {}
    design_dir = root / prep_d["design"] if prep_d.get("design") else None
    waivers, werr = load_waivers(design_dir)
    if werr:
        fails.append({"rule": "EXC-WAIVER", "position": None, "file": "waivers.yaml", "line": None, "text": None,
                      "vivado": {"message": werr}})
    waived: list[dict[str, Any]] = []
    if waivers:
        clocks = ports = None
        dump_io = d / f"io_paths_{stage}.txt"
        if dump_io.exists():
            clocks, ports = {}, {}
            for ln in dump_io.read_text(errors="replace").splitlines():
                f_ = ln.split("|")
                if f_[0] == "CLOCK" and len(f_) >= 7:
                    clocks[f_[1]] = {"virtual": f_[4] == "1", "generated": f_[5] == "1", "source": f_[6]}
                elif f_[0] == "PORT" and len(f_) >= 3:
                    ports[f_[1]] = f_[2]
        fails, waived = apply_waivers(fails, waivers, clocks, ports)
    return {"stage": stage, "pass": not fails, "status": ("waived" if waived else "pass") if not fails else "fail",
            "waived": len(waived), "waived_rules": sorted({f["rule"] for f in waived}), "exceptions": len(exc), "ignored": len(ign) + len(debug_ip & {r["position"] for r in parse_exceptions((d / f"exceptions_ignored_{stage}.rpt").read_text(errors="replace"))}),
            "info": info,
            "covered": {r["position"]: r["endpoints"] for r in cov}, "failures": fails}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("build_dir", type=Path)
    ap.add_argument("--stage", choices=["synth", "route"], default="synth")
    ap.add_argument("--xdc", type=Path, nargs="*", help="the XDC files in read order (default: prepare.json)")
    a = ap.parse_args(argv)
    r = evaluate(a.build_dir, a.stage, a.xdc)
    print(json.dumps(r, indent=2))
    return 0 if r["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
