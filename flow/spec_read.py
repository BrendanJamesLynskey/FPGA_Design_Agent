"""Brief 413: the one reading of spec.yaml's reset, clocks and ports.

The Clarifier's prompt gives no shape for these fields, so kept specs spell them in several ways (``reset.port`` or ``reset.name``, ``active low`` or
``active_low``, ``frequency: 100 MHz`` or ``freq_mhz: 100``). Every place in the flow that needs one of them reads it here, so two gates cannot read one
spec two ways. The spellings accepted are listed in docs/agent.md ("How spec.yaml is read").

:func:`reset` answers ``input``, ``none`` or ``unclear``. ``unclear`` is an answer: a caller must not then state that there is, or is not, a reset input.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

#: the ways a spec writes "there is none"
_NONE = re.compile(r"(?i)^\W*(?:none|no|n/?a|nil|null|false|not (?:used|applicable|present|needed|required)|unused|no reset(?: (?:input|port|pin|signal))*)\W*$")
#: the same, with a remark after it ("none (every reset is a reconfiguration)")
_NONE_HEAD = re.compile(r"(?i)^\W*(?:none|n/a|no reset(?: (?:input|port|pin|signal))*)\s*(?:[(,;:.-]|$)")
_NO_INPUT = re.compile(r"(?i)\bno (?:board |external )?reset (?:input|port|pin)\b|^\W*no reset\b")
_IDENT = re.compile(r"[A-Za-z_]\w*(?:\[\d+\])?")
#: a port name that says reset: rst, arstn, sys_rst_n, CPU_RESETN, reset_in. Not first, burst, preset, reset_count.
_RESET_NAME = re.compile(r"(?i)^(?:\w*_)?(?:a|s|p|h|po|n|sys|cpu|sync|async)?(?:rst|reset)n?(?:_?(?:n|ni|b|l|i|in|async|sync|btn|pin))*$")
_LOW_NAME = re.compile(r"(?i)(?:^|_)n(?:rst|reset)|(?:rst|reset)_?(?:n|ni|b|l)$|_n(?:_?i|_?in)?$|(?:rst|reset)n_|_n_")
_LOW_HIGH = re.compile(r"(?i)\bactive[\s_-]*(low|high)\b|\b(low|high)[\s_-]*active\b")
_PORT_KEYS = ("port", "name", "signal")
_LEVEL_KEYS = ("polarity", "active", "active_level", "level")
#: a reset named by the request: a phrase, or an identifier that is a reset's name (``rst`` alone, or one with an underscore, a final n or capitals)
_ASKED = re.compile(r"(?i)\breset[\s-]+(?:input|pin|port|button|switch|key|line|signal)\b|\b(?:active[\s_-]*(?:low|high)|synchronous|asynchronous|external|board|global)[\s-]+reset\b")
_ASKED_NAME = re.compile(r"\b(?:\w+_)?(?:[aspAS]|sys_?|cpu_?|CPU_?|SYS_?)?(?:rst|RST|reset(?=_?n|_i)|RESET)(?:_?[nN]|_?[iI]n?|_IN)?\b")
_NOT_ASKED = re.compile(r"(?i)\b(?:no|without(?: an?| any)?|not have an?|needs? no|has no)\s+(?:\w+\s+){0,2}?(?:reset|rst)\w*(?:\s+(?:input|pin|port|button|signal))?")


def base(name: Any) -> str:
    """A port's name without its bit select: ``KEY[0]`` is ``KEY``."""
    return str(name).split("[", 1)[0].strip()


def says_none(v: Any) -> bool:
    """The value says "there is none" (``None`` itself is a field left empty, not a statement)."""
    return v is False or isinstance(v, str) and bool(_NONE.match(v) or _NONE_HEAD.match(v) or v.strip() == "-")


# ---- ports ---------------------------------------------------------------------------------------------------------------------------------
def direction(entry: Any) -> str:
    """``in``, ``out``, ``inout``, ``internal`` (a net of the top with no pin; ``internal_input`` too) or ``""`` (not stated), from ``direction`` or ``dir``."""
    if not isinstance(entry, dict):
        return ""
    d = str(entry.get("direction") or entry.get("dir") or "").strip().lower()
    if d.startswith("internal") or d == "wire":
        return "internal"
    return {"in": "in", "input": "in", "out": "out", "output": "out", "inout": "inout", "bidirectional": "inout"}.get(d, "")


def port_entries(spec: Any) -> list[dict[str, Any]]:
    """The ``ports`` entries, each with its ``name``: a list of mappings, or a mapping of name to entry."""
    ports = spec.get("ports") if isinstance(spec, dict) else None
    if isinstance(ports, dict):
        return [{"name": str(k), **(v if isinstance(v, dict) else {"direction": v} if v else {})} for k, v in ports.items() if not isinstance(v, list)]   # a list: ports by module
    return [p for p in ports or [] if isinstance(p, dict) and p.get("name")] if isinstance(ports, list) else []


