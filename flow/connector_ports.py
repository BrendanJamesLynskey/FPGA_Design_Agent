"""Which connector pin a port of ``spec.yaml`` is tied to (brief 493).

A signal that arrives over a cable has the customer's name (``spi_cs_n``), and the board's name for its pin (``JA[1]``) says nothing about it. The rules on port names
(:mod:`agent.core.constraints`, :mod:`agent.core.constraints_sdc`, :mod:`flow.quartus.project`) therefore let such a port keep its own name on the top, when ``spec.yaml``
ties it to a **connector pin** and the constraints put it on exactly that pin. This module reads the tie, for both vendors' boards:

* the fields read are ``pins``, ``pin``, ``resource``, ``board_resource``, ``board_port``, ``connector``, ``board_pin_role``, ``pin_role`` and ``role``. A ``note`` or a
  ``description`` is prose and ties nothing;
* a pin is named by the board's own port (``JA[1]``, ``ck_io3``, ``ARDUINO_IO[4]``; brackets mean the board file's index), by the connector's own pin number (``JA pin 1``,
  ``JA1``, ``pmod_ja_pin_1``, ``Pmod JA pins 2 to 4``: the number printed on the connector, whatever index the board file starts at), or by the package pin (``C17``);
* a port of several bits takes a list in its order, bit 0 first, and a range lowest first (as ``board_constraints`` does), and only when the number of pins is the width;
* a role that says the pin is another signal's, or is not used (``not JA pin 1``, ``mirrors the signal on JA1``), ties nothing, nor does one that names a second connector;
* a choice (``JA pin 3 or pin 4``) ties nothing, and neither does a list whose own words give another order (``bit 0 = JA3``, ``LSB on pin 4``, ``MSB first``);
* all the fields must agree. A one-bit port whose entry names two pins, or a pin the board does not have, is tied to nothing. So is one tied to a fixed peripheral (an
  LED, a switch, the display): that pin has one meaning on the board, and the board's name says it.
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from typing import Any, NamedTuple

import yaml

from flow import spec_read

FIELDS = ("pins", "pin", "resource", "board_resource", "board_port", "connector", "board_pin_role", "pin_role", "board pin role", "role")
_PMOD = re.compile(r"(?:pmod_?)?j?(xadc|[a-h])", re.I)
_HEADER = re.compile(r"ck_(?:io\w*|a|miso|mosi|sck|ss|scl|sda)|pio|arduino_(?:io|a)|gpio|rpi_gpio|user_dio|pl_gpio|grove\d*|exp_[pn]_io|xa_[np]|pmod_ab|fmc_\w+", re.I)
_PMOD_PINS = (1, 2, 3, 4, 7, 8, 9, 10)                         # pins 5, 6, 11 and 12 of a 12-pin Pmod are ground and supply
_END = r"(?![\w\]]|\.\d|\s*-?\s*(?:pin|way|V)\b)"               # "JA, 3.3 V" and "a JA 6-pin plug" name no pin
_LIST, _TO = r"(?:,\s*and\s+then|,\s*then|,\s*and|,|and\s+then|then|and|plus|&|/)", r"(?:to|through|thru|up to|\.\.\.?|-|\u2013)"
_NUMBERS = rf"\d+(?:\s*(?:{_LIST}|{_TO}|:)\s*(?:pins?\s*)?\d+)*{_END}"
_WORD = r"(?:pmod[\s_]*)?j(?P<a>[a-h]|xadc)|pmod[\s_]*(?P<b>[a-h])"


_PLACE = r"(?:pmod|connector|header|port|socket|shield)"


class Pin(NamedTuple):
    port: str           # the board's own port name
    pin: str            # the package pin


def _split(port: str) -> tuple[str, int | None]:
    m = re.fullmatch(r"(\w+?)(?:\[(\d+)\]|(\d+))?", port)
    return (m.group(1), int(m.group(2) or m.group(3)) if (m.group(2) or m.group(3)) else None) if m else (port, None)


def _pmod_letter(base: str) -> str | None:
    if not re.match(r"j|pmod", base, re.I):
        return None
    m = _PMOD.fullmatch(base)
    return m.group(1).lower() if m else None


@lru_cache(maxsize=64)
def _board_pins(board_dir: Path) -> dict[str, str]:
    """``{board port: package pin}`` from the board's pin file, for either vendor."""
    y = yaml.safe_load((board_dir / "board.yaml").read_text()) or {}
    if y.get("master_xdc"):
        from tools.inventory_check import parse_xdc
        return {p: v[0] for p, v in parse_xdc((board_dir / y["master_xdc"]).read_text())[0].items()}
    f = board_dir / str(y.get("master_pins") or "pins.yaml")
    groups = (yaml.safe_load(f.read_text()) or {}).get("groups") or [] if f.is_file() else []
    return {p: str(v["pin"]) for g in groups for p, v in (g.get("pins") or {}).items()}


