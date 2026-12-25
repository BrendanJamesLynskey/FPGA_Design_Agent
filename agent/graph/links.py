"""The connections a run depends on, checked where the receiving end uses them (brief 395): a cut one is a named fault, never a quiet pass.

``FDA_LINK_CHECKS=0`` turns these checks off."""

from __future__ import annotations

import os
from typing import Any, Callable

SWITCH = "FDA_LINK_CHECKS"


def enabled() -> bool:
    return os.environ.get(SWITCH) != "0"


def place(state: dict) -> int:
    """Which visit this is: its place in the run's history. Never (stage, visit number): the numbers start again after a route back."""
    return len(state.get("history") or [])


def verdict(state: dict, out: dict) -> dict[str, Any]:
    """What the gate node stamps on its own result: which stage and visit it judged, and what it found."""
    return {"n": state["stage"], "place": place(state), "fails": list(out["fails"]) if "fails" in out else None}


def checked_review(review: Callable[[dict], dict]) -> Callable[[dict], dict]:
    """The review node of the production graph: it (and so the router after it) takes a verdict only for this visit, with the failures the
    gate named. Without one the visit is written up as not gated and the run stops."""
    def node_review(state: dict) -> dict:
        if not enabled() or state.get("stop"):
            return review(state)
        v, n = state.get("verdict") or {}, state["stage"]
        if (v.get("n"), v.get("place")) == (n, place(state)) and v.get("fails") is not None and v["fails"] == list(state.get("fails") or []):
            return review(state)
        why = (f"harness fault: the gate of stage {n} left no verdict for this visit (gate to router: expected history place {place(state)}, got "
               f"{v or 'nothing'}), so nothing is passed on")
        return {**review({**state, "stop": why, "fails": [why]}), "stop": why, "fails": [why]}
    return node_review


def lost_answers(questions: list, spec: dict) -> str | None:
    """None when every answered interview question is in the specification with its answer; else what is missing."""
    if not enabled():
        return None
    have = {(r.get("question"), r.get("answer")) for r in spec.get("resolved_questions") or []}
    lost = [q.text for q in questions if q.status != "unresolved" and (q.text, q.answer) not in have]
    if not lost:
        return None
    return (f"harness fault: {len(lost)} interview answer(s) did not reach the specification (interview to spec), first: {lost[0][:160]}. "
            "Nothing is built from a specification without them.")