# ---- clocks --------------------------------------------------------------------------------------------------------------------------------
_MHZ = {"hz": 1e-6, "khz": 1e-3, "mhz": 1.0, "ghz": 1e3}
_FREQ_KEYS = (("freq_mhz", 1.0), ("frequency_mhz", 1.0), ("mhz", 1.0), ("freq_hz", 1e-6), ("frequency_hz", 1e-6), ("hz", 1e-6), ("frequency", None), ("freq", None))
_QUANTITY = re.compile(r"(?i)^\s*(\d[\d_,]*(?:\.\d+)?(?:e[+-]?\d+)?)\s*([a-z]*)")


def _quantity(v: Any) -> tuple[float, str] | None:
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v), ""
    m = _QUANTITY.match(str(v))
    return (float(re.sub(r"[_,]", "", m.group(1))), m.group(2).lower()) if m else None


def clock_mhz(clock: Any) -> float | None:
    """A clock's frequency in MHz: ``freq_mhz``, ``frequency_mhz``, ``mhz``, ``freq_hz``, ``frequency_hz``, ``frequency`` or ``freq`` with its unit
    (``100 MHz``), else ``period_ns`` or ``period`` with its unit. A bare number under ``frequency`` or ``freq`` has no unit: not read."""
    if not isinstance(clock, dict):
        return None
    for key, scale in _FREQ_KEYS:
        q = _quantity(clock.get(key))
        if q and q[0] > 0:
            unit = _MHZ.get(q[1]) if q[1] else scale
            if unit:
                return round(q[0] * unit, 9)
    for key, plain in (("period_ns", 1.0), ("period", None)):
        q = _quantity(clock.get(key))
        if q and q[0] > 0:
            ns = {"ps": 1e-3, "ns": 1.0, "us": 1e3}.get(q[1]) if q[1] else plain
            if ns:
                return round(1000.0 / (q[0] * ns), 9)
    return None


def clock_period_ns(clock: Any) -> float | None:
    """A clock's period in ns: ``period_ns`` when it is stated, else from :func:`clock_mhz`."""
    q = _quantity(clock.get("period_ns")) if isinstance(clock, dict) else None
    mhz = clock_mhz(clock)
    return q[0] if q and q[0] > 0 and q[1] in ("", "ns") else 1000.0 / mhz if mhz else None


def clock_entries(spec: Any) -> list[dict[str, Any]]:
    """The clocks as their own entries plus ``name``, ``port`` (the entry's, else its name) and ``freq_mhz`` (:func:`clock_mhz`; None when not stated)."""
    clocks = spec.get("clocks") if isinstance(spec, dict) else None
    if isinstance(clocks, dict):
        clocks = [{"name": k, **(v if isinstance(v, dict) else {})} for k, v in clocks.items()]
    out = []
    for c in clocks if isinstance(clocks, list) else []:
        c = {"name": c} if isinstance(c, str) else c
        if isinstance(c, dict) and (c.get("name") or c.get("port")):
            out.append({**c, "name": str(c.get("name") or c["port"]), "port": str(c.get("port") or c["name"]), "freq_mhz": clock_mhz(c)})
    return out


def clock_ports(spec: Any) -> list[str]:
    """What the first clock's port may be called on the top module, best first: its ``port``, its ``name``, ``clk``. Never empty."""
    first = next(iter(clock_entries(spec)), {})
    return list(dict.fromkeys([*(base(first[k]) for k in ("port", "name") if first), "clk"]))


# ---- the registers ----
def register_rows(spec: Any) -> list[dict[str, Any]]:
    """Copies of the entries of ``registers.map``, each with ``offset`` when the spec gives it as ``offset``, ``address`` or ``addr``. A bare list under
    ``registers`` is read as the map (the spec's schema still asks for the mapping)."""
    regs = spec.get("registers") if isinstance(spec, dict) else None
    rows = regs.get("map") if isinstance(regs, dict) else regs
    out = []
    for r in rows if isinstance(rows, list) else []:
        if isinstance(r, dict):
            at = next((r[k] for k in ("offset", "address", "addr") if r.get(k) is not None), None)
            out.append({**r, **({"offset": at} if at is not None else {})})
    return out


# ---- the reset -----------------------------------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Reset:
    state: str                         # input | none | unclear
    port: str | None = None            # the input port, as written in ``ports`` when it is there (``KEY[0]`` keeps its bit); None unless ``input``
    net: str | None = None             # the signal the entry names, whatever the state: with no input it is a net inside the top
    active_low: bool | None = None     # None: neither stated nor said by the name (the house default is active high)
    stated: bool = False               # the level is written in the spec, not taken from the name
    model: str | None = None           # ``reset.model`` as written
    why: str = ""                      # for ``unclear``: a clause that is true of this spec
    kind: str = ""                     # the kind or style as written (synchronous ...)

    @property
    def low(self) -> bool:
        return bool(self.active_low)


