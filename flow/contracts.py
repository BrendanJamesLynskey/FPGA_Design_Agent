#!/usr/bin/env python3
"""Interface contracts between blocks (brief 382, ``--hier on``): ``contracts.yaml`` beside ``architecture.yaml``.

Everything here is code over files, with no model call:

1. :func:`check_contracts` refuses a missing or contradictory contract before any RTL exists;
2. :func:`requirement_map` records which block holds each requirement, and lists those no block holds;
3. :func:`block_packet` and :func:`integration_packet` are what the block-bench author and the Verifier are given;
4. :func:`monitor_sources` turns the contracts into plain-Verilog protocol monitors for a simulation (block tests and the whole design alike);
5. :func:`violations` reads the monitors' lines out of a simulator log and :func:`owner_of` says whose fault each one is.

    python3 flow/contracts.py check designs/<name>

The format and what the monitors cannot check: docs/hier_method.md.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

import yaml

SCHEMA = "fda-contracts/v1"
FILE = "contracts.yaml"
#: written by the harness when a run has ``--hier on``; every hierarchical behaviour outside the run's own code keys on it, so a design without it is untouched
MARKER = Path("build") / "hier" / "on"
EXTERNAL = "external"                  # the other end of an interface that is the top's own ports
#: handshake -> the signal roles it needs, the roles it forbids, and who may stall
HANDSHAKES: dict[str, dict[str, Any]] = {
    "valid_ready": {"need": {"valid": "from", "ready": "to"}, "forbid": {"req", "ack"}, "stall": "consumer"},
    "strobe": {"need": {"valid": "from"}, "forbid": {"ready", "req", "ack"}, "stall": "none"},
    "pulse": {"need": {"valid": "from"}, "forbid": {"ready", "req", "ack"}, "stall": "none"},
    "req_ack": {"need": {"req": "from", "ack": "to"}, "forbid": {"valid", "ready"}, "stall": "consumer"},
    "level": {"need": {}, "forbid": {"valid", "ready", "req", "ack"}, "stall": "none"},
}
ORDERINGS = ("in_order", "unordered", "not_applicable")
ERROR_BEHAVIOURS = ("none", "flag", "drop")
SIGNAL_ROLES = ("valid", "ready", "req", "ack", "data", "flag")
_ID = re.compile(r"[A-Za-z_]\w*\Z")
_PATH = re.compile(r"[A-Za-z_]\w*(\.[A-Za-z_]\w*)*\Z")
_FILE = re.compile(r"rtl/[\w./-]+\.(sv|v|svh|vh)\Z")


def is_on(design: Path) -> bool:
    return (Path(design) / MARKER).is_file()


def load(design: Path) -> dict[str, Any]:
    p = Path(design) / FILE
    data = yaml.safe_load(p.read_text()) if p.is_file() else None
    return data if isinstance(data, dict) else {}


def _int(v: Any, low: int = 0) -> bool:
    return isinstance(v, int) and not isinstance(v, bool) and v >= low


def _blocks(data: dict) -> dict[str, dict]:
    return {b["name"]: b for b in data.get("blocks") or [] if isinstance(b, dict) and isinstance(b.get("name"), str)}


def port_of(iface: dict, side: str, signal: str) -> str:
    """The port that carries ``signal`` on the ``side`` (from/to) block: ``ports.<side>.<signal>``, else the signal's name."""
    return str(((iface.get("ports") or {}).get(side) or {}).get(signal) or signal)


