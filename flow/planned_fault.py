"""Faults made on purpose, one for each requirement line, as edits to a copy of the RTL (brief 461, docs/customer_pages.md).

- :func:`by_code`: where a line names a number or a comparison that stands in exactly one place of the RTL, code makes the fault.
- :func:`read_edits`: otherwise a model writes it as OLD/NEW blocks. The edits written are compared with the edits applied: one that cannot be read, or whose
  OLD text does not stand exactly once, is an error and never left out quietly.
- :func:`file_facts`, :func:`file_fault`: a line about a pin, a clock period or a default value is compared with the design's files, and the comparison is
  tried on text with that figure changed.

Nothing here writes to the delivered design."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from flow import sources

MAX_EDITS = 3

#: a line with a time, a count, a limit or a wait gets a second fault, the smallest one (one clock, one count, one long wait)
SMALL = re.compile(r"\b\d[\d,_]*\s*(?:ns|us|ms|s|seconds?|minutes?|clocks?|cycles?|ticks?|times|samples?|steps?|readings?|bytes?|words?|entries|[kM]?Hz|baud)\b"
                   r"|\b(?:clocks?|cycles?|ticks?|periods?|time-?outs?|delays?|durations?|milliseconds?|at least|at most|up to|(?:no )?more than|less than|exactly|within"
                   r"|counts?|counted|counter|full|empty|wraps?|limits?|threshold|maximum|minimum|waits?|stretch\w*|until|steady|debounced?|how long)\b"
                   r"|\d\s*(?:\u00b0|\u00ba|\u2103|deg(?:rees?|C|F)?\b)", re.I)          # brief 492: a temperature limit is a limit


def wants_small(line: dict) -> bool:
    return bool(SMALL.search(f"{line.get('line', '')} {line.get('check', '')}"))


def editable(design: Path) -> dict[str, Path]:
    """The design's own SystemVerilog files by their path under ``rtl/``; the simulation stand-ins of vendor cells are not part of the design."""
    base = Path(design) / "rtl"
    return {str(p.relative_to(base)): p for p in sorted(base.rglob("*")) if p.suffix in (".sv", ".v") and "stubs" not in p.name}


# ---- by code ---------------------------------------------------------------------------------------------------------------------------

_LITERAL = re.compile(r"(?<![\w'.])(?:(\d+)'s?([hdbHDB])([0-9A-Fa-f_]+)|(\d[\d_]*))(?![\w'])")
_COMPARES = re.compile(r"at least|at most|or more|or less|>=|<=|\babove\b|\bbelow\b|\bup to\b|\bsmaller\b|\blarger\b|\bmore than\b|\bless than\b|\bexceed|\breach", re.I)
_COMMON = set("the and for not end begin else case default logic assign always comb posedge clk clock rst reset bit bits int with from that this then each "
              "one wdata rdata win addr".split())


def _blank(text: str) -> str:
    """Comments, bit ranges and parameter defaults replaced by spaces, so that positions stay."""
    def spaces(m: re.Match) -> str:
        return re.sub(r"[^\n]", " ", m.group(0))
    return re.sub(r"\bparameter\b[^,\n)]*", spaces, re.sub(r"\[[^\]\[]*:[^\]\[]*\]", spaces, sources.strip_comments(text, "sv")))


def _words(s: str) -> set[str]:
    return {w for w in re.findall(r"[a-z]{3,}", s.lower())} - _COMMON