class Board(NamedTuple):
    ports: dict[str, Pin]                       # lower-case board port on a connector -> Pin
    numbered: dict[str, dict[int, Pin]]         # Pmod letter -> {number on the connector: Pin}
    by_pin: dict[str, Pin]
    indexed: dict[str, dict[int, Pin]]          # lower-case bus name of any connector -> {index: Pin}


@lru_cache(maxsize=64)
def connectors(board_dir: Path) -> Board:
    """The board's connector pins. A name that is not on a connector (LED, SW, UART, VGA, a clock) is not in it."""
    ports: dict[str, Pin] = {}
    fams: dict[str, dict[int, Pin]] = {}
    letters: dict[str, dict[int, Pin]] = {}
    for port, pin in _board_pins(board_dir).items():
        base, i = _split(port)
        letter = _pmod_letter(base)
        diff = re.fullmatch(r"J[A-E]\d_[PN]", port)
        if not (letter or diff or _HEADER.fullmatch(base) or _HEADER.fullmatch(port)):
            continue
        ports[port.lower()] = p = Pin(port, pin)
        if i is not None:
            fams.setdefault(base.lower(), {})[i] = p
            if letter:
                letters.setdefault(letter, {})[i] = p
    numbered = {}
    for letter, have in letters.items():
        if len(have) == len(_PMOD_PINS):
            numbered[letter] = dict(zip(_PMOD_PINS, (have[i] for i in sorted(have))))
    return Board(ports, numbered, {p.pin.upper(): p for p in ports.values()}, fams)


def _numbers(text: str, have: Any) -> list[int]:
    """The numbers a text lists, bit 0 first: ``1, 2 and 4``; a range (``2 to 4``) is the pins there are between its ends, lowest first."""
    out: list[int] = []
    for part in re.split(rf"\s*{_LIST}\s*", text):
        ends = [int(x) for x in re.findall(r"\d+", part)]
        if len(ends) == 2:
            out += [n for n in sorted(have) if min(ends) <= n <= max(ends)] if min(ends) in have and max(ends) in have else [-1]
        else:
            out += ends
    return out


