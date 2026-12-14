"""Brief 314: a Vivado build or check refused because the machine-wide Vivado limit (``FDA_VIVADO_MAX``) is reached. Brief 317: and a build refused for too little
free memory (exit 69, kind ``low_memory``), which takes the same wait, record and stop.

``flow/run_vivado.sh`` puts the earlier build back and exits when another Vivado is running. Until brief 314 the ``build`` tool read the earlier
build's ``run.json`` after that exit and returned it as this build's result (same stamp, same wall time, ``ok`` true for a synthesis build),
which reads as "my change had no effect", and each stage visit that ended on it counted (310: p5 r3 15 refusals, p6 r3 6). Now a refusal is
recognised, waited out inside a bounded wait, recorded in the run (``vivado_busy.jsonl``), and a wait that runs out stops the run as a harness
fault, not an agent stop, with the visit not counted.

Wait rule (``FDA_VIVADO_WAIT_S``, default 1200 s, polled every ``FDA_VIVADO_POLL_S``, default 30 s): the 310 builds took 137 s to 236 s, so one other
job that holds Vivado for a full build or a place-and-route is covered with room to spare; a job that is still there after 20 minutes (p5 r3's
process was there for the whole run) is a stuck or long job, and waiting longer only spends the run's wall time. One wait is per build call.
"""
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path

LOW_MEMORY_EXIT = 69                # brief 317: EX_UNAVAILABLE: flow/run_vivado.sh refuses for too little free memory (MIN_AVAIL_GB); nothing ran
BUSY_EXIT = 75                      # EX_TEMPFAIL: flow/run_vivado.sh and flow/checks/run_vivado_checks.sh exit with it when they refuse for the limit
DEFAULT_WAIT_S = 1200
DEFAULT_POLL_S = 30
FILE = "vivado_busy.jsonl"
STATUS = "refused: Vivado busy"
STATUS_MEMORY = "refused: low memory"
_RX_MEM = re.compile(r"only (\d+) MiB available, need (\d+) GiB")
_RX = re.compile(r"(\d+) Vivado job\(s\) running(?: \(PIDs ([0-9, ]*|\(test override\))\))?, limit FDA_VIVADO_MAX=(\d+)")


def refusal(rc: int, text: str) -> dict | None:
    """The refusal in a finished ``run_vivado.sh`` call, or None. ``kind`` is ``busy`` (the Vivado limit; exit 75) or ``low_memory`` (too little free memory;
    exit 69, brief 317). The flow's own exit codes are read, and the messages alone too (runs made before the codes existed, and a script that still exits 1)."""
    t = text or ""
    m = _RX.search(t)
    if m and rc != 0:
        return {"kind": "busy", "running": int(m.group(1)), "pids": (m.group(2) or "").strip(), "limit": int(m.group(3))}
    mm = _RX_MEM.search(t)
    if mm and rc != 0:
        return {"kind": "low_memory", "running": None, "pids": "", "limit": None, "available_mib": int(mm.group(1)), "need_gib": int(mm.group(2))}
    if rc == BUSY_EXIT:
        return {"kind": "busy", "running": None, "pids": "", "limit": None}
    if rc == LOW_MEMORY_EXIT:
        return {"kind": "low_memory", "running": None, "pids": "", "limit": None, "available_mib": None, "need_gib": None}
    return None


def limits() -> tuple[float, float]:
    """(total wait, poll interval) in seconds from the environment; a bad value falls back to the default."""
    def num(name: str, default: float) -> float:
        try:
            v = float(os.environ.get(name, default))
            return v if v >= 0 else default
        except ValueError:
            return float(default)
    return num("FDA_VIVADO_WAIT_S", DEFAULT_WAIT_S), num("FDA_VIVADO_POLL_S", DEFAULT_POLL_S)


def log_path(s) -> Path:
    """Where this session's refusals are recorded: the run directory when the session knows it, else the design's build folder."""
    rd = getattr(s, "permissions_run_dir", None) or getattr(s, "policy_run_dir", None)
    return (Path(rd) if rd else Path(s.design) / "build") / FILE


