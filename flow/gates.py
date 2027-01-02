#!/usr/bin/env python3
"""Parse a build directory's Vivado reports into one JSON, and pass or fail the build, stage by stage.

    python3 flow/gates.py designs/<name>/build/<variant> [--json gates.json]

Exit status 0 = every gate passed. The checks are grouped by UltraFast stage
(docs/methodology.md; AMD UG949 v2026.1), and the JSON names the first stage
that failed:

    rtl         report_methodology on the elaborated RTL: no critical warnings
    post_synth  check_timing all zero, methodology and DRC clean (no critical
                warnings, no DRC errors); post-synthesis WNS and the
                post-synthesis report_qor_assessment score are recorded (the
                score as a warning when below 4), not gated
    post_place  WHS > -0.5 ns after placement (large hold violations must be
                fixed before routing); WNS recorded
    post_route  setup, hold and pulse-width slack non-negative with zero totals;
                report_qor_assessment score >= 4 (the QoR gate, after routing);
                no unconstrained endpoints; no DRC errors or critical warnings;
                no critical methodology violations; no critical CDC violations;
                (post_synth also: the structural CDC check, brief 16: no unsafe crossing)
                the exception check (brief 20, flow/exceptions_check.py) after
                synthesis and after routing: no exception ignored or covering no
                path, no XDC message dropping one, no TIMING-29/-46/-47
                the clock-mux check (brief 514, flow/clock_mux_check.py) after synthesis and after routing, for a netlist
                with a clock mux or a LUT on a clock: no LUT on a clock, no modes timed against each other, no real path
                hidden by a clock group or false path, no chain past the cascade ring; what it cannot judge is a warning
                the I/O check (brief 20 part B, flow/io_check.py) after synthesis and
                after routing: no invented delay on a slow port, synchronous
                interfaces (io_interfaces) with -min and -max from the data sheet,
                relative to the right clock, IOB-packed; I/O setup and hold slack,
                the worst paths' uncertainty breakdown and corner, and the
                implementation-only timing margin (timing_margin_ns) recorded
                report_power run for the board's thermal environment with the
                junction at or below 85 C
    bitstream   the bitstream (and, for an ILA build, the .ltx) present

QoR gate (brief 05g): ``post_route_qor_assessment`` (score >= 4 in qor_assessment_route.rpt) is the gate.
The post-synthesis score is a recorded warning (``stages.post_synth.warnings`` and the top-level ``warnings``
list), not a gate: on small designs Vivado's post-synthesis predicted-congestion item reads 3 while the routed
score is 5 (benchmark 06a: 11 of 24 reference designs, all at most 1.2 % of the device, with timing met).

A stage whose reports are absent (an older build) is marked ``ran: false`` and
skipped. The top-level ``gates`` dict keeps the F0A names for the post_route
and bitstream checks and adds the other stages' checks under stage-prefixed
names. Raw tool messages and rule IDs only: no fix hints (the harness stays
neutral).

``parse_utilization``, ``parse_wns`` and ``parse_report_power`` started as copies
of the HW Design Space Agent's parsers (see the attribution comments); the rest
is new here.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

try:
    from flow import predict, version_pin
except ImportError:      # run as a script: flow/ is on sys.path, not the repo
    import predict
    import version_pin

# --- copied and extended from HW_Design_Space_Agent -----------------------------

# From BrendanJamesLynskey/HW_Design_Space_Agent @ 80415c6, scripts/vivado_points.py
# parse_utilization (MIT). Extended: LUT/FF/CARRY4 plus BRAM tiles, DSPs, IOBs,
# BUFGs, LUTRAM, and "Available" for each.
_UTIL_ROWS = {
    "Slice LUTs": "lut", "LUT as Memory": "lutram", "Slice Registers": "ff", "CARRY4": "carry4",
    "Block RAM Tile": "bram_tile", "DSPs": "dsp", "Bonded IOB": "iob", "BUFGCTRL": "bufg",
    # brief 56A: UltraScale+ reports (the K26) name the logic rows "CLB LUTs" and "CLB Registers"; before this their LUT and FF
    # counts read as missing and the resource-sanity gate compared 0 with the prediction
    "CLB LUTs": "lut", "CLB Registers": "ff", "CARRY8": "carry8",
}


def parse_utilization(text: str) -> dict[str, Any]:
    """Used (and available) counts from report_utilization's tables."""
    out: dict[str, Any] = {}
    for label, key in _UTIL_ROWS.items():
        m = re.search(rf"^\|\s*{re.escape(label)}\*?\s*\|\s*([0-9.]+)\s*\|(.*)$", text, re.M)
        if not m:
            continue
        used = float(m.group(1))
        out[key] = int(used) if used.is_integer() else used          # BRAM tiles can be x.5
        cells = [c.strip() for c in m.group(2).split("|")]
        nums = [c for c in cells if re.fullmatch(r"[0-9.]+", c)]
        if len(nums) >= 2:                                           # ... Available | Util%
            out[f"{key}_available"] = int(float(nums[-2]))
    return out


# From BrendanJamesLynskey/HW_Design_Space_Agent @ 80415c6, scripts/vivado_points.py
# parse_wns (MIT). Extended: all twelve columns of the Design Timing Summary
# (setup, hold, pulse width; slack, total, failing and total endpoints).
_TIMING_KEYS = ["wns_ns", "tns_ns", "tns_failing_endpoints", "tns_total_endpoints",
                "whs_ns", "ths_ns", "ths_failing_endpoints", "ths_total_endpoints",
                "wpws_ns", "tpws_ns", "tpws_failing_endpoints", "tpws_total_endpoints"]


def parse_timing_summary(text: str) -> dict[str, Any]:
    """The Design Timing Summary row of report_timing_summary."""
    m = re.search(r"Design Timing Summary.*?WNS\(ns\)[^\n]*\n[ \t]*-+[^\n]*\n[ \t]*(\S[^\n]*)", text, re.S)
    if not m:
        raise ValueError("no Design Timing Summary in report")
    vals = m.group(1).split()
    if len(vals) != len(_TIMING_KEYS):
        raise ValueError(f"Design Timing Summary has {len(vals)} columns, expected {len(_TIMING_KEYS)}")
    out: dict[str, Any] = {}
    for k, v in zip(_TIMING_KEYS, vals):
        # Vivado prints NA when a check has no endpoints (e.g. no hold paths)
        out[k] = None if v == "NA" else (int(v) if k.endswith("endpoints") else float(v))
    out["timing_met"] = "All user specified timing constraints are met." in text
    return out


# Brief 140: clocks that AMD's debug IP creates in its own constraint files carry the names of the IP's cells (the generated clocks of the Debug Bridge's
# TCK divider and soft BSCAN TAP, the debug hub's TCK): name fragments of those cells. A clock of the design's own never has them.
DEBUG_CLOCK = re.compile(r"u_jtag_proc|USE_SOFTBSCAN|U_BSCAN_TAP|BSCANID|dbg_hub|ila_core_inst")
_NUM = r"(?:-?\d+(?:\.\d+)?|NA)"
_ROW8 = rf"((?:{_NUM}\s+){{7}}{_NUM}(?:\s+(?:{_NUM}\s+){{3}}{_NUM})?)\s*$"   # setup and hold columns, then the pulse-width ones when the table has them


def place_hold_by_clock(text: str) -> list[tuple[tuple[str, ...], float | None]]:
    """The hold slack (WHS) of every clock row of the Intra Clock and Inter Clock tables of report_timing_summary: ``((clock,), whs)`` for an
    intra-clock row, ``((from, to), whs)`` for an inter-clock row. Rows with no numbers (a parent clock's heading) are left out."""
    out: list[tuple[tuple[str, ...], float | None]] = []
    for head, tail, n in (("Intra Clock Table", "Inter Clock Table", 1), ("Inter Clock Table", "Other Path Groups Table", 2)):
        a = text.find("| " + head)
        b = text.find("| " + tail, a + 1) if a >= 0 else -1
        if a < 0 or b < 0:
            continue
        rx = re.compile(rf"^\s*" + r"(\S+)\s+" * n + _ROW8, re.M)
        for m in rx.finditer(text[a:b]):
            v = m.group(n + 1).split()[4]
            out.append((tuple(m.group(i) for i in range(1, n + 1)), None if v == "NA" else float(v)))
    return out


def place_hold_split(text: str) -> dict[str, Any] | None:
    """Worst placement-stage hold slack outside and inside AMD debug IP clocks (``DEBUG_CLOCK``), from the clock tables. None when the tables
    cannot be read or their worst row is not the design's WHS (then the gate keeps judging the design-wide WHS)."""
    rows = place_hold_by_clock(text)
    if not rows:
        return None
    whs_all = parse_timing_summary(text)["whs_ns"]
    vals = [v for _, v in rows if v is not None]
    if whs_all is None or not vals or abs(min(vals) - whs_all) > 1e-9:
        return None
    dbg = [(c, v) for c, v in rows if v is not None and any(DEBUG_CLOCK.search(x) for x in c)]
    rest = [v for c, v in rows if v is not None and not any(DEBUG_CLOCK.search(x) for x in c)]
    return {"worst_outside_debug_ip_ns": min(rest) if rest else None,
            "worst_debug_ip_ns": min((v for _, v in dbg), default=None),
            "debug_ip_clocks": sorted({x for c, _ in dbg for x in c if DEBUG_CLOCK.search(x)})}


_HOLD_PATH = re.compile(r"^Slack \(VIOLATED\) :\s+(-[\d.]+)ns  \(arrival time - required time\)\n  Source:\s+(\S+)\n\s+\((.*?)\)?\n(?:.*\n)*?  Destination:\s+(\S+)\n\s+\((.*?)\)?\n"
                        r"(?:.*\n)*?  Logic Levels:\s+\d+\s*(?:\((.*?)\))?", re.M)


def place_hold_at_pins(d: Path, place_text: str) -> tuple[bool, str]:
    """Brief 531: (whether every path below the gate's limit after placement starts or ends at a pin of the device, what stands against it). From flow/hold_paths.tcl's list. A build
    made before that list: from the placement timing summary, when it lists every failing endpoint and each listed path has only the pin's own buffer between
    pin and register, so that no second path can end there unseen."""
    f = d / "hold_paths_place.txt"
    if f.is_file():
        lines = f.read_text(errors="replace").splitlines()
        if "# hold_paths v1" not in lines or "# end" not in lines or any(x.startswith(("ERROR|", "CAP|")) for x in lines):
            return False, "the list of failing hold paths is not complete"
        rows = [x.split("|") for x in lines if x.startswith("PATH|")]
        inside = [r for r in rows if r[1] != "pin" and not float(r[2]) > PLACE_WHS_MIN_NS]      # the gate's own limit, as when no pin path fails
        if inside:
            w = min(inside, key=lambda r: float(r[2]))
            return False, f"{w[3]} to {w[4]} runs inside the device and fails hold by {w[2]} ns"
        return bool(rows), "" if rows else "no failing path is listed"
    total = re.search(r"Design Timing Summary.*?\n\s+-+[ -]*\n\s*(\S[^\n]*)", place_text, re.S)
    rows_ = _HOLD_PATH.findall(place_text)
    n = total.group(1).split()[6] if total and len(total.group(1).split()) > 6 else ""
    if not rows_ or str(len(rows_)) != n or len({r[3] for r in rows_}) != len(rows_):
        return False, f"{len(rows_)} of {n or '?'} failing endpoints are listed"
    for slack, src, src_is, dst, dst_is, logic in rows_:
        if not (src_is.startswith("input port") and logic == "IBUF=1" or dst_is.startswith("output port") and logic == "OBUF=1"):
            return False, f"{src} to {dst} ({slack} ns) is not shown to be a pin's only path"
    return True, ""