def pins_named(text: str, board: Board, bus: bool = False) -> list[Pin | None]:
    """The connector pins a role or pin field names, in its order; ``None`` for a connector pin the board does not have. ``bus``: the connector may be said once for several
    pins (``JD: bit 0 on pin 4, bit 1 on pin 3``)."""
    found: list[tuple[int, list[Pin | None]]] = []

    def ends(m: re.Match) -> str:                    # IO2 to IO5, JA1 to JA4, ck_io2-ck_io5: a range that repeats its name
        name, a, b = m["name"], m["x"], m["y"]
        return f"{name}[{a}:{b}]" if name.lower() in board.indexed and not _pmod_letter(name) else f"{name} pins {a} to {b}" if _pmod_letter(name) else f"{name}{a} to {b}"

    left = re.sub(rf"(?<!\w)(\w+)\s*\[(\d+)\]\s*{_TO}\s*\1\s*\[(\d+)\]", r"\1[\2:\3]", text, flags=re.I)
    left = re.sub(rf"(?<!\w)(?P<name>[A-Za-z]\w*?)(?P<x>\d+)\s*{_TO}\s*(?P=name)(?P<y>\d+)(?!\w)", ends, left, flags=re.I)

    def take(rx: str, make: Any) -> None:
        nonlocal left
        for m in re.finditer(rx, left, re.I):
            if (got := make(m)) is not None:
                found.append((m.start(), got))
                left = left[:m.start()] + " " * (m.end() - m.start()) + left[m.end():]

    def bracket(m: re.Match) -> list[Pin | None] | None:
        have = board.indexed.get(m.group(1).lower())
        if have is None:
            return None
        ns = _numbers(m.group(2), have)
        return [have.get(n) for n in ns]

    def number(m: re.Match) -> list[Pin | None] | None:
        have = board.numbered.get(next(x for x in (m["a"], m["b"]) if x).lower())
        return None if have is None else [have.get(n) for n in _numbers(m["n"], have)]

    def header(m: re.Match) -> list[Pin | None] | None:
        have = board.indexed.get("arduino_io") or board.indexed.get("ck_io")
        return None if have is None else [have.get(n) for n in _numbers(m.group(1), have)]

    take(r"(?<!\w)(\w+)\s*\[\s*([\d:,\s]+)\]", bracket)
    take(r"(?<!\w)[A-Za-z]\w*(?![\w\[])", lambda m: [board.ports[m.group().lower()]] if m.group().lower() in board.ports and not re.fullmatch(r"j[a-h]\d+", m.group(), re.I) else None)
    take(rf"(?<![A-Za-z0-9])(?:{_WORD})(?:'s)?[\s_,:(-]*(?:{_PLACE}[\s_,:(-]*)*(?:pins?|io)[\s_:.-]*(?P<n>{_NUMBERS})", number)
    take(rf"(?<![A-Za-z0-9])pins?[\s_]*(?P<n>{_NUMBERS})[\s,(]+(?:(?:of|on|at|in)\s+)?(?:(?:the|{_PLACE})\s+)*(?:{_WORD})(?![A-Za-z0-9])", number)
    take(rf"(?<![A-Za-z0-9])(?:{_WORD})[\s_.:-]?(?P<n>\d+{_END})", number)
    take(rf"(?<![A-Za-z0-9])(?:arduino|chipkit)(?:[\s_/-]*{_PLACE})?[\s_,:(-]*(?:digital[\s_]*)?(?:(?:pins?|io|d)[\s_:.-]*){{1,2}}({_NUMBERS})", header)
    if re.search(r"\b(?:arduino|chipkit|shield|header)\b", text, re.I):          # "header IO8 and IO9"
        take(rf"(?<!\w)(?:IO|D)({_NUMBERS})", header)
    one = {(m["a"] or m["b"]).lower() for m in re.finditer(rf"(?<![A-Za-z0-9])(?:{_WORD})(?=[\W_\d]|$)", text, re.I)}
    if bus and len(one) == 1 and (have := board.numbered.get(min(one))):
        take(rf"(?<![\w])pins?\s*({_NUMBERS})", lambda m: [have.get(n) for n in _numbers(m.group(1), have)])
    # a package pin on its own (sensor U13 is a part, not a pin): after the word "pin", as the whole field, or beside a pin named another way, which it must then agree with
    said = {t for m in re.finditer(r"\bpins?\b[\s:(]*((?:[A-Z]{1,2}\d{1,2}\b[\s,/]*(?:and\s+)?)+)", text) for t in re.findall(r"[A-Z]{1,2}\d{1,2}", m[1])}
    alone = bool(re.fullmatch(r"[\s,;]*(?:[A-Z]{1,2}\d{1,2}[\s,;]*)+", text))
    beside = bool(found)
    take(r"(?<![\w\[])[A-Z]{1,2}\d{1,2}(?![\w\[])", lambda m: [board.by_pin[m.group().upper()]] if m.group() in board.by_pin and (alone or beside or m.group() in said) else None)
    out: list[Pin | None] = []
    for p in (p for _, ps in sorted(found, key=lambda x: x[0]) for p in ps):
        if p is None or p.pin not in {q.pin for q in out if q}:          # one pin may have two names (a Pmod pin that is also on another header)
            out.append(p)
    return out


