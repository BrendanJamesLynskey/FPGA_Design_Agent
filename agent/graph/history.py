"""The run's history is appended to, never rewritten (brief 395).

``state["history"]`` holds one entry per reviewed visit, as the review node wrote it. What is learnt later (where a failure was routed, and
why) is appended to ``state["routes"]`` as ``{"of": <entry number>, ...}``. ``view`` gives readers each entry with what was appended to it.
``FDA_APPEND_ONLY_HISTORY=0`` restores the old rewrite of the last entry."""

from __future__ import annotations

import os
from typing import Any

SWITCH = "FDA_APPEND_ONLY_HISTORY"


def annotate(state: dict, fields: dict[str, Any]) -> dict[str, Any]:
    """The state update that records ``fields`` about the last history entry; empty when that entry ran no gate (or there is none)."""
    hist = state.get("history") or []
    if not hist or not hist[-1].get("gated", True):
        return {}
    if os.environ.get(SWITCH) == "0":
        return {"history": [*hist[:-1], {**hist[-1], **fields}]}
    return {"routes": [*(state.get("routes") or []), {"of": len(hist) - 1, **fields}]}


def view(state: dict) -> list[dict]:
    """The history with each entry's later records merged over a copy of it. The state is not changed."""
    out = list(state.get("history") or [])
    for r in state.get("routes") or []:
        i = r.get("of")
        if isinstance(i, int) and 0 <= i < len(out):
            out[i] = {**out[i], **{k: v for k, v in r.items() if k != "of"}}
    return out
