#!/usr/bin/env python3
"""Brief 290: count distinct placements in the 248 pblock study, not setting names (brief 284's fingerprint, as brief 287 does for the tournament).

A run is a duplicate of an earlier run of the same design and arm when its routed fingerprint (``flow/placement_id.identity``: the placement hash and the routing
hash of the last step) equals that run's. Earlier means earlier in ``SEEDS`` order, the order the matrix runs them. Different arms are never compared: arm B and arm C
hold a pblock, so they are different placements by construction and the question is about the settings inside one arm. The budget rule is the closure search's and the
tournament's: a duplicate still counts as a run (it was spent), it is recorded as ``duplicate_of: <seed>``, and it is not a separate placement. A run without a
fingerprint (a failed run, or a run made before the fingerprint existed) is never a duplicate and is counted as distinct.
"""
from __future__ import annotations

from typing import Any

from flow import placement_id as PID
from tools.pblock248.plans import SEEDS


def mark_duplicates(rows: list[dict[str, Any]]) -> int:
    """Sets ``duplicate_of`` (the earlier seed's name) on a run whose fingerprint equals an earlier run's of the same design and arm. Returns the number marked."""
    order = {s: i for i, s in enumerate(SEEDS)}
    seen: dict[tuple[str, str, str], str] = {}
    n = 0
    for r in sorted(rows, key=lambda r: (r["design"], r["arm"], order.get(r["seed"], len(order)))):
        r.pop("duplicate_of", None)
        ident = r.get("fingerprint") if r.get("status", "ok") == "ok" else None
        if ident is None:
            continue
        key = (r["design"], r["arm"], ident)
        if key in seen:
            r["duplicate_of"] = seen[key]
            n += 1
        else:
            seen[key] = r["seed"]
    return n


def summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """The count a report quotes: ``distinct_placements`` of ``runs`` (a failed run is a run, not a placement)."""
    runs = len(rows)
    ok = sum(1 for r in rows if r.get("status", "ok") == "ok")
    dups = sum(1 for r in rows if r.get("duplicate_of"))
    fp = sum(1 for r in rows if r.get("fingerprint"))
    text = f"{ok - dups} distinct placements of {runs} runs"
    if dups:
        text += f" ({dups} duplicate)"
    if ok > fp:
        text += f" ({ok - fp} ok runs without a fingerprint, each counted distinct)"
    return {"runs": runs, "ok": ok, "fingerprinted": fp, "duplicates": dups, "distinct_placements": ok - dups, "text": text}


def load_fingerprint(run_dir) -> str | None:
    """The run's routed identity from its ``placement_id.json``; None when the run has none."""
    try:
        return PID.identity(PID.load(run_dir))
    except (OSError, ValueError, KeyError):
        return None