def check_contracts(data: Any, arch: dict | None = None, requirement_ids: list[str] | None = None) -> list[str]:
    """Problems with a parsed ``contracts.yaml`` (empty: usable). ``arch``: the parsed architecture.yaml, whose blocks and block-to-block
    interfaces must each have their contract. ``requirement_ids``: the ids of spec.yaml."""
    if not isinstance(data, dict) or not data:
        return [f"{FILE} is missing or is not a mapping"]
    errs: list[str] = []
    if data.get("schema") != SCHEMA:
        errs.append(f"'schema' must be {SCHEMA}")
    if not _ID.match(str(data.get("top") or "")):
        errs.append("'top' must name the module that instantiates the blocks")
    raw = data.get("blocks")
    blocks = _blocks(data)
    if not isinstance(raw, list) or len(raw) < 2 or len(blocks) != len(raw):
        errs.append("'blocks' must list two or more blocks with different names")
    modules: list[str] = []
    for name, b in blocks.items():
        where = f"block {name}"
        if not _ID.match(name) or name == EXTERNAL:
            errs.append(f"{where}: the name must be an identifier other than '{EXTERNAL}'")
        for key in ("module", "clock"):
            if not _ID.match(str(b.get(key) or "")):
                errs.append(f"{where}: '{key}' must be an identifier")
        if not _PATH.match(str(b.get("instance") or "")):
            errs.append(f"{where}: 'instance' must be the block's instance name under 'top'")
        modules.append(str(b.get("module")))
        files = b.get("files")
        if not isinstance(files, list) or not files or not all(isinstance(f, str) and _FILE.match(f) and ".." not in f for f in files):
            errs.append(f"{where}: 'files' must list the block's sources under rtl/")
        r = b.get("reset", "missing")
        if r is not None and not (isinstance(r, dict) and _ID.match(str(r.get("port") or "")) and r.get("active") in ("high", "low")):
            errs.append(f"{where}: 'reset' must be {{port, active: high|low}}, or null for a block with no reset")
        if not isinstance(b.get("requirements"), list):
            errs.append(f"{where}: 'requirements' must be a list of requirement ids (it may be empty)")
    for m in sorted({m for m in modules if modules.count(m) > 1}):
        errs.append(f"two blocks name the module {m!r}: one block per module")
    ifaces = data.get("interfaces")
    if not isinstance(ifaces, list) or not ifaces:
        errs.append("'interfaces' must be a non-empty list")
        ifaces = []
    seen: set[str] = set()
    used: dict[tuple[str, str], str] = {}                       # (block, port) -> interface.signal that drives into it
    for i, f in enumerate(ifaces):
        if not isinstance(f, dict) or not _ID.match(str(f.get("name") or "")):
            errs.append(f"interfaces[{i}] must be a mapping with an identifier 'name'")
            continue
        n = f["name"]
        where = f"interface {n}"
        if n in seen:
            errs.append(f"{where}: declared twice")
        seen.add(n)
        ends = {s: f.get(s) for s in ("from", "to")}
        for side, b in ends.items():
            if b != EXTERNAL and b not in blocks:
                errs.append(f"{where}: '{side}' must be a block or '{EXTERNAL}', not {b!r}")
        if ends["from"] == ends["to"]:
            errs.append(f"{where}: 'from' and 'to' are the same end")
        hs = f.get("handshake")
        if hs not in HANDSHAKES:
            errs.append(f"{where}: 'handshake' must be one of {', '.join(HANDSHAKES)}")
            continue
        rule = HANDSHAKES[hs]
        sigs = f.get("signals")
        if not isinstance(sigs, list) or not sigs or not all(isinstance(s, dict) for s in sigs):
            errs.append(f"{where}: 'signals' must be a non-empty list of mappings")
            continue
        names, roles = [], {}
        for s in sigs:
            sn = str(s.get("name") or "")
            names.append(sn)
            w, at = s.get("width"), f"{where}, signal {sn or '?'}"
            if not _ID.match(sn) or sn in ("clk", "rst"):
                errs.append(f"{at}: needs an identifier name other than clk and rst")
            if s.get("role") not in SIGNAL_ROLES:
                errs.append(f"{at}: 'role' must be one of {', '.join(SIGNAL_ROLES)}")
            if not _int(w, 1):
                errs.append(f"{at}: 'width' must be a positive whole number")
            if s.get("driver") not in ("from", "to"):
                errs.append(f"{at}: 'driver' (the direction) must be from or to")
            rv = s.get("reset", "missing")
            if rv != "any" and not _int(rv):
                errs.append(f"{at}: 'reset' must be the value in reset, or 'any' when none is promised")
            elif rv != "any" and _int(w, 1) and rv >= 1 << w:
                errs.append(f"{at}: reset value {rv} does not fit in {w} bit(s)")
            if s.get("role") in ("valid", "ready", "req", "ack"):
                if s["role"] in roles:
                    errs.append(f"{where}: two signals with role {s['role']}")
                roles[s["role"]] = s
                if w != 1:
                    errs.append(f"{at}: a {s['role']} signal is one bit")
        if len(set(names)) != len(names):
            errs.append(f"{where}: signal names repeat")
        for role, drv in rule["need"].items():
            if role not in roles:
                errs.append(f"{where}: handshake {hs} needs a signal with role {role}")
            elif roles[role].get("driver") != drv:
                errs.append(f"{where}: the {role} signal of {hs} is driven by '{drv}', not '{roles[role].get('driver')}'")
        for role in sorted(rule["forbid"] & set(roles)):
            errs.append(f"{where}: handshake {hs} contradicts a signal with role {role}")
        st = f.get("stall")
        if not isinstance(st, dict) or st.get("who") not in ("consumer", "none"):
            errs.append(f"{where}: 'stall' must say who may stall: {{who: consumer|none, max_cycles: N or null}}")
        else:
            if st["who"] != rule["stall"]:
                errs.append(f"{where}: handshake {hs} contradicts 'stall.who: {st['who']}' (it is {rule['stall']})")
            mx = st.get("max_cycles")
            if mx is not None and (st["who"] == "none" or not _int(mx, 1)):
                errs.append(f"{where}: 'stall.max_cycles' is a positive number of clocks, only where the consumer may stall")
        if f.get("ordering") not in ORDERINGS:
            errs.append(f"{where}: 'ordering' must be one of {', '.join(ORDERINGS)}")
        elif (hs == "level") != (f["ordering"] == "not_applicable"):
            errs.append(f"{where}: ordering is not_applicable for a level and for nothing else")
        er = f.get("errors")
        if not isinstance(er, dict) or er.get("behaviour") not in ERROR_BEHAVIOURS:
            errs.append(f"{where}: 'errors' must be {{behaviour: {'|'.join(ERROR_BEHAVIOURS)}}} (flag also names its 'signal')")
        elif er["behaviour"] == "flag" and er.get("signal") not in names:
            errs.append(f"{where}: errors.behaviour flag needs 'signal' naming one of the interface's signals")
        elif er["behaviour"] != "flag" and er.get("signal") is not None:
            errs.append(f"{where}: errors.behaviour {er['behaviour']} contradicts an error signal")
        a, b = (blocks.get(ends[s]) for s in ("from", "to"))
        if a and b and hs != "level" and a.get("domain", "main") != b.get("domain", "main"):
            errs.append(f"{where}: a {hs} handshake cannot cross clock domains; name a crossing block or use level")
        for side in ("from", "to"):
            if ends[side] not in blocks:
                continue
            ports = [port_of(f, side, str(s.get("name"))) for s in sigs]
            if len(set(ports)) != len(ports) or not all(_ID.match(p) for p in ports):
                errs.append(f"{where}: the {side} block's port names must be different identifiers")
            for s, p in zip(sigs, ports):
                drives_in = s.get("driver") != side                          # an input of this block: one source only
                key, mine = (str(ends[side]), p), f"{n}.{s.get('name')}"
                if drives_in and key in used:
                    errs.append(f"{where}: port {p} of block {ends[side]} is already driven by {used[key]}")
                elif drives_in:
                    used[key] = mine
    if arch:
        errs += _against_architecture(data, blocks, ifaces, arch)
    if requirement_ids is not None:
        ids = set(requirement_ids)
        for name, b in blocks.items():
            for r in b.get("requirements") or []:
                if str(r) not in ids:
                    errs.append(f"block {name}: requirement {r} is not in spec.yaml")
        for r in data.get("whole_requirements") or []:
            if str(r) not in ids:
                errs.append(f"whole_requirements: {r} is not in spec.yaml")
    return errs


