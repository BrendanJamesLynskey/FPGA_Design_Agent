#!/usr/bin/env python3
"""A deterministic width check on a generated assertion (brief 260): rules that need only the port widths, no model.

``flow.sva_req.expr_problems`` already refuses a name that is not a port. This module adds three width rules and says which constructs it leaves alone:

1. a bit-select or part-select with plain numbers (``p[40]``, ``p[7:4]``) outside ``[width-1:0]`` (or written the wrong way round);
2. a sized literal whose value does not fit its own size (``4'hFF``, ``8'd300``);
3. an equality or relational comparison (``== != === !== < <= > >=``) of a **bare** port (or ``$past(port)`` / ``$past(port, n)``) with a literal:
   a sized literal whose size is not the port's width (``h_addr == 8'h08`` on a 12-bit port), or an unsized or unsized-based literal whose value
   cannot fit the port (``h_addr < 5000`` on a 12-bit port: the comparison is constant).

Not reasoned about, and skipped without a guess (``width_skipped`` lists each one it met): a comparison with an expression on either side, a comparison
of two ports, a concatenation or replication (``{}``), a part-select with a variable or ``+:`` ``-:`` range, a select on anything but a bare port, a
``$past`` of an expression, a port whose width is not a number, and a name that is a parameter (not a port, so it has no width here).
Signedness is not modelled: a literal's size and value are compared as unsigned bits."""
from __future__ import annotations

import re

#: sized or based literal, then plain decimal, then a system function, an identifier, a two- or three-character operator, anything else
_TOKEN = re.compile(r"""\s*(?:
    (?P<lit>(?P<size>\d*)\s*'\s*(?P<signed>[sS]?)(?P<base>[bBdDhHoO])\s*(?P<digits>[0-9a-fA-F_xXzZ?]+))
  | (?P<num>\d[\d_]*)
  | (?P<sys>\$[A-Za-z_]\w*)
  | (?P<id>[A-Za-z_]\w*)
  | (?P<op>===|!==|==|!=|<=|>=|&&|\|\||<<|>>|\+:|-:|\S)
)""", re.X)
_BITS = {"b": 1, "o": 3, "h": 4}
_CMP = {"==", "!=", "===", "!==", "<", "<=", ">", ">="}
#: tokens that may stand just outside a bare operand of a comparison without changing what the operand is (they bind more loosely than a comparison)
_OUTSIDE = {None, "(", ")", "&&", "||", ","}


def _tokens(expr: str) -> list[tuple[str, str, re.Match]]:
    out, pos = [], 0
    while pos < len(expr):
        m = _TOKEN.match(expr, pos)
        if not m:
            break
        pos = m.end()
        for kind in ("lit", "num", "sys", "id", "op"):
            if m.group(kind) is not None:
                out.append((kind, m.group(kind).strip() if kind != "lit" else re.sub(r"\s+", "", m.group("lit")), m))
                break
    return out


def literal_bits(kind: str, m: re.Match) -> tuple[int | None, int | None]:
    """``(size, significant bits)`` of a literal token: ``size`` is None for an unsized one; ``bits`` is None when the value cannot be counted
    (an ``x``/``z`` in a decimal literal)."""
    if kind == "num":
        return None, int(m.group("num").replace("_", "")).bit_length()
    size = int(m.group("size")) if m.group("size") else None
    base, digits = m.group("base").lower(), m.group("digits").replace("_", "").lower()
    if base == "d":
        return size, (int(digits).bit_length() if digits.isdigit() else None)
    digits = digits.lstrip("0")
    if not digits:
        return size, 0
    first = digits[0]
    if first in "xz?":
        return size, len(digits) * _BITS[base]
    return size, int(first, 16 if base == "h" else 8 if base == "o" else 2).bit_length() + (len(digits) - 1) * _BITS[base]


def _operand(toks: list[tuple[str, str, re.Match]], i: int, step: int):
    """The bare operand that starts (step 1) or ends (step -1) at token ``i``: ``(kind, port_or_lit_index, first, last)`` or None.
    A bare operand is a literal, a port name, or ``$past(name)`` / ``$past(name, n)``."""
    t = toks[i]
    if t[0] in ("lit", "num"):
        return ("lit", i, i, i)
    if step == 1:
        if t[0] == "id":
            return ("port", i, i, i)
        if t[0] == "sys" and t[1] == "$past" and i + 3 < len(toks) and toks[i + 1][1] == "(" and toks[i + 2][0] == "id":
            j = i + 3
            if toks[j][1] == "," and j + 2 < len(toks) and toks[j + 1][0] == "num":
                j += 2
            if j < len(toks) and toks[j][1] == ")":
                return ("port", i + 2, i, j)
        return None
    if t[0] == "id":
        return ("port", i, i, i)
    if t[1] == ")":
        j = i
        while j >= 0 and toks[j][1] != "(":
            j -= 1
        if j >= 1 and toks[j - 1][1] == "$past" and j + 1 < len(toks) and toks[j + 1][0] == "id" and all(toks[k][1] != ")" for k in range(j + 1, i)):
            return ("port", j + 1, j - 1, i)
    return None


