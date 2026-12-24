#!/usr/bin/env python3
"""The architecture artefact (brief 05d, additions 2 and 4): ``architecture.yaml`` beside ``ARCHITECTURE.md``.

``architecture.yaml`` is the machine-readable half of the architecture note: blocks, interfaces, clock domains,
clock-domain crossings and the **predicted resources** the post-synthesis sanity gate compares the synthesised
design with. Three things live here, all pure functions over files, so the flow, the core tools and the tests
share one definition:

1. :func:`check_architecture` - the shape the gates read (validated when the file is written, with the path of
   the bad key);
2. :func:`resource_check` - the resource sanity gate. The architect predicts a LUT/FF/BRAM/DSP range; a result
   outside it by more than ``factor`` (``flow/gates.yaml``, default 2x) fails (Taylor, FPGA Horizons issue 5:
   the AI's own estimate of what it is about to build is a cheap cross-check on what came out);
3. the **approval record**: the architecture must be approved before the RTL stage. The record stores the SHA-256
   of both files at approval time, so a later edit invalidates it (the gate then sends the run back to the
   architecture stage).

    python3 flow/architecture.py check designs/<name> [--json OUT]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
from pathlib import Path
from typing import Any

import yaml

SCHEMA = "fpga-design-agent/architecture/v1"
RESOURCES = ("lut", "ff", "bram_tile", "dsp")
#: interface protocols a new block interface may use (design standard STD-AXI-01); others are internal wiring
PROTOCOLS = ("axi4-lite", "axi4-stream", "simple", "uart", "gpio", "other")
#: clock-domain-crossing primitives a crossing may name: the patterns of the bank's clock-domain-crossing and
#: reset-strategy skills, the test shell's two, and AMD's XPM CDC macros
CDC_PRIMITIVES = ("sync_2ff", "sync2", "pulse_cdc", "reset_sync", "gray_pointer", "handshake_cdc", "async_fifo",
                  "xpm_cdc_single", "xpm_cdc_array_single", "xpm_cdc_gray", "xpm_cdc_handshake", "xpm_cdc_pulse",
                  "xpm_cdc_async_rst", "xpm_fifo_async",
                  "ts_cross",            # brief 252: a time value from the time-of-day domain into a fast domain (ip_lib/ts_cross): the destination's own free-running counter, corrected by a handshake
                  "ce_sync")             # brief 251: our clock-enabled level synchroniser (ip_lib/ce_sync); proposed only when XPM stages cannot meet the MTBF requirement in the latency budget
def cdc_primitives(vendor: str = "vivado") -> tuple[str, ...]:
    """The crossing primitives a design may name: all of them for a Vivado board; without the XPM macros and the two library blocks built on AMD
    attributes for a board Quartus builds (brief 352)."""
    return CDC_PRIMITIVES if vendor != "quartus" else tuple(p for p in CDC_PRIMITIVES if not p.startswith("xpm_") and p not in ("ts_cross", "ce_sync"))


#: ``rtl.initial_values`` (brief 205, owner decision 38); flow/standards_check.py STD-INIT-01 reads it
INITIAL_VALUES_MODES = ("allow", "warn", "deny")
#: ``rtl.reset_model`` (brief 231, owner 2026-11-26); flow/standards_check.py STD-INIT-02 reads it
RESET_MODELS = ("reset", "reprogram")
#: ``clock_muxes`` (brief 208): the clock-buffer primitives a declared clock mux may use (BUFGMUX, which switches on its CE
#: pins, is not one: a select that misses CE setup can glitch, UG472 ch. 2), and the reasons a run-time clock mux is
#: acceptable (Altera Design Recommendations 18.1, 1.2.2.4: fixed after configuration, test only, the clocked logic is
#: reset on every switch, or a wrong response just after a switch is harmless)
CLOCK_MUX_PRIMITIVES = ("BUFGMUX_CTRL", "BUFGCTRL")
#: ``clock_gates`` (brief 266): the clock-buffer primitives that gate one clock for power (glitch-free: the enable is sampled while the
#: clock is low); a declared gate's output is the same clock domain as its input, so registers on it are not a derived clock
CLOCK_GATE_PRIMITIVES = ("BUFGCE", "BUFHCE")
CLOCK_MUX_CONDITIONS = ("static", "test_only", "reset_on_switch", "tolerant")
#: ``clock_relations`` (brief 242): how each pair of clock domains relates; the flow writes set_clock_groups from it (never for ``related``)
CLOCK_RELATION_KINDS = ("async", "related", "exclusive", "logically_exclusive")
#: ``crossings[].applied.mode`` (brief 252): when a configuration value that crosses into the design takes effect; flow/config_apply.py, standards rule STD-CDC-03
APPLIED_MODES = ("commit", "frame_boundary", "static", "immediate")
#: Brief 319: the text of a ``clock_domains[].clock_object`` is written into ``known_post.xdc`` as it stands, so it is one ``get_clocks`` expression of a few known
#: forms and nothing else: by clock name, or the clocks on a pin, port or net (``[get_clocks -of_objects [get_pins {u_mux/O}]]``).
_NAME = r"[\w.\[\]]+"
_REF = r"[\w./\[\]]+"
CLOCK_OBJECT_FORMS = (re.compile(rf"\[get_clocks\s+\{{?{_NAME}\}}?\]"),
                      re.compile(rf"\[get_clocks\s+-of_objects\s+\[get_(?:pins|ports|nets)\s+\{{?{_REF}\}}?\]\]"))
CLOCK_PIN_FORM = re.compile(r"[\w.\[\]]+(?:/[\w.\[\]]+)*/\w+")
#: the output pins of the clock-making primitives (UG472, UG572, UG974): the pin a ``clock_pin`` may name
CLOCK_OUTPUT_PINS: tuple[tuple[re.Pattern[str], re.Pattern[str]], ...] = (
    (re.compile(r"^(BUFGCTRL|BUFGMUX\w*|BUFG|BUFGCE|BUFGCE_DIV|BUFG_GT|BUFH|BUFHCE|BUFR|BUFIO)$"), re.compile(r"^O$")),
    (re.compile(r"^MMCM\w*_(ADV|BASE)$"), re.compile(r"^(CLKOUT[0-6]B?|CLKFBOUTB?)$")),
    (re.compile(r"^PLLE\w*_(ADV|BASE)$"), re.compile(r"^(CLKOUT[0-5]B?|CLKOUTPHY|CLKFBOUT)$")),
)


def clock_object_problem(obj: Any) -> str | None:
    """Brief 319: ``None`` when ``obj`` is a clock object the flow may write into an XDC (one ``get_clocks`` expression of ``CLOCK_OBJECT_FORMS``), else why not."""
    if not isinstance(obj, str) or not obj.strip():
        return "must be a Tcl text such as [get_clocks -of_objects [get_pins {u_mux/O}]]"
    if any(re.fullmatch(f, obj.strip()) for f in CLOCK_OBJECT_FORMS):
        return None
    return ("must be exactly one [get_clocks <name>] or [get_clocks -of_objects [get_pins|get_ports|get_nets {<name>}]] (no wildcard, variable, command "
            "separator or second command: the text is written into the XDC as it stands)")


def clock_output_pin_ok(primitive: str, pin: str) -> bool:
    """Brief 319: whether ``pin`` is a clock output of the library primitive ``primitive`` (a BUFGCTRL's O, an MMCM's CLKOUTn, a BUFG_GT's O)."""
    return any(p.match(primitive) and q.match(pin) for p, q in CLOCK_OUTPUT_PINS)


GATES_YAML = Path(__file__).with_name("gates.yaml")
APPROVAL = Path("build") / "approvals" / "architecture.json"
FILES = ("architecture.yaml", "ARCHITECTURE.md")


def gates_config(path: Path | None = None) -> dict[str, Any]:
    """``flow/gates.yaml``: thresholds the flow owns (the resource sanity factor). Missing file: the defaults."""
    cfg = {"resource_sanity": {"factor": 2.0, "resources": list(RESOURCES)}, "rtl": {"initial_values": "allow", "reset_model": "reset"}}
    p = path or GATES_YAML
    if p.is_file():
        data = yaml.safe_load(p.read_text()) or {}
        for k, v in (data.get("resource_sanity") or {}).items():
            cfg["resource_sanity"][k] = v
        for k, v in (data.get("rtl") or {}).items():
            cfg["rtl"][k] = v
    return cfg


# ---- the file ---------------------------------------------------------------------------------------------
def _range(v: Any) -> tuple[float, float] | None:
    if isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0:
        return float(v), float(v)
    if (isinstance(v, (list, tuple)) and len(v) == 2 and all(isinstance(x, (int, float)) and not isinstance(x, bool)
                                                              for x in v) and 0 <= v[0] <= v[1]):
        return float(v[0]), float(v[1])
    return None


def check_architecture(data: Any) -> list[str]:
    """What the gates read from ``architecture.yaml``, as problems (empty list: it can read it)."""
    if not isinstance(data, dict):
        return ["architecture.yaml must be a YAML mapping at the top level"]
    errs: list[str] = []
    blocks = data.get("blocks")
    if not isinstance(blocks, list) or not blocks or not all(isinstance(b, dict) and b.get("name") for b in blocks):
        errs.append("'blocks' must be a non-empty list of mappings, each with a 'name' (and a 'function')")
    names = {b["name"] for b in blocks if isinstance(b, dict) and b.get("name")} if isinstance(blocks, list) else set()
    rtl = data.get("rtl")
    if rtl is not None and (not isinstance(rtl, dict) or str(rtl.get("initial_values", "allow")) not in INITIAL_VALUES_MODES):
        errs.append(f"'rtl' must be a mapping whose 'initial_values' is one of {', '.join(INITIAL_VALUES_MODES)} "
                    "(brief 205: how the design's initial values are treated; the flow default is in flow/gates.yaml)")
    elif isinstance(rtl, dict) and str(rtl.get("target", "fpga")) not in ("fpga", "portable"):
        errs.append("'rtl.target' must be fpga or portable (brief 268: portable RTL for systems that are not FPGAs)")
    elif isinstance(rtl, dict) and str(rtl.get("reset_style", "sync")) not in ("sync", "async_assert_sync_release"):
        errs.append("'rtl.reset_style' must be sync or async_assert_sync_release (brief 268)")
    elif isinstance(rtl, dict) and str(rtl.get("reset_model", "reset")) not in RESET_MODELS:
        errs.append(f"'rtl.reset_model' must be one of {', '.join(RESET_MODELS)} (brief 231: reprogram when every reset reconfigures the FPGA)")
    ifs = data.get("interfaces")
    if not isinstance(ifs, list):
        errs.append("'interfaces' must be a list (it may be empty: each entry {name, between: [a, b], protocol, "
                    f"prefix}}, protocol one of {', '.join(PROTOCOLS)})")
    else:
        for i, f in enumerate(ifs):
            if not isinstance(f, dict) or not f.get("name") or f.get("protocol") not in PROTOCOLS:
                errs.append(f"interfaces[{i}] must be a mapping with a 'name' and a 'protocol' in {', '.join(PROTOCOLS)}")
            elif f["protocol"].startswith("axi4") and not f.get("prefix"):
                errs.append(f"interfaces[{i}] ({f['name']}): an AXI interface needs a 'prefix' (for example s_axi) "
                            "and, optionally, 'module' (the module that has the ports)")
    doms = data.get("clock_domains")
    if not isinstance(doms, list) or not doms or not all(isinstance(d, dict) and d.get("name") and d.get("clock")
                                                         for d in doms):
        errs.append("'clock_domains' must be a non-empty list of mappings, each with a 'name' and a 'clock' (the "
                    "clock port or net name; freq_mhz recommended)")
    dnames = {d["name"] for d in doms if isinstance(d, dict) and d.get("name")} if isinstance(doms, list) else set()
    for d in doms if isinstance(doms, list) else []:                           # brief 319: a clock the flow cannot derive a name for
        if not isinstance(d, dict):
            continue
        if d.get("clock_object") is not None and d.get("clock_pin") is not None:
            errs.append(f"clock_domains {d.get('name')!r}: give clock_object or clock_pin, not both (brief 319)")
        if d.get("clock_object") is not None and (why := clock_object_problem(d["clock_object"])):
            errs.append(f"clock_domains {d.get('name')!r}: clock_object {why}")
        if "gt_refclk" in d and not isinstance(d["gt_refclk"], bool):
            errs.append(f"clock_domains {d.get('name')!r}: gt_refclk must be true or false (true on the domain of a top-level port that carries a transceiver "
                        "reference clock and so enters through the family's IBUFDS_GTE* buffer; brief 330)")
        if d.get("clock_pin") is not None and not (isinstance(d["clock_pin"], str) and CLOCK_PIN_FORM.fullmatch(d["clock_pin"].strip())):
            errs.append(f"clock_domains {d.get('name')!r}: clock_pin must be <instance path>/<output pin>, for example u_mux/O or u_mmcm/CLKOUT0 (brief 319: the flow names the "
                        "clock on that pin)")
    xs = data.get("crossings")
    if not isinstance(xs, list):
        errs.append("'crossings' must be a list (empty if there are none): each {from, to, signal, primitive}; "
                    "'from' may be 'async' for an asynchronous external input")
    else:
        for i, x in enumerate(xs):
            if not (isinstance(x, dict) and x.get("from") and x.get("to") and x.get("primitive")):
                errs.append(f"crossings[{i}] must be a mapping with 'from', 'to', 'primitive' (and 'signal')")
                continue
            for end in ("from", "to"):
                if x[end] != "async" and dnames and x[end] not in dnames:
                    errs.append(f"crossings[{i}].{end} = {x[end]!r} is not a declared clock domain ({', '.join(sorted(dnames))})")
            if x["primitive"] not in CDC_PRIMITIVES:
                errs.append(f"crossings[{i}].primitive = {x['primitive']!r} is not a bank CDC primitive "
                            f"({', '.join(CDC_PRIMITIVES)})")
            ap = x.get("applied")
            if ap is not None and not (isinstance(ap, dict) and ap.get("mode") in APPLIED_MODES):
                errs.append(f"crossings[{i}].applied must be a mapping whose 'mode' is one of {', '.join(APPLIED_MODES)} (brief 252: when a configuration value takes effect)")
    cm = data.get("clock_muxes")
    if cm is not None:
        if not isinstance(cm, list):
            errs.append("'clock_muxes' must be a list (brief 208): each {instance, primitive, inputs: [domain, ...], output, "
                        f"condition, reason}}, primitive one of {', '.join(CLOCK_MUX_PRIMITIVES)}")
        else:
            for i, m in enumerate(cm):
                if not (isinstance(m, dict) and m.get("instance") and m.get("reason")
                        and m.get("primitive") in CLOCK_MUX_PRIMITIVES and m.get("condition") in CLOCK_MUX_CONDITIONS
                        and isinstance(m.get("inputs"), list) and len(m["inputs"]) >= 2 and m.get("output")):
                    errs.append(f"clock_muxes[{i}] must be a mapping with 'instance', 'primitive' in "
                                f"{', '.join(CLOCK_MUX_PRIMITIVES)}, 'inputs' (two or more clock domains), 'output' (the "
                                f"muxed clock's domain), 'condition' in {', '.join(CLOCK_MUX_CONDITIONS)} and a 'reason' "
                                "(why a clock enable or a data mux does not do)")
                    continue
                for d in [*m["inputs"], m["output"]]:
                    if not isinstance(d, str):
                        errs.append(f"clock_muxes[{i}] ({m['instance']}): {d!r} must be a clock-domain name")
                    elif dnames and d not in dnames:
                        errs.append(f"clock_muxes[{i}] ({m['instance']}): {d!r} is not a declared clock domain "
                                    f"({', '.join(sorted(dnames))})")
    cg = data.get("clock_gates")
    if cg is not None:
        if not isinstance(cg, list):
            errs.append("'clock_gates' must be a list (brief 266): each {instance, primitive, enable, reason}, primitive one of "
                        f"{', '.join(CLOCK_GATE_PRIMITIVES)}")
        else:
            for i, g in enumerate(cg):
                if not (isinstance(g, dict) and g.get("instance") and g.get("reason") and g.get("enable")
                        and g.get("primitive") in CLOCK_GATE_PRIMITIVES):
                    errs.append(f"clock_gates[{i}] must be a mapping with 'instance', 'primitive' in {', '.join(CLOCK_GATE_PRIMITIVES)}, "
                                "'enable' (the signal that drives CE, from a register on the free-running clock) and a 'reason' "
                                "(the requirement that allows a gated clock, for example a power goal)")
    cr = data.get("clock_relations")
    if cr is not None:
        if not isinstance(cr, list):
            errs.append("'clock_relations' must be a list (brief 242): each {between: [domain, domain], kind, reason}, kind one of "
                        f"{', '.join(CLOCK_RELATION_KINDS)}")
        else:
            for i, r in enumerate(cr):
                if not (isinstance(r, dict) and isinstance(r.get("between"), list) and len(r["between"]) == 2 and r.get("kind") in CLOCK_RELATION_KINDS):
                    errs.append(f"clock_relations[{i}] must be a mapping with 'between' (two clock domains) and 'kind' in {', '.join(CLOCK_RELATION_KINDS)}")
                    continue
                for d in r["between"]:
                    if dnames and d not in dnames:
                        errs.append(f"clock_relations[{i}]: {d!r} is not a declared clock domain ({', '.join(sorted(dnames))})")
    pr = data.get("predicted_resources")
    if not isinstance(pr, dict):
        errs.append("'predicted_resources' must be a mapping with a [low, high] range for each of "
                    f"{', '.join(RESOURCES)} (a single number means exactly that many)")
    else:
        for r in RESOURCES:
            if r not in pr:
                errs.append(f"predicted_resources has no {r!r}")
            elif _range(pr[r]) is None:
                errs.append(f"predicted_resources.{r} must be a number or [low, high] with 0 <= low <= high")
    try:                                                 # closure-loop hook: the optional design-time datapaths (timing plan)
        from flow.timing_plan import check_datapaths
    except ModuleNotFoundError:                          # run as a script from flow/ (standards_check.py)
        from timing_plan import check_datapaths
    errs += check_datapaths(data)
    return errs


def load(design: Path) -> dict[str, Any]:
    p = design / "architecture.yaml"
    return yaml.safe_load(p.read_text()) or {} if p.is_file() else {}


def predicted(data: dict[str, Any]) -> dict[str, tuple[float, float]]:
    return {r: _range((data.get("predicted_resources") or {}).get(r)) or (0.0, 0.0) for r in RESOURCES}


def declared_clocks(data: dict[str, Any]) -> set[str]:
    return {str(d["clock"]) for d in data.get("clock_domains") or [] if isinstance(d, dict) and d.get("clock")}


# ---- resource sanity (addition 4) -------------------------------------------------------------------------
def resource_check(util: dict[str, Any], arch: dict[str, Any], factor: float | None = None) -> dict[str, Any]:
    """Compare a utilisation (``flow/gates.parse_utilization``) with the predicted ranges. A resource passes when
    ``low / factor <= used <= high * factor`` (a predicted 0 therefore allows 0 only). ``direction`` says which
    side it fell off; the rows hold raw numbers only."""
    f = float(factor if factor is not None else gates_config()["resource_sanity"]["factor"])
    rows: dict[str, Any] = {}
    for r, (lo, hi) in predicted(arch).items():
        used = util.get(r)
        used = 0 if used is None else used
        lo_lim, hi_lim = lo / f, hi * f
        ok = lo_lim <= used <= hi_lim
        rows[r] = {"used": used, "predicted": [lo, hi], "allowed": [round(lo_lim, 2), round(hi_lim, 2)], "pass": ok,
                   "direction": None if ok else ("above" if used > hi_lim else "below")}
    return {"factor": f, "resources": rows, "pass": all(v["pass"] for v in rows.values())}


def resource_failures(rc: dict[str, Any]) -> list[str]:
    return [f"resources: {r} used {v['used']} outside the predicted {v['predicted']} by more than {rc['factor']:g}x "
            f"({v['direction']}; allowed {v['allowed']})" for r, v in rc["resources"].items() if not v["pass"]]


# ---- the approval record (addition 2) ---------------------------------------------------------------------
def approved_files(design: Path) -> tuple[str, ...]:
    """What an approval covers and freezes: FILES, and in a ``--hier on`` design (brief 382) the interface contracts."""
    from flow import contracts
    return FILES + ((contracts.FILE,) if contracts.is_on(design) else ())


def digest(design: Path) -> str:
    h = hashlib.sha256()
    for n in approved_files(design):
        p = design / n
        h.update(n.encode() + b"\0" + (p.read_bytes() if p.is_file() else b"") + b"\0")
    return h.hexdigest()


def write_approval(design: Path, by: str, source: str, note: str = "") -> dict[str, Any]:
    """Record an approval. ``by``: ``owner`` (a person approved it), ``auto`` (``--review off``). ``source``:
    ``agent`` (the agent wrote it) or ``owner`` (the owner supplied or edited it).

    Brief 309: a copy of the approved files is kept (``build/approvals/architecture_approved/``). An approval after an earlier one, with the files
    different from that copy, is a **change of the frozen architecture**: it is recorded with its unified diff, the reason (the change request
    that sent the run back to stage 1, when there was one) and who approved it, in ``build/approvals/architecture_changes.json``."""
    rec = {"decision": "approve", "by": by, "source": source, "note": note, "sha256": digest(design),
           "time": time.strftime("%Y-%m-%d %H:%M:%S")}
    _record_change(design, rec)
    p = design / APPROVAL
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(rec, indent=1) + "\n")
    _keep_copy(design)
    return rec