def _against_architecture(data: dict, blocks: dict, ifaces: list, arch: dict) -> list[str]:
    errs: list[str] = []
    anames = {str(b.get("name")) for b in arch.get("blocks") or [] if isinstance(b, dict)}
    skipped = {str(x) for x in data.get("not_blocks") or []}
    for n in sorted(set(blocks) - anames):
        errs.append(f"block {n} is not a block of architecture.yaml")
    for n in sorted(anames - set(blocks) - skipped):
        errs.append(f"architecture.yaml block {n} has no contract block (list it under 'not_blocks' only if it is not designed here)")
    have = {f["name"]: f for f in ifaces if isinstance(f, dict) and f.get("name")}
    for f in arch.get("interfaces") or []:
        if not isinstance(f, dict):
            continue
        ends = [str(x) for x in f.get("between") or []]
        if len(ends) == 2 and all(e in blocks for e in ends):
            c = have.get(str(f.get("name")))
            if c is None:
                errs.append(f"interface {f.get('name')} of architecture.yaml has no contract")
            elif {c.get("from"), c.get("to")} != set(ends):
                errs.append(f"interface {f.get('name')}: the contract joins {c.get('from')} and {c.get('to')}, architecture.yaml joins {' and '.join(ends)}")
    return errs


def requirement_ids(spec: dict | None) -> list[str]:
    return [str(r.get("id")) for r in (spec or {}).get("requirements") or [] if isinstance(r, dict) and r.get("id")]


