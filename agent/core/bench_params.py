"""Brief 395: a bench that hands the top module a parameter it does not have is the bench's fault, and the simulator says so in as many words."""

from __future__ import annotations

import re
from pathlib import Path

#: the simulator's words (Verilator, Icarus)
_NO_PARAMETER = (re.compile(r"%Error: Parameters from the command line were not found in the design: ([A-Za-z_]\w*(?: [A-Za-z_]\w*)*)"),
                 re.compile(r"error: parameter `([A-Za-z_]\w*)` not found in `\w+`"))


def missing_parameters(text: str) -> list[str]:
    out: list[str] = []
    for rx in _NO_PARAMETER:
        for m in rx.finditer(text or ""):
            out += m.group(1).split()
    return sorted(set(out))


def asked_for(names: list[str], design: Path) -> list[str]:
    """Those of ``names`` that the request or the approved architecture names."""
    asked = "\n".join(f.read_text(errors="replace") for f in (design / "spec.md", design / "architecture.yaml") if f.is_file())
    return [n for n in names if re.search(rf"\b{re.escape(n)}\b", asked)]


def bench_parameter_error(text: str, design: Path) -> list[str]:
    """The parameters the bench passes that the top does not have and that nothing asked for. One the request or the approved architecture names may be
    missing from the RTL through the design's fault, so then nothing is said."""
    names = missing_parameters(text)
    return [] if asked_for(names, design) else names