# ---- the change path for the frozen architecture (brief 309) ----------------------------------------------------------------------------
#: A sub-agent after the architecture stage may not write the approved ``architecture.yaml`` (the write is refused: ``roles.RoleJail``). When a repair
#: needs a change to it, the Designer writes this file instead (``reason``: why, ``change``: the proposed edit, as a diff or a description). The stage
#: machine takes it at the end of the visit, sends the run to stage 1 with both texts, and the architecture stage's own exit and approval step (the
#: owner's, or automatic with ``--review off``, exactly as for the first approval) accept the new file. Stage 1's visit limit bounds a loop of requests.
CHANGE_REQUEST = "ARCH_CHANGE_REQUEST.yaml"
_APPROVED_COPY = Path("build") / "approvals" / "architecture_approved"
_PENDING = Path("build") / "approvals" / "architecture_change_pending.json"
_CHANGES = Path("build") / "approvals" / "architecture_changes.json"
_REQUESTS = Path("build") / "approvals" / "architecture_change_requests.json"
#: Brief 319: a change request has its own budget. The visits stage 1 had used before the request repaired the plan as it was, so they are not counted against
#: the changed one (``agent.graph.stages.visits_after_arch_change``); what ends a loop of requests is this cap, taken per run. 310's p6 run 2 (two stage 1 visits,
#: one request, the request visit and two repairs) stopped on "stage 1 visited more than 4 times" with the request still the only one it had made.
ARCH_CHANGE_CAP = 3