def parse_wns(text: str) -> float:
    """WNS (ns) from the Design Timing Summary (the DSE agent's original interface)."""
    wns = parse_timing_summary(text)["wns_ns"]
    if wns is None:
        raise ValueError("WNS is NA")
    return wns


# From BrendanJamesLynskey/HW_Design_Space_Agent @ 80415c6, src/hw_dse/synth/vivado_power.py
# parse_report_power, _w, _decimals (MIT). Unchanged apart from names.
_SUMMARY = {"total_w": "Total On-Chip Power (W)", "dynamic_w": "Dynamic (W)", "static_w": "Device Static (W)"}
_COMPONENTS = {"Clocks": "clocks_w", "Slice Logic": "slice_logic_w", "Signals": "signals_w", "I/O": "io_w"}
_NOT_CORE = {"I/O", "Static Power", "Total", "Device Static", "On-Chip"}


def _decimals(text: str) -> int:
    t = text.strip()
    d = len(t.split(".", 1)[1]) if "." in t else 0
    return d + 1 if t.startswith("<") else d


def _w(text: str) -> float:
    t = text.strip()
    if t.startswith("<"):
        return round(float(t[1:]) / 2, _decimals(t))
    return float(t)


def parse_report_power(text: str) -> dict[str, Any]:
    """Summary and on-chip component rows of a Vivado report_power text report."""
    out: dict[str, Any] = {}
    for key, label in _SUMMARY.items():
        m = re.search(r"^\|\s*" + re.escape(label) + r"\s*\|\s*([<0-9.]+)\s*\|", text, re.M)
        if m:
            out[key] = _w(m.group(1))
    m = re.search(r"^\|\s*Confidence Level\s*\|\s*(\w+)\s*\|", text, re.M)
    out["confidence"] = m.group(1) if m else ""
    sec = text.split("On-Chip Components", 1)[1] if "On-Chip Components" in text else ""
    core, places = 0.0, 0
    for row in re.finditer(r"^\|( *)([A-Za-z/ ]+?)\s*\|\s*([<0-9.]+)\s*\|", sec, re.M):
        if len(row.group(1)) > 1:
            continue
        name, val = row.group(2).strip(), _w(row.group(3))
        places = max(places, _decimals(row.group(3)))
        if name in _COMPONENTS:
            out[_COMPONENTS[name]] = val
        if name not in _NOT_CORE:
            core += val
        if name == "Total":
            break
    if sec:
        out["core_w"] = round(core, places)
    if "dynamic_w" not in out:
        raise ValueError("no 'Dynamic (W)' row: not a report_power summary")
    return out


# --- new in this repo -------------------------------------------------------------

def parse_power_supplies(text: str) -> dict[str, dict[str, float]]:
    """report_power's Power Supply Summary: per supply, its voltage and total/dynamic/static current (A)."""
    sec = text.split("Power Supply Summary", 1)[1] if "Power Supply Summary" in text else ""
    out: dict[str, dict[str, float]] = {}
    for name, v, tot, dyn, sta in re.findall(
            r"^\|\s*(\w+)\s*\|\s*([0-9.]+)\s*\|\s*([<0-9.]+)\s*\|\s*([<0-9.]+)\s*\|\s*([<0-9.]+)\s*\|", sec, re.M):
        out[name.lower()] = {"v": float(v), "total_a": _w(tot), "dynamic_a": _w(dyn), "static_a": _w(sta)}
        if name.lower() == "vccadc":
            break
    return out


def parse_power_environment(text: str) -> dict[str, Any]:
    """Junction temperature and the thermal environment report_power assumed (Summary and Settings)."""
    def row(label: str) -> str | None:
        m = re.search(r"^\|\s*" + re.escape(label) + r"\s*\|\s*(.*?)\s*\|", text, re.M)
        return m.group(1) if m else None

    def num(label: str) -> float | None:
        v = row(label)
        try:
            return float(v) if v is not None else None
        except ValueError:
            return None

    hs = row("Heat Sink")
    return {"junction_c": num("Junction Temperature (C)"), "max_ambient_c": num("Max Ambient (C)"),
            "theta_ja_c_per_w": num("Effective TJA (C/W)"), "ambient_c": num("Ambient Temp (C)"),
            "airflow_lfm": num("Airflow (LFM)"), "heatsink": hs.split()[0] if hs else None,
            "board": row("Board Selection"), "board_layers": row("# of Board Layers")}


def parse_check_timing(text: str) -> dict[str, int]:
    """Counts from check_timing (or the check_timing section of report_timing_summary)."""
    out: dict[str, int] = {}
    for name, n in re.findall(r"^\s*\d+\.\s+checking\s+(\w+)\s+\((\d+)\)", text, re.M):
        out.setdefault(name, int(n))          # the summary list comes first; details repeat it
    if not out:
        raise ValueError("no 'checking <name> (<n>)' lines: not a check_timing report")
    return out


def parse_check_timing_ports(text: str) -> dict[str, list[str]]:
    """The names check_timing -verbose lists under each non-empty check (``no_input_delay``: the input ports,
    ``no_output_delay``: the output ports, ...), from the detail sections (the ones with a dashed rule under the
    heading). Checks whose detail lists no names (a count of pins, say) are left out."""
    out: dict[str, list[str]] = {}
    heads = list(re.finditer(r"^\d+\.\s+checking\s+(\w+)\s+\((\d+)\)\n-+\n", text, re.M))
    for i, m in enumerate(heads):
        if int(m.group(2)) == 0:
            continue
        end = heads[i + 1].start() if i + 1 < len(heads) else len(text)
        names = [ln.strip() for ln in text[m.end():end].splitlines() if ln and not ln[0].isspace() and ln.strip()]
        if names:
            out[m.group(1)] = names
    return out


def parse_rule_table(text: str) -> list[dict[str, Any]]:
    """The REPORT SUMMARY table of report_drc / report_methodology: rule, severity, description, count."""
    rows = []
    for rule, sev, desc, n in re.findall(
            r"^\|\s*([A-Z][A-Z0-9_]*-\d+)\s*\|\s*([A-Za-z ]+?)\s*\|\s*(.*?)\s*\|\s*(\d+)\s*\|\s*$", text, re.M):
        rows.append({"rule": rule, "severity": sev, "description": desc, "count": int(n)})
    if not rows and not re.search(r"(Checks|Violations) found:\s*0", text):
        if "REPORT SUMMARY" not in text:
            raise ValueError("no REPORT SUMMARY: not a DRC or methodology report")
    return rows


def parse_cdc(text: str) -> dict[str, Any]:
    """report_cdc -details: 'All paths are Safely Timed', or the summary rows (ID, severity, count, description)."""
    if "CDC Report" not in text:
        raise ValueError("not a report_cdc report")
    out: dict[str, Any] = {"safely_timed": "All paths are Safely Timed." in text, "rules": []}
    # Summary rows (2025.2 and 2026.1 alike):  CDC-1  Critical      2  1-bit unknown CDC circuitry
    # (the per-crossing detail rows start with a row number, so they do not match)
    for rule, sev, n, desc in re.findall(r"^(CDC-\d+)\s+(Critical|Warning|Info)\s+(\d+)\s+(.*?)\s*$", text, re.M):
        out["rules"].append({"rule": rule, "severity": sev, "count": int(n), "description": desc})
    return out


HUB_OK = ("Max Delay Datapath Only", "Asynchronous Groups", "User Ignored")


def parse_clock_interaction(text: str) -> list[dict[str, str]]:
    """report_clock_interaction rows: {from, to, classification, constraints} (the table is column-aligned, two or more spaces apart)."""
    rows = []
    for line in text.splitlines():
        f = re.split(r"\s{2,}", line.strip())
        if len(f) >= 4 and f[0] and not set(f[0]) <= {"-"} and f[0] != "From Clock" and f[-2] != "Clock-Pair":
            rows.append({"from": f[0], "to": f[1], "classification": f[-2], "constraints": f[-1]})
    return rows


def hub_crossings(rows: list[dict[str, str]]) -> dict[str, Any]:
    """Brief 48. Every clock pair between the debug hub's JTAG clock (a name with dbg_hub and TCK) and another clock must be
    constrained as asynchronous: Max Delay Datapath Only, Asynchronous Groups or User Ignored (plain False Path is accepted too;
    a Partial False Path is not, nor is Timed). Measured on the T1 ILA build, Vivado 2026.1: TCK to sys_clk_pin and back are
    Ignored / Max Delay Datapath Only (WNS +31.34 and +8.63 ns); the build without the hub's properties timed the crossing
    as synchronous (WNS -2.993 ns inside dbg_hub)."""
    def is_hub(n: str) -> bool:
        return "dbg_hub" in n and "TCK" in n
    pairs = [r for r in rows if (is_hub(r["from"]) or is_hub(r["to"])) and r["from"] != r["to"]]
    bad = [r for r in pairs if not (r["constraints"] in ("False Path",) or any(o in r["constraints"] for o in HUB_OK))]
    return {"pairs": len(pairs), "ok": bool(pairs) and not bad, "timed_as_synchronous": [f"{r['from']} -> {r['to']}: {r['constraints']}" for r in bad]}


def parse_qor_assessment(text: str) -> dict[str, Any]:
    """report_qor_assessment: the 1-5 score, its text, the flow guidance and the detail rows marked REVIEW."""
    m = re.search(r"^\|\s*QoR Assessment Score\s*\|\s*(\d)\s*-\s*(.*?)\s*\|", text, re.M)
    if not m:
        raise ValueError("no 'QoR Assessment Score' row: not a report_qor_assessment report")
    # the Flow Guidance row and its continuation rows (empty first cell) in the summary table
    block = re.search(r"^\|\s*Flow Guidance\s*\|.*?(?=^\+-)", text, re.M | re.S)
    guidance = re.findall(r"^\|[^|]*\|\s*(\S[^|]*?)\s*\|\s*$", block.group(0), re.M) if block else []
    review = []
    for name, thr, actual, status in re.findall(
            r"^\|\s*(\*?\s*[A-Za-z][^|]*?)\s*\|\s*([0-9.]*)\s*\|\s*([0-9.]*)\s*\|[^|]*\|[^|]*\|[^|]*\|\s*(REVIEW|OK)\s*\|",
            text, re.M):
        if status == "REVIEW":
            review.append({"name": name.lstrip("* ").strip(), "threshold": thr, "actual": actual,
                           "affects_score": not name.startswith("*")})
    return {"score": int(m.group(1)), "meaning": m.group(2), "flow_guidance": guidance, "review": review}


UNCONSTRAINED_CHECKS = ("no_clock", "unconstrained_internal_endpoints", "no_input_delay", "no_output_delay",
                        "partial_input_delay", "partial_output_delay", "multiple_clock", "loops", "latch_loops")