def requirement_map(data: dict, spec: dict) -> dict[str, Any]:
    ids = requirement_ids(spec)
    blocks = _blocks(data)
    held = {r: [n for n, b in blocks.items() if r in [str(x) for x in b.get("requirements") or []]] for r in ids}
    whole = {str(x) for x in data.get("whole_requirements") or []}
    return {"blocks": {n: [str(x) for x in b.get("requirements") or []] for n, b in blocks.items()},
            "whole_only": [r for r in ids if not held[r] and r in whole],
            "no_block_and_not_whole": [r for r in ids if not held[r] and r not in whole]}


def check_design(design: Path) -> dict[str, Any]:
    """The stage-1 check of one design directory: ``{"ok", "errors", "map"}``."""
    design = Path(design)
    try:
        data = load(design)
        arch = yaml.safe_load((design / "architecture.yaml").read_text()) if (design / "architecture.yaml").is_file() else None
        spec = yaml.safe_load((design / "spec.yaml").read_text()) if (design / "spec.yaml").is_file() else None
    except (yaml.YAMLError, OSError) as e:
        return {"ok": False, "errors": [f"cannot read: {' '.join(str(e).split())[:200]}"], "map": None}
    try:
        errs = check_contracts(data, arch if isinstance(arch, dict) else None, requirement_ids(spec))
        rmap = None if errs else requirement_map(data, spec or {})
    except (TypeError, AttributeError, KeyError) as e:          # a shape no rule above expects is a refusal, never a crash of the gate
        errs, rmap = [f"{FILE} has a value of the wrong shape ({type(e).__name__}: {e})"], None
    return {"ok": not errs, "errors": errs, "map": rmap}


# ---- what each role is given ----------------------------------------------------------------------------------------------------

def _touching(data: dict, block: str) -> list[dict]:
    return [f for f in data.get("interfaces") or [] if block in (f.get("from"), f.get("to"))]


def block_packet(data: dict, spec: dict, block: str) -> str:
    """The one file the author of a block's bench sees: the block's ports and contract slice, the parameters and the texts of its requirements."""
    b = _blocks(data)[block]
    want = [str(x) for x in b.get("requirements") or []]
    ifaces = []
    for f in _touching(data, block):
        side = "from" if f["from"] == block else "to"
        ifaces.append({"name": f["name"], "you_are": "producer" if side == "from" else "consumer", "handshake": f["handshake"],
                       "stall": f["stall"], "ordering": f["ordering"], "errors": f["errors"],
                       "signals": [{"port": port_of(f, side, s["name"]), "role": s["role"], "width": s["width"], "reset": s["reset"],
                                    "direction": "output" if s["driver"] == side else "input"} for s in f["signals"]]})
    out = {"block": block, "module": b["module"], "clock": b["clock"], "reset": b.get("reset"), "interfaces": ifaces,
           "parameters": spec.get("parameters"),
           "requirements": [r for r in spec.get("requirements") or [] if str(r.get("id")) in want]}
    return yaml.safe_dump(out, sort_keys=False, width=110)


def integration_packet(data: dict, spec: dict) -> str:
    """What the Verifier is told so that its tests aim between the blocks: the interfaces and the requirements no single block holds."""
    rmap = requirement_map(data, spec)
    rest = set(rmap["whole_only"]) | set(rmap["no_block_and_not_whole"]) | {str(x) for x in data.get("whole_requirements") or []}
    out = {"blocks": list(_blocks(data)),
           "interfaces": [{k: f[k] for k in ("name", "from", "to", "handshake", "stall", "ordering", "errors")} for f in data.get("interfaces") or []],
           "requirements_between_blocks": [r for r in spec.get("requirements") or [] if str(r.get("id")) in rest],
           "requirements_in_no_block": rmap["no_block_and_not_whole"]}
    return yaml.safe_dump(out, sort_keys=False, width=110)