def record(s, event: dict) -> None:
    """Append one event (refused, ran_after_wait, gave_up) with the clock. Never raises: a record that cannot be written must not fail a build."""
    try:
        p = log_path(s)
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a") as f:
            f.write(json.dumps({"at": time.strftime("%Y-%m-%dT%H:%M:%S"), **event}) + "\n")
    except OSError:
        pass


def events(run_dir: Path | str) -> list[dict]:
    p = Path(run_dir) / FILE
    out = []
    try:
        for line in p.read_text().splitlines():
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
    except OSError:
        pass
    return out


def gave_up_count(run_dir: Path | str) -> int:
    return sum(1 for e in events(run_dir) if e.get("event") == "gave_up")


def last_gave_up(run_dir: Path | str) -> dict | None:
    g = [e for e in events(run_dir) if e.get("event") == "gave_up"]
    return g[-1] if g else None


def summarise(run_dir: Path | str) -> dict:
    """What the run record keeps: refusals, the seconds spent waiting for them, how many waits ran out, the distinct busy PIDs."""
    ev = events(run_dir)
    return {"refusals": sum(1 for e in ev if e.get("event") == "refused"),
            "low_memory": sum(1 for e in ev if e.get("event") == "refused" and e.get("kind") == "low_memory"),
            "waited_s": round(sum(float(e.get("waited_s") or 0) for e in ev if e.get("event") in ("ran_after_wait", "gave_up"))),
            "gave_up": sum(1 for e in ev if e.get("event") == "gave_up"),
            "distinct_pids": len({e.get("pids") for e in ev if e.get("event") == "refused" and e.get("pids")})}


def run_waiting(s, kind: str, argv: list[str], env: dict | None, timeout: int, what: str):
    """Run ``argv`` through the session's runner; while the flow refuses for the Vivado limit, wait and run it again, up to the bounded wait.
    Returns ``(result, busy)``: ``busy`` is None when the call ran (or failed for another reason), else the last refusal with ``refusals`` and
    ``waited_s`` (the wait ran out). Every refusal, and the wait that ended in a run, is recorded."""
    wait_s, poll_s = limits()
    waited, n = 0.0, 0
    while True:
        r = s.runner.run(kind, argv, s.root, env, timeout=timeout)
        busy = refusal(r.returncode, f"{r.stdout}\n{r.stderr}")
        if busy is None:
            if n:
                record(s, {"event": "ran_after_wait", "what": what, "refusals": n, "waited_s": round(waited)})
            return r, None
        n += 1
        record(s, {"event": "refused", "what": what, "n": n, **busy})
        if waited >= wait_s:
            busy = {**busy, "refusals": n, "waited_s": round(waited), "returncode": r.returncode}
            record(s, {"event": "gave_up", "what": what, **busy})
            return r, busy
        step = min(poll_s, wait_s - waited) if poll_s > 0 else (wait_s - waited)
        time.sleep(step)
        waited += step


def refused_result(busy: dict, until: str, variant: str, what: str = "build") -> dict:
    """The tool result for a refusal that outlasted the wait: explicit, with nothing of an earlier build in it."""
    mem = busy.get("kind") == "low_memory"
    if mem:
        have = f"{busy['available_mib']} MiB" if busy.get("available_mib") is not None else "too little memory"
        why = f"only {have} of memory was available, the flow needs {busy.get('need_gib', '?')} GiB free before it starts Vivado"
    else:
        who = f" (PIDs {busy['pids']})" if busy.get("pids") else ""
        why = f"{busy.get('running', '?')} other Vivado job(s) running{who}, the limit on this PC is {busy.get('limit', '?')}"
    status = STATUS_MEMORY if mem else STATUS
    return {"ok": False, "status": status, "vivado_busy": True, "kind": "low_memory" if mem else "busy", "returncode": busy.get("returncode", LOW_MEMORY_EXIT if mem else BUSY_EXIT),
            "until": until, "variant": variant, "refusals": busy["refusals"], "waited_s": busy["waited_s"],
            "output": (f"{status}. Nothing was run: {why}, and the {what} waited {busy['waited_s']} s for it to clear. This is not a result: no report, stamp or time of an earlier "
                       f"{what} is passed on as this one's, your last edit has not been tested, and it is a fault of the machine, not of the design. "
                       "The run stops here and the stage visit is not counted. Do not edit the design to work around it; end your turn with one line saying what you "
                       "changed and what was not tested.")}