STAGES = ("rtl", "post_synth", "post_place", "post_route", "bitstream")
QOR_SCORE_MIN = 4          # the post-route gate (brief 05g) and the post-synthesis warning. UG949 ch. 5 "Assessing Post-Synthesis Quality of Results": "Scores of 1 and 2 have no chance
                           # of meeting timing closure and a score of 3 is unlikely to close"; 4 = likely, 5 = will
PLACE_WHS_MIN_NS = -0.5    # UG949 ch. 6 "Pre- and Post-Placement": hold violations of -0.500 ns or more must be fixed
JUNCTION_MAX_C = 85.0      # commercial grade; the power gate flow/hw.py uses the same limit


def forwarded_clock_ports(d: Path, stage: str) -> set[str]:
    """Brief 20 part B: output ports that carry a generated (forwarded) clock, from flow/io_paths.tcl's dump. check_timing
    lists such a port under no_output_delay (fixture I7: an ODDR-forwarded clock with create_generated_clock on the port),
    but a clock output takes no output delay: the outputs are timed against the clock it carries."""
    f = d / f"io_paths_{stage}.txt"
    return forwarded_clock_ports_text(f.read_text(errors="replace")) if f.exists() else set()


def forwarded_clock_ports_text(dump: str) -> set[str]:
    """The ports of a flow/io_paths.tcl dump that are the source of a generated clock."""
    out = set()
    for line in dump.splitlines():
        x = line.split("|")
        if x[0] == "CLOCK" and len(x) >= 7 and x[5] == "1":
            out |= set(x[6].split())
    return out & {x.split("|")[1] for x in dump.splitlines() if x.startswith("PORT|")}


def bounded_async_inputs(d: Path, stage: str) -> set[str]:
    """Brief 518: the input ports that a ``set_max_delay -datapath_only`` bounds and that reach nothing but first stages of synchronisers, from flow/io_paths.tcl's
    INPUT lines. check_timing puts such a port under partial_input_delay, though it has no input delay at all: UG903 gives this command for a path with no timing
    relation, it checks no hold on purpose, and a synchroniser needs none."""
    f = d / f"io_paths_{stage}.txt"
    out = set()
    for line in f.read_text(errors="replace").splitlines() if f.exists() else []:
        x = line.split("|")
        if x[0] == "INPUT" and len(x) == 5 and x[2] != "0" and x[2] == x[3] == x[4]:
            out.add(x[1])
    return out


def _bounded_input_warning(ports: dict[str, list[str]], bounded: set[str], stage: str) -> list[dict[str, Any]]:
    """The inputs the gate lets pass on that ground, named, with what nobody has checked."""
    names = [p for p in ports.get("partial_input_delay", []) if p in bounded]
    return [{"name": "inputs_bounded_not_timed", "stage": stage, "ports": names,
             "note": "taken by a synchroniser and bounded by set_max_delay -datapath_only, so not timed against a clock: right for a signal with no fixed phase. If "
                     "it answers a clock (its own or one this FPGA sends), declare it in io_interfaces so that its timing is judged"}] if names else []


_PLAIN_PORTS = r"\[\s*get_ports\s+(?:\{[^{}$]*\}|[^\s{}$\"-][^\s{}$\"]*)\s*\]"
_DELAY_OPTIONS = re.compile(r"-clock\s+(?:\[\s*get_clocks\s+(?:\{[^{}]*\}|[^\s{}\[\]]+)\s*\]|\{[^{}]*\}|[^\s\[\]{}]+)|-(?:max|min|add_delay|clock_fall)\b")


def _plain_delay(text: str, variables: set[str]) -> bool:
    """True when a ``set_input_delay`` has only the options this reader knows, one value and one object argument whose every name it has read."""
    rest = _DELAY_OPTIONS.sub(" ", re.sub(r"^\s*set_input_delay\b", "", text)).strip()
    m = re.fullmatch(rf"(?:-?[\d.]+|\$\w+|\[\s*expr\s[^\[\]]*\])\s+({_PLAIN_PORTS}|\[\s*all_inputs\s*\]|\$(\w+))", rest)
    return m is not None and (m.group(2) is None or m.group(2) in variables)


def both_delays_given(d: Path, stage: str) -> set[str]:
    """Brief 531: the input ports that have their -max and their -min delay (``set_input_delay`` with neither option gives both) and that check_timing still lists under
    partial_input_delay, because a ``set_max_delay -datapath_only`` takes their hold check away. "Partial" is not true of them. Shown twice: by the XDC's own lines, read
    in order, and by the input delay that Vivado's worst max path and worst min path from the port both carry (flow/io_paths.tcl). A port whose
    delays the reader cannot follow is not in the set."""
    try:
        from flow import io_check
    except ImportError:      # run as a script: flow/ is on sys.path, not the repo
        import io_check
    f = d / f"io_paths_{stage}.txt"
    if not f.exists():
        return set()
    lines = [ln.split("|") for ln in f.read_text(errors="replace").splitlines()]
    bounded = {x[1] for x in lines if x[0] == "INPUT" and len(x) == 5 and x[4] not in ("0", "-1")}
    carried = {k: {x[1] for x in lines if x[0] == "IO" and len(x) >= 7 and x[2] == "in" and x[3] == k and x[6] != ""} for k in ("max", "min")}
    ports = bounded & carried["max"] & carried["min"]
    if not ports:
        return set()
    prep = json.loads((d / "prepare.json").read_text()) if (d / "prepare.json").exists() else {}
    root = Path(__file__).resolve().parents[1]
    files = [f for f in [d / "known_pre.xdc", *(root / x for x in prep.get("files") or [] if str(x).endswith(".xdc")), d / "known_post.xdc"] if f.is_file()]
    texts = [(f.name, re.sub(r"\\[ \t]*\n[ \t]*", " ", f.read_text(errors="replace"))) for f in files]      # a command over several lines is one line
    text = "\n".join(t for _, t in texts)
    if re.search(r"^[ \t]*(?:[^#\n]*[;\[{][ \t]*)?(reset_input_delay|reset_timing|remove_input_delay|source|read_xdc)\b", text, re.M):
        return set()
    delays = [x for x in io_check.parse_xdc_delays(texts)["delays"] if x["dir"] == "in"]
    if len(delays) != len(re.findall(r"^(?![ \t]*#).*?\bset_input_delay\b", text, re.M)):
        return set()              # a delay line this reader did not take as one command
    variables = set(re.findall(rf"^[ \t]*set\s+(\w+)\s+{_PLAIN_PORTS}[ \t]*;?[ \t]*(?:#.*)?$", text, re.M))
    statements = [c.strip() for ln in text.splitlines() if not ln.lstrip().startswith("#") for c in ln.split("#", 1)[0].split(";") if c.strip().startswith("set_input_delay")]
    if not all(x["ports"] and x["clock"] and not re.search(r"[$*?\s]", x["clock"]) for x in delays) or not all(_plain_delay(c, variables) for c in statements):
        return set()              # it may be about any port
    out = set()
    for p in ports:
        mine = [x for x in delays if any(n == "<all_inputs>" or io_check.port_match(n, p) for n in x["ports"])]
        groups: dict[tuple[Any, bool], set[str]] = {}
        clear = bool(mine)
        for x in mine:
            key = (x["clock"], x["fall"])
            clear = clear and (x["add"] or set(groups) <= {key})      # without -add_delay it takes the delays of other clocks and edges away
            groups.setdefault(key, set()).update(x["kinds"])
        if clear and all(k == {"max", "min"} for k in groups.values()):
            out.add(p)
    return out


def _both_delays_warning(ports: dict[str, list[str]], both: set[str], stage: str) -> list[dict[str, Any]]:
    names = [p for p in ports.get("partial_input_delay", []) if p in both]
    return [{"name": "inputs_hold_not_checked", "stage": stage, "ports": names,
             "note": f"{', '.join(names)}: both input delays are given, and set_max_delay -datapath_only on the same pins takes their hold check away. Right for a signal with no fixed phase to "
                     "the clock that samples it. If it answers that clock, remove the bound, so that hold is checked too"}] if names else []


_FALSE_PATH_LIST = re.compile(r"^ There (?:is|are) \d+ (?:input )?ports? with no (?:input|output) delay but user has a false path constraint\b.*$", re.M)


def false_path_ports(text: str, check: str) -> set[str]:
    """Brief 519: the ports check_timing lists under ``check`` (no_input_delay, no_output_delay) with the words "no input delay but user has a false path
    constraint": the section's own second list, not the ports that have no constraint at all."""
    m = re.search(rf"^\d+\.\s+checking\s+{check}\s+\(\d+\)\n-+\n(.*?)(?=^\d+\.\s+checking\s|\Z)", text, re.M | re.S)
    h = _FALSE_PATH_LIST.search(m.group(1)) if m else None
    if not h:
        return set()
    rest = re.split(r"^ There (?:is|are) ", m.group(1)[h.end():], maxsplit=1, flags=re.M)[0]
    return {ln.strip() for ln in rest.splitlines() if ln.strip() and not ln[0].isspace()}


def declared_async_ports(design: Path) -> set[str]:
    """The ports the design itself declares asynchronous (names and ``get_ports`` patterns): ``async: true`` in spec.yaml or build.yaml ``ports``, or listed in an
    ``io_interfaces`` entry of kind asynchronous. A port that is also in an interface of another kind contradicts itself and is not in the set."""
    try:
        from flow import io_check
    except ImportError:      # run as a script: flow/ is on sys.path, not the repo
        import io_check
    ifs, names, _ = io_check.load_interfaces(design / "spec.yaml", design / "build.yaml")

    def ports(i: dict[str, Any]) -> list[str]:
        p = i.get("ports") or []
        return [str(x) for x in ([p] if isinstance(p, str) else p)]
    timed = [p for i in ifs if i.get("kind") != "asynchronous" for p in ports(i)]
    names = names + [p for i in ifs if i.get("kind") == "asynchronous" for p in ports(i)]
    return {n for n in names if not any(_names_port(n, t) or _names_port(t, n) for t in timed)}


def _names_port(pattern: str, port: str) -> bool:
    """A declared name against one port of the netlist: the name itself, a bus by its base name, or a ``get_ports`` pattern."""
    rx = "".join(".*" if c == "*" else re.escape(c) for c in pattern)
    return re.fullmatch(rx + r"(\[\d+\])?", port) is not None