def width_check(expr: str, widths: dict[str, int | None]) -> tuple[list[str], list[str]]:
    """``(problems, skipped)`` for one expression. ``widths`` maps a port name to its width (None or absent: unknown, never reasoned about)."""
    problems: list[str] = []
    skipped: list[str] = []
    toks = _tokens(expr)

    def add(lst: list[str], s: str) -> None:
        if s not in lst:
            lst.append(s)

    if any(t[1] in ("{", "}") for t in toks):
        add(skipped, "a concatenation or replication ({}): widths not reasoned about")
    for i, (kind, text, _m) in enumerate(toks):
        if kind == "sys" and text == "$past" and _operand(toks, i, 1) is None:
            add(skipped, "a $past of an expression: width not reasoned about")
    # rule 2: a sized literal that does not fit its own size
    for kind, text, m in toks:
        if kind == "lit" and m.group("size"):
            size, bits = literal_bits(kind, m)
            if size == 0:
                add(problems, f"literal {text} has size 0")
            elif bits is not None and bits > size:
                add(problems, f"literal {text} needs {bits} bits but is sized {size}")
    # rule 1: selects
    for i, (kind, text, _m) in enumerate(toks):
        if kind != "id" or i + 1 >= len(toks) or toks[i + 1][1] != "[":
            continue
        if i > 0 and toks[i - 1][1] in (")", "]", "."):
            add(skipped, f"a select on something other than a bare port, after `{toks[i - 1][1]}`")
            continue
        close = next((j for j in range(i + 2, len(toks)) if toks[j][1] == "]"), None)
        body = [t[1] for t in toks[i + 2:close]] if close else []
        if close is None or not (len(body) in (1, 3) and body[0].isdigit() and (len(body) == 1 or (body[1] == ":" and body[2].isdigit()))):
            add(skipped, f"a select of {text} with a variable or indexed range ({text}[...] not reasoned about)")
            continue
        w = widths.get(text)
        if not w:
            continue
        hi, lo = int(body[0]), int(body[-1])
        if hi < lo:
            add(problems, f"part-select {text}[{hi}:{lo}] is written the wrong way round")
        elif hi > w - 1:
            add(problems, f"{text}[{body[0]}{'' if len(body) == 1 else ':' + body[2]}] is outside {text}'s [{w - 1}:0]")
    # rule 3: a bare port compared with a literal
    for i, (kind, text, _m) in enumerate(toks):
        if kind != "op" or text not in _CMP or i == 0 or i + 1 >= len(toks):
            continue
        left, right = _operand(toks, i - 1, -1), _operand(toks, i + 1, 1)
        before = toks[left[2] - 1][1] if left and left[2] > 0 else None
        after = toks[right[3] + 1][1] if right and right[3] + 1 < len(toks) else None
        bare_l = left is not None and (before in _OUTSIDE or before is None)
        bare_r = right is not None and (after in _OUTSIDE or after is None)
        if not (bare_l and bare_r) or {left[0], right[0]} != {"port", "lit"}:
            if not (left and right and left[0] == "port" == right[0]):
                add(skipped, f"a comparison `{text}` with an expression or a name that is not a port on one side")
            continue
        port, lit = (left, right) if left[0] == "port" else (right, left)
        pname = toks[port[1]][1]
        w = widths.get(pname)
        if not w:
            add(skipped, f"{pname}: no numeric width known")
            continue
        lkind, ltext, lm = toks[lit[1]]
        size, bits = literal_bits(lkind, lm)
        if bits is None:
            continue
        if size is not None and size != w:
            add(problems, f"{pname} is {w} bits wide but is compared with the {size}-bit literal {ltext}")
        elif size is None and bits > w:
            add(problems, f"{ltext} needs {bits} bits and cannot fit {pname}, which is {w} bits wide: the comparison is constant")
    return problems, skipped


def width_problems(expr: str, widths: dict[str, int | None]) -> list[str]:
    return width_check(expr, widths)[0]


def width_skipped(expr: str, widths: dict[str, int | None]) -> list[str]:
    return width_check(expr, widths)[1]


def rule_of(problem: str) -> str:
    """Which rule a problem text belongs to: ``select``, ``literal`` (does not fit its own size) or ``compare`` (a bare port against a literal)."""
    if "-select" in problem or "outside" in problem:
        return "select"
    if "needs" in problem and ("but is sized" in problem or "has size 0" in problem) or "has size 0" in problem:
        return "literal"
    return "compare"