def read_change_request(design: Path) -> dict[str, Any] | None:
    """The request in the design directory: ``None`` when there is none, else ``{"reason", "change", "problems"}`` (``problems`` lists what makes it
    unusable: no reason, no change, not a mapping)."""
    p = design / CHANGE_REQUEST
    if not p.is_file():
        return None
    try:
        data = yaml.safe_load(p.read_text())
    except yaml.YAMLError as e:
        return {"reason": "", "change": "", "problems": [f"{CHANGE_REQUEST} is not valid YAML: {' '.join(str(e).split())[:160]}"]}
    if not isinstance(data, dict):
        return {"reason": "", "change": "", "problems": [f"{CHANGE_REQUEST} must be a mapping with 'reason' and 'change'"]}
    reason, change = str(data.get("reason") or "").strip(), str(data.get("change") or "").strip()
    problems = [f"{CHANGE_REQUEST}: '{k}' is empty" for k, v in (("reason", reason), ("change", change)) if not v]
    return {"reason": reason, "change": change, "problems": problems}


def take_change_request(design: Path, from_stage: int | None = None) -> dict[str, Any] | None:
    """Move a valid request out of the design directory into the pending record (so the next visit does not route again); ``None`` when there is no valid one."""
    r = read_change_request(design)
    if r is None or r["problems"]:
        return None
    rec = {"reason": r["reason"], "change": r["change"], "from_stage": from_stage, "time": time.strftime("%Y-%m-%d %H:%M:%S")}
    p = design / _PENDING
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(rec, indent=1) + "\n")
    (design / CHANGE_REQUEST).unlink()
    q = design / _REQUESTS
    q.write_text(json.dumps([*_read_list(q), {k: rec[k] for k in ("reason", "from_stage", "time")}], indent=1) + "\n")
    return rec