def false_path_inputs(d: Path, stage: str, text: str, design: Path) -> tuple[set[str], dict[str, str]]:
    """Brief 519: (the input pins that may have a false path and no delay, what is missing for each of the others). A pin may when the design declares it asynchronous
    AND the netlist shows every path from it ending at the first stage of a synchroniser (flow/io_paths.tcl's INPUT line). UG949 writes this very line for a pin with
    no timing relation; the netlist, not the comment above the line, is what shows that nothing else reads the pin."""
    fp = false_path_ports(text, "no_input_delay")
    f = d / f"io_paths_{stage}.txt"
    ends = {x[1]: x[2:4] for x in (ln.split("|") for ln in (f.read_text(errors="replace").splitlines() if f.exists() else [])) if x[0] == "INPUT" and len(x) == 5}
    decl = declared_async_ports(design)
    ok: set[str] = set()
    why: dict[str, str] = {}
    for p in sorted(fp):
        named = any(_names_port(n, p) for n in decl)
        n, first = ends.get(p, ("?", "?"))
        if n == "?":
            shown = "the netlist dump does not say what reads it"
        elif first == "-1":
            shown = f"it reaches {n} register or block pins, too many to be a synchroniser"
        elif n == "0":
            shown = "nothing reads it"
        elif n != first:
            shown = (f"of the {n} register or block pins it reaches, {first} are the first stage of a synchroniser: take it into one synchroniser (two or more ASYNC_REG registers in a "
                     "row, only the next stage reading the first) and let the rest of the design read the synchroniser's output. A reset that a reset synchroniser takes on its asynchronous controls is right as it is: "
                     "mark that port async: true in spec.yaml, and the flow writes its constraint")
        else:
            shown = ""
        if named and not shown:
            ok.add(p)
            continue
        ask = "" if named else ("it is not declared asynchronous: if it has no timing relation to any clock, say so in spec.yaml (async: true on the port, with the reason); if it "
                                "answers a clock, give it its input delays instead of the false path")
        why[p] = "; ".join(x for x in (shown, ask) if x)
    return ok, why


def false_path_outputs(text: str, design: Path) -> dict[str, str]:
    """Brief 531: what would answer the finding, for each output that has a false path and no output delay. The rule stays: a false path can hide what a chip with a
    clock needs. The one line that says there is no such chip is named."""
    decl = declared_async_ports(design)
    return {p: ("if a chip with a clock takes this signal, give it its output delays instead of the false path. If nothing at the other end samples it with a clock (a relay, a lamp, "
                f"a serial line), declare that: mark port {p.split('[')[0]} `async: true` in spec.yaml, with the reason, and the flow writes its constraint")
            for p in sorted(false_path_ports(text, "no_output_delay") - false_path_ports(text, "no_input_delay")) if not any(_names_port(n, p) for n in decl)}


def _false_path_warning(ports: set[str], stage: str) -> list[dict[str, Any]]:
    return [{"name": "inputs_false_path_not_timed", "stage": stage, "ports": sorted(ports),
             "note": f"{', '.join(sorted(ports))}: a false path and no input delay, let pass because the design declares the pin asynchronous and only synchronisers read it. Nobody has "
                     "checked that the declaration is true; what the design drives on a two-way pin is not timed either"}] if ports else []


def unloaded_noclock_pins(d: Path) -> set[str]:
    """Brief 140: the output pins in check_timing's post-synthesis no_clock list that drive nothing (flow/build.tcl
    ``fda_unloaded_noclock``: pin direction out, net with no load pin). Nothing can be timed from them, so they are no endpoint."""
    f = d / "no_clock_unloaded_synth.txt"
    return {ln.strip() for ln in f.read_text(errors="replace").splitlines() if ln.strip()} if f.is_file() else set()


def unconstrained_ok(counts: dict[str, int], ports: dict[str, list[str]], fwd: set[str], unloaded: set[str] | frozenset = frozenset(),
                     bounded: set[str] | frozenset = frozenset(), false_in: set[str] | frozenset = frozenset(), false_out: set[str] | frozenset = frozenset()) -> bool:
    """Every check_timing unconstrained count is zero, except no_output_delay entries that are forwarded-clock ports,
    no_clock entries that are output pins with no load (``unloaded``, post-synthesis only), partial_input_delay entries that are
    :func:`bounded_async_inputs` or :func:`both_delays_given`, and the no_input_delay entries of :func:`false_path_inputs` (``false_in``; ``false_out`` is the output side of those of
    them that are two-way pins and have a false path there too)."""
    for k in UNCONSTRAINED_CHECKS:
        n = counts.get(k, 0)
        if k == "no_output_delay" and n and (fwd or false_out):
            n = len([p for p in ports.get(k, []) if p not in fwd and p not in false_out]) if ports.get(k) else n
        if k == "no_input_delay" and n and false_in:
            n = max(0, n - len({p for p in ports.get(k, []) if p in false_in}))
        if k == "no_clock" and n and unloaded:
            n = max(0, n - len([p for p in ports.get(k, []) if p in unloaded]))
        if k == "partial_input_delay" and n and bounded:
            n = max(0, n - len({p for p in ports.get(k, []) if p in bounded}))
        if n:
            return False
    return True


def unconstrained_text(ports: dict[str, list[str]], limit: int = 40) -> str:
    """The ports check_timing lists, one clause per check, in plain form (raw names, no advice)."""
    what = {"no_input_delay": "input ports with no input delay", "no_output_delay": "output ports with no output delay",
            "no_clock": "register pins with no clock", "unconstrained_internal_endpoints": "unconstrained internal endpoints"}
    return "; ".join(f"{what.get(k, k)} ({len(v)}): " + ", ".join(v[:limit]) + (f", ... {len(v) - limit} more" if len(v) > limit else "")
                     for k, v in ports.items())


def _read(d: Path, name: str) -> str:
    p = d / name
    if not p.exists():
        raise FileNotFoundError(f"{p} missing: did the flow reach the reports stage?")
    return p.read_text(errors="replace")


ROUTED_IMPORT_DRC_WAIVED = ("RTSTAT-2", "RTSTAT-3", "RTSTAT-9")


def routed_import_waived(d: Path) -> bool:
    """True when the build read a placed-and-routed checkpoint into a cell (inputs.tcl: ``set netlists {{checkpoint <file> <cell>} ...}``,
    from build.yaml ``netlists:`` of a managed project's ``placed_routed`` component, brief 102)."""
    f = d / "inputs.tcl"
    return f.is_file() and re.search(r"^set netlists \{.*\{checkpoint ", f.read_text(), re.M) is not None


def _n_sev(rows: list[dict[str, Any]], sev: str) -> int:
    return sum(r["count"] for r in rows if r["severity"].lower() == sev.lower())


def _slack_ok(s: float | None, t: float | None) -> bool:
    return s is None or (s >= 0 and (t or 0.0) == 0.0)


def _rule_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    return {"errors": _n_sev(rows, "Error"), "critical_warnings": _n_sev(rows, "Critical Warning"),
            "warnings": _n_sev(rows, "Warning"), "rules": rows}


def _architecture_for(d: Path, architecture: Path | None) -> dict[str, Any] | None:
    """The design's architecture.yaml (``build/<variant>`` -> the design directory), or None for a build that has
    none (a milestone before 05d): the resource gate is then not applied."""
    import yaml
    p = architecture or d.parent.parent / "architecture.yaml"
    try:
        data = yaml.safe_load(p.read_text()) if p.is_file() else None
    except yaml.YAMLError:
        return None
    return data if isinstance(data, dict) and isinstance(data.get("predicted_resources"), dict) else None


def _cdc_structure(d: Path, architecture: Path | None) -> dict[str, Any]:
    """flow/cdc_structure.py on the build's cdc_paths_synth.rpt and cdc_synth.rpt; the design's architecture.yaml
    ``cdc_waivers`` (each ``{cell: <regex>, reason: <text>}``, a reason required) excuse named crossings."""
    import yaml
    try:
        from flow import cdc_structure
    except ImportError:      # run as a script: flow/ is on sys.path, not the repo
        import cdc_structure
    waivers: list[dict[str, str]] = []
    ignored: list[dict[str, str]] = []
    p = architecture or d.parent.parent / "architecture.yaml"
    try:
        data = yaml.safe_load(p.read_text()) if p.is_file() else None
        if isinstance(data, dict):
            waivers = [w for w in (data.get("cdc_waivers") or []) if isinstance(w, dict)]
    except yaml.YAMLError:
        pass
    try:
        from flow import waiver_trust
    except ImportError:      # run as a script: flow/ is on sys.path, not the repo
        import waiver_trust
    waivers, ignored = waiver_trust.filter_list(p.parent, "cdc_waivers", waivers)       # brief 320: an agent-written entry excuses nothing
    r = cdc_structure.evaluate(d / "cdc_paths_synth.rpt", d / "cdc_synth.rpt", waivers)
    if ignored:
        r["ignored_agent_waivers"] = ignored
    return r


def _cdc_margin(d: Path, architecture: Path | None, prep: dict[str, Any]) -> dict[str, Any] | None:
    """flow/cdc_margin.py on a routed build (brief 207); the architecture's ``crossings`` (declared intent) and
    ``mtbf_target_years`` refine it. None when the build has no bus_skew_route.rpt (made before brief 207)."""
    if not (d / "bus_skew_route.rpt").exists():
        return None
    try:
        from flow import cdc_margin
    except ImportError:      # run as a script: flow/ is on sys.path
        import cdc_margin
    arch = _architecture_for(d, architecture) or {}
    try:
        from flow import waiver_trust
    except ImportError:      # run as a script: flow/ is on sys.path, not the repo
        import waiver_trust
    decl = [c for c in (arch.get("crossings") or []) if isinstance(c, dict)]
    p = architecture or d.parent.parent / "architecture.yaml"
    decl, ignored = waiver_trust.filter_list(p.parent, "crossings", decl)       # brief 323: a crossing type the agent added after the baseline loosens no bound
    r = cdc_margin.evaluate(d, crossings=decl, mtbf_target_years=arch.get("mtbf_target_years"), part=str(prep.get("part", "")),
                            mtbf_requirement=_mtbf_requirement(d, prep))
    if ignored:
        r["ignored_agent_crossings"] = ignored
    return r


def _mtbf_requirement(d: Path, prep: dict[str, Any]) -> dict[str, Any] | None:
    """The spec's ``mtbf_requirement`` (brief 251: ``{years, scope, source}``), from the design's spec.yaml; None when the spec has none (the check is then
    advisory against the default target)."""
    import yaml
    root = Path(__file__).resolve().parents[1]
    design = root / prep["design"] if prep.get("design") else d.parent.parent
    try:
        data = yaml.safe_load((design / "spec.yaml").read_text()) if (design / "spec.yaml").is_file() else None
    except (yaml.YAMLError, OSError):
        return None
    r = data.get("mtbf_requirement") if isinstance(data, dict) else None
    try:                       # YAML reads 1e9 (no sign in the exponent) as a string
        return {**r, "years": float(r["years"])} if isinstance(r, dict) and r.get("years") else None
    except (TypeError, ValueError):
        return None


def _gt(d: Path, g: dict[str, bool]) -> dict[str, Any] | None:
    """Brief 56A: flow/gt_gates.py's gates (reference-clock pin and quad, lane pins, line-rate window, user-clock limit, reset
    sequence, timed user clocks, transceiver DRCs) when the build has a gtwizard_ultrascale core; None otherwise. A gate whose data is
    missing for the part is listed under ``not_applicable`` in the result and is not counted."""
    try:
        from flow import gt_gates
    except ImportError:      # run as a script: flow/ is on sys.path, not the repo
        import gt_gates
    try:
        r = gt_gates.evaluate(d)
    except (OSError, ValueError, KeyError) as e:
        g["post_synth_gt_evaluated"] = False
        return {"pass": False, "error": f"{type(e).__name__}: {e}"}
    if r is not None:
        g.update(r["gates"])
    return r


