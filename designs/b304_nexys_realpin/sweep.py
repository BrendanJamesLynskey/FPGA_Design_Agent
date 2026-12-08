"""The host side of brief 304's sweep: one board load's up-sweep and down-sweep over the clock grid (see selfcheck.py and PREREG.md).

`run_load(sh, cfg)` takes a shell-like object (`read`, `write` of window addresses) and the build's configuration and returns the record. It is
pure of the board: tests/test_b304_sweep.py runs it against a model of the harness's registers.
"""

from __future__ import annotations

import importlib.util
import json
import time
from pathlib import Path
from typing import Any

from shell.host import protocol as p

ROOT = Path(__file__).resolve().parents[2]
RES = ROOT / "results" / "304_boundary_real_pin"
(CTRL, STATUS, SIG, NFOLD, FCNT, CFG0, CUR, CFG2, REQ, ERRCNT, EM0, EM1, EM2, EM3, XTEMP, XVINT, XVAUX, NRECFG) = (p.WINDOW_BASE + i for i in range(18))

NRUNS = 5
FREQ_TOL = 0.005
STOP_AFTER_ALL_FAIL = 2
TEMP_STOP_C = 85.0
SANITY_STEPS = 3
TIME = time.monotonic


def _grid() -> list[tuple[float, int, int, int]]:
    spec = importlib.util.spec_from_file_location("pts304", RES / "points.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.grid()


def _ref(row: str) -> dict[str, Any]:
    return json.loads((RES / "reference.json").read_text())["rows"][row]


def temp_c(raw: int) -> float:
    return raw / 65536.0 * 503.975 - 273.15


def volts(raw: int) -> float:
    return raw / 65536.0 * 3.0


def xadc(sh: Any) -> dict[str, float]:
    t, vi, va = sh.read(XTEMP), sh.read(XVINT), sh.read(XVAUX)
    return {"temp_c": round(temp_c(t), 2), "vccint_v": round(volts(vi), 4), "vccaux_v": round(volts(va), 4)}


def _poll(sh: Any, reg: int, mask: int, want: int, timeout_s: float) -> bool:
    t0 = TIME()
    while True:
        if (sh.read(reg) & mask) == want:
            return True
        if TIME() - t0 > timeout_s:
            return False


def run_step(sh: Any, cfg: dict[str, Any], ref: dict[str, Any], pt: tuple[float, int, int, int]) -> dict[str, Any]:
    """Reconfigure to `pt`, measure the clock, make NRUNS runs. Returns the step's record."""
    f, m, d, o = pt
    exp_khz = 100000.0 * m / (d * o)
    rec: dict[str, Any] = {"mhz": round(f, 3), "m": m, "d": d, "o": o, "void": False, "runs": []}
    sh.write(CTRL, 0x0)                                     # go low; a hung core is reset by the reconfiguration below
    rec["xadc_before"] = xadc(sh)
    for attempt in (1, 2):
        sh.write(REQ, (d << 16) | (m << 8) | o)
        sh.write(CTRL, 0x4)
        if not _poll(sh, STATUS, 0x8, 0, 2.0):
            rec["why"] = "the reconfiguration did not finish"
            continue
        st = sh.read(STATUS)
        rec["locked"] = bool(st & 2)
        rec["drp_bad"] = bool(st & 0x10)
        sh.write(CTRL, 0x2)
        if not _poll(sh, STATUS, 0x4, 0, 2.0):
            rec["why"] = "the frequency measurement did not finish"
            continue
        khz = sh.read(FCNT)
        cur = sh.read(CUR)
        rec.update(measured_khz=khz, expected_khz=round(exp_khz, 3), freq_error=round(khz / exp_khz - 1.0, 6),
                   cur_dmo=[(cur >> 16) & 0xFF, (cur >> 8) & 0xFF, cur & 0xFF], attempts=attempt)
        if rec["locked"] and not rec["drp_bad"] and abs(khz / exp_khz - 1.0) <= FREQ_TOL and rec["cur_dmo"] == [d, m, o]:
            rec["void"] = False
            rec.pop("why", None)
            break
        rec["void"] = True
        rec["why"] = rec.get("why") or "void: not locked, or the clock is outside 0.5 % of the intended frequency, or the setting was not applied"
    if rec["void"]:
        return rec
    ncyc = cfg["ncyc"]
    timeout = 3.0 * ncyc / (f * 1e6) + 1.0
    for n in range(NRUNS):
        run: dict[str, Any] = {"run": n + 1}
        sh.write(CTRL, 0x1)
        run["done"] = _poll(sh, STATUS, 0x1, 0x1, timeout)
        if run["done"]:
            run["sig"] = f"{sh.read(SIG):08x}"
            run["nfold"] = sh.read(NFOLD)
            run["errcnt"] = sh.read(ERRCNT)                                    # bits the checker found different from the bit sent
            run["sub"] = [f"{sh.read(r):08x}" for r in (EM1, EM2, EM3)]       # rise errors, fall errors, ones read
            run["groups_wrong"] = [i for i, (a, b) in enumerate(zip(run["sub"], ref["sub"])) if a != b]
        sh.write(CTRL, 0x0)
        run["cleared"] = _poll(sh, STATUS, 0x1, 0x0, 2.0) if run["done"] else None
        run["ok"] = bool(run["done"] and run["sig"] == ref["sig"] and run["nfold"] == ref["nfold"] and run["sub"] == ref["sub"]
                         and run["errcnt"] == 0 and run["cleared"])
        rec["runs"].append(run)
    rec["xadc_after"] = xadc(sh)
    rec["nfail"] = sum(not r["ok"] for r in rec["runs"])
    rec["groups_wrong_union"] = sorted({g for r in rec["runs"] for g in r.get("groups_wrong", [])})
    rec["hung_runs"] = sum(not r["done"] for r in rec["runs"])
    rec["errcnt_max"] = max((r.get("errcnt", 0) for r in rec["runs"]), default=0)
    rec["errcnt_sum"] = sum(r.get("errcnt", 0) for r in rec["runs"])
    return rec


def run_load(sh: Any, cfg: dict[str, Any]) -> dict[str, Any]:
    """One load: identity, up-sweep, down-sweep. `cfg`: row, block, impl, ncyc, build_dmo (the build's own D, M, O)."""
    ref = _ref(cfg["row"])
    grid = _grid()
    res: dict[str, Any] = {"row": cfg["row"], "build": cfg.get("build"), "pass": False, "void": False}
    c0, c2, cur = sh.read(CFG0), sh.read(CFG2), sh.read(CUR)
    want_c0 = (cfg["block"] << 24) | (cfg["impl"] << 16)
    res["config"] = {"cfg0": f"0x{c0:08X}", "expected_cfg0": f"0x{want_c0:08X}", "ncyc": c2, "cur_dmo": [(cur >> 16) & 0xFF, (cur >> 8) & 0xFF, cur & 0xFF],
                     "expected_cur_dmo": list(cfg["build_dmo"])}
    if c0 != want_c0 or c2 != cfg["ncyc"] or res["config"]["cur_dmo"] != res["config"]["expected_cur_dmo"]:
        res["why"] = "the configuration registers do not name this build (wrong bitstream)"
        return res
    res["xadc_start"] = xadc(sh)
    res["reference"] = {"sig": ref["sig"], "nfold": ref["nfold"], "sub": ref["sub"]}
    up: list[dict[str, Any]] = []
    stop = None
    after_all_fail = None
    for i, pt in enumerate(grid):
        s = run_step(sh, cfg, ref, pt)
        up.append(s)
        if s["void"]:
            continue
        temps = [s["xadc_before"]["temp_c"], s["xadc_after"]["temp_c"]]
        if max(temps) > TEMP_STOP_C:
            stop = f"die temperature {max(temps)} C above {TEMP_STOP_C} C at {s['mhz']} MHz"
            break
        if s["nfail"] == NRUNS and after_all_fail is None:
            after_all_fail = 0
        elif after_all_fail is not None:
            after_all_fail += 1
            if after_all_fail >= STOP_AFTER_ALL_FAIL:
                stop = "two steps after the first all-fail step"
                break
    res["up"] = up
    res["up_stop"] = stop or "top of the grid"
    last = len(up) - 1
    down: list[dict[str, Any]] = []
    for i in range(last, -1, -1):
        s = run_step(sh, cfg, ref, grid[i])
        down.append(s)
        if not s["void"] and max(s["xadc_before"]["temp_c"], s["xadc_after"]["temp_c"]) > TEMP_STOP_C:
            res["down_stop"] = f"die temperature above {TEMP_STOP_C} C at {s['mhz']} MHz"
            break
    res["down"] = down
    res.setdefault("down_stop", "bottom of the grid")
    res["xadc_end"] = xadc(sh)
    res["summary"] = summarise(up, down)
    sane = [s for s in up[:SANITY_STEPS]]
    res["sanity_ok"] = len(sane) == SANITY_STEPS and all(not s["void"] and s["nfail"] == 0 for s in sane)
    res["temp_stop"] = bool(stop and stop.startswith("die temperature"))
    res["pass"] = res["sanity_ok"] and not res["temp_stop"]
    if not res["sanity_ok"]:
        res["why"] = "the lowest steps did not give the reference in every run, so the sweep is not a valid measurement"
    return res


def summarise(up: list[dict[str, Any]], down: list[dict[str, Any]]) -> dict[str, Any]:
    """First failure, all-fail and last clean frequency of the up-sweep; the same in the down-sweep, read downward."""
    def first(steps: list[dict[str, Any]]) -> dict[str, Any]:
        f_first = f_all = f_clean = None
        for s in steps:
            if s["void"]:
                continue
            if s["nfail"] == 0 and f_first is None:
                f_clean = s["mhz"]
            if s["nfail"] > 0 and f_first is None:
                f_first = s["mhz"]
            if s["nfail"] == NRUNS and f_all is None:
                f_all = s["mhz"]
        return {"f_clean_mhz": f_clean, "f_first_mhz": f_first, "f_all_mhz": f_all, "void_steps": sum(s["void"] for s in steps), "steps": len(steps)}
    out = {"up": first(up)}
    # downward: the highest frequency (first in the list) at which the runs were all clean
    d = first(down)
    clean_down = [s["mhz"] for s in down if not s["void"] and s["nfail"] == 0]
    out["down"] = {"highest_clean_mhz": max(clean_down) if clean_down else None, "void_steps": d["void_steps"], "steps": d["steps"]}
    return out
