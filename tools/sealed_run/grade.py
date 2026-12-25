"""The grader with a wall-clock limit around it. A hidden test that waits for an edge that never comes hangs for ever, and the grader has no limit
of its own; the whole process group is killed at the limit and the design counts as failed. No grader file is changed."""
from __future__ import annotations

import json
import os
import shlex
import signal
import subprocess
import time
from pathlib import Path

DEFAULT_TIMEOUT_S = 2400
DEFAULT_GRADER = "{python} {grader_root}/benchmark/tools/run_task.py {task} --rtl {rtl} --json {json} --tag {tag}"


def argv_of(template: str, **values: str) -> list[str]:
    """The command of a grader template: split first, then filled, so that a path with a space stays one argument."""
    return [tok.format(**values) for tok in shlex.split(template)]


def grade(argv: list[str], json_out: Path, log: Path, timeout_s: float = DEFAULT_TIMEOUT_S, env: dict[str, str] | None = None) -> dict:
    """``{"grade": "passed" | "failed" | "not graded", "timed_out", "tests", "tests_passed", "seconds", ...}``. Everything the grader prints goes to
    ``log`` and nowhere else."""
    json_out.unlink(missing_ok=True)
    t0, timed_out = time.monotonic(), False
    with log.open("w") as f:
        p = subprocess.Popen(argv, stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True,
                             env={**os.environ, **(env or {})})
        try:
            rc = p.wait(timeout=timeout_s)
        except subprocess.TimeoutExpired:
            timed_out, rc = True, None
        finally:
            try:
                os.killpg(p.pid, signal.SIGKILL)         # also what a finished or interrupted grader left behind
            except ProcessLookupError:
                pass
            p.wait()
    out = {"timed_out": timed_out, "returncode": rc, "seconds": round(time.monotonic() - t0, 1), "timeout_s": timeout_s,
           "tests": 0, "tests_passed": 0, "log": str(log)}
    if timed_out:
        return {**out, "grade": "failed", "reason": f"the grader did not finish within {timeout_s} s; read the simulator logs"}
    try:
        r = json.loads(json_out.read_text())
    except (OSError, ValueError):
        return {**out, "grade": "not graded", "reason": "the grader wrote no result; read the log"}
    tests = r.get("tests") or {}
    state = r.get("grade") or (("passed" if r.get("pass") else "failed") if tests else "failed" if r.get("design_fault") else "not graded")
    out.update(grade=state, tests=len(tests), tests_passed=sum(1 for v in tests.values() if v is True))
    for k in ("built", "design_fault", "reason", "error", "replaced_modules"):
        if r.get(k) is not None:
            out[k] = r[k]
    return out
