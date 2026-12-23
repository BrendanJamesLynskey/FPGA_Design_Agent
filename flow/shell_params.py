#!/usr/bin/env python3
"""Which parameters of a design belong to the test shell, and where the design uses one of them for something else (brief 356).

The test shell (``shell/rtl/fpga_shell.sv``) is the serial register link used to test a design. Its parameters set that link: how long a serial bit is, how long the
shell waits for the rest of a frame, what its ID registers read. The top module has to declare them to pass them on, so they are in sight when the design is written, and two
December designs took the link's timeout as a limit of their own bus. A test bench then shortens it to speed up the link, and the design changes behaviour.

``findings`` is exact for what it reports: in a module that instantiates ``fpga_shell``, a parameter whose whole value is handed to a shell parameter is that shell parameter
(also through a plain ``localparam B = A;``); any other use of the name in that module is reported with file and line. A shell parameter set from an expression
(``.CLKS_PER_BIT(CLK_HZ / BAUD)``) makes no claim on the names in it. Nothing is reported for a design with no shell.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import yaml

try:
    from flow.standards_check import _balanced, _line_of, _split_top, strip_comments
except ImportError:                     # run as a script: flow/ itself is on sys.path
    from standards_check import _balanced, _line_of, _split_top, strip_comments     # type: ignore[no-redef]

#: what each parameter of the shell is for (the names are checked against shell/rtl/fpga_shell.sv by the tests)
SHELL_PARAMETERS = {
    "CLKS_PER_BIT": "clocks per bit of the shell's own serial link",
    "TIMEOUT_CYCLES": "the wait after which the serial link gives up on a half-received frame",
    "DESIGN_ID": "the value the shell's DESIGN_ID register reads",
    "BUILD_STAMP": "the value the shell's BUILD_STAMP register reads",
    "SIM_BUILD_ID": "the value the shell's BUILD_ID register reads in simulation",
}
SHELL = "fpga_shell"
#: the parameters whose use elsewhere is a fault. The rest carry an ID or a bit length: a design that shows the same ID or has a second serial port at the same speed is
#: not wrong, so a use of those is advice. Counted on every kept design before it was decided: results/356_three_causes/a/counts.json
FAULT = ("TIMEOUT_CYCLES",)


@dataclass(frozen=True)
class Use:
    file: str
    line: int
    name: str                           # as the design spells it
    shell_parameter: str
    text: str


def _shell_overrides(body: str) -> tuple[list[tuple[int, int]], dict[str, str]]:
    """The spans of the ``fpga_shell #( ... )`` override lists, and {design name: shell parameter} for each whole-name override."""
    spans, names = [], {}
    for m in re.finditer(rf"(?<![\w.$]){SHELL}\s*#\s*\(", body):
        e = _balanced(body, m.end() - 1)
        spans.append((m.start(), e))
        for c in _split_top(body[m.end():e - 1]):
            o = re.fullmatch(r"\s*\.\s*(\w+)\s*\(\s*([A-Za-z_]\w*)\s*\)\s*", c, re.S)
            if o and o.group(1) in SHELL_PARAMETERS:
                names[o.group(2)] = o.group(1)
    return spans, names


def findings(text: str, fname: str) -> list[Use]:
    clean, _ = strip_comments(text)
    out: list[Use] = []
    for m in re.finditer(r"\bmodule\b.*?\bendmodule\b", clean, re.S):
        body = m.group(0)
        spans, names = _shell_overrides(body)
        declared = {d.group(1): d for d in re.finditer(r"(?<![\w.$])([A-Za-z_]\w*)\s*=(?!=)", body) if re.search(r"\b(parameter|localparam)\b[^;=]*$|,\s*(\w+\s+)*(\[[^\]]*\]\s*)?$", body[:d.start()])}
        names = {n: p for n, p in names.items() if n in declared}
        skip = list(spans)
        grew = True
        while grew:                     # `localparam B = A;` with B handed to the shell: A is the shell's as well, and that line is not a use
            grew = False
            for n in list(names):
                a = re.match(r"\s*([A-Za-z_]\w*)\s*(?=[;,)])", body[declared[n].end():])
                if a and a.group(1) in declared and a.group(1) not in names:
                    names[a.group(1)] = names[n]
                    grew = True
                if a and a.group(1) in names:
                    skip.append((declared[n].start(), declared[n].end() + a.end()))
        lines = body.split("\n")
        for n, p in sorted(names.items()):
            for u in re.finditer(rf"(?<![\w.$'`]){re.escape(n)}\b(?!\s*\()", body):
                if u.start() == declared[n].start() or any(a <= u.start() < b for a, b in skip):
                    continue
                k = body.count("\n", 0, u.start())
                out.append(Use(fname, _line_of(clean, m.start()) + k, n, p, " ".join(lines[k].split())))
    return sorted(set(out), key=lambda x: (x.file, x.line, x.name))


def scan(files: list[Path], root: Path | None = None) -> list[Use]:
    return [u for f in files for u in findings(f.read_text(errors="replace"), str(f.relative_to(root) if root else f))]


#: words that say what a length of time is used for; a sentence with a value and none of these only states the value ("TIMEOUT_CYCLES is 100000, not as proposed")
_USE_WORDS = re.compile(r"(?i)\b(after|within|until|unless|when|while|if|exceed\w*|longer|at most|more than|limit\w*|for|also|same)\b")


def asked_for(design: Path, parameter: str) -> str:
    """Where the customer asks for a use of ``parameter``: "the request" or "an answer", else "". A sentence of spec.md, or an answer the customer gave in the interview (not a
    default the agent proposed), that names it and no other shell
    parameter. A sentence that names several is the list of parameters the top module carries, and one that only gives the value asks for nothing."""
    texts = []
    if (design / "spec.md").is_file():
        texts.append(("the request", (design / "spec.md").read_text(errors="replace")))
    try:
        spec = yaml.safe_load((design / "spec.yaml").read_text())
        qs = spec.get("resolved_questions") if isinstance(spec, dict) else None
        texts += [("an answer", str(q.get("answer") or "")) for q in qs or [] if isinstance(q, dict) and q.get("status") == "answered"]
    except (OSError, yaml.YAMLError):
        pass
    for where, t in texts:
        for sentence in re.split(r"(?<=[.!?;:])\s+|\n\s*\n|\n\s*[-*|]", t):
            named = [p for p in SHELL_PARAMETERS if re.search(rf"\b{p}\b", sentence)]
            if named == [parameter] and not (re.search(rf"\b{parameter}\b[`'\")]*\s*(=|:|is|of|\()\s*[`'\"]?\d", sentence) and not _USE_WORDS.search(sentence)):
                return where
    return ""