def _level(v: Any) -> bool | None:
    """True active low, False active high, None not said."""
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, int):
        return {0: True, 1: False}.get(v)
    m = re.match(r"(?i)\W*(?:active[\s_-]*)?(low|high|negative|positive|neg|pos|[01])(?![a-z0-9])", str(v)) or _LOW_HIGH.search(str(v))
    return next(g for g in m.groups() if g).lower() in ("low", "negative", "neg", "0") if m else None


def _entry_level(entry: dict[str, Any], words: bool = True) -> bool | None:
    for k in _LEVEL_KEYS:
        got = _level(entry.get(k))
        if got is not None:
            return got
    for k, low in (("active_low", True), ("active_high", False)):
        if isinstance(entry.get(k), bool):
            return low if entry[k] else not low
    if words:                                                    # a sentence in another field: only "active low" and "active high" count
        for v in entry.values():
            m = _LOW_HIGH.search(v) if isinstance(v, str) else None
            if m:
                return next(g for g in m.groups() if g).lower() == "low"
    return None


def is_reset_name(name: Any) -> bool:
    return bool(_RESET_NAME.match(base(name))) and base(name).lower() != "preset"


def request_names_reset(request: str) -> str | None:
    """The words with which the request names a reset input, or None. "No reset input" is not one; nor is a register's reset value."""
    text = _NOT_ASKED.sub(" ", request or "")
    m = _ASKED.search(text) or _ASKED_NAME.search(text)
    return " ".join(m.group(0).split()) if m else None


def reset(spec: Any, request: str = "") -> Reset:
    """The reset of a spec. ``request`` (the customer's words), when given, can turn ``none`` into ``unclear``, never the other way."""
    spec = spec if isinstance(spec, dict) else {}
    raw = spec.get("reset")
    many = [r for r in raw if r] if isinstance(raw, list) else []
    raw = many[0] if isinstance(raw, list) and many else None if isinstance(raw, list) else raw
    entry = raw if isinstance(raw, dict) else {}
    text = raw.strip() if isinstance(raw, str) else ""
    model = str(entry["model"]) if entry.get("model") is not None else None
    kind = " ".join(str(entry.get("kind") or entry.get("style") or entry.get("type") or "").split())
    ports = port_entries(spec)
    by_name = {}
    for p in ports:
        by_name.setdefault(base(p["name"]).lower(), p)

    def found(state: str, port: str | None = None, why: str = "", own: bool = True) -> Reset:
        level = _entry_level(entry) if own else None             # ``own``: the reset entry is about this port, not about a net inside the top
        if level is None and own and text:
            level = _level(text) if not _IDENT.fullmatch(text) else None
        name = port if port else named[0] if named else None
        if level is None and name and base(name).lower() in by_name:
            level = _entry_level(by_name[base(name).lower()])
        low = level if level is not None else True if name and _LOW_NAME.search(base(name)) else None
        return Reset(state, port, named[0] if named else None, low, level is not None, model, why, kind)

    def in_ports(name: str) -> dict[str, Any] | None:
        return by_name.get(base(name).lower())

    def as_written(name: str) -> str:
        hit = in_ports(name)
        return name if "[" in name or hit is None else str(hit["name"])

    named = [str(entry[k]).strip() for k in _PORT_KEYS if entry.get(k) and not says_none(entry[k])]
    if text and not says_none(text):
        words = _IDENT.findall(text)
        named += words if len(words) == 1 else [w for w in words if in_ports(w) or is_reset_name(w) and w.lower() != "reset"][:1]
    named += [str(entry[k]).strip() for k in ("source", "pin") if entry.get(k) and in_ports(str(entry[k])) is not None]
    pins = [n for n in named if (hit := in_ports(n)) is not None and direction(hit) in ("in", "inout", "")]
    if pins:                                                     # a name that is an input of ``ports`` wins over one that is not
        return found("input", as_written(pins[0]))
    listed = [p for p in ports if is_reset_name(p["name"]) and direction(p) in ("in", "inout", "")]
    if listed:                                                   # only in ``ports``, or there under another name
        return found("input", str(listed[0]["name"]), own=not named)
    if named and not ports:
        return found("input", named[0])
    denied = says_none(raw) or any(says_none(entry.get(k)) for k in (*_PORT_KEYS, "kind", "type")) or model == "reprogram" \
        or any(isinstance(v, str) and _NO_INPUT.search(v) for v in entry.values())
    if named and entry.get("port") and not says_none(entry["port"]) and in_ports(str(entry["port"])) is None and not denied:
        return found("input", str(entry["port"]).strip())        # ``port`` says it is one, though ``ports`` does not list it
    if named and not denied:
        return found("unclear", None, f"spec.yaml names the reset `{named[0]}` and lists no input port for it")
    asked = request_names_reset(request)
    if asked:
        return found("unclear", None, f"spec.yaml gives no reset input, and the request speaks of a reset (\"{asked}\")")
    if text and not denied or entry and not denied and set(entry) - {"async_waivers", "model"}:
        return found("unclear", None, "spec.yaml describes a reset and names no input port for it")
    return found("none")
