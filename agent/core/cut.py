"""The limits on text that goes to a role, and the only ways it is cut (brief 411, docs/agent.md "What a role is told").

Two kinds of text, two rules. A **list of findings** is never cut inside a finding: whole findings up to a limit, then one line that counts and names
the rest. A **log** or one long message may be cut, but its failing lines survive and the text says that it was cut. Every cut leaves a marker that
:func:`cuts` finds, so the run's record can say what a role was not given."""

from __future__ import annotations

import re
from typing import Sequence

#: a list of findings in one message, in bytes of UTF-8. The instructions are one argument of the CLI's command line, which the kernel refuses at 131,072
#: bytes, and one request can hold two such lists beside its fixed text
LIST_CHARS = 20_000
#: one finding or one message: more than the longest finding seen (2,600), so only a log pasted into a finding is cut
ITEM_CHARS = 6_000
#: findings that one gate line carries in brackets: less than ITEM_CHARS, so that the line is never cut inside one of them
INNER_CHARS = 5_000
#: the tail of a tool's log beside the finding it belongs to: the end of a log says how it ended, the failing lines are kept apart
LOG_CHARS = 3_000
#: the last tool output shown beside failing lines that the message already holds whole
SUPPORT_CHARS = 6_000
#: findings of one rule in a gate's own lines: the message has LIST_CHARS as well; this keeps a runaway checker out of the run's state
FINDINGS = 100
#: a tool's result inside a role's own session
RESULT_CHARS = 20_000
#: the value of one failed check, inside that check's line (a list of ids)
VALUE_CHARS = 1_500
#: one free-text field of a finding that a model wrote
FIELD_CHARS = 2_000

FAILING = re.compile(r"%(?:Error|Warning|Fatal)|\b(?:error|fatal|failed|failure|traceback)\b|^E\s|\bFAIL\b|(?:Error|Exception)\b|Assertion|"
                     r"syntax error|CRITICAL WARNING|\.(?:s?vh?|vhdl?):\d+:\d+:|"
                     # brief 416: the verification gate's failed checks, a Vivado timing path, and the bring-up artefact check
                     r"(?-i:^\s*BAD\s)|(?-i:\bVIOLATED\b)|(?-i:\bNOT READY\b)|^bringup artefacts: (?!ready\b)", re.I)
_CLEAN = re.compile(r"\b(?:0|no) (?:errors?|failed|failures?)\b|\bFAIL=0\b", re.I)
_CUT = re.compile(r"\[\.\.\. \d+ characters cut[^\]]*\.\.\.\]|\[\d+ more not shown[^\]]*\]|\[[^\[\]]*\d+ of \d+ failures left out[^\]]*\]")
_NAME = re.compile(r"\b(?:CUST|REQ|F|S|STD|RPT|PORT|CONST|FDA)-[\w-]*\w|(?<![\w./-])[\w./-]{1,120}\.(?:py|svh?|vh?|vhdl?|xdc|sdc|ya?ml)(?::| line )\d+")


def size(text: str) -> int:
    return len(text.encode("utf-8", "replace"))


def cuts(text: str) -> list[str]:
    """The markers of every cut in a text."""
    return list(dict.fromkeys(_CUT.findall(text)))


def clip(text: str, limit: int = ITEM_CHARS) -> str:
    """One message: whole within ``limit``, else its start, then the rest as :func:`log` cuts it."""
    text = str(text)
    if len(text) <= limit:
        return text
    head = limit // 2
    return text[:head] + "\n" + log(text[head:], limit - head)


def log(text: str, limit: int = LOG_CHARS) -> str:
    """A log: whole within ``limit``, else the failing lines of the part that is cut (the first ones, up to ``limit``), a marker, and the log's tail."""
    text = str(text)
    if len(text) <= limit:
        return text
    at = text.find("\n", len(text) - limit)                  # the tail starts at a line, unless its first line is most of it
    at = at + 1 if 0 <= at < len(text) - limit // 2 else len(text) - limit
    kept, room, left = [], limit, 0
    for line in text[:at].splitlines():
        if FAILING.search(line) and not _CLEAN.search(line):
            short = line[:600]
            if left or room < len(short) + 1:
                left += 1
                continue
            kept.append(short)
            room -= len(short) + 1
    lost = at - sum(len(x) + 1 for x in kept)
    if not left and lost < 200:                              # the part to cut is almost all failing lines: a cut would lose less than its marker says
        return text
    # brief 416: the marker claims only what is so: how many failing lines it kept, and how many it lost
    above = f"; {len(kept)} failing line{'s' if len(kept) != 1 else ''} from before the cut {'are' if len(kept) != 1 else 'is'} above" if kept else ""
    more = f", {left} {'more ' if kept else ''}failing line{'s' if left != 1 else ''} not shown" if left else ""
    return "\n".join([*kept, f"[... {lost} characters cut{above}{more} ...]", text[at:]])


def name_of(item: str) -> str:
    """How a finding that is not shown is named: its ids or places, else its first words."""
    found = list(dict.fromkeys(_NAME.findall(item)))[:2]
    return " ".join(found) if found else " ".join(item.split())[:60]


def choose(items: Sequence[str], limit: int = LIST_CHARS) -> tuple[list[str], list[str]]:
    """``(shown, left)``: whole findings in their order up to ``limit`` (the first always), and the rest."""
    shown: list[str] = []
    used = 0
    for k, item in enumerate(items):
        used += size(item) + 2
        if shown and used > limit:
            return shown, list(items[k:])
        shown.append(item)
    return shown, []


def more(left: Sequence[str]) -> str:
    """The one line that stands for the findings not shown; "" for none."""
    if not left:
        return ""
    names = list(dict.fromkeys(name_of(x).replace("[", "(").replace("]", ")") for x in left))
    said = ", ".join(names[:60]) + (f", and {len(names) - 60} others" if len(names) > 60 else "")
    return f"[{len(left)} more not shown: {said}]"


def listed(items: Sequence[str], limit: int = LIST_CHARS, sep: str = "\n") -> str:
    """``items`` joined, each whole, with the line for the rest."""
    shown, left = choose([str(x) for x in items], limit)
    return sep.join([*shown, *([more(left)] if left else [])])


def capped(items: Sequence[str], count: int = FINDINGS) -> list[str]:
    """The first ``count`` items, and one more line that counts and names the rest."""
    return [*items[:count], *([more(items[count:])] if len(items) > count else [])]


def value(items: Sequence[object], limit: int = VALUE_CHARS) -> str:
    """The value of a failed check that is a list: ``[n] a, b, ...`` with whole items up to ``limit``, and how many are not shown."""
    return f"[{len(items)}] " + listed([str(x) for x in items], limit, ", ")


def head(text: str, limit: int) -> str:
    """The start of a source document or a tool's result, and how much of it is not shown."""
    text = str(text)
    return text if len(text) <= limit else text[:limit] + f"\n[... {len(text) - limit} characters cut ...]"
