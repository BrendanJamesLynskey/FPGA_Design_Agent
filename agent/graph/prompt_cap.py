"""Brief 400: a list of failures joined into a role's instructions has a limit. The instructions are one argument of the CLI's command line, and
the kernel refuses an argument of 131,072 bytes or more."""

from __future__ import annotations

from pathlib import Path
from typing import Sequence

from agent.core.cut import LIST_CHARS

FAILS_CHARS = LIST_CHARS             # the most of the joined list that goes into the instructions; the reason is in agent/core/cut.py


def fails_text(problems: Sequence[str], full_list: Path, limit: int = FAILS_CHARS) -> str:
    """``"; ".join(problems)`` when it is within ``limit``. Over it: the first failures, each whole, then how many were left out and where all of
    them are (written to ``full_list``). A first failure longer than the limit on its own keeps its start and its end."""
    text = "; ".join(problems)
    if len(text) <= limit:
        return text
    full_list.parent.mkdir(parents=True, exist_ok=True)
    full_list.write_text("\n\n".join(problems) + "\n")
    kept: list[str] = []
    for p in problems:
        if len("; ".join([*kept, p])) > limit:
            break
        kept.append(p)
    cut = ""
    if not kept:
        p, half = problems[0], limit // 2
        kept = [f"{p[:half]} [... {len(p) - 2 * half} characters cut ...] {p[-half:]}"]
        cut = "the first failure is too long and is cut in the middle; "
    return f"{'; '.join(kept)} [{cut}{len(problems) - len(kept)} of {len(problems)} failures left out of this message; the full list is in {full_list}]"
