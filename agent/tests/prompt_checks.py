"""Assertions about private prompt text without quoting it (brief 99): a phrase is kept as ``<sha256>:<length>`` and ``has`` slides a
window of that length over the text. ``phrase_id("...")`` makes an id when a test is written; the phrase itself is never committed."""

from __future__ import annotations

import hashlib


def phrase_id(phrase: str) -> str:
    return f"{hashlib.sha256(phrase.encode()).hexdigest()}:{len(phrase)}"


def has(text: str, pid: str) -> bool:
    sha, n = pid.split(":")
    n = int(n)
    return any(hashlib.sha256(text[i:i + n].encode()).hexdigest() == sha for i in range(len(text) - n + 1))


def _prompts_unavailable_reason() -> str | None:
    """Brief 320: why the private prompts cannot be read here (no checkout, or a checkout that is not at the pinned commit), else None.
    CI checks the private repository out at the pin; a workstation or a worktree often has neither it nor the pin."""
    from agent.core import prompts as P
    try:
        P._manifest(P.prompts_dir(), P.read_pin())
        return None
    except P.PromptUnavailable as e:
        return str(e)[:160]


import pytest  # noqa: E402

_WHY = _prompts_unavailable_reason()
#: skip, naming the reason, a test that reads private prompt text when the prompts are not available at the pin (set FDA_PROMPTS_DIR, and FDA_PROMPTS_UNPINNED=1 for an unpinned checkout, to run it)
needs_prompts = pytest.mark.skipif(_WHY is not None, reason=f"private prompts not available at the pin: {_WHY}")
