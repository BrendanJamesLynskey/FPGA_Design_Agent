"""Brief 317 (review 315 F6): a model call that ended because of the model service, not because of the design, is a fault of the harness.

A usage limit, a rate limit, an overloaded reply and a call that hung with no model output at all are not the design's failure and not the agent's: until
this brief they took the ordinary path (the call's ``is_error`` was recorded, the visit was charged, the gate ran on what was on disk), so the next failing
gate was blamed on the design, and a reply that merely mentioned ``login`` stopped the run as an authentication failure. They now stop the run as a harness
fault, named, with the visit given back (the same path as brief 280's tool-server fault); ``python -m agent resume`` goes on from the same stage.

What is NOT a model fault: the turn limit (``error_max_turns``: the agent used its turns), a reply that is not an error, an error reply that is the agent's own
text (a failing test that prints ``429``), and a call that ran into the stage's time budget while the model was producing output (that is the stage's limit).
"""
from __future__ import annotations

import re
from typing import Any

# order matters: a usage limit message also says "limit", so it is tried before the rate limit
_USAGE = re.compile(r"usage limit|limit reached|hit your (?:\w+ ){0,2}limit|credit balance is too low|out of (?:extra )?usage|reached your (?:\w+ ){0,2}limit", re.I)
_RATE = re.compile(r"rate_limit_error|\brate[- ]limit(?:ed|s)?\b|api error[^\n]{0,24}\b429\b|(?:status|http)[ :=]+429\b|too many requests", re.I)
_OVERLOAD = re.compile(r"overloaded_error|\boverloaded\b|api error[^\n]{0,24}\b529\b|(?:status|http)[ :=]+529\b", re.I)
LABEL = {"model_usage_limit": "model usage limit", "model_rate_limit": "model rate limit", "model_overloaded": "model overloaded", "model_timeout": "model timeout"}
#: a reply longer than this is the agent's own message, not an API error text
MAX_ERROR_TEXT = 1200


def classify(res: dict[str, Any] | None, text: str, stderr: str, timed_out: bool, silent: bool) -> dict[str, Any] | None:
    """The model fault in a finished call, or ``None``. ``res`` is the stream's result event ({} when there was none); ``text`` its reply; ``silent`` is true
    when the call produced no model output (no assistant tokens, no tool calls) before it ended. Returns ``{"cause", "label", "reply"}``."""
    res = res or {}
    if timed_out:
        return _fault("model_timeout", f"the call ended on its time limit with no model output at all (silent {silent})", "") if silent else None
    is_error = bool(res.get("is_error")) or not res
    if not is_error or res.get("subtype") == "error_max_turns":
        return None
    reply = (text or "") if res else ""
    if len(reply) > MAX_ERROR_TEXT:
        return None
    hay = f"{reply}\n{stderr or ''}"[: 2 * MAX_ERROR_TEXT]
    for cause, rx in (("model_usage_limit", _USAGE), ("model_rate_limit", _RATE), ("model_overloaded", _OVERLOAD)):
        if rx.search(hay):
            return _fault(cause, (reply or stderr or "").strip()[:300], reply)
    return None


def _fault(cause: str, detail: str, reply: str) -> dict[str, Any]:
    return {"cause": cause, "label": LABEL[cause], "reply": detail, "message": f"{LABEL[cause]}: {detail}"[:400]}
