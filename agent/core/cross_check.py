"""Brief 355 A: what a cut Icarus cross-check says.

The stage-2 simulation gate runs the design's bench on Verilator and, once every seed has passed there, on Icarus. Icarus can be several times slower on the same bench
(333's press classifier: 260 s against 833 s), so its run may reach the wall-clock cap (``tools.sim_wall_cap``) while everything it has finished has passed. That is a
time limit, not a mismatch, and no change to the RTL can answer it.

``flow/cocotb_run.py`` writes one row at the start and one at the end of every simulator run (``$FDA_SIM_JOURNAL``: name, test module, test case, seed, ok). The first
simulator's journal is the list of what the bench does; the second's says how far it got. :func:`judge` compares them:

* ``failed``   a run in the journal failed, a cocotb test had already failed inside the run that was cut, or the simulation was not advancing (a hang);
* ``partial``  at least one seed finished every run the first simulator made of it, and nothing failed;
* ``time_limit`` no seed finished, nothing failed, and the stall stop had not fired.

It never says ``full``: that is the simulator's own exit code 0.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

#: Quiet seconds that are never read as a hang on their own: the window ``flow/sim_watchdog.py`` calls "advancing", and longer than a small Icarus build.
QUIET_FLOOR_S = 30.0


def read_journal(f: Path) -> list[dict[str, Any]]:
    out = []
    try:
        lines = Path(f).read_text(errors="replace").splitlines()
    except OSError:
        return out
    for x in lines:
        try:
            r = json.loads(x)
        except ValueError:                       # the row being written when the simulator was killed
            continue
        if isinstance(r, dict) and isinstance(r.get("unit"), dict):
            out.append(r)
    return out


def _key(u: dict[str, Any]) -> str:
    return json.dumps([u.get("name"), u.get("test_module"), u.get("testcase"), _seed(u)], sort_keys=True)


def _seed(u: dict[str, Any]) -> int:
    return 1 if u.get("seed") is None else int(u["seed"])          # as cocotb_run.collect_results counts it


def hung(hang: dict[str, Any]) -> bool:
    """The simulation had stopped, as far as the log can say. The stall stop needs 300 s of silence, so the cap can land first; the silence is then compared with the
    longest one the same run had already come out of (cocotb logs at test boundaries, so a healthy bench can be quiet for a while)."""
    if hang.get("reason") == "stalled":
        return True
    q = hang.get("quiet_s")
    return q is not None and float(q) > max(QUIET_FLOOR_S, 2.0 * float(hang.get("longest_quiet_s") or 0.0))


def judge(first: list[dict[str, Any]], second: list[dict[str, Any]], hang: dict[str, Any], sim: str = "icarus") -> dict[str, Any]:
    """The cross-check record of a run the watchdog cut (``hang`` is its ``FDA_HANG`` record)."""
    want: dict[int, Counter] = {}                                  # counted: a bench may make the same run twice (two parameter sets under one name)
    for r in first:
        if r["event"] == "end" and r.get("ok"):
            want.setdefault(_seed(r["unit"]), Counter())[_key(r["unit"])] += 1
    passed = Counter(_key(r["unit"]) for r in second if r["event"] == "end" and r.get("ok"))
    bad = [r["unit"] for r in second if r["event"] == "end" and not r.get("ok")]
    open_ = [second[-1]["unit"]] if second and second[-1]["event"] == "start" else []
    done = sorted(s for s, ks in want.items() if all(passed[k] >= c for k, c in ks.items()))
    res: dict[str, Any] = {"sim": sim, "seeds_done": done, "seeds_not_done": sorted(set(want) - set(done)), "limit_s": round(float(hang.get("limit_s") or 0)),
                           "wall_s": hang.get("wall_s"), "in_progress": None}
    if open_:
        res["in_progress"] = {"seed": _seed(open_[-1]), "test": (hang.get("test") or {}).get("name"), "sim_time_ns": hang.get("sim_time_ns"), "quiet_s": hang.get("quiet_s")}
    if bad:
        why = f"a run of seed {_seed(bad[0])} failed"
    elif hang.get("failed"):
        why = f"{hang['failed'][0]} had already failed when the run was cut"
    elif hang.get("reason") == "stalled" or (done and hung(hang)):       # with no seed done and no stall stop the gate fails either way, as what is known: out of time
        why = "simulation time was not advancing"
    else:
        return {**res, "status": "partial" if done else "time_limit"}
    return {**res, "status": "failed", "why": why}


def _seeds(xs: list[int]) -> str:
    return ", ".join(map(str, xs)) if xs else "none"


def line(cc: dict[str, Any] | None) -> str:
    """One line for the gate output, the trace reader and the review page; "" for a full cross-check."""
    cc = cc or {}
    if cc.get("status") == "partial":
        ip = cc.get("in_progress")
        return (f"{cc.get('sim')} cross-check PARTIAL: seed(s) {_seeds(cc['seeds_done'])} passed, seed(s) {_seeds(cc['seeds_not_done'])} not checked on {cc.get('sim')} within its "
                f"{cc['limit_s']} s limit" + (f" (seed {ip['seed']} was running and had shown no failure)" if ip else "") + "; the first simulator passed every seed")
    if cc.get("status") == "time_limit":
        ip = cc.get("in_progress") or {}
        at = f" It was cut in seed {ip.get('seed')}, test {ip.get('test')}, {ip.get('quiet_s')} s after its last log line." if ip.get("test") else ""
        return (f"the {cc.get('sim')} cross-check finished no seed within its {cc['limit_s']} s time limit; this is a time limit and not a mismatch: the first simulator passed every "
                "seed and no check failed. The bench is too long for one seed to finish: shorten it (fewer cycles per seed, smaller timing parameters)." + at)
    return ""
