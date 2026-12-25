"""Brief 400: a role that cannot be started is a fault of our flow, and the run still ends with its record.

A run once crashed while a role was being started (a command line too long for the kernel) and left no ``summary.json``. An exception that leaves
a role call BEFORE the model call was launched (``launched()``) is marked here; ``agent.__main__._drive`` ends a run on a marked exception with a
summary whose failure kind is ``our_flow``. The exception itself is not changed, so whoever catches it today still does. Stops the flow makes on
purpose (``ArmBlocked`` and its harness faults, a budget, a pause) are not marked, and neither is anything raised after the launch.
"""

from __future__ import annotations

import functools
import sys
import threading
import traceback
from typing import Any, Callable

MARK = "fda_role_start"
_local = threading.local()                  # per thread: the two lanes of stage 2 call roles at the same time (brief 265)


def _calls() -> list[dict]:
    if not hasattr(_local, "calls"):
        _local.calls = []
    return _local.calls


def launched() -> None:
    """The model call of the role in this thread has been handed over: what is raised from here on is not a fault of starting it."""
    for c in _calls():
        c["launched"] = True


def _on_purpose(e: BaseException) -> bool:
    from langgraph.errors import GraphBubbleUp

    from agent.graph.llm import BudgetExceeded
    from agent.graph.run import ArmBlocked
    return isinstance(e, (ArmBlocked, BudgetExceeded, GraphBubbleUp))


def guard(fn: Callable) -> Callable:
    """Around ``run_role(rt, role, ...)``."""
    @functools.wraps(fn)
    def call(rt: Any, role: str, *args: Any, **kw: Any) -> Any:
        frame = {"launched": False}
        _calls().append(frame)
        try:
            return fn(rt, role, *args, **kw)
        except Exception as e:
            if not frame["launched"] and not _on_purpose(e):
                setattr(e, MARK, {"role": role, "stage": getattr(getattr(rt, "session", None), "stage", None)})
            raise
        finally:
            _calls().pop()
    return call


def marked(e: BaseException) -> bool:
    return hasattr(e, MARK)


def end_run(graph: Any, rt: Any, cfg_lg: dict, e: BaseException) -> dict:
    """The summary of a run that stops because a role could not be started. The exception's own text is not recorded, only its type (and the
    system's wording of an ``OSError``): a message can quote private prompt text. The traceback goes to standard error."""
    from agent.graph.run import MACHINE, summary
    from flow import failure_kind
    at = getattr(e, MARK)
    n = next((s.n for s in MACHINE if s.name == at["stage"]), None)
    what = type(e).__name__ + (f": {e.strerror}" if isinstance(e, OSError) and e.strerror else "")
    message = f"the {at['role']} role of stage {n} could not be started ({what})"
    detail = {"kind": "harness_fault", "cause": "role_start", "stage": n, "role": at["role"], "message": message,
              "reason": {"kind": "our_flow", "message": message, "place": f"role_start:{at['role']}", "details": {"exception": type(e).__name__}}}
    traceback.print_exception(e, file=sys.stderr)
    values: dict = {}
    try:
        values = dict(graph.get_state(cfg_lg).values or {})
        return summary(rt, {**values, "stop": f"harness fault: {message}", "stop_detail": detail})
    except Exception as again:                      # noqa: BLE001 (the record must be written even when the full summary cannot be built)
        traceback.print_exception(again, file=sys.stderr)
        short = {"run_id": rt.run_id, "design": rt.cfg.name, "stop": f"harness fault: {message}", "stop_detail": detail, "clean_stop": False,
                 "harness_fault": detail, "summary_incomplete": type(again).__name__}
        return failure_kind.attach(short, values.get("history") or [])
