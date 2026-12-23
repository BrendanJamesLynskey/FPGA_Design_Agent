"""SYNCASYNCNET per bit of a top-level input bus (brief 352; used on boards Quartus builds).

Verilator's SYNCASYNCNET ("signal flopped as both synchronous and async") tracks a whole bus as one net. A board whose keys are one port, such as the
DE10-Lite's ``KEY[1:0]``, then gets the finding for a reset synchroniser on ``KEY[0]`` beside an ordinary synchroniser on ``KEY[1]``, though no bit is used both
ways, and the port cannot be renamed because the pins are assigned by name. Verilator stays the judge: it reads a copy of the top in which the bus is one port
per bit. Only when that copy has no SYNCASYNCNET finding at all is the rule off for the real sources, where every other rule is judged as before. A bus that is
used in any way but single bits with a number is not split, so its finding stands."""
from __future__ import annotations

import re
from pathlib import Path

RULE = "SYNCASYNCNET"
OFF = f"-Wno-{RULE}"
_FOUND = re.compile(rf"^%Warning-{RULE}: \S+?:\d+:\d+: .*'([^']+)'\s*$", re.M)
_COMMENT = re.compile(r"//[^\n]*|/\*.*?\*/", re.S)


def split_port(text: str, port: str) -> str | None:
    """``text`` with the input bus ``port`` declared and used as ``<port>__<bit>``; None when it is not a plain input bus or is used other than bit by bit.
    Comments are blanked and the line numbers kept."""
    code = _COMMENT.sub(lambda m: "\n" * m.group(0).count("\n"), text)
    decl = re.compile(rf"\binput\s+(?:(?:logic|wire)\s+)?\[\s*(\d+)\s*:\s*(\d+)\s*\]\s*{re.escape(port)}\b(?!\s*\[)")
    d = decl.findall(code)
    if len(d) != 1:
        return None
    lo, hi = sorted(map(int, d[0]))
    code = decl.sub(", ".join(f"input logic {port}__{i}" for i in range(lo, hi + 1)), code)
    code = re.sub(rf"(?<![\w.$]){re.escape(port)}\s*\[\s*(\d+)\s*\]", rf"{port}__\1", code)
    return None if re.search(rf"\b{re.escape(port)}\b", code) else code


def per_bit_copy(text: str, srcs: list[str], top: str, out_dir: Path) -> list[str] | None:
    """The source list with the top's file replaced by its split copy (written under ``out_dir``), or None when a finding in ``text`` is not on such a bus."""
    ports = list(dict.fromkeys(_FOUND.findall(text)))
    if not ports or len(_FOUND.findall(text)) != text.count(f"%Warning-{RULE}"):
        return None
    for i, f in enumerate(srcs):
        code = Path(f).read_text(errors="replace")
        if not re.search(rf"^\s*module\s+{re.escape(top)}\b", code, re.M):
            continue
        for p in ports:
            new = split_port(code, p)
            if new is None:
                return None
            code = new
        out_dir.mkdir(parents=True, exist_ok=True)
        copy = Path(out_dir) / Path(f).name            # the same file name: DECLFILENAME stays silent
        copy.write_text(code)
        return [*srcs[:i], str(copy), *srcs[i + 1:]]
    return None


def cleared(text: str) -> bool:
    """The split copy was read to the end (no error) and has no finding of the rule."""
    errors = [l for l in text.splitlines() if l.startswith("%Error") and "Exiting due to" not in l]
    return not errors and f"%Warning-{RULE}" not in text


def note(text: str) -> str:
    return (f"[{RULE} judged per bit: {', '.join(dict.fromkeys(_FOUND.findall(text)))} is one bus, and no single bit of it is used both as an asynchronous reset and as data]")