def _oss_netlist(d: Path, g: dict[str, bool]) -> dict[str, Any] | None:
    """Brief 101: gate ``post_synth_oss_netlist_equivalent``. Any flow that changes logic outside Vivado's own synthesis (Yosys,
    direct primitives, RapidWright, hand edits) leaves its netlist under ``oss_netlists/<name>/`` in the build directory, and the
    netlist passes only with a PASS from flow/eqy_gate.py bound to that exact netlist and its RTL. None (no gate) for a build with no
    such netlist."""
    try:
        from flow import eqy_gate
    except ImportError:      # run as a script: flow/ is on sys.path, not the repo
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        from flow import eqy_gate
    r = eqy_gate.evidence(d)
    if r is not None:
        g["post_synth_oss_netlist_equivalent"] = r["pass"]
    return r


def _security(d: Path, g: dict[str, bool]) -> dict[str, Any] | None:
    """Brief 196: flow/security.py's gates (``security_*``, with ``security_profile_met`` for the whole request) for a build that had a
    production_secure request, and ``security_policy_pin`` where a build.yaml request disagreed with the run's pin. None for a build with no request."""
    try:
        from flow import security
    except ImportError:      # run as a script: flow/ is on sys.path, not the repo
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        from flow import security
    try:
        r = security.evaluate(d)
    except (OSError, ValueError, KeyError) as e:
        g["security_profile_met"] = False
        return {"error": f"{type(e).__name__}: {e}"}
    if r is not None:
        g.update(r["gates"])
    return r


def _resets(d: Path, g: dict[str, bool]) -> dict[str, Any] | None:
    """Brief 71: the check suite's ``resets`` check (flow/checks/resets.py: AMD's reset rows and our netlist scan) as gate
    ``post_synth_resets_clean``, the same function the agent's ``check`` tool runs. Only for a build that ran the scan
    (reset_scan_synth.tsv, or reset_scan_synth.not_run.txt when the scan failed); older builds have no such gate."""
    if not (d / "reset_scan_synth.tsv").is_file() and not (d / "reset_scan_synth.not_run.txt").is_file():
        return None
    if (d / "reset_scan_synth.not_run.txt").is_file():
        g["post_synth_resets_clean"] = False
        return {"status": "not_run", "why": (d / "reset_scan_synth.not_run.txt").read_text(errors="replace")[:300], "findings": []}
    root = str(Path(__file__).resolve().parents[1])
    if root not in sys.path:
        sys.path.insert(0, root)
    from flow import checks as C
    r = C.run_one("resets", d.parent.parent, "synth", d.name)
    g["post_synth_resets_clean"] = r["status"] == "pass" and (r.get("parts") or {}).get("netlist") == "ran"
    keep = [f for f in r.get("findings") or [] if f["blocking"] and "waived" not in f]
    return {"status": r["status"], "parts": r.get("parts"), "n_findings": len(keep),
            "findings": [{k: f[k] for k in ("rule", "code", "where", "message", "fix")} for f in keep[:20]],
            "advice": [{k: f[k] for k in ("rule", "code", "where", "message")} for f in r.get("findings") or [] if not f["blocking"] and f["code"].startswith("RST-POL")]}