_CHOICE = re.compile(r"\d\s*\]?\s*\)?[\s,;(]*(?:or|alternatively|otherwise|failing that)\b|\beither\b", re.I)


# words of doubt, or of another signal's pin: such a role ties nothing, since a guess would be believed
_ANOTHERS = re.compile(r"\b(?:not|never|no longer|but|except|formerly|previously|used to be|reserved|unused|spare|mirrors?|instead|rather than|avoid|next to|beside|adjacent|same as|"
                       r"clocked by|sampled (?:by|on|with)|synchronous (?:to|with)|relative to|in step with|copy of|follows|close to|near(?:by|est)?|which|whose|taken (?:by|up)|occupied|belongs?|sits|"
                       r"elsewhere|already|e\.?g|for example|for instance|such as|provisional\w*|perhaps|maybe|probably|possibly|likely|suggest\w*|prefer\w*|t\.?b\.?[dc]|to be (?:decided|"
                       r"confirmed|chosen|agreed)|undecided|any|whichever)\b"
                       r"|[;.]\s+(?:the|another|other|its|a)\s[^;.]*\b(?:is|are|goes|uses|sits|runs|has)\b"          # a second sentence, about another line
                       r"|\b(?:line|signal|wire|input|output|one|lead)s?\s+(?:is|are|goes|uses|runs|has)\s+(?:on|at|to|over|wired|connected)\b", re.I)
_BACKWARDS = re.compile(r"\brevers\w*|\bdescending\b|\bbackwards?\b|\b(?:highest|top|upper)[\s-]+bit\b|\b(?:MSB|most significant(?: bit)?)[\s-]*(?:first|to|down|\.\.|-|\u2013)|\]\s*first\b", re.I)


def _bits_said(text: str, pins: list[Pin], board: Board, name: str = "") -> dict[int, Pin] | None:
    """The bits of the bus whose pin the words give: ``bit 0 = JA3``, ``LSB on pin 4``, ``pin 1 is d[3]``. None when they give one a pin that cannot be read, or two."""
    out: dict[int, Pin] = {}
    own = rf"|(?<!\w){re.escape(name)}\s*\[?(\d+)\]?(?!\w)" if name and name.lower() not in board.indexed and not _pmod_letter(name) else r"|(?!)()"
    bit = rf"(?:\bbit\s*\[?(\d+)\]?|(?<!\w)\[(\d+)\]|\b(LSB|least significant bit)|\b(MSB|most significant bit){own})"
    said = [(m, m[6]) for m in re.finditer(bit + r"\s*(?:=|->|:|on|is|at|to|goes (?:on|to))\s*([^,;.()]+?)(?=\s*(?:[,;.()]|$|\b(?:and|then|while|with|bit|LSB|MSB|least|most)\b))", text, re.I)]
    ahead = len(said)
    said += [(m, re.split(r"[,;.()]", text[:m.start()])[-1]) for m in re.finditer(r"(?:=|->|:|\bis|\bcarries|\btakes|\bfor)\s*(?:the\s+)?" + bit, text, re.I)]
    for k, (m, where) in enumerate(said):
        if re.search(rf"\d+\]?\s*{_TO}\s*$", text[:m.start()], re.I) or re.match(rf"\s*{_TO}\s*\w", text[m.end():], re.I) or re.match(r"\s*,\s*\d", text[m.end():]):
            continue                                  # "bit0..bit3 on pins 4, 3, 2, 1": the list says the order
        at = 0 if m[3] else len(pins) - 1 if m[4] else int(m[1] or m[2] or m[5])
        there = pins_named(where, board)
        if not there and (n := re.match(r"\s*(?:and\s+)?(?:the\s+)?pin\s*(\d+)\b", where, re.I)):
            letters = {_pmod_letter(_split(p.port)[0]) for p in pins}
            there = [board.numbered.get(letters.pop() or "", {}).get(int(n[1]))] if len(letters) == 1 else []
        there = there or pins_named("header " + where, board)                    # "bit 0 on IO5"
        if not there and k < ahead and re.search(r"\b(?:pins?|io|d|j[a-h]|ck_io)[\s_]*\[?\d", where, re.I):          # it names a pin that is not one of the connector's
            return None
        if len(there) == 1:
            if there[0] is None or at >= len(pins) or out.get(at, there[0]).pin != there[0].pin:
                return None
            out[at] = there[0]
    return out