def block_key(design: Path, data: dict, spec: dict, block: str, bench: Path) -> str:
    """What a block's pass depends on: its contract slice and packet, its bench and its sources. Unchanged key, no re-run."""
    h = hashlib.sha256()
    b = _blocks(data)[block]
    h.update(json.dumps([b, _touching(data, block)], sort_keys=True, default=str).encode())
    h.update(block_packet(data, spec, block).encode())
    for p in [bench, *[Path(design) / f for f in b.get("files") or []]]:
        h.update(b"\0" + (p.read_bytes() if p.is_file() else b"missing"))
    return h.hexdigest()


# ---- the monitors ------------------------------------------------------------------------------------------------------------------

def _rng(w: int) -> str:
    return f"[{w - 1}:0] " if w > 1 else ""


#: clocks after which a monitor watches although it has seen no reset yet
START_CLOCKS = 64


def _monitor_module(iface: dict, side: str, block: str, has_reset: bool = True) -> str:
    """One monitor module: the contract's rules, watched at the pins of the ``side`` block, sampled at the rising clock edge."""
    name = f"fda_mon_{iface['name']}_{side}"
    sigs = iface["signals"]
    by = {s["role"]: s["name"] for s in sigs if s["role"] in ("valid", "ready", "req", "ack")}
    data = [s for s in sigs if s["role"] == "data"]
    hs, mx = iface["handshake"], (iface.get("stall") or {}).get("max_cycles")
    ports = ["input wire clk", "input wire rst"] + [f"input wire {_rng(s['width'])}{s['name']}" for s in sigs]
    params = ", ".join(f"parameter B_{s['name']} = {s['width']}" for s in sigs)
    head = f"iface={iface['name']} side={side} at={block}"
    out = [f"module {name} #({params}) (", "  " + ",\n  ".join(ports), ");"]
    rules: list[tuple[str, str, str]] = []                       # (rule, signal, condition of a violation)
    for s in sigs:
        if s["reset"] != "any":
            rules.append(("reset", s["name"], f"rst && was_rst && {s['name']} !== {s['width']}'d{s['reset']}"))
    live = "live"
    req, ans = by.get("valid") or by.get("req"), by.get("ready") or by.get("ack")
    if req:
        rules.append(("known", req, f"{live} && (^{req}) === 1'bx"))
        for s in data:
            rules.append(("known", s["name"], f"{live} && {req} === 1'b1 && (^{s['name']}) === 1'bx"))
    if hs in ("valid_ready", "req_ack"):
        rules.append(("known", ans, f"{live} && {req} === 1'b1 && (^{ans}) === 1'bx"))
        rules.append(("held", req, f"{live} && p_live && p_{req} === 1'b1 && p_{ans} !== 1'b1 && {req} !== 1'b1"))
        for s in data:
            rules.append(("payload_stable", s["name"],
                          f"{live} && p_live && p_{req} === 1'b1 && p_{ans} !== 1'b1 && {req} === 1'b1 && {s['name']} !== p_{s['name']}"))
        if mx:
            rules.append(("max_stall", ans, f"{live} && {req} === 1'b1 && {ans} !== 1'b1 && stalled >= {mx}"))
    if hs == "req_ack":
        rules.append(("ack_without_req", ans, f"{live} && p_live && {ans} === 1'b1 && {req} !== 1'b1 && p_{req} !== 1'b1"))
    if hs == "pulse":
        rules.append(("pulse_width", req, f"{live} && p_live && p_{req} === 1'b1 && {req} === 1'b1"))
    # brief 455: a reset that comes through a synchroniser is low for the first clocks of a simulation, before the first reset has reached the block. Nothing is
    # promised of that time, so the rules start with the first reset; START_CLOCKS bounds the wait, so a bench that never resets is still watched
    out += ["  reg was_rst = 1'b0, p_live = 1'b0;", f"  reg armed = 1'b{int(not has_reset)};", "  integer stalled = 0, early = 0;",
            "  wire live = armed && !rst && !was_rst;"]
    out += [f"  reg {_rng(s['width'])}p_{s['name']};" for s in sigs]
    out += [f"  reg said_{i} = 1'b0;" for i in range(len(rules))]
    out += ["  initial begin", f"    $display(\"FDA_CONTRACT on {head}\");"]
    out += [f"    if (B_{s['name']} != {s['width']}) $display(\"FDA_CONTRACT error: violation {head} rule=width signal={s['name']}\");" for s in sigs]
    out += ["  end", "  always @(posedge clk) begin"]
    for i, (rule, sig, cond) in enumerate(rules):
        out.append(f"    if (!said_{i} && ({cond})) begin said_{i} <= 1'b1; "
                   f"$display(\"FDA_CONTRACT error: violation {head} rule={rule} signal={sig} time=%0t\", $time); end")
    out += ["    was_rst <= (rst !== 1'b0);", "    p_live <= live;", "    early <= early + 1;",
            f"    if (rst === 1'b1 || early >= {START_CLOCKS}) armed <= 1'b1;"]
    if req and ans:
        out.append(f"    stalled <= (live && {req} === 1'b1 && {ans} !== 1'b1) ? stalled + 1 : 0;")
    out += [f"    p_{s['name']} <= {s['name']};" for s in sigs]
    out += ["  end", "endmodule", ""]
    return "\n".join(out)


