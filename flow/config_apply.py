#!/usr/bin/env python3
"""A configuration value that enters the fast path is applied at a defined point (brief 252; Edwards 2026 ch. 5.5 and question 5.2, generalising brief 188).

A multi-bit configuration value (a limit, a threshold, a mode word) written in a control domain and read on the latency path crosses by a handshake (``xpm_cdc_handshake``
or our own) so that the destination never sees a half-updated value. The crossing alone does not say WHEN the value takes effect: a handshake delivers it whenever it finishes, which
can be in the middle of a frame, so one frame is judged against two limits. The convention: the value takes effect at a defined point, one of

    commit          the control side writes a staged copy and one explicit commit copies every staged word to the working register in one clock (brief 188: IT_CMD COMMIT)
    frame_boundary  the working register loads from the arriving value only at a frame boundary (start of frame, or the idle state between frames)
    static          the value changes only while the datapath is idle or in reset (``reason`` says how that is guaranteed)
    immediate       the value is meant to act on the next clock, as an arm or kill bit is (``reason`` says why); stated so a reader knows it is deliberate

Declared in architecture.yaml on the crossing, next to ``signal`` and ``primitive``::

    applied: {mode: commit, register: c2, staged: c2s, qualifier: M_COMMIT}
    applied: {mode: frame_boundary, register: limit_q, staged: cfg_limit, qualifier: frame_start}
    applied: {mode: static, reason: "written only while the generator is stopped"}
    applied: {mode: immediate, reason: "kill acts on the next clock by design"}

STD-CDC-03 (flow/standards_check.py, advisory: warnings only) says, for each crossing that carries a configuration value (``primitive`` a handshake or array synchroniser, ``signal`` naming a
configuration, limit, threshold, setting, parameter or control value and not a status, counter or timestamp):

    undeclared   no ``applied`` block: nothing says when the value takes effect
    notfound     ``applied`` names a commit or frame_boundary but the RTL has no non-blocking assignment ``register <= ... staged ...``
    unguarded    that assignment is not under ``qualifier`` (the qualifier is not in the condition text just before it): the value moves on any clock, so mid-frame

What it does NOT see: that the qualifier really is a frame boundary or a commit, that the register is the only way the value reaches the datapath, or a value that reaches the datapath by another
route. A pass means the declared structure is in the RTL, not that the design is safe; a ``static`` or ``immediate`` claim is taken on its word and shown with its reason.
"""

from __future__ import annotations

import re
from typing import Any

CONFIG_PRIMS = ("xpm_cdc_handshake", "handshake_cdc", "xpm_cdc_array_single")
MODES = ("commit", "frame_boundary", "static", "immediate")
CONFIG_WORDS = re.compile(r"(?i)\b(config\w*|limit\w*|threshold\w*|setting\w*|parameter\w*|control\w*|mode\w*|vector)\b")
NOT_CONFIG = re.compile(r"(?i)\b(status|counters?|counts?|statistics?|stamps?|timestamps?|results?|done|lock\w*|state|response|data|payload|readback)\b")
_STATIC_WORD = re.compile(r"(?i)\bstatic\b")


def is_config_crossing(x: dict[str, Any]) -> bool:
    """A crossing that carries a configuration value into the design: a handshake or array synchroniser whose signal text names a configuration word and no status word.
    A crossing the author calls static in its signal text (``7 bits, static``) is not asked: it changes only by a deliberate, rare write."""
    sig = str(x.get("signal", ""))
    return (x.get("primitive") in CONFIG_PRIMS and bool(CONFIG_WORDS.search(sig)) and not NOT_CONFIG.search(sig)
            and not _STATIC_WORD.search(sig))


def _strip(text: str) -> str:
    return re.sub(r"//[^\n]*|/\*.*?\*/", lambda m: re.sub(r"[^\n]", " ", m.group(0)), text, flags=re.S)


def _guarded(text: str, start: int, qualifier: str, window: int = 400) -> bool:
    """The condition text in the ``window`` characters before an assignment names ``qualifier`` inside an ``if (...)``, a ``case`` item or a ternary."""
    before = text[max(0, start - window):start]
    # the text since the last begin of an always block bounds the look-back
    m = list(re.finditer(r"\balways(?:_ff|_comb|_latch)?\b", before))
    if m:
        before = before[m[-1].start():]
    q = re.escape(qualifier)
    return bool(re.search(rf"\b(?:if|case[xz]?|else\s+if)\b[^;]*\b{q}\b", before) or re.search(rf"\?\s*[^;]*\b{q}\b", before) or re.search(rf"\b{q}\b[^;]*\?", before))


def check_applied(x: dict[str, Any], texts: dict[str, str]) -> tuple[str, str] | None:
    """(code, text) for a declared ``applied`` block that the RTL does not show; None when it is shown (or static). ``texts`` is every RTL file's text."""
    a = x.get("applied")
    if not isinstance(a, dict) or a.get("mode") not in MODES:
        return "undeclared", f"the applied block needs a mode in {', '.join(MODES)}"
    if a["mode"] in ("static", "immediate"):
        return None if a.get("reason") else ("undeclared", f"a {a['mode']} value needs a reason ({'how the datapath is idle when it changes' if a['mode'] == 'static' else 'why it must act at once'})")
    reg, staged, qual = a.get("register"), a.get("staged"), a.get("qualifier")
    if not (reg and staged and qual):
        return "undeclared", f"mode {a['mode']} needs register (the working register), staged (the value it loads from) and qualifier (the commit or frame-boundary signal)"
    found = False
    for t in texts.values():
        c = _strip(t)
        for m in re.finditer(rf"\b{re.escape(str(reg))}\b(?:\s*\[[^\]]*\])*\s*<=\s*([^;]*\b{re.escape(str(staged))}\b[^;]*);", c):
            found = True
            if not _guarded(c, m.start(), str(qual)):
                return "unguarded", (f"{reg} loads from {staged} on any clock, not under {qual}: the value takes effect mid-frame "
                                     f"(declared {a['mode']})")
    if not found:
        return "notfound", f"declared {a['mode']} but no assignment `{reg} <= ... {staged} ...` is in the RTL"
    return None


def evaluate(arch: dict[str, Any], texts: dict[str, str]) -> list[dict[str, Any]]:
    """Findings (all advisory: level ``warn``) for every configuration crossing of an architecture mapping."""
    out: list[dict[str, Any]] = []
    for i, x in enumerate(arch.get("crossings") or []):
        if not isinstance(x, dict):
            continue
        has = isinstance(x.get("applied"), dict)
        if not (is_config_crossing(x) or has):
            continue
        sig = str(x.get("signal", ""))[:80]
        if not has:
            out.append({"crossing": i, "signal": sig, "code": "undeclared", "level": "warn",
                        "text": "a configuration value crosses into the design with no stated point where it takes effect (applied: commit, frame_boundary or static); "
                                "a handshake delivers it at any time, which can be mid-frame"})
            continue
        r = check_applied(x, texts)
        if r:
            out.append({"crossing": i, "signal": sig, "code": r[0], "level": "warn", "text": r[1]})
    return out