def by_code(line: dict, design: Path) -> tuple[dict[str, str], str] | None:
    """``({file: new text}, what was done)`` or None. (1) The line speaks of a comparison and names a value in capitals: every comparison with that name in the
    RTL (one or two, all with the same operator) swaps strict and inclusive. (2) A number from 2 up stands once in the RTL as a literal, on a source line that
    shares a word with the requirement: it goes one up, or one down when one up does not fit."""
    files = [(n, p.read_text()) for n, p in editable(design).items()]
    body = f"{line['line']} {line.get('check', '')}"
    if _COMPARES.search(body):
        for name in dict.fromkeys(re.findall(r"\b[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)*\b", line["line"])):
            if len(name) < 3:
                continue
            hits = []
            ident = r"(?:\d+'\(\s*)?\b" + name.lower() + r"\b\s*\)?"
            for f, text in files:
                b = _blank(text)
                for m in re.finditer(r"(?:(?<=[\w\)\]])\s*(>=|<=|>|<)\s*" + ident + r")|(?:" + ident + r"\s*(>=|<=|>|<)(?=\s*[\w(]))", b, re.I):
                    k = 1 if m.group(1) else 2
                    before = b[b.rfind("\n", 0, m.start(k)) + 1: m.start(k)]
                    if m.group(k) == "<=" and before.count("(") <= before.count(")") and not re.search(r"(?<![<>=!])=(?!=)", before):
                        continue                                     # an assignment, not a comparison
                    hits.append((f, m.start(k), m.group(k)))
            if 1 <= len(hits) <= 2 and len({h[2] for h in hits}) == 1:
                op = hits[0][2]
                new = {">=": ">", "<=": "<", ">": ">=", "<": "<="}[op]
                out: dict[str, str] = {}
                for f, pos, _ in sorted(hits, key=lambda h: -h[1]):
                    text = out.get(f, dict(files)[f])
                    out[f] = text[:pos] + new + text[pos + len(op):]
                return out, f"comparison with {name}: {op} became {new}"
    for digits in dict.fromkeys(re.findall(r"(?<![\w.\[:'])(\d+)(?![\w.\]:%])", line["line"])):
        n, hits = int(digits), []
        if n < 2:
            continue
        for f, text in files:
            b = _blank(text)
            for m in _LITERAL.finditer(b):
                v = int(m.group(3).replace("_", ""), {"h": 16, "d": 10, "b": 2}[m.group(2).lower()]) if m.group(2) else int(m.group(4).replace("_", ""))
                end = b.find("\n", m.end())
                if v == n and _words(b[b.rfind("\n", 0, m.start()) + 1: end if end >= 0 else len(b)]) & _words(body):
                    hits.append((f, text, m))
        if len(hits) == 1:
            f, text, m = hits[0]
            width = int(m.group(1)) if m.group(1) else 32
            v = n + 1 if n + 1 < 2 ** width else n - 1
            new = f"{width}'d{v}" if m.group(1) else str(v)
            return {f: text[:m.start()] + new + text[m.end():]}, f"the number {m.group(0)} became {new} in {f}"
    return None


# ---- by a model ------------------------------------------------------------------------------------------------------------------------

_BLOCK = re.compile(r"^FILE:\s*(\S+)\s*$|^<{5,} OLD[ \t]*\n(.*?)\n={5,}[ \t]*\n(.*?)\n?>{5,} NEW", re.S | re.M)


def read_edits(text: str, design: Path) -> tuple[dict[str, str], str, int]:
    """``({file: new text}, the fault in one sentence, edits applied)``. ValueError, with what is wrong, when any edit that was written cannot be applied."""
    said = re.search(r"^FAULT:\s*(.+)$", text, re.M)
    hunks, name = [], None
    for m in _BLOCK.finditer(text):
        if m.group(1):
            name = m.group(1)
        elif name:                                                   # an edit without a FILE line of its own belongs to the file named last
            hunks.append((name, m.group(2), m.group(3)))
    written = max(len(re.findall(p, text, re.M | re.I)) for p in (r"^[ \t]*<{3,}[ \t]*OLD\b", r"^[ \t]*>{3,}[ \t]*NEW\b"))   # counted loosely: a badly marked edit is not skipped
    if len(hunks) != written:
        raise ValueError(f"an edit could not be read: {written} written, {len(hunks)} understood")
    if not hunks:
        raise ValueError("no FILE / OLD / NEW edit found")
    if len(hunks) > MAX_EDITS:
        raise ValueError(f"more than {MAX_EDITS} edits")
    files = editable(design)
    out: dict[str, str] = {}
    for name, old, new in hunks:
        rel = name if name in files else next((f for f in files if Path(f).name == Path(name).name), None)
        if rel is None:
            raise ValueError(f"{name} is not one of the design's files")
        now = out.get(rel, files[rel].read_text())
        if now.count(old) != 1:
            raise ValueError(f"the OLD text for {rel} occurs {now.count(old)} times in the file, not once: {old[:120]!r}")
        if old == new:
            raise ValueError(f"an edit of {rel} changes nothing")
        out[rel] = now.replace(old, new)
    return out, (said.group(1).strip() if said else ""), len(hunks)