def _wire_module(iface: dict) -> str:
    """The whole-design check that what one end drives is what the other end sees, clock by clock."""
    name = f"fda_wire_{iface['name']}"
    sigs = iface["signals"]
    ports = ["input wire clk"] + [f"input wire {_rng(s['width'])}{s['name']}_{e}" for s in sigs for e in ("a", "b")]
    out = [f"module {name} (", "  " + ",\n  ".join(ports), ");"]
    out += [f"  reg said_{s['name']} = 1'b0;" for s in sigs]
    out.append("  always @(posedge clk) begin")
    for s in sigs:
        n = s["name"]
        out.append(f"    if (!said_{n} && {n}_a !== {n}_b) begin said_{n} <= 1'b1; "
                   f"$display(\"FDA_CONTRACT error: violation iface={iface['name']} side=both at=top rule=wiring signal={n} time=%0t\", $time); end")
    out += ["  end", "endmodule", ""]
    return "\n".join(out)


def monitor_plan(data: dict, toplevel: str) -> tuple[list[tuple[dict, str, str]], list[dict]]:
    """(monitors, wiring checks) for a simulation whose top module is ``toplevel``: the contract top (every block end and every block-to-block
    link), or one block's module (that block's ends). Any other top gets none. A monitor is (interface, side, block name)."""
    blocks = _blocks(data)
    ifaces = data.get("interfaces") or []
    if toplevel == data.get("top"):
        mons = [(f, s, f[s]) for f in ifaces for s in ("from", "to") if f[s] in blocks]
        return mons, [f for f in ifaces if f["from"] in blocks and f["to"] in blocks]
    mine = [n for n, b in blocks.items() if b.get("module") == toplevel]
    return [(f, s, f[s]) for f in ifaces for s in ("from", "to") if f[s] in mine], []


def _reset_expr(block: dict, prefix: str) -> str:
    r = block.get("reset")
    if not r:
        return "1'b0"
    return f"{prefix}{r['port']}" if r["active"] == "high" else f"~{prefix}{r['port']}"


def monitor_text(data: dict, toplevel: str, simulator: str) -> tuple[str, list[str], list[str]]:
    """(Verilog text, extra root modules, the ``on`` lines a run must print) for ``toplevel``. Verilator attaches with ``bind``; Icarus has no
    bind, so a second root module reaches the pins by hierarchical name. Empty text when ``toplevel`` has nothing to watch."""
    mons, wires = monitor_plan(data, toplevel)
    if not mons:
        return "", [], []
    blocks = _blocks(data)
    whole = toplevel == data.get("top")
    parts = ["// Generated from contracts.yaml by flow/contracts.py; do not edit.", ""]
    parts += [_monitor_module(f, s, b, bool(blocks[b].get("reset"))) for f, s, b in mons]
    parts += [_wire_module(f) for f in wires]
    inst: list[str] = []
    expect = [f"FDA_CONTRACT on iface={f['name']} side={s} at={b}" for f, s, b in mons]
    for f, s, bname in mons:
        b = blocks[bname]
        mon = f"fda_mon_{f['name']}_{s}"
        ref = "" if simulator == "verilator" else (f"{toplevel}.{b['instance']}." if whole else f"{toplevel}.")
        widths = ", ".join(f".B_{x['name']}($bits({port_of(f, s, x['name'])}))" for x in f["signals"])
        conns = [f".clk({ref}{b['clock']})", f".rst({_reset_expr(b, ref)})"] + [f".{x['name']}({ref}{port_of(f, s, x['name'])})" for x in f["signals"]]
        if simulator == "verilator":
            inst.append(f"bind {b['module']} {mon} #({widths}) u_{f['name']}_{s} ({', '.join(conns)});")
        else:       # Icarus gives $bits of a hierarchical name as 0 in a parameter: the width is compared at time 0 instead
            inst.append(f"  {mon} u_{f['name']}_{s} ({', '.join(conns)});")
            inst += [f"  initial if ($bits({ref}{port_of(f, s, x['name'])}) != {x['width']}) $display(\"FDA_CONTRACT error: violation iface={f['name']} "
                     f"side={s} at={bname} rule=width signal={x['name']}\");" for x in f["signals"]]
    for f in wires:
        a, b = blocks[f["from"]], blocks[f["to"]]
        ref = "" if simulator == "verilator" else f"{toplevel}."
        conns = [f".clk({ref}{a['instance']}.{a['clock']})"]
        conns += [f".{x['name']}_{e}({ref}{blk['instance']}.{port_of(f, side, x['name'])})"
                  for x in f["signals"] for e, blk, side in (("a", a, "from"), ("b", b, "to"))]
        line = f"fda_wire_{f['name']} u_wire_{f['name']} ({', '.join(conns)});"
        inst.append(f"bind {toplevel} {line}" if simulator == "verilator" else "  " + line)
    if simulator == "verilator":
        return _no_coverage(parts + inst), [], expect
    return _no_coverage(parts + ["module fda_hier_root;", *inst, "endmodule"]), ["fda_hier_root"], expect


