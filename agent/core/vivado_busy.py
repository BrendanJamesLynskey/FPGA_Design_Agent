"""Brief 314: a Vivado build or check refused because the machine-wide Vivado limit (``FDA_VIVADO_MAX``) is reached.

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

BUSY_EXIT = 75                      # EX_TEMPFAIL: flow/run_vivado.sh and flow/checks/run_vivado_checks.sh exit with it when they refuse for the limit
DEFAULT_WAIT_S = 1200
DEFAULT_POLL_S = 30
FILE = "vivado_busy.jsonl"
STATUS = "refused: Vivado busy"
_RX = re.compile(r"(\d+) Vivado job\(s\) running(?: \(PIDs ([0-9, ]*|\(test override\))\))?, limit FDA_VIVADO_MAX=(\d+)")


def refusal(rc: int, text: str) -> dict | None:
    """The refusal in a finished ``run_vivado.sh`` call, or None. Exit 75 is the flow's own code; the message alone is read too (runs made
    before the exit code existed, and a script that still exits 1)."""
    m = _RX.search(text or "")
    if m and rc != 0:
        return {"running": int(m.group(1)), "pids": (m.group(2) or "").strip(), "limit": int(m.group(3))}
    if rc == BUSY_EXIT:
        return {"running": None, "pids": "", "limit": None}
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
    who = f" (PIDs {busy['pids']})" if busy.get("pids") else ""
    return {"ok": False, "status": STATUS, "vivado_busy": True, "returncode": busy.get("returncode", BUSY_EXIT), "until": until, "variant": variant,
            "refusals": busy["refusals"], "waited_s": busy["waited_s"],
            "output": (f"{STATUS}. Nothing was run: {busy.get('running', '?')} other Vivado job(s) running{who}, the limit on this PC is "
                       f"{busy.get('limit', '?')}, and the {what} waited {busy['waited_s']} s for them. This is not a result: no report, stamp or time of an earlier "
                       f"{what} is passed on as this one's, your last edit has not been tested, and it is a fault of the machine, not of the design. "
                       "The run stops here and the stage visit is not counted. Do not edit the design to work around it; end your turn with one line saying what you "
                       "changed and what was not tested.")}