# ---- figures in the design's files -----------------------------------------------------------------------------------------------------

FACTS = ("pin", "clock_period_ns", "parameter_default")


def _number(s: Any) -> float | None:
    t = str(s).replace("_", "").replace(",", "").strip()
    m = re.fullmatch(r"(?:\d*'s?([hdb]))?([0-9A-Fa-f.]+)(?:\s*(?:ns|clocks|cycles))?", t)
    try:
        return None if not m else float(int(m.group(2), {"h": 16, "d": 10, "b": 2}[m.group(1)])) if m.group(1) else float(m.group(2))
    except ValueError:
        return None


def _same(a: Any, b: Any) -> bool:
    x, y = _number(a), _number(b)
    return a is not None and (x == y if x is not None and y is not None else str(a).strip().lower() == str(b).strip().lower())


def _find(fact: dict, xdc: str, top: str) -> re.Match | None:
    n = re.escape(str(fact["name"]))
    if fact["what"] == "pin":
        return re.search(r"PACKAGE_PIN\s+(\w+)[^\n]*get_ports\s*\{?\s*" + n + r"(?![\w\[])", xdc)
    if fact["what"] == "clock_period_ns":
        return re.search(r"create_clock[^\n]*-period\s+([\d.]+)[^\n]*get_ports\s*\{?\s*" + n + r"\b", xdc)
    return re.search(r"\b" + n + r"\s*=\s*([^,\n/)]+)", top)


def _texts(design: Path, top: str) -> tuple[str | None, str | None]:
    x = Path(design) / "design.xdc"
    t = next((sources.strip_comments(p.read_text(), "sv") for p in editable(design).values() if re.search(r"\bmodule\s+" + re.escape(top) + r"\b", p.read_text())), None)
    return re.sub(r"(?m)^\s*#.*$", "", x.read_text()) if x.is_file() else None, t


def file_facts(line: dict, design: Path, top: str) -> dict[str, Any]:
    """``{"status": "pass"|"fail"|"not run", "found": [...], "why"}`` for a line about figures in the design's files."""
    xdc, rtl = _texts(design, top)
    for f in line["facts"]:
        if (rtl if f["what"] == "parameter_default" else xdc) is None:
            return {"status": "not run", "found": [], "why": "the design has no " + ("top module file" if f["what"] == "parameter_default" else "design.xdc yet")}
    found = [{**f, "found": m.group(1).strip() if (m := _find(f, xdc or "", rtl or "")) else None} for f in line["facts"]]
    return {"status": "pass" if all(_same(x["found"], x["value"]) for x in found) else "fail", "found": found, "why": ""}


def file_fault(line: dict, design: Path, top: str) -> dict[str, Any]:
    """The same comparison on text with the first figure changed: ``{"made", "edit", "caught"}``."""
    xdc, rtl = _texts(design, top)
    f = line["facts"][0]
    m = _find(f, xdc or "", rtl or "")
    if m is None:
        return {"made": False, "why": "the figure is not in the files"}
    was = m.group(1).strip()
    n = _number(was)
    new = "ZZ99" if f["what"] == "pin" else None if n is None else str(int(n) + 1 if n == int(n) else n + 1)
    if new is None:
        return {"made": False, "why": f"the value {was} is not a plain number"}
    text = (rtl if f["what"] == "parameter_default" else xdc) or ""
    broken = text[:m.start(1)] + new + text[m.end(1):]
    again = _find(f, broken, broken)
    return {"made": True, "edit": f"{f['name']}: {was} became {new}", "found_after": again.group(1).strip() if again else None,
            "caught": again is None or not _same(again.group(1), f["value"])}
