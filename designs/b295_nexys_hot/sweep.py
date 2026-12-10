"""The host side of brief 295's hot sweep: the heater, the die-temperature control and settle rule, and brief 294's step (reconfigure, measure the clock, 5 runs)
repeated over a narrowed clock grid at each temperature (see selfcheck.py and results/295_nexys_hot_margin/PREREG.md).

`run_stages(sh, cfg)` takes a shell-like object (`read`, `write` of window addresses) and the build's configuration and returns the record. It is pure of the board:
tests/test_b295_sweep.py runs it against a model of the harness's registers with a thermal model of the die.

Safety, all of it in this file and in rtl/m5_heat_ctl.sv: the heater is on only while `Heater.tick` keeps rewriting its register (the RTL switches it off 5 s after the
last write); every register access through `Guarded` ticks; the die temperature is read at least every 2 s and 75 C or more switches the heater off and ends the stage
(`HeatAbort`); every stage runs inside a `finally` that writes 0 to the heater register three times and reads it back.
"""

from __future__ import annotations

import importlib.util
import json
import os
import signal
import time
from pathlib import Path
from typing import Any, Callable

from designs.b294_nexys_margin import sweep as s4
from shell.host import protocol as p

ROOT = Path(__file__).resolve().parents[2]
RES294 = ROOT / "results" / "294_nexys_timing_margin"
RES = ROOT / "results" / "295_nexys_hot_margin"
B = p.WINDOW_BASE
HEAT, HCFG = B + 0x12, B + 0x13
NB = 16
NRUNS = s4.NRUNS
KEEPALIVE_S = 1.0           # the host rewrites the heater register at least this often (the RTL gives up after 5 s)
TEMP_CHECK_S = 2.0          # the die temperature is read at least this often while the heater is on
ABORT_C = 75.0              # the host's stop; the RTL's own is 80 C
MID_TARGET_C = 42.0
AMBIENT_MAX_C = 31.0
SETTLE_SPREAD_C = 1.0
SETTLE_WINDOW_S = 60.0
SETTLE_POLL_S = 5.0
SETTLE_LIMIT_S = 720.0
AMBIENT_WAIT_S = 300.0
MID_STEP_S = 20.0
MID_START_BANKS = 8
STOP_AFTER_ALL_FAIL = 2
SANITY_STEPS = 3
COOL_FROM_MHZ = 330.0       # amendment 4: the cooling control starts here, so that the steps near the failure come within seconds of the heater going off
TIME: Callable[[], float] = time.monotonic
SLEEP: Callable[[float], None] = time.sleep


class HeatAbort(Exception):
    pass


class Heater:
    """The heater's register with its keepalive and the host's temperature stop."""

    def __init__(self, sh: Any) -> None:
        self.sh = sh
        self.n = 0
        self.last_write = -1e9
        self.last_temp = -1e9
        self.temp_c = None
        self.aborted: str | None = None

    def write_banks(self, n: int, clear: bool = False) -> None:
        self.n = max(0, min(NB, n))
        self.sh.write(HEAT, ((1 << 31) if clear else 0) | ((1 << self.n) - 1))
        self.last_write = TIME()

    def read_temp(self) -> float:
        self.temp_c = s4.temp_c(self.sh.read(s4.XTEMP))
        self.last_temp = TIME()
        if self.temp_c >= ABORT_C and self.n:
            self.off()
            self.aborted = f"die temperature {self.temp_c:.1f} C at or above {ABORT_C} C: heater off"
            raise HeatAbort(self.aborted)
        return self.temp_c

    def tick(self) -> None:
        now = TIME()
        if self.n and now - self.last_write >= KEEPALIVE_S:
            self.write_banks(self.n)
        if self.n and now - self.last_temp >= TEMP_CHECK_S:
            self.read_temp()

    def off(self) -> dict[str, Any]:
        for _ in range(3):
            self.n = 0
            self.sh.write(HEAT, 0)
        self.last_write = TIME()
        st = self.sh.read(HEAT)
        return {"heat_reg": f"0x{st:08X}", "banks_running": st & 0xFFFF, "ot_latch": bool(st & 1 << 16), "timeout_latch": bool(st & 1 << 17)}