def _in_order(texts: list[str], pins: list[Pin], board: Board, name: str) -> list[Pin] | None:
    """The bus's pins, bit 0 first: the list as written, or as its own words order it when they place every bit, or both ends of a list the other way round. None when the
    words and the list do not agree, or only say that the order is another (``MSB first``)."""
    said: dict[int, Pin] = {}
    for t in texts:
        if (got := _bits_said(t, pins, board, name)) is None or any(said.get(k, p).pin != p.pin for k, p in got.items()):
            return None
        said |= got
    if len(said) == len(pins):
        whole = [said[i] for i in range(len(pins))]
        return whole if {p.pin for p in whole} == {p.pin for p in pins} else None
    fits = [order for order in (pins, pins[::-1]) if all(order[k].pin == p.pin for k, p in said.items())]
    if any(_BACKWARDS.search(t) for t in texts):
        fits = [f for f in fits if f is not pins]
    if not fits or (fits[0] is not pins and not {0, len(pins) - 1} <= said.keys()):
        return None
    return fits[0]


def _width(entry: dict[str, Any], name: str) -> int | None:
    m = re.search(r"\[\s*(\d+)\s*:\s*(\d+)\s*\]$", name)
    if m:
        return abs(int(m.group(1)) - int(m.group(2))) + 1
    w = str(entry.get("width", 1) or 1).strip()
    r = re.fullmatch(r"\[\s*(\d+)\s*:\s*(\d+)\s*\]", w)
    return abs(int(r.group(1)) - int(r.group(2))) + 1 if r else int(w) if w.isdigit() else None


def _fixed_too(text: str, board_dir: Path, board: Board) -> bool:
    """The text also names a pin that is not on a connector (``LED[3]``, ``UART_TXD_IN``, ``pin H17``): the port is then not only on the connector, and nothing is tied."""
    fixed = {p: pin for p, pin in _board_pins(Path(board_dir)).items() if p.lower() not in board.ports}
    words = {w.lower() for w in re.findall(r"(?<![\w.])[A-Za-z]\w*(?:\[\d+\])?", text)}
    if any(re.sub(r"[\[\]]", "", p).lower() in words for p in fixed if re.fullmatch(r"[A-Za-z]{2,}\[\d+\]", p)):               # LED0 for LED[0]
        return True
    if any(p.lower() in words for p in fixed if "[" in p or "_" in p or (p.isupper() and len(p) > 3)):
        return True
    return bool(set(fixed.values()) & {w for m in re.finditer(r"\bpins?\b[\s:]*((?:[A-Z]{1,2}\d{1,2}[\s,]*)+)", text) for w in re.findall(r"[A-Z]{1,2}\d{1,2}", m.group(1))})