def _edge(d: Path, g: dict[str, bool], warn: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Brief 500: the two checks at the design's edges (flow/edge_checks.py: asynchronous inputs, and the resets of a crossing's two sides), from the
    ``edge_checks.json`` that flow/run_vivado.sh writes before Vivado runs. A build without the file (an older one) has neither gate, and a check that
    could not judge has no gate either: it is in ``not_judged`` and is a warning, never a pass."""
    p = d / "edge_checks.json"
    if not p.is_file():
        return None
    try:
        r = json.loads(p.read_text())["checks"]
        v_in, v_rst = r["post_synth_async_inputs_synchronised"], r["post_synth_crossing_resets_paired"]
    except (OSError, ValueError, KeyError, TypeError):
        g["post_synth_async_inputs_synchronised"] = g["post_synth_crossing_resets_paired"] = False
        return {"error": "edge_checks.json is unreadable: build again"}
    if v_in["verdict"] in ("pass", "fail"):
        g["post_synth_async_inputs_synchronised"] = v_in["verdict"] == "pass"
    if v_rst["verdict"] in ("pass", "fail"):
        g["post_synth_crossing_resets_paired"] = v_rst["verdict"] == "pass"
    for name, v in r.items():
        for kind, rows in (("not judged", v["not_judged"]), ("note", [n["message"] for n in v["notes"]])):
            if rows:
                warn.append({"name": name, "stage": "post_synth", "meaning": kind, "note": "; ".join(rows[:5]) + (f"; and {len(rows) - 5} more" if len(rows) > 5 else "")})
    return r


def _design_of(d: Path, prep: dict[str, Any]) -> Path:
    root = Path(__file__).resolve().parents[1]
    return root / prep["design"] if prep.get("design") and (root / prep["design"]).is_dir() else d.parent.parent


def _pins(d: Path, stage: str, g: dict[str, bool], warn: list[dict[str, Any]], design: Path) -> dict[str, Any] | None:
    """Brief 515: the two checks at the pins (flow/pin_checks.py), from the ``pin_checks.json`` that flow/run_vivado.sh writes before Vivado runs, and after routing
    from the FPGA's own pin delays (``pin_delays_route.tsv``, flow/pin_delays.tcl). A build without the file has no gate; what could not be judged is a warning
    with what it lacks, never a pass and never a failure by itself."""
    p = d / "pin_checks.json"
    if not p.is_file():
        return None
    root = str(Path(__file__).resolve().parents[1])
    if root not in sys.path:
        sys.path.insert(0, root)
    from flow import pin_checks as PC
    st = {"synth": "post_synth", "route": "post_route"}[stage]
    try:
        rec = json.loads(p.read_text())
        if stage == "synth":
            r = {k: rec["checks"][k] for k in PC.GATES}
        else:
            t, bad = d / "pin_delays_route.tsv", d / "pin_delays_route.not_run.txt"
            why, delays = "the build has no pin_delays_route.tsv: build again", None
            if bad.is_file():
                why = bad.read_text(errors="replace").strip()[:300]
            elif t.is_file():
                try:
                    delays, why = PC.parse_delays(t.read_text(errors="replace")), ""       # the file is there: judge_routed names the pin it lacks
                except ValueError as e:
                    why = str(e)
            r = {PC.READS_ROUTED: PC.judge_routed(rec, delays, design, why)}
    except (OSError, ValueError, KeyError, TypeError):
        if stage == "synth":
            g["post_synth_serial_reads_in_time"] = g["post_synth_pins_driven_cleanly"] = False
        else:
            g["serial_reads_in_time"] = False
        return {"error": "pin_checks.json is unreadable: build again"}
    said = {k: v["verdict"] == "pass" for k, v in r.items() if v["verdict"] in ("pass", "fail")}       # each gate is written by its name: flow/gate_names.py reads the names here
    if "post_synth_serial_reads_in_time" in said:
        g["post_synth_serial_reads_in_time"] = said["post_synth_serial_reads_in_time"]
    if "post_synth_pins_driven_cleanly" in said:
        g["post_synth_pins_driven_cleanly"] = said["post_synth_pins_driven_cleanly"]
    if "serial_reads_in_time" in said:
        g["serial_reads_in_time"] = said["serial_reads_in_time"]
    for name, v in r.items():
        for kind, rows in (("not judged", v["not_judged"]), ("note", [n["message"] for n in v.get("notes") or []])):
            if rows:
                warn.append({"name": name, "stage": st, "meaning": kind, "note": "; ".join(rows[:5]) + (f"; and {len(rows) - 5} more" if len(rows) > 5 else "")})
    return r


def _clock_mux(d: Path, stage: str, g: dict[str, bool], name: str, warn: list[dict[str, Any]]) -> dict[str, Any]:
    """Brief 514: the clock-mux check (brief 208) for one stage (``synth`` or ``route``) into gate ``name``. The verdict is
    ``flow.clock_mux_check.judge``, which the check suite calls too, on the dump and the clock-interaction report flow/build.tcl wrote. Only ``pass`` and
    ``fail`` make a gate. A netlist with no clock mux has none. What could not be judged (no dump, as in every build made before this brief, a cut-off
    dump, no register found on the mux output) has no gate either and is a warning with the reason: never a pass, and never a failure by itself."""
    root = str(Path(__file__).resolve().parents[1])
    if root not in sys.path:
        sys.path.insert(0, root)
    from flow import clock_mux_check as CM
    dump, ci, bad = d / f"clock_mux_{stage}.tsv", d / f"clock_interaction_{stage}.rpt", d / f"clock_mux_{stage}.not_run.txt"
    r = CM.judge(dump.read_text(errors="replace") if dump.is_file() else None, ci.read_text(errors="replace") if ci.is_file() else None)
    why = list(r["not_judged"])
    if bad.is_file():
        why.insert(0, bad.read_text(errors="replace").strip()[:300])
    elif not dump.is_file():
        why = [f"the build has no {dump.name} (made before the build wrote one, or the file was removed): build again to have its clock multiplexers judged"]
    if r["verdict"] in ("pass", "fail"):
        g[name] = r["verdict"] == "pass"
    st = {"synth": "post_synth", "route": "post_route"}[stage]
    if why:
        warn.append({"name": name, "stage": st, "meaning": "not judged", "note": "; ".join(why[:5]) + (f"; and {len(why) - 5} more" if len(why) > 5 else "")})
    warn += [{"name": f["code"], "stage": st, "meaning": "note", "where": f["where"], "note": f["message"]} for f in r["findings"] if not f["blocking"]
             and f["code"] != "CLKMUX-UNTRACED"]                      # an untraced mux is in the "not judged" line
    blocking = [f for f in r["findings"] if f["blocking"]]
    return {"verdict": r["verdict"], "muxes": r["muxes"], "not_judged": why,
            "findings": [{"rule": CM.RULE, "code": f["code"], "where": f["where"], "message": f["message"], "fix": CM.rule_fix()} for f in blocking[:20]]}


def _firmware(d: Path, prep: dict, bit: Path, g: dict[str, bool]) -> dict[str, Any] | None:
    """Brief 337B1: a design with build.yaml ``firmware:`` must have its program in the delivered bitstream (gate
    ``bitstream_holds_firmware``). The evidence: the compiled image (fw/firmware.json), and what flow/build.tcl recorded when
    updatemem wrote it (firmware_embed.txt): the image it read, and the bitstream before and after. The bitstream's contents
    are not read back."""
    if not prep.get("firmware"):
        return None
    g["bitstream_holds_firmware"] = False
    try:
        fw = json.loads((d / "fw" / "firmware.json").read_text())
        emb = dict(ln.split(" ", 1) for ln in (d / "firmware_embed.txt").read_text().splitlines() if " " in ln)
        sha = lambda f: hashlib.sha256(f.read_bytes()).hexdigest()
        problems = []
        if not (sha(d / "fw" / "fw.mem") == fw["mem_sha256"] == emb.get("mem_sha256")):
            problems.append("the image updatemem read is not the image compiled for this build")
        if sha(bit) != emb.get("bit_sha256"):
            problems.append("the bitstream is not the one updatemem wrote")
        if emb.get("bit_sha256") == emb.get("bit_without_sha256"):
            problems.append("updatemem changed nothing: the bitstream holds no program")
    except (OSError, KeyError, ValueError) as e:
        return {"error": f"no program was put into the bitstream ({type(e).__name__}: {e})"}
    g["bitstream_holds_firmware"] = not problems
    return {"elf_sha256": fw["elf_sha256"], "image_sha256": fw["image_sha256"], "used_bytes": fw["used_bytes"],
            "memory_bytes": fw["memory_bytes"], "processor": emb.get("proc"), **({"problems": problems} if problems else {})}


def _exceptions(d: Path, stage: str, strict: bool, g: dict[str, bool], name: str) -> dict[str, Any] | None:
    """Brief 20: flow/exceptions_check.py for one stage (``synth`` or ``route``) into gate ``name``. A build of this flow
    version (``strict``) that lacks the reports fails it; an older build without them skips it."""
    try:
        from flow import exceptions_check
    except ImportError:      # run as a script: flow/ is on sys.path, not the repo
        import exceptions_check
    if not (d / f"exceptions_{stage}.rpt").exists():
        if strict:
            g[name] = False
            return {"pass": False, "missing_report": f"exceptions_{stage}.rpt"}
        return None
    try:
        r = exceptions_check.evaluate(d, stage)
    except (OSError, ValueError) as e:
        g[name] = False
        return {"pass": False, "error": f"{type(e).__name__}: {e}"}
    g[name] = r["pass"]
    return r


def _no_path_warnings(r: dict[str, Any] | None, stage: str) -> list[dict[str, Any]]:
    """The flow's own lines that cover no path, as recorded warnings, where something may be missing: the ports it false-pathed (brief 379), and a
    direction between two clocks with a declared crossing the netlist does not have (brief 504; also when the build does not record what is declared)."""
    info = (r or {}).get("info", [])
    return ([{"name": "slow_port_no_path", "stage": stage, "ports": i["ports"], "note": i["note"]} for i in info if i["rule"] == "EXC-IGNORED-FLOW-SLOW-PORT"]
            + [{"name": "declared_crossing_no_path", "stage": stage, "declared": i["declared"], "note": i["note"]} for i in info
               if i["rule"] == "EXC-IGNORED-FLOW-PAIR-NO-PATH" and i["declared"] != []])


def _io(d: Path, stage: str, strict: bool, g: dict[str, bool], name: str) -> dict[str, Any] | None:
    """Brief 20 part B: flow/io_check.py for one stage (``synth`` or ``route``) into gate ``name``. The interfaces come
    from the design's spec.yaml / build.yaml ``io_interfaces``, the slow ports from the board's ``slow_ports``. A build
    of this flow version (``strict``) without the dump fails the gate; an older build skips it."""
    try:
        from flow import io_check
    except ImportError:      # run as a script: flow/ is on sys.path, not the repo
        import io_check
    import yaml
    if not (d / f"io_paths_{stage}.txt").exists():
        if strict and (d / f"exceptions_{stage}.rpt").exists():
            g[name] = False
            return {"pass": False, "missing_report": f"io_paths_{stage}.txt"}
        return None
    prep = json.loads((d / "prepare.json").read_text()) if (d / "prepare.json").exists() else {}
    root = Path(__file__).resolve().parents[1]
    design = root / prep["design"] if prep.get("design") else d.parent.parent
    ifs, asy, errs = io_check.load_interfaces(design / "spec.yaml", design / "build.yaml")
    slow = None
    board = prep.get("board")
    bdata: dict[str, Any] = {}
    if board and (root / "boards" / board / "board.yaml").is_file():
        bdata = yaml.safe_load((root / "boards" / board / "board.yaml").read_text()) or {}
        slow = bdata.get("slow_ports")
    try:
        r = io_check.evaluate(d, stage, None, ifs, asy, slow)
    except (OSError, ValueError) as e:
        g[name] = False
        return {"pass": False, "error": f"{type(e).__name__}: {e}"}
    for e in errs:
        r["failures"].append({"rule": "IO-INTERFACES", "file": None, "line": None, "text": None, "message": e})
        r["pass"] = False
    # a published input jitter for the board clock and no set_input_jitter: a warning (never a made-up number)
    ij = (bdata.get("clock") or {}).get("input_jitter_ns")
    if ij is not None and stage == "route":
        bc = [c for c, v in (r.get("clocks") or {}).items() if (bdata.get("clock") or {}).get("port") in (v.get("source") or "")]
        if bc and not any((r["clocks"][c].get("input_jitter") or 0) > 0 for c in bc):
            r.setdefault("warnings", []).append({"name": "board_clock_input_jitter", "stage": "post_route",
                                                 "clock": bc[0], "published_ns": ij,
                                                 "note": "the board's oscillator jitter is published; no set_input_jitter"})
    g[name] = r["pass"]
    return r


def _constraint_scope(d: Path, prep: dict[str, Any], drc: list[dict[str, Any]], g: dict[str, bool]) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    """Brief 105A (flow/constraint_gates.py). Adds gate ``config_voltage_declared`` for a board whose configuration voltage is confirmed
    (CFGBVS-1/2 in report_drc fail it); returns the verdict record and the advisory warnings (a CFGBVS value the board file does not
    share, and every blanket asynchronous clock group). Never raises: a missing report is no finding."""
    try:
        from flow import constraint_gates as CG
    except ImportError:      # run as a script: flow/ is on sys.path, not the repo
        import constraint_gates as CG
    root = Path(__file__).resolve().parents[1]
    try:
        cfg = CG.board_config(prep.get("board"), root)
    except Exception:       # an unreadable board file: no board gate (a confirmed voltage cannot be shown), never a crash
        cfg = None
    info = None
    warn: list[dict[str, Any]] = []
    xdcs = [root / f for f in prep.get("files", []) if f.endswith(".xdc")]
    if cfg and cfg["confirmed"]:
        info = CG.cfgbvs_verdict(drc, cfg)
        g["config_voltage_declared"] = info["ok"]
        for m in CG.cfgbvs_mismatch(cfg, CG.xdc_declared(xdcs)):
            warn.append({"name": "config_voltage_differs_from_board", "stage": "post_route", "note": m})
    elif cfg:
        info = CG.cfgbvs_verdict(drc, cfg)      # advisory: the voltage is not confirmed for this board
    ci = d / "clock_interaction_route.rpt"
    texts = []
    for x in xdcs:
        try:
            texts.append(x.read_text(errors="replace"))
        except OSError:
            pass
    try:
        async_f = CG.async_group_findings(ci.read_text(errors="replace") if ci.is_file() else "", texts)
    except Exception:       # advisory only: a report that cannot be read is no finding
        async_f = []
    for f in async_f:
        warn.append({"name": "async_clock_groups_review", "stage": "post_route", "code": f["code"], "where": f["where"], "note": f["message"]})
    return info, warn


def _iob_packing(d: Path, prep: dict[str, Any], strict: bool, g: dict[str, bool]) -> dict[str, Any] | None:
    """Brief 129 (flow/iob_check.py). Adds gate ``iob_packed`` when the design marks a register ``IOB TRUE`` (on the register or its
    port) or declares an interface ``iob: true``: such a register that is not in the I/O block fails it, with the cell and the reason
    (Vivado's own critical warning when the log has one). A design that marks nothing gets no gate and no record, so its gates do not
    change. Advice (an unmarked register next to a synchronous interface's pin) is returned as warnings, never a gate. Never raises."""
    try:
        from flow import iob_check, io_check
    except ImportError:      # run as a script: flow/ is on sys.path, not the repo
        import iob_check
        import io_check
    f = d / "iob_route.txt"
    if not f.exists():
        return None         # a build from before brief 129 (or one that never routed): no dump, no gate
    root = Path(__file__).resolve().parents[1]
    design = root / prep["design"] if prep.get("design") else d.parent.parent
    try:
        ifs, _asy, _errs = io_check.load_interfaces(design / "spec.yaml", design / "build.yaml")
        text = f.read_text(errors="replace")
        if not iob_check.applies(text, ifs) and not [i for i in ifs if i.get("kind") not in ("asynchronous", "sampled_read") and i.get("iob") is not False]:
            return None
        log = d / "vivado.log"
        r = iob_check.evaluate(text, log.read_text(errors="replace") if log.is_file() else "", ifs)
    except (OSError, ValueError) as e:
        g["iob_packed"] = False
        return {"pass": False, "error": f"{type(e).__name__}: {e}"}
    if iob_check.applies(text, ifs):
        g["iob_packed"] = r["pass"]
    r["warnings"] = [{"name": "iob_register_advice", "stage": "post_route", "code": x["code"], "where": x["where"], "note": x["message"]}
                     for x in r["findings"] if not x["blocking"]]
    return r


def _margin(d: Path) -> dict[str, Any] | None:
    """Brief 20 part B: the implementation-only setup margin (timing_margin.txt from flow/build.tcl) and the placed WNS
    with and without it. Sign-off (timing_summary.rpt) is after its removal."""
    f = d / "timing_margin.txt"
    if not f.exists():
        return None
    kv = dict(line.split(" ", 1) for line in f.read_text().splitlines() if " " in line)
    out: dict[str, Any] = {"margin_ns": float(kv.get("margin_ns", 0)), "clocks": kv.get("clocks", "").split()}
    for k, n in (("place_wns_with_margin_ns", "timing_summary_place.rpt"),
                 ("place_wns_without_margin_ns", "timing_summary_place_nomargin.rpt")):
        if (d / n).exists():
            try:
                out[k] = parse_timing_summary(_read(d, n))["wns_ns"]
            except ValueError:
                out[k] = None
    return out


def _place_directive(d: Path) -> str | None:
    """Brief 299: the ``place_design -directive`` the build used (place_directive.txt from flow/build.tcl), None for the plain command."""
    f = d / "place_directive.txt"
    if not f.exists():
        return None
    parts = f.read_text().split()
    return parts[1] if len(parts) > 1 else None


def evaluate(build_dir: Path, architecture: Path | None = None) -> dict[str, Any]:
    d = build_dir
    prep = json.loads((d / "prepare.json").read_text()) if (d / "prepare.json").exists() else {}
    top = prep.get("top") or next((p.stem for p in d.glob("*.bit")), "")
    variant = prep.get("variant", "base")
    stages: dict[str, dict[str, Any]] = {}
    # QR1: a build made by this flow (run_vivado.sh writes run.json before the gates run) always writes the reports below;
    # for such a build a missing one FAILS its gate instead of skipping it (a deleted report was a gate that vanished).
    # A directory without run.json (an older build, a hand-made fixture) keeps the old "absent = not run" behaviour.
    strict = (d / "run.json").exists()

    # --- rtl: methodology DRCs on the elaborated design (UG949 ch. 3 "Running RTL DRCs") ---
    if (d / "methodology_rtl.rpt").exists():
        meth_rtl = parse_rule_table(_read(d, "methodology_rtl.rpt"))
        stages["rtl"] = {"ran": True, "gates": {"rtl_methodology_no_critical": _n_sev(meth_rtl, "Critical Warning") == 0},
                         "methodology": _rule_summary(meth_rtl)}
    elif strict and (d / "timing_summary_synth.rpt").exists():
        stages["rtl"] = {"ran": True, "gates": {"rtl_methodology_no_critical": False}, "missing_report": "methodology_rtl.rpt"}
    else:
        stages["rtl"] = {"ran": False, "gates": {}}

    # --- post_synth: UG949 ch. 5 "Moving Past Synthesis" ---
    if (d / "timing_summary_synth.rpt").exists():
        t_s = parse_timing_summary(_read(d, "timing_summary_synth.rpt"))
        c_s_text = _read(d, "check_timing_synth.rpt")
        c_s = parse_check_timing(c_s_text)
        m_s = parse_rule_table(_read(d, "methodology_synth.rpt"))
        d_s = parse_rule_table(_read(d, "drc_synth.rpt"))
        # brief 102 stage 2: a placed-and-routed block imported with read_checkpoint -cell is routed at the synthesis stage, so report_drc says its
        # nets are partially routed and their terminals unplaced until the rest is placed; that is the supplier's work, not a fault (waived here for
        # these rules only; the post-route DRC, which has no such waiver, still runs on the finished design)
        d_s_gated = [r for r in d_s if not (routed_import_waived(d) and r["rule"] in ROUTED_IMPORT_DRC_WAIVED)]
        q_s = parse_qor_assessment(_read(d, "qor_assessment_synth.rpt")) if (d / "qor_assessment_synth.rpt").exists() else None
        fp_in, fp_why = false_path_inputs(d, "synth", c_s_text, _design_of(d, prep))      # brief 519
        both = both_delays_given(d, "synth")      # brief 531
        g = {"post_synth_no_unconstrained_endpoints": unconstrained_ok(c_s, parse_check_timing_ports(c_s_text),
                                                                       forwarded_clock_ports(d, "synth"), unloaded_noclock_pins(d),
                                                                       bounded_async_inputs(d, "synth") | both, fp_in, fp_in & false_path_ports(c_s_text, "no_output_delay")),
             "post_synth_methodology_no_critical": _n_sev(m_s, "Critical Warning") == 0,
             "post_synth_drc_clean": _n_sev(d_s_gated, "Error") == 0 and _n_sev(d_s_gated, "Critical Warning") == 0}
        warn: list[dict[str, Any]] = _bounded_input_warning(parse_check_timing_ports(c_s_text), bounded_async_inputs(d, "synth"), "post_synth") \
            + _both_delays_warning(parse_check_timing_ports(c_s_text), both - bounded_async_inputs(d, "synth"), "post_synth") \
            + _false_path_warning(fp_in, "post_synth")
        if q_s is not None and q_s["score"] < QOR_SCORE_MIN:      # a warning, not a gate (docstring: QoR gate)
            warn.append({"name": "post_synth_qor_assessment", "stage": "post_synth", "score": q_s["score"], "min": QOR_SCORE_MIN,
                         "meaning": q_s["meaning"],
                         "note": "post-synthesis score is a prediction; the gate is the post-route score"})
        cdc_s = parse_cdc(_read(d, "cdc_synth.rpt")) if (d / "cdc_synth.rpt").exists() else None
        if cdc_s is None and strict:
            g["post_synth_cdc_no_critical"] = False
        if cdc_s is not None:              # design standard STD-CDC-02 (brief 05d): report_cdc at post-synthesis
            g["post_synth_cdc_no_critical"] = sum(r["count"] for r in cdc_s["rules"] if r["severity"] == "Critical") == 0
        # brief 16: the structural CDC check (flow/cdc_structure.py) on every asynchronous crossing of the netlist, of every
        # severity; report_cdc alone passes a bus crossed bit by bit, reconverging synchronisers and a bit sampled twice
        cdc_struct = None
        if (d / "cdc_paths_synth.rpt").exists():
            try:
                cdc_struct = _cdc_structure(d, architecture)
                g["post_synth_cdc_structure_clean"] = cdc_struct["pass"]
            except ValueError:
                g["post_synth_cdc_structure_clean"] = False
        elif strict:
            g["post_synth_cdc_structure_clean"] = False
        exc_s = _exceptions(d, "synth", strict, g, "post_synth_exceptions_clean")
        warn = warn + _no_path_warnings(exc_s, "post_synth")
        io_s = _io(d, "synth", strict, g, "post_synth_io_constraints_clean")
        warn += (io_s or {}).get("warnings", [])
        gt_s = _gt(d, g)                   # brief 56A: the GT gates, only for a design with a GT Wizard core
        rst_s = _resets(d, g)              # brief 71: the reset check, for a build made with the reset scan
        warn += [{"name": "resets_advice", "stage": "post_synth", "code": f["code"], "where": f["where"], "note": f["message"]} for f in (rst_s or {}).get("advice", [])]
        edge_s = _edge(d, g, warn)         # brief 500: asynchronous inputs, and the resets of both sides of a crossing
        pin_s = _pins(d, "synth", g, warn, _design_of(d, prep))      # brief 515: reads that answer a clock this FPGA sends, and pins driven cleanly
        cmx_s = _clock_mux(d, "synth", g, "post_synth_clock_mux_clean", warn)      # brief 514
        oss_s = _oss_netlist(d, g)         # brief 101: a netlist written outside Vivado's synthesis must have passed eqy
        util_s = parse_utilization(_read(d, "utilization_synth.rpt")) if (d / "utilization_synth.rpt").exists() else {}
        arch = _architecture_for(d, architecture)
        sanity = None
        if arch is not None and util_s:    # resource sanity gate (brief 05d, Taylor addition 4)
            try:
                from flow.architecture import resource_check
            except ImportError:      # run as a script: flow/ is on sys.path, not the repo
                from architecture import resource_check
            sanity = resource_check(util_s, arch)
            g["post_synth_resources_in_range"] = sanity["pass"]
        stages["post_synth"] = {"ran": True, "gates": g, "warnings": warn, "timing": t_s, "check_timing": c_s,
                                "unconstrained_ports": parse_check_timing_ports(c_s_text), "false_path_inputs": fp_why, "false_path_outputs": false_path_outputs(c_s_text, _design_of(d, prep)),
                                "methodology": _rule_summary(m_s), "drc": _rule_summary(d_s), "qor_assessment": q_s,
                                "cdc": cdc_s, "cdc_structure": cdc_struct, "exceptions": exc_s, "io_timing": io_s,
                                "gt": gt_s, "resets": rst_s, "edge": edge_s, "pins": pin_s, "clock_mux": cmx_s, "oss_netlist": oss_s, "resource_sanity": sanity,
                                "utilization": util_s}
    else:
        stages["post_synth"] = {"ran": False, "gates": {}}

    # --- post_place: UG949 ch. 6 "Pre- and Post-Placement" ---
    if (d / "timing_summary_place.rpt").exists():
        place_text = _read(d, "timing_summary_place.rpt")
        t_p = parse_timing_summary(place_text)
        whs = t_p["whs_ns"]
        # brief 140: a build with the Debug Bridge's soft BSCAN has debug-IP clocks whose placement-stage hold slack is a clock-tree estimate (the TCK reaches
        # the debug hub through a second BUFGCE the hub puts in series: 3 ns of clock skew before routing, closed by the router). Those clock rows are
        # judged after routing (post_route_hold); the rest of the design keeps the -0.5 ns limit here. The split is recorded; any other clock row counts.
        split = place_hold_split(place_text)
        gated = whs
        if split is not None and split["worst_debug_ip_ns"] is not None:
            gated = split["worst_outside_debug_ip_ns"]
        stages["post_place"] = {"ran": True, "gates": {"post_place_hold": gated is None or gated > PLACE_WHS_MIN_NS}, "timing": t_p}
        if gated is whs and not stages["post_place"]["gates"]["post_place_hold"] and (d / "timing_summary.rpt").exists():
            # brief 531: at a pin the clock's own way in is an estimate until it is routed, and the router adds the delay that hold needs. When routing has closed it, and nothing
            # inside the device is below the limit, the placement figure is a warning. Not routed yet: a stop, as before
            final = parse_timing_summary(_read(d, "timing_summary.rpt"))
            at_pins, against = place_hold_at_pins(d, place_text)
            if final["whs_ns"] is not None and _slack_ok(final["whs_ns"], final["ths_ns"]) and at_pins:
                stages["post_place"]["gates"]["post_place_hold"] = True
                stages["post_place"]["warnings"] = [{"name": "post_place_hold_closed_by_routing", "stage": "post_place", "place_whs_ns": whs, "route_whs_ns": final["whs_ns"],
                                   "note": f"hold slack {whs} ns after placement, {final['whs_ns']} ns after routing. Every path below the limit starts or ends at a pin; the router added the "
                                           "delay. A large figure can mean that the clock comes in at a pin without a dedicated clock route"}]
            elif against:
                stages["post_place"]["hold_at_pins"] = against
        if split is not None and split["worst_debug_ip_ns"] is not None:
            stages["post_place"]["hold_debug_ip"] = {**split, "judged_after_routing": "post_route_hold"}
    else:
        stages["post_place"] = {"ran": False, "gates": {}}

    # --- post_route and bitstream: only if the flow got that far (a stage-limited build, brief 05a, stops earlier) ---
    routed = (d / "timing_summary.rpt").exists()
    timing = checks = util = power = env = None
    drc = meth = []
    cdc = None
    if not routed:
        stages["post_route"] = {"ran": False, "gates": {}}
        stages["bitstream"] = {"ran": False, "gates": {}}
    else:
        # --- post_route: the closure checks (UG949 ch. 6) ---
        timing = parse_timing_summary(_read(d, "timing_summary.rpt"))
        checks_text = _read(d, "check_timing.rpt")
        checks = parse_check_timing(checks_text)
        util = parse_utilization(_read(d, "utilization.rpt"))
        drc = parse_rule_table(_read(d, "drc.rpt"))
        meth = parse_rule_table(_read(d, "methodology.rpt"))
        cdc = parse_cdc(_read(d, "cdc.rpt"))
        power_text = _read(d, "power.rpt")
        power = parse_report_power(power_text)
        env = parse_power_environment(power_text)
        q_r = parse_qor_assessment(_read(d, "qor_assessment_route.rpt")) if (d / "qor_assessment_route.rpt").exists() else None
        fp_in, fp_why = false_path_inputs(d, "route", checks_text, _design_of(d, prep))      # brief 519
        both = both_delays_given(d, "route")      # brief 531
        route_gates = {
            "setup": _slack_ok(timing["wns_ns"], timing["tns_ns"]),
            "hold": _slack_ok(timing["whs_ns"], timing["ths_ns"]),
            "pulse_width": _slack_ok(timing["wpws_ns"], timing["tpws_ns"]),
            "no_unconstrained_endpoints": unconstrained_ok(checks, parse_check_timing_ports(checks_text),
                                                           forwarded_clock_ports(d, "route"), bounded=bounded_async_inputs(d, "route") | both,
                                                           false_in=fp_in, false_out=fp_in & false_path_ports(checks_text, "no_output_delay")),
            # NSTD-1/UCIO-1 are critical warnings in report_drc but errors at write_bitstream
            "drc_clean": _n_sev(drc, "Error") == 0 and _n_sev(drc, "Critical Warning") == 0,
            "methodology_no_critical": _n_sev(meth, "Critical Warning") == 0,
            "cdc_no_critical": sum(r["count"] for r in cdc["rules"] if r["severity"] == "Critical") == 0,
        }
        qor_na = (d / "qor_unavailable_route.txt").exists()   # brief 48: Vivado 2026.1 on the Basic licence tier cannot run it
        if q_r is not None:        # the QoR gate (brief 05g): judged after routing, from qor_assessment_route.rpt
            route_gates["post_route_qor_assessment"] = q_r["score"] >= QOR_SCORE_MIN
        elif qor_na:
            q_r = {"available": False, "reason": "report_qor_assessment needs a licence tier above Basic (Implflow 47-2944); "
                                                 "the QoR gate is not judged"}
        elif strict:
            route_gates["post_route_qor_assessment"] = False
        # UG949 ch. 6 "Power Closure": the junction temperature must fit the thermal budget, computed for the
        # board's own environment (still air, no heat sink: flow/build.tcl applies boards/<board>/board.yaml)
        if (d / "methodology_rtl.rpt").exists() or strict:      # a build of this flow version: the environment is set
            route_gates["power_junction_ok"] = (env["airflow_lfm"] == 0 and env["heatsink"] == "none"
                                                and env["junction_c"] is not None and env["junction_c"] <= JUNCTION_MAX_C)
        # brief 105A: CFGBVS-1/2 are gate failures on a board whose configuration voltage is confirmed in its board file (advisory elsewhere);
        # blanket set_clock_groups -asynchronous is an advisory flag for owner review (a warning, never a gate)
        cfg_info, cfg_warn = _constraint_scope(d, prep, drc, route_gates)
        ci = d / "clock_interaction_route.rpt"
        if (d / "probe_nets.txt").exists():      # an ILA that is an IP (brief 48): the hub's JTAG crossing must be constrained as asynchronous
            hub = hub_crossings(parse_clock_interaction(_read(d, "clock_interaction_route.rpt")) if ci.exists() else [])
            route_gates["ila_hub_crossing_async"] = hub["ok"]
            hub_info = hub
        else:
            hub_info = None
        # brief 207: clock-crossing margins (flow/cdc_margin.py): a bus-skew violation is a gate failure (UG906 p. 162); missing
        # bus-skew coverage and a loose datapath-only value are warnings until the skew is unexpectedly large (above 10 x the bound, brief 246: then a gate);
        # a missing or low MTBF and high user uncertainty stay warnings
        cdcm = _cdc_margin(d, architecture, prep)
        if cdcm is not None and cdcm["evaluated"]:
            route_gates["post_route_bus_skew_met"] = cdcm["pass"]
        exc_r = _exceptions(d, "route", strict, route_gates, "exceptions_clean")
        cfg_warn = cfg_warn + _no_path_warnings(exc_r, "post_route")
        pin_r = _pins(d, "route", route_gates, cfg_warn, _design_of(d, prep))      # brief 515
        cmx_r = _clock_mux(d, "route", route_gates, "clock_mux_clean", cfg_warn)      # brief 514
        io_r = _io(d, "route", strict, route_gates, "io_timing_clean")
        iob_r = _iob_packing(d, prep, strict, route_gates)
        stages["post_route"] = {"ran": True, "gates": route_gates, "qor_assessment": q_r, "exceptions": exc_r,
                                "io_timing": io_r, "timing_margin": _margin(d), "place_directive": _place_directive(d), "ila_hub_crossing": hub_info,
                                "config_voltage": cfg_info,
                                **({"iob_packing": iob_r} if iob_r is not None else {}),
                                "cdc_margin": cdcm, "pins": pin_r, "clock_mux": cmx_r,
                                "warnings": _bounded_input_warning(parse_check_timing_ports(checks_text), bounded_async_inputs(d, "route"), "post_route")
                                + _both_delays_warning(parse_check_timing_ports(checks_text), both - bounded_async_inputs(d, "route"), "post_route")
                                + _false_path_warning(fp_in, "post_route") + (io_r or {}).get("warnings", []) + cfg_warn + (iob_r or {}).get("warnings", [])
                                + [{"name": f["code"], "stage": "post_route", **f} for f in (cdcm or {}).get("findings", [])
                                   if f["level"] == "advisory"],
                                "unconstrained_ports": parse_check_timing_ports(checks_text), "false_path_inputs": fp_why,
                                "false_path_outputs": false_path_outputs(checks_text, _design_of(d, prep))}

        # --- bitstream ---
        bit = d / f"{top}.bit"
        ltx = d / f"{top}.ltx"
        bit_gates = {"bitstream_present": bit.exists() and bit.stat().st_size > 0}
        if variant == "ila":
            bit_gates["debug_probes_present"] = ltx.exists() and ltx.stat().st_size > 0
        stages["bitstream"] = {"ran": True, "gates": bit_gates}
        fwr = _firmware(d, prep, bit, bit_gates)  # brief 337B1: None for a build without build.yaml firmware:
        if fwr is not None:
            stages["bitstream"]["firmware"] = fwr
        sec = _security(d, bit_gates)             # brief 196: production_secure, from what Vivado wrote (None for an ordinary build)
        if sec is not None:
            stages["bitstream"]["security"] = sec

    gates: dict[str, bool] = {}
    warnings: list[dict[str, Any]] = []
    first_failed = None
    for name in STAGES:
        st = stages[name]
        warnings.extend(st.get("warnings", []))
        st["pass"] = all(st["gates"].values()) if st["ran"] else None
        gates.update(st["gates"])
        if st["ran"] and not st["pass"] and first_failed is None:
            first_failed = name
    return {
        "build_dir": str(d),
        **version_pin.record(d, json.loads((d / "run.json").read_text()) if strict else None),
        "top": top,
        "variant": variant,
        "pass": bool(gates) and all(gates.values()),   # nothing ran is not a pass
        "first_failed_stage": first_failed,
        "gates": gates,
        "warnings": warnings,
        "stages": stages,
        "timing": timing,
        "check_timing": checks,
        "utilization": util,
        "drc": _rule_summary(drc) if routed else None,
        "methodology": _rule_summary(meth) if routed else None,
        "cdc": cdc,
        "power": power,
        "power_environment": env,
        **_power_saif_evidence(d),
        "bitstream": {"file": bit.name, "bytes": bit.stat().st_size if bit.exists() else 0} if routed else None,
        "build_stamp": prep.get("build_stamp"),
        "sources_sha256": prep.get("sources_sha256"),
        **_xprobe_evidence(d),
    }


def _power_saif_evidence(d: Path) -> dict[str, Any]:
    """Brief 266: the SAIF power record (``flow/power_saif.py``) and the low-power lever list (``flow/power_levers.py``) of this build when they were made, else no key (so a build without one
    changes no result and no golden request). Evidence only; the closure loop judges the SAIF goals on it."""
    out: dict[str, Any] = {}
    for key, name in (("power_saif", "power_saif.json"), ("power_levers", "power_levers.json")):
        f = d / name
        if f.is_file():
            try:
                out[key] = json.loads(f.read_text())
            except ValueError:
                pass
    return out


def _xprobe_evidence(d: Path) -> dict[str, Any]:
    """Evidence only (brief 18): the cross-probe summary when the build ran with FDA_XPROBE=1; no gate reads it, and a
    build without xprobe.json gets no extra key (so the results and the golden requests do not change)."""
    f = d / "xprobe.json"
    if not f.is_file():
        return {}
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import xprobe
        return {"xprobe": xprobe.summary(json.loads(f.read_text()))}
    except (OSError, ValueError, KeyError, ImportError) as e:
        return {"xprobe": {"error": f"{type(e).__name__}: {e}"}}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("build_dir", type=Path)
    ap.add_argument("--json", type=Path, help="write the result here")
    ap.add_argument("--architecture", type=Path, help="architecture.yaml (default: the design's, two levels up)")
    a = ap.parse_args(argv)
    try:
        r = evaluate(a.build_dir, a.architecture)
    except (OSError, KeyError, ValueError, TypeError) as e:       # no reports to read: a failed gate, not a traceback
        print(f"gates: {a.build_dir.name}: FAIL: no usable build reports ({type(e).__name__}: {e}); the build did not "
              f"complete, read the build output")
        if a.json:
            a.json.parent.mkdir(parents=True, exist_ok=True)
            a.json.write_text(json.dumps({"pass": False, "stages": {}, "first_failed_stage": None,
                                          "error": f"{type(e).__name__}: {e}"}, indent=2) + "\n")
        return 1
    if a.json:
        a.json.parent.mkdir(parents=True, exist_ok=True)
        a.json.write_text(json.dumps(r, indent=2) + "\n")
    predict.shadow(a.build_dir, r)          # brief 177: shadow-mode prediction per stage; never changes a gate
    t, u = r["timing"] or {}, r["utilization"] or {}
    if (n := version_pin.note(r)):
        print(f"gates: {n}")
    print(f"gates: {r['top']} ({r['variant']}): {'PASS' if r['pass'] else 'FAIL'}  "
          f"WNS {t.get('wns_ns')} ns, TNS {t.get('tns_ns')}, WHS {t.get('whs_ns')} ns, THS {t.get('ths_ns')}; "
          f"LUT {u.get('lut')}, FF {u.get('ff')}, BRAM {u.get('bram_tile')}, DSP {u.get('dsp')}")
    for name in STAGES:
        st = r["stages"][name]
        if not st["ran"]:
            print(f"  {name}: not run (no reports)")
            continue
        print(f"  {name}: {'pass' if st['pass'] else 'FAIL'}")
        for g, ok in st["gates"].items():
            ex = st.get("exceptions") or {}
            if ok and g.endswith("exceptions_clean") and ex.get("waived"):      # a waiver is reported, never as a plain pass
                print(f"    waiv {g}: {ex['waived']} {'/'.join(ex.get('waived_rules') or [])} (waivers.yaml)")
                continue
            print(f"    {'ok  ' if ok else 'FAIL'} {g}")
            if not ok and "unconstrained" in g and st.get("unconstrained_ports"):
                print(f"         check_timing: {unconstrained_text(st['unconstrained_ports'])}")
                for p, why in (st.get("false_path_inputs") or {}).items():
                    print(f"         {p} has a false path and no input delay: {why}")
                for p, why in (st.get("false_path_outputs") or {}).items():
                    print(f"         {p} has a false path and no output delay: {why}")
            if not ok and "_gt_" in g and (st.get("gt") or {}).get("checks", {}).get(g, {}).get("why"):
                print(f"         {st['gt']['checks'][g]['why']}")
            if not ok and ((st.get("pins") or {}).get(g) or {}).get("findings"):
                for f in st["pins"][g]["findings"]:
                    print(f"         {f['code']} {f['message']}")
            if not ok and g.endswith("clock_mux_clean"):
                for f in (st.get("clock_mux") or {}).get("findings", []):
                    print(f"         {f['code']} {f['where']}: {f['message']}")
        for w in st.get("warnings", []):
            print(f"    warn {w['name']}: " + (f"score {w['score']} < {w['min']}" if "score" in w else w.get("note", ""))
                  + " (recorded, not a gate)")
    if r["first_failed_stage"]:
        print(f"first failed stage: {r['first_failed_stage']}")
    return 0 if r["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