def _no_coverage(lines: list[str]) -> str:
    """The monitors are not the design: they stay out of its code coverage."""
    return "\n".join(["/* verilator coverage_off */", *lines, "/* verilator coverage_on */"]) + "\n"


def monitor_sources(design: Path, toplevel: str, simulator: str, out_dir: Path) -> tuple[list[Path], list[str], list[str]]:
    """For ``flow/cocotb_run.py``: (extra sources, extra root modules, expected ``on`` lines). Nothing for a design without ``--hier on``."""
    if not is_on(design):
        return [], [], []
    data = load(design)
    if check_contracts(data):
        return [], [], []
    text, roots, expect = monitor_text(data, toplevel, simulator)
    if not text:
        return [], [], []
    out_dir.mkdir(parents=True, exist_ok=True)
    f = out_dir / "fda_contract_monitors.sv"
    f.write_text(text)
    return [f], roots, expect


# ---- what a log says ------------------------------------------------------------------------------------------------------------------

_VIOLATION = re.compile(r"FDA_CONTRACT error: violation iface=(\w+) side=(\w+) at=(\w+) rule=(\w+) signal=(\w+)")


def violations(text: str) -> list[dict[str, str]]:
    seen = dict.fromkeys(m.groups() for m in _VIOLATION.finditer(text or ""))
    return [dict(zip(("iface", "side", "at", "rule", "signal"), g)) for g in seen]


def owner_of(data: dict, v: dict, under_test: str | None = None) -> tuple[str, str | None]:
    """Whose fault a violation is: ``("rtl", block)``, ``("rtl", None)`` (the top-level wiring), ``("bench", block)`` (the block's own bench drove
    the breaking value) or ``("tests", None)`` (the whole design's bench did)."""
    if v["rule"] == "wiring":
        return "rtl", None
    if v["rule"] == "width":
        return "rtl", v["at"]
    iface = next((f for f in data.get("interfaces") or [] if f.get("name") == v["iface"]), None)
    sig = next((s for s in (iface or {}).get("signals") or [] if s.get("name") == v["signal"]), None)
    if not sig:
        return "rtl", v["at"]
    # payload rules are about the producer's data whichever end saw them
    driver = iface[sig["driver"]]
    if under_test is not None:
        return ("rtl", under_test) if driver == under_test else ("bench", under_test)
    return ("tests", None) if driver == EXTERNAL else ("rtl", driver)


def describe(v: dict) -> str:
    return f"interface {v['iface']}: rule {v['rule']} broken on signal {v['signal']} (seen at block {v['at']})"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("cmd", choices=["check"])
    ap.add_argument("design", type=Path)
    a = ap.parse_args(argv)
    res = check_design(a.design.resolve())
    for e in res["errors"]:
        print(f"contracts: {e}")
    print(f"contracts: {'valid' if res['ok'] else 'INVALID'}")
    if res["map"]:
        print(json.dumps(res["map"], indent=1))
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