def ties(spec: Any, board_dir: Path) -> dict[str, Pin]:
    """``{port bit: Pin}``: ``spi_cs_n`` for a one-bit port, ``dout[0]`` ... for a bus. Empty when the spec or the board's files cannot be read."""
    out: dict[str, Pin] = {}
    twice: set[str] = set()
    try:
        board = connectors(Path(board_dir))
    except (OSError, KeyError, TypeError, ValueError, AttributeError, yaml.YAMLError):
        return out
    if not board.ports or not isinstance(spec, dict):
        return out
    for e in spec_read.port_entries(spec):
        name = str(e.get("name") or "").strip()
        base = spec_read.base(name)
        if not re.fullmatch(r"[A-Za-z_]\w*", base) or spec_read.direction(e) == "internal":
            continue
        said: list[list[Pin | None]] = []
        number = next((str(v) for k in ("pin", "pins") if (v := e.get(k)) is not None and str(v).isdigit()), None)      # connector: JA with pin: 1
        texts = [("pin " if k in ("pin", "pins") else "") + (", ".join(map(str, v)) if isinstance(v, (list, tuple)) else str(v)) for k in FIELDS if (v := e.get(k)) not in (None, "", [], {}) and not isinstance(v, dict)]
        letters = {(m["a"] or m["b"]).lower() for t in texts for m in re.finditer(rf"(?<![A-Za-z0-9])(?:{_WORD})(?=[\W_\d]|$)", t, re.I)}
        if number and len(letters) == 1:
            texts.append(f"J{min(letters)} pin {number}")
        width = _width(e, name)
        for t in texts:
            got = pins_named(t, board, bus=(width or 1) > 1)
            if got:
                said.append(got)
        if any(_CHOICE.search(t) or _ANOTHERS.search(t) for t in texts if pins_named(t, board)):
            continue
        if not said or any(None in s for s in said) or any({p.pin for p in s} != {p.pin for p in said[0]} for s in said) or _fixed_too("; ".join(texts), board_dir, board):
            continue
        pins = said[0]
        if letters - {_pmod_letter(_split(p.port)[0]) or (m[1].lower() if (m := re.match(r"J([A-E])\d_[PN]$", p.port)) else None) for p in pins}:                # it names a second connector as well
            continue
        if width and width > 1:
            if len(pins) != width or (ordered := _in_order(texts, pins, board, base)) is None:
                continue
            pins = ordered
        mine: dict[str, Pin] = {}
        low = min(map(int, m.groups())) if (m := re.search(r"\[\s*(\d+)\s*:\s*(\d+)\s*\]$", name)) else 0          # d[7:4] is bits 4 to 7 of d
        one = re.search(r"\[(\d+)\]$", name)
        if one and len(pins) == 1:
            mine[f"{base}[{one.group(1)}]"] = pins[0]
        elif width == 1 and len(pins) == 1:
            mine[base] = pins[0]
        elif width is not None and width > 1 and len(pins) == width:
            mine.update({f"{base}[{low + i}]": p for i, p in enumerate(pins)})
        twice |= mine.keys() & out.keys()                       # one bit in two entries: neither is believed
        out.update(mine)
    out = {k: p for k, p in out.items() if k not in twice}
    return out


def of_design(design: Path, board_dir: Path) -> dict[str, Pin]:
    """:func:`ties` of a design folder's ``spec.yaml``; empty when there is none or it cannot be read."""
    try:
        return ties(yaml.safe_load((Path(design) / "spec.yaml").read_text()), board_dir)
    except (OSError, ValueError, yaml.YAMLError):
        return {}


def _norm(name: str) -> str:
    return re.sub(r"[_\-]", "", name).lower()


def near_board_name(port: str, board_ports: Any) -> str | None:
    """The board port a name of the design's own is a near miss of (``ja_2``, ``Led3``, ``uart_rxd_out`` for ``UART_RXD_OUT``), or None: case, underscores and the brackets
    of an index are all that differ. Such a name reads as the board's, so it is refused even for a tied port."""
    base = re.sub(r"\[\d+\]$", "", port)
    for b in board_ports:
        if port == b or base == re.sub(r"\[\d+\]$", "", b):
            return None
    want = {_norm(base), _norm(re.sub(r"\[(\d+)\]$", r"\1", port))}
    for b in sorted(board_ports):
        if _norm(re.sub(r"\[\d+\]$", "", b)) in want or _norm(re.sub(r"\[(\d+)\]$", r"\1", b)) in want:
            return b
    return None
