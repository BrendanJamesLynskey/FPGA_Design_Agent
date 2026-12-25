"""Brief 396: an open question is a result, not a failed visit.

The clarify gate runs the interview at its exit, so answers given there become the customer's statements after the Clarifier's last word. A visit
whose only failing lines are about such statements has nothing wrong in it that the Clarifier could have put right: it is waiting for a visit that
records them, and it is not charged. At most :data:`MAX_FREE_IN_A_ROW` in a row, so that an interview that asks for ever still stops. A run that
stops because a question must be answered first (``--requirements standard|strict``) is waiting for a person: not charged either."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Iterable

from agent.graph import switches
from flow import customer_ledger

MAX_FREE_IN_A_ROW = 2
WAITING = "waiting for answers"
_ID = re.compile(r"\bCUST-\d+\b")


def shown(design: Path) -> set[str]:
    """The statements the ledger holds now: before the interview, those the Clarifier was given."""
    return {e["id"] for e in (customer_ledger.load_ledger(design) or {}).get("entries") or []}


def only_fresh(fails: Iterable[str], seen: set[str]) -> bool:
    """Every failing line is about statements the Clarifier has not been shown, and about nothing else."""
    fails = list(fails)
    return bool(fails) and bool(seen) and all(ids and not ids & seen for ids in (set(_ID.findall(x)) for x in fails))


def charge(cfg: Any, free_total: int, free_in_a_row: int, *, fails: Iterable[str], seen: set[str], stopped: bool) -> tuple[int, int, str]:
    """``(uncharged visits of stage 0, in a row, why this one is not charged or "")`` after a clarify gate. ``stopped``: the run stops to wait
    for answers. The visit keeps its number (records and pages are keyed by it); the limit counts :func:`charged`."""
    if not switches.on(cfg, "answers_free"):
        return free_total, 0, ""
    if stopped:
        why = WAITING
    elif only_fresh(fails, seen) and free_in_a_row < MAX_FREE_IN_A_ROW:
        why = "only answers given at this visit's end are still to be recorded"
    else:
        return free_total, 0, ""
    return free_total + 1, free_in_a_row + 1, why


def charged(stage: int, visits: int, free_total: int) -> int:
    """The visits of ``stage`` that count against its limit."""
    return visits - free_total if stage == 0 else visits
