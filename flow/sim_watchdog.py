#!/usr/bin/env python3
"""Brief 42 H2: run a simulation command under a wall-clock limit and say WHERE it hung.

    python3 flow/sim_watchdog.py --limit 600 -- <argv>

The command runs in its own process group with its output passed through. cocotb writes ``build/**/sim.log`` (one line per
log record, led by the simulation time). While the command runs this watchdog samples the newest such log; when the limit
passes it kills the group and prints one line, ``FDA_HANG {json}``, naming the test that was running, the last simulation
time, whether simulation time was still advancing, and the log's tail; it then exits 124.

Brief 340: ``--stall S`` also stops the command when the newest simulation time in the log has not changed for S seconds of wall time (counted from
the first time the log shows one, so a long build is not a stall); the line's ``reason`` is ``stalled`` then and ``cap`` when the limit passed.
Brief 355: the line also says how long the simulation time had been unchanged (``quiet_s``), the longest such silence the run had come out of before
(``longest_quiet_s``), and the cocotb tests that had already failed in the log that was cut (``failed``, ``failed_text``).
``--progress FILE`` is the heartbeat: every sample that shows a new simulation time rewrites FILE with the time, the running test and the wall seconds. Standard library only: it runs
inside the sandbox image, which mounts ``flow/`` read-only.
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
import signal
import subprocess
import sys
import time

_TIME = re.compile(r"^\s*([0-9]+(?:\.[0-9]+)?)(fs|ps|ns|us|ms|s)\s+(?:DEBUG|INFO|WARNING|ERROR|CRITICAL)\b")
_ANSI = re.compile(r"\x1b\[[0-9;]*m")
_FAILED = re.compile(r"cocotb\.regression\s+(\S+)\s+failed\b(?! as expected)")
_RUNNING = re.compile(r"cocotb\.regression\s+running\s+(\S+)\s+\((\d+)/(\d+)\)")
_NS = {"fs": 1e-6, "ps": 1e-3, "ns": 1.0, "us": 1e3, "ms": 1e6, "s": 1e9}


def parse_sim_log(text: str) -> dict:
    """The running test (name, index, count), the last simulation time in ns, and the log's last lines."""
    test, last_ns = None, None
    for line in text.splitlines():
        m = _RUNNING.search(line)
        if m:
            test = {"name": m.group(1), "index": int(m.group(2)), "of": int(m.group(3))}
        t = _TIME.match(line)
        if t:
            last_ns = float(t.group(1)) * _NS[t.group(2)]
    return {"test": test, "sim_time_ns": last_ns, "tail": "\n".join(text.splitlines()[-12:])}


def failed_tests(text: str, limit: int = 3000) -> tuple[list[str], str]:
    """Brief 355: the cocotb tests that had already failed in a log cut before its end (cocotb reports a failure when the test ends, the run's exit code comes only at
    the end of the simulation), and the log lines of the first one."""
    lines = _ANSI.sub("", text).splitlines()
    hits = [(i, m.group(1)) for i, l in enumerate(lines) for m in [_FAILED.search(l)] if m]
    return [t for _, t in hits], ("\n".join(lines[hits[0][0]:hits[0][0] + 30])[:limit] if hits else "")


_REASON = re.compile(r"^\s*([\w.]*(?:Error|Exception|Failure|Timeout|Exit)\b.*)$")


def each_failure(text: str) -> list[dict]:
    """Brief 463: every cocotb test that had failed in a log cut before its end, each with its own reason (the last exception its lines name): ``failed_text`` is cut
    after the first one's lines."""
    out, block = [], []
    for line in _ANSI.sub("", text).splitlines():
        m = _FAILED.search(line)
        if m:
            why = [x.group(1).strip() for x in map(_REASON.match, block) if x] or [x.strip() for x in block if re.search(r"\b(?:WARNING|ERROR)\b", x)][-1:]
            out.append({"test": m.group(1), "why": why[-1][:240] if why else ""})
        if "cocotb.regression" in line:
            block = []
        else:
            block.append(line)
    return out


def newest_log(root: str) -> str | None:
    logs = glob.glob(os.path.join(root, "build", "**", "sim.log"), recursive=True)
    return max(logs, key=os.path.getmtime) if logs else None


def sample(root: str) -> dict:
    f = newest_log(root)
    if not f:
        return {"test": None, "sim_time_ns": None, "tail": "", "log": None}
    try:
        with open(f, errors="replace") as fh:
            text = fh.read()
            return {**parse_sim_log(text), "log": f, "text": text}
    except OSError:
        return {"test": None, "sim_time_ns": None, "tail": "", "log": f}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=float, required=True, help="wall-clock seconds")
    ap.add_argument("--heartbeat", type=float, default=5.0)
    ap.add_argument("--stall", type=float, default=0.0, help="stop when the log's simulation time has not changed for this many wall seconds (0: off)")
    ap.add_argument("--progress", default=None, help="file rewritten with the latest simulation time at every heartbeat that shows a new one")
    ap.add_argument("--each-failure", action="store_true", help="brief 463: the line also lists every failed test with its reason (each_failure)")
    ap.add_argument("--root", default=os.getcwd())
    ap.add_argument("cmd", nargs=argparse.REMAINDER)
    a = ap.parse_args(argv)
    cmd = a.cmd[1:] if a.cmd[:1] == ["--"] else a.cmd
    if cmd and os.path.basename(cmd[0]).startswith("python"):
        cmd = [sys.executable, *cmd[1:]]               # the host's interpreter path means nothing inside the sandbox
    proc = subprocess.Popen(cmd, start_new_session=True)
    t0, history = time.monotonic(), []
    last_ns, last_change, reason, longest_quiet = None, None, "cap", 0.0
    while True:
        try:
            return proc.wait(timeout=a.heartbeat)
        except subprocess.TimeoutExpired:
            pass
        now = time.monotonic() - t0
        smp = sample(a.root)
        history.append((now, smp.get("sim_time_ns")))
        if smp.get("sim_time_ns") is not None and smp["sim_time_ns"] != last_ns:
            if last_change is not None:
                longest_quiet = max(longest_quiet, now - last_change)
            last_ns, last_change = smp["sim_time_ns"], now
            if a.progress:
                try:
                    with open(a.progress, "w") as fh:
                        json.dump({"sim_time_ns": last_ns, "test": smp.get("test"), "wall_s": round(now, 1)}, fh)
                except OSError:
                    pass
        if a.stall > 0 and last_change is not None and now - last_change >= a.stall:
            reason = "stalled"
            break
        if now >= a.limit:
            break
    snap = sample(a.root)
    cutoff = now - 30
    recent = [t for w, t in history if w >= cutoff and t is not None]
    advancing = len(set(recent)) > 1
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    proc.wait()
    failed, failed_text = failed_tests(snap.get("text") or "")
    print("\nFDA_HANG " + json.dumps({"limit_s": a.limit, "reason": reason, "wall_s": round(time.monotonic() - t0, 1), "test": snap["test"], "sim_time_ns": snap["sim_time_ns"],
                                    "sim_time_advancing": advancing, "quiet_s": None if last_change is None else round(now - last_change, 1),
                                    "longest_quiet_s": round(longest_quiet, 1), "failed": failed, "failed_text": failed_text,
                                    **({"each_failure": each_failure(snap.get("text") or "")} if a.each_failure else {}), "tail": snap["tail"]}), flush=True)
    return 124


if __name__ == "__main__":
    sys.exit(main())