def _read_list(path: Path) -> list[Any]:
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        return []
    return data if isinstance(data, list) else []


def change_request_count(design: Path) -> int:
    """Brief 319: how many valid change requests this run has taken (``build/approvals/architecture_change_requests.json``)."""
    return len(_read_list(design / _REQUESTS))


def pending_change(design: Path) -> dict[str, Any] | None:
    try:
        return json.loads((design / _PENDING).read_text())
    except (OSError, ValueError):
        return None


def change_records(design: Path) -> list[dict[str, Any]]:
    try:
        return json.loads((design / _CHANGES).read_text())
    except (OSError, ValueError):
        return []


def _keep_copy(design: Path) -> None:
    d = design / _APPROVED_COPY
    d.mkdir(parents=True, exist_ok=True)
    for n in approved_files(design):
        if (design / n).is_file():
            (d / n).write_text((design / n).read_text())


def _record_change(design: Path, rec: dict[str, Any]) -> None:
    import difflib
    d = design / _APPROVED_COPY
    if not d.is_dir():
        return                                       # the first approval: nothing to change from
    diff: list[str] = []
    for n in approved_files(design):
        old = (d / n).read_text().splitlines(keepends=True) if (d / n).is_file() else []
        new = (design / n).read_text().splitlines(keepends=True) if (design / n).is_file() else []
        diff += list(difflib.unified_diff(old, new, f"approved/{n}", f"proposed/{n}"))
    pend = pending_change(design)
    if not diff:
        (design / _PENDING).unlink(missing_ok=True)      # a request that led to no change leaves nothing to attach to a later one
        return
    row = {"time": rec["time"], "by": rec["by"], "source": rec["source"],
           "reason": (pend or {}).get("reason") or "no change request: the architecture stage was visited again after a failure and changed the files",
           "requested_change": (pend or {}).get("change"), "requested_from_stage": (pend or {}).get("from_stage"),
           "diff": "".join(diff), "sha256": rec["sha256"]}
    p = design / _CHANGES
    p.write_text(json.dumps([*change_records(design), row], indent=1) + "\n")
    (design / _PENDING).unlink(missing_ok=True)