class Guarded:
    """A shell whose every access first services the heater's keepalive and temperature check."""

    def __init__(self, sh: Any, heater: Heater) -> None:
        self._sh, self._h = sh, heater

    def read(self, a: int) -> int:
        self._h.tick()
        return self._sh.read(a)

    def write(self, a: int, v: int) -> None:
        self._h.tick()
        self._sh.write(a, v)


def _points() -> Any:
    spec = importlib.util.spec_from_file_location("pts295", RES / "points.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def grid(row: str) -> list[tuple[float, int, int, int]]:
    return _points().grid(row)


def _ref(row: str) -> dict[str, Any]:
    return json.loads((RES294 / "reference.json").read_text())["rows"][row]


def pause(heater: Heater, seconds: float) -> None:
    """Wait `seconds` in slices of at most 0.5 s, servicing the heater's keepalive and temperature check in each."""
    end = TIME() + seconds
    while True:
        left = end - TIME()
        if left <= 0:
            return
        SLEEP(min(0.5, left))
        heater.tick()


def settle(sh: Any, heater: Heater, kind: str, log: list[dict[str, Any]]) -> dict[str, Any]:
    """Bring the die to the stage's temperature and apply the settle rule. kind: amb, mid or hot."""
    t0 = TIME()
    out: dict[str, Any] = {"kind": kind, "settled": False}
    last_change = t0
    window: list[tuple[float, float]] = []

    def sample() -> float:
        t = heater.read_temp() if heater.n else s4.temp_c(sh.read(s4.XTEMP))
        window.append((TIME(), t))
        while window and window[0][0] < TIME() - SETTLE_WINDOW_S:
            window.pop(0)
        log.append({"t_s": round(TIME() - t0, 1), "temp_c": round(t, 2), "banks": heater.n, "kind": kind})
        return t

    if kind == "amb":
        heater.write_banks(0)
        t = sample()
        while t > AMBIENT_MAX_C and TIME() - t0 < AMBIENT_WAIT_S:
            pause(heater, SETTLE_POLL_S)
            t = sample()
        out["cooled_to_ambient"] = t <= AMBIENT_MAX_C
        window.clear()
        last_change = TIME()
    elif kind == "hot":
        for n in range(1, NB + 1):                    # one bank every 0.5 s: no step in the supply current
            heater.write_banks(n)
            pause(heater, 0.5)
            heater.read_temp()
        last_change = TIME()
    elif kind == "mid":
        n = 0
        t = sample()
        while t < MID_TARGET_C - 6.0 and TIME() - t0 < SETTLE_LIMIT_S:     # phase A: everything on until within 6 C of the target
            n = min(NB, n + 1)
            heater.write_banks(n)
            pause(heater, 0.5 if n < NB else SETTLE_POLL_S)
            t = sample()
        heater.write_banks(MID_START_BANKS)
        last_change = TIME()
    while TIME() - t0 < SETTLE_LIMIT_S:
        pause(heater, SETTLE_POLL_S)
        t = sample()
        if kind == "mid" and TIME() - last_change >= MID_STEP_S and abs(t - MID_TARGET_C) > 1.0:   # phase B: one bank at a time
            heater.write_banks(heater.n + (1 if t < MID_TARGET_C else -1))
            last_change = TIME()
            window.clear()
        full = window and window[-1][0] - window[0][0] >= SETTLE_WINDOW_S - SETTLE_POLL_S
        if full and TIME() - last_change >= SETTLE_WINDOW_S and max(x[1] for x in window) - min(x[1] for x in window) <= SETTLE_SPREAD_C:
            out["settled"] = True
            break
    ws = [x for x in window]
    out.update(seconds=round(TIME() - t0, 1), banks=heater.n, temp_c=round(ws[-1][1], 2) if ws else None,
               spread_c=round(max(x[1] for x in ws) - min(x[1] for x in ws), 2) if ws else None,
               drift_c_per_min=round((ws[-1][1] - ws[0][1]) / max(ws[-1][0] - ws[0][0], 1e-9) * 60.0, 3) if len(ws) > 1 else None)
    return out


def sweep_up(sh: Any, cfg: dict[str, Any], ref: dict[str, Any], gr: list[tuple[float, int, int, int]], deadline: float) -> tuple[list[dict[str, Any]], str]:
    up: list[dict[str, Any]] = []
    after_all_fail: int | None = None
    for pt in gr:
        if TIME() > deadline:
            return up, "the hold's time ran out"
        s = s4.run_step(sh, cfg, ref, pt)
        up.append(s)
        if s["void"]:
            continue
        temps = [s["xadc_before"]["temp_c"], s["xadc_after"]["temp_c"]]
        if max(temps) > ABORT_C:
            return up, f"die temperature {max(temps)} C above {ABORT_C} C at {s['mhz']} MHz"
        if s["nfail"] == NRUNS and after_all_fail is None:
            after_all_fail = 0
        elif after_all_fail is not None:
            after_all_fail += 1
            if after_all_fail >= STOP_AFTER_ALL_FAIL:
                return up, "two steps after the first all-fail step"
    return up, "top of the grid"


def sweep_down(sh: Any, cfg: dict[str, Any], ref: dict[str, Any], gr: list[tuple[float, int, int, int]], n_up: int, deadline: float) -> tuple[list[dict[str, Any]], str]:
    down: list[dict[str, Any]] = []
    for i in range(n_up - 1, -1, -1):
        if TIME() > deadline:
            return down, "the hold's time ran out"
        s = s4.run_step(sh, cfg, ref, gr[i])
        down.append(s)
        if not s["void"] and max(s["xadc_before"]["temp_c"], s["xadc_after"]["temp_c"]) > ABORT_C:
            return down, f"die temperature above {ABORT_C} C at {s['mhz']} MHz"
    return down, "bottom of the grid"


def temp_range(steps: list[dict[str, Any]]) -> dict[str, Any]:
    t = [x for s in steps if not s["void"] for x in (s["xadc_before"]["temp_c"], s["xadc_after"]["temp_c"])]
    v = [x for s in steps if not s["void"] for x in (s["xadc_before"]["vccint_v"], s["xadc_after"]["vccint_v"])]
    return {"temp_c_min": min(t) if t else None, "temp_c_max": max(t) if t else None, "vccint_v_min": min(v) if v else None, "vccint_v_max": max(v) if v else None}


def at_first_fail(up: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Die temperature and VCCINT at the first failing step (the mean of its start and end readings)."""
    for s in up:
        if not s["void"] and s["nfail"] > 0:
            a, b = s["xadc_before"], s["xadc_after"]
            return {"mhz": s["mhz"], "temp_c": round((a["temp_c"] + b["temp_c"]) / 2, 2), "vccint_v": round((a["vccint_v"] + b["vccint_v"]) / 2, 4)}
    return None


def run_stage(sh: Any, heater: Heater, cfg: dict[str, Any], ref: dict[str, Any], kind: str, deadline: float, log: list[dict[str, Any]]) -> dict[str, Any]:
    g = grid(cfg["row"])
    rec: dict[str, Any] = {"kind": kind}
    rec["settle"] = settle(sh, heater, kind, log)
    rec["xadc_start"] = s4.xadc(sh)
    rec["heater_status"] = f"0x{sh.read(HEAT):08X}"
    up, stop = sweep_up(sh, cfg, ref, g, deadline)
    rec.update(up=up, up_stop=stop)
    rec["summary"] = s4.summarise(up, [])["up"]
    rec["at_first_fail"] = at_first_fail(up)
    rec["conditions"] = temp_range(up)
    sane = up[:SANITY_STEPS]
    rec["sanity_ok"] = len(sane) == SANITY_STEPS and all(not s["void"] and s["nfail"] == 0 for s in sane)
    if kind == "hot":
        down, dstop = sweep_down(sh, cfg, ref, g, len(up), deadline)
        rec.update(down=down, down_stop=dstop)
        clean = [s["mhz"] for s in down if not s["void"] and s["nfail"] == 0]
        rec["summary_down"] = {"highest_clean_mhz": max(clean) if clean else None, "void_steps": sum(s["void"] for s in down), "steps": len(down)}
        rec["conditions_down"] = temp_range(down)
        # the control: heater off, die still hot, the up-sweep again while it cools
        rec["cooling_off"] = heater.off()
        cg = g if "full_cooling" in os.environ.get("B295_OPTS", "") else [pt for pt in g if pt[0] >= COOL_FROM_MHZ]
        if rec["summary"]["f_first_mhz"] is None and "full_cooling" not in os.environ.get("B295_OPTS", ""):
            cg = []                                      # no failure while hot: nothing for the control to separate
        cool, cstop = sweep_up(sh, cfg, ref, cg, deadline) if cg else ([], "not run: no failure at the hot point")
        rec.update(cooling=cool, cooling_stop=cstop, cooling_from_mhz=cg[0][0] if cg else None)
        rec["summary_cooling"] = s4.summarise(cool, [])["up"]
        rec["at_first_fail_cooling"] = at_first_fail(cool)
        rec["conditions_cooling"] = temp_range(cool)
    return rec


def run_stages(sh: Any, cfg: dict[str, Any]) -> dict[str, Any]:
    """One load: identity, then each stage named in B295_STAGES (comma list of amb, mid, hot; default amb) with the heater off at the end."""
    ref = _ref(cfg["row"])
    stages = [s for s in os.environ.get("B295_STAGES", "amb").split(",") if s]
    limit = float(os.environ.get("B295_HOLD_S", "1500"))
    t_start = TIME()
    deadline = t_start + limit
    res: dict[str, Any] = {"row": cfg["row"], "build": cfg.get("build"), "pass": False, "stages_asked": stages, "stages": {}}
    c0, c2, cur = sh.read(s4.CFG0), sh.read(s4.CFG2), sh.read(s4.CUR)
    want_c0 = (cfg["block"] << 24) | (cfg["impl"] << 16)
    res["config"] = {"cfg0": f"0x{c0:08X}", "expected_cfg0": f"0x{want_c0:08X}", "ncyc": c2, "cur_dmo": [(cur >> 16) & 0xFF, (cur >> 8) & 0xFF, cur & 0xFF],
                     "expected_cur_dmo": list(cfg["build_dmo"])}
    if c0 != want_c0 or c2 != cfg["ncyc"] or res["config"]["cur_dmo"] != res["config"]["expected_cur_dmo"]:
        res["why"] = "the configuration registers do not name this build (wrong bitstream)"
        return res
    hc = sh.read(HCFG)
    res["heater_cfg"] = {"hcfg": f"0x{hc:08X}", "flip_flops_per_bank": hc & 0xFFFF, "banks": NB}
    if hc >> 16 != 0x0295:
        res["why"] = "the heater configuration register is not the heater of brief 295 (wrong bitstream)"
        return res
    heater = Heater(sh)
    g = Guarded(sh, heater)
    res["xadc_start"] = s4.xadc(sh)
    res["reference"] = {"sig": ref["sig"], "nfold": ref["nfold"]}
    res["settle_log"] = []

    def _term(signum: int, frame: Any) -> None:          # `timeout` sends SIGTERM: leave through the `finally` below
        raise KeyboardInterrupt("terminated")
    old = signal.signal(signal.SIGTERM, _term)
    try:
        heater.write_banks(0, clear=True)                 # clears the latches, heater off
        for kind in stages:
            if TIME() > deadline:
                res["stages"][kind] = {"kind": kind, "not_run": "the hold's time ran out"}
                continue
            try:
                res["stages"][kind] = run_stage(g, heater, cfg, ref, kind, deadline, res["settle_log"])
            except HeatAbort as e:
                res["stages"][kind] = {"kind": kind, "abort": str(e)}
                break
    finally:
        res["heater_off"] = heater.off()
        signal.signal(signal.SIGTERM, old)
    res["xadc_end"] = s4.xadc(sh)
    res["seconds"] = round(TIME() - t_start, 1)
    done = [v for v in res["stages"].values() if "up" in v]
    res["sanity_ok"] = bool(done) and all(v["sanity_ok"] for v in done)
    res["aborted"] = heater.aborted
    res["heater_is_off"] = res["heater_off"]["banks_running"] == 0
    res["pass"] = res["sanity_ok"] and res["heater_is_off"] and not heater.aborted and len(done) == len(stages)
    if not res["sanity_ok"]:
        res["why"] = "the lowest steps did not give the reference in every run in some stage, or no stage ran"
    elif not res["pass"]:
        res["why"] = "a stage was cut short (temperature stop or the hold's time) or the heater was not read back off"
    return res
