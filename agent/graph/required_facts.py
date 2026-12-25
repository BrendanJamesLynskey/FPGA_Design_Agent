"""The board and shell facts a role must be given, checked before the call (brief 393).

The facts themselves are put into a role's request by code (``agent.core.boards``: port widths, where the indexed parts are; the private
prompts: what the test shell's parameters are for). This module reads the same board files again, on its own, and looks for each fact in
the request as it is about to be sent. A fact that is missing stops the run before the model is called, naming the fact: an injection that
was removed, renamed or lost on one path shows at once, not after a design has been built on a guess.

``--required-facts off`` takes the check out.
"""

from __future__ import annotations

import re

from agent.core.boards import left_to_right, port_buses, port_groups

#: the parameters of the test shell's own serial link: a role that sees one in the specification must be told what it is for
SHELL_LINK_PARAMETERS = ("TIMEOUT_CYCLES", "CLKS_PER_BIT")
SHELL_ROLES = ("model", "tests", "rtl")


class RequiredFactMissing(Exception):
    """A role's request lacks a fact it must be given. No model was called."""


def missing(board: str | None, role: str, stage_n: int, prompt: str, spec_text: str = "", no_shell: bool = False) -> list[str]:
    """The required facts that ``prompt`` (the request's instructions, without the design's files) does not state."""
    out = []
    for name, bits in port_buses(board).items():                 # every role: the board's port widths
        idx = f"{bits[-1]}:{bits[0]}" if bits == list(range(bits[0], bits[-1] + 1)) else None
        line = (rf"\[{idx}\]" if idx else r"\[[\d,\-]+\]") + rf":[^\n]*(?<![\w\[]){re.escape(name)}(?!\w)"
        if not re.search(line, prompt):
            out.append(f"port width: {name} [{idx or 'non-contiguous'}] of board {board}")
    for pins in port_groups(board).values():
        if f"one bit each: {', '.join(pins)}" not in prompt:
            out.append(f"single-bit group: {', '.join(pins)} of board {board}")
    for row in left_to_right(board).get("rows") or []:           # every role: which end is on the left
        if f"{row['what']}: leftmost {row['left']}, rightmost {row['right']}" not in prompt:
            out.append(f"left-to-right order: {row['what']} of board {board}")
    if not no_shell and role in SHELL_ROLES and stage_n == 2:    # the shell's parameters, when the specification puts one in sight
        for p in SHELL_LINK_PARAMETERS:
            if re.search(rf"\b{p}\b", spec_text) and not any(p in para and re.search(r"serial\s+link", para) for para in re.split(r"\n(?=\s*[-*#]|\s*\n)", prompt)):
                out.append(f"shell parameter: {p} belongs to the test shell's serial link")
    return out


def check(cfg, design, role: str, stage_n: int, prompt: str) -> None:
    """Raise :class:`RequiredFactMissing` when the request lacks a required fact."""
    if getattr(cfg, "required_facts", "off") != "on":
        return
    f = design / "spec.yaml"
    gone = missing(getattr(cfg, "board", None), role, stage_n, prompt, f.read_text(errors="replace") if f.is_file() else "", bool(getattr(cfg, "no_shell", False)))
    if gone:
        raise RequiredFactMissing(f"the {role} role's request at stage {stage_n} lacks {len(gone)} required fact(s): {'; '.join(gone[:6])}. "
                                  "The run stops before the call (--required-facts off takes this check out).")