def read_approval(design: Path) -> dict[str, Any] | None:
    p = design / APPROVAL
    try:
        return json.loads(p.read_text())
    except (OSError, ValueError):
        return None


def approval_status(design: Path) -> tuple[bool, str]:
    """(approved, why not). Approved means a record exists AND the files are the ones it was made for."""
    rec = read_approval(design)
    if not rec or rec.get("decision") != "approve":
        return False, "the architecture has not been approved"
    if rec.get("sha256") != digest(design):
        return False, "architecture.yaml or ARCHITECTURE.md changed after it was approved"
    return True, ""


def gt_refclk_board_problems(data: Any, board_dir: Path | None) -> list[str]:
    """Brief 336 (stage 1, board planning): a clock domain that declares ``gt_refclk: true`` needs a transceiver reference-clock pair the board's pin data can place.

    335's p6 r6 declared one on a board whose pin data had no MGTREFCLK pin, and found out at stage 3 after four constraints visits. Each such domain takes one
    MGTREFCLK pair listed in the board's pin file (``dedicated transceiver pin``); a domain beyond the pairs listed, or on a board that lists none, is a problem that
    names the port and the board's MGTREFCLK pins (board.yaml ``gt``, the pin file). No board directory, or no declaration, is nothing to check."""
    if board_dir is None or not isinstance(data, dict):
        return []
    decl = [d for d in data.get("clock_domains") or [] if isinstance(d, dict) and d.get("gt_refclk") is True]
    if not decl:
        return []
    from tools.inventory_check import board_gt_pins
    try:
        gt = board_gt_pins(board_dir)
    except (OSError, KeyError, ValueError, yaml.YAMLError):
        return []
    listed = sorted({p for k, v in gt["ports"].items() if (p := v["pin"]) in gt["refclk_p"]})
    board = board_dir.name
    out: list[str] = []
    for i, d in enumerate(decl):
        port = str(d.get("clock"))
        if not gt["refclk_p"]:
            out.append(f"clock_domains {d.get('name')!r}: port {port} declares gt_refclk: true, but board {board} has no MGTREFCLK pins in its data (board.yaml gt, the board "
                       f"pin file), so the port cannot be placed. Use a board with a transceiver reference clock, or declare no transceiver reference clock (brief 336)")
        elif i >= len(listed):
            pins = ", ".join(f"{p}/{n}" for p, n in zip(sorted(gt["refclk_p"]), sorted(gt["refclk_n"])))
            why = ("the board pin data lists no MGTREFCLK resource for it" if not listed else f"the board pin data lists only {len(listed)} MGTREFCLK pair(s)")
            out.append(f"clock_domains {d.get('name')!r}: port {port} declares gt_refclk: true, but {why} (board {board}: MGTREFCLK pins {pins or 'none'}; "
                       f"board.yaml gt, the board pin file), so the port cannot be placed (brief 336)")
    return out


