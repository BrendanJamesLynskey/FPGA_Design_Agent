"""Brief 420: what a passing gate shows about a requirement. The Verifier may name any gate of the flow as the analysis proof of a requirement, and the trace asks only
that the gate passed. For the requirements report this file says what each gate looks at, and whether the statement is about that; it decides no gate.

* :func:`not_about`: what the gate looks at, when the statement is about something else. A match is by words and errs towards "not shown". A gate this file does not know
  is not judged.
* :func:`names_shown`: a statement that only names the top module, its ports or its parameters is shown by the names of the elaborated design, which the stage-2
  omission check reads (``agent/graph/omission.py``) and keeps here for the RTL it read. A value, a width, a direction or a file is not a name."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

try:
    from flow import sources
except ImportError:                                  # run as a script: flow/ itself is on sys.path
    import sources                                   # type: ignore[no-redef]

#: "runs on the 25 MHz clock" names a clock and is not about a met constraint; "runs at 25 MHz" is
_TIMING = (r"\b(wns|whs|tns|slack)\b|\b(meets?|closes?|passes) (the )?(post-route )?timing\b|\btiming (closes|closure|is met|met)\b|\bfrequency (is )?met\b"
           r"|\bno (failing|violated) (setup|hold|timing)\b|\b(clocks?|clk\w*|design|datapath|logic|core)\b.*\b(runs?|closes?|works?|operates?) at\b.*\b[MG]Hz\b")
#: gate name (its stage and any ``post_synth_`` taken off) -> (what it looks at, the statements that are about it)
LOOKS_AT = {
    "setup": ("whether the setup time of every constrained path is met", _TIMING),
    "hold": ("whether the hold time of every constrained path is met", _TIMING),
    "pulse_width": ("the clock pulse widths", r"\bpulse width"),
    "resources_in_range": ("whether the LUT, flip-flop, block RAM and DSP counts are near the plan's",
                           r"^(?!.*\b\d+\b).*\b(fits?|within|budget|planned|utili[sz]ation)\b.*\b(luts?|flip-flops?|ffs?|block rams?|brams?|dsps?|resources?|device|budget)\b"),
    "cdc_no_critical": ("the clock-domain crossings", r"\bcross(es|ing|ings)?\b|\bsynchronis|\bsynchroniz|\bclock domains?\b|\bmetastab"),
    "resets_clean": ("how the resets are built", r"\breset\w*\b.*\b(synchron\w*|asynchron\w*|releases?d?)\b|\b(synchron\w*|asynchron\w*|releases?d?)\b.*\breset"),
    "drc_clean": ("the tool's design rule checks", r"\bdrc\b|\bdesign rule"),
    "methodology_no_critical": ("the tool's methodology checks", r"\bmethodology\b"),
    "no_unconstrained_endpoints": ("whether any path or port has no timing constraint", r"\b(un)?constrained\b"),
    "exceptions_clean": ("the timing exceptions of the constraints", r"\bfalse path|\bmulticycle|\btiming exception|\basynchronous\b.*\bclock groups?\b"),
    "io_timing_clean": ("the input and output delays", r"\b(input|output|i/o) (delay|timing)"),
    "power_junction_ok": ("the estimated junction temperature", r"\bjunction\b|\btemperature\b"),
    "bus_skew_met": ("the skew of the buses that cross clock domains", r"\bskew\b"),
    "bitstream_present": ("whether a bitstream was written", r"\bbitstream\b"),
}
LOOKS_AT["cdc_structure_clean"] = LOOKS_AT["cdc_no_critical"]
LOOKS_AT["async_inputs_synchronised"] = ("whether each input with no timing relation to a clock ends in one synchroniser", r"\basynchronous\b|\bsynchronis|\bsynchroniz|\bmetastab")
LOOKS_AT["crossing_resets_paired"] = ("the resets of the two sides of a clock domain crossing", r"\breset\w*\b")
LOOKS_AT["serial_reads_in_time"] = ("whether a serial input is sampled after the device has sent the bit",
                                    r"\bserial\b|\bspi\b|\bsampl\w*|\bclock-to-output\b|\bdata sheet\b|\b(miso|sdo|sdata)\b|\barriv\w*")
LOOKS_AT["pins_driven_cleanly"] = ("whether serial clocks, selects and strobes leave from a register, and an open-drain line is never driven high",
                                   r"\bglitch\w*|\bopen[ -]drain\b|\bstrobe\b|\b(serial|bit|shift|spi) clock\b|\bchip select\b|\bi2c\b|\bdriven high\b|\bfalse pulse\b")
LOOKS_AT["clock_mux_clean"] = ("whether each clock multiplexer is built from a clock buffer and constrained without hiding a path",
                               r"\bclock (mux\w*|multiplex\w*|select\w*|switch\w*)|\bglitch")
LOOKS_AT["io_constraints_clean"] = LOOKS_AT["io_timing_clean"]

NAMES = ("build", "requirements", "names.json")
_WORDS = set("the a an and as in of on with top level module design is are named name names called has have carry match parameter parameters port ports board board's "
             "master xdc its their all every each".split())


def not_about(artefact: str, text: str) -> str:
    """What the gate looks at when the statement is about something else; "" when it is about that, or the gate is not known here."""
    name = re.sub(r"^(rtl|post_(synth|place|route))_", "", str(artefact).rsplit(":", 1)[-1])
    looks, about = LOOKS_AT.get(name, ("", ""))
    return "" if not looks or re.search(about, " ".join(str(text).split()), re.I) else looks


def _rtl_hash(design: Path) -> str:
    h = hashlib.sha256()
    for p in sorted(sources.design_rtl(design)):
        h.update(p.name.encode() + b"\0" + p.read_bytes() + b"\0")
    return h.hexdigest()


def record_names(design: Path, top: str, found: dict[str, set[str]], board_ports: set[str]) -> None:
    """Keep the names of the elaborated design for the report. Never raises."""
    known = {n.lower() for n in board_ports}
    try:
        p = Path(design).joinpath(*NAMES)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"top": top.lower(), "ports": sorted(found["ports"]), "parameters": sorted(found.get("params") or ()),
                                 "ports_not_on_the_board": sorted(found["ports"] - known), "rtl_sha256": _rtl_hash(Path(design))}, indent=1) + "\n")
    except OSError:
        pass


def load_names(design: Path) -> dict[str, Any] | None:
    """The kept names, when the design's RTL is still what they were read from."""
    try:
        rec = json.loads(Path(design).joinpath(*NAMES).read_text())
        return rec if rec["rtl_sha256"] == _rtl_hash(Path(design)) else None
    except (OSError, ValueError, KeyError):
        return None


def names_shown(rec: dict[str, Any] | None, text: str) -> bool:
    """Does the statement say nothing but names (of the top, its ports, its parameters), and does the elaborated design have each?"""
    if not rec:
        return False
    toks = re.findall(r"\w+(?:'s)?|[^\w\s]", str(text).replace("`", "").strip().rstrip("."))
    if any(not re.match(r"\w", t) and t not in ",()-:" for t in toks):
        return False
    words = [t for t in toks if re.match(r"\w", t)]
    ids = [w for w in words if "_" in w or re.search(r"\d", w) or (w.isupper() and len(w) > 1 and w != "XDC")]
    said = {w.lower() for w in words if w not in ids}
    if said - _WORDS:
        return False
    par, port, board = bool(said & {"parameter", "parameters"}), bool(said & {"port", "ports"}), bool(said & {"board", "board's", "xdc"})
    have = set(rec["parameters"] if par else ()) | set(rec["ports"] if port else ())
    if board and (not port or not rec["ports"] or rec["ports_not_on_the_board"]):
        return False
    return bool(ids or board) and all(w.lower() == rec["top"] or w.lower() in have for w in ids)