def check_design(design: Path, board_dir: Path | None = None) -> dict[str, Any]:
    p = design / "architecture.yaml"
    if not p.is_file():
        return {"ok": False, "errors": ["architecture.yaml does not exist"], "approved": False}
    try:
        data = yaml.safe_load(p.read_text())
    except yaml.YAMLError as e:
        return {"ok": False, "errors": [f"architecture.yaml is not valid YAML: {' '.join(str(e).split())}"],
                "approved": False}
    errs = check_architecture(data)
    errs += gt_refclk_board_problems(data, board_dir)            # brief 336: found at board planning, not at stage 3
    if not (design / "ARCHITECTURE.md").is_file():
        errs.append("ARCHITECTURE.md does not exist")
    ok, why = approval_status(design)
    return {"ok": not errs, "errors": errs, "approved": ok, "approval_note": why, "approval": read_approval(design)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("cmd", choices=["check"])
    ap.add_argument("design", type=Path)
    ap.add_argument("--json", type=Path)
    a = ap.parse_args(argv)
    res = check_design(a.design.resolve())
    for e in res["errors"]:
        print(f"architecture: {e}")
    print(f"architecture: {'valid' if res['ok'] else 'INVALID'}; approved: {res['approved']}"
          + ("" if res["approved"] else f" ({res['approval_note']})"))
    if a.json:
        a.json.parent.mkdir(parents=True, exist_ok=True)
        a.json.write_text(json.dumps(res, indent=1) + "\n")
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
