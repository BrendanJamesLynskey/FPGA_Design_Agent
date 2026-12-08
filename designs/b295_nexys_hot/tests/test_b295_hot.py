"""Brief 295: the heater's RTL in simulation (Icarus Verilog) and the host's temperature control and hot sweep against models of the harness and the die.

RTL: the heater control's safeguards (no reading, no heat; the keepalive; the 80 C latch; the clear; the off command) and the heater banks (every flip-flop of an enabled
bank changes on every clock edge; a disabled bank holds). Host: a thermal model of the die (first order, heater power by banks) drives the settle rule, the mid-point control,
the hot stage with its down-sweep and its cooling sweep, the 75 C stop, the keepalive, and the heater being read back off in every case.
"""
from __future__ import annotations

import importlib.util
import math
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from designs.b295_nexys_hot import sweep
from designs.b294_nexys_margin import sweep as s4

ROOT = Path(__file__).resolve().parents[3]
D = ROOT / "designs" / "b295_nexys_hot"
B = s4.p.WINDOW_BASE
needs_iverilog = pytest.mark.skipif(shutil.which("iverilog") is None, reason="Icarus Verilog not installed")


def _sim(top: str, srcs: list[str], tmp_path: Path) -> str:
    exe = tmp_path / top
    subprocess.run(["iverilog", "-g2012", "-s", top, "-o", str(exe), *[str(D / s) for s in srcs]], check=True, capture_output=True)
    return subprocess.run(["vvp", str(exe)], check=True, capture_output=True, text=True).stdout


@needs_iverilog
def test_heat_control_safeguards(tmp_path):
    out = _sim("m5_heat_tb", ["tb/m5_heat_tb.sv", "rtl/m5_heat_ctl.sv"], tmp_path)
    assert "FAIL" not in out and "DONE errors=0" in out, out
    assert out.count("ok   ") >= 12


@needs_iverilog
def test_heater_banks_toggle_every_clock_and_hold_when_off(tmp_path):
    out = _sim("m5_heater_tb", ["tb/m5_heater_tb.sv", "rtl/m5_heater.sv"], tmp_path)
    assert "FAIL" not in out and "DONE errors=0" in out, out


def test_the_register_map_in_the_rtl_matches_the_host():
    text = (D / "rtl/m5_regs.sv").read_text()
    assert "7'h12" in text and "7'h13" in text and "16'h0295" in text
    assert sweep.HEAT - B == 0x12 and sweep.HCFG - B == 0x13
    assert re.search(r"OT_CODE\s*=\s*16'd45923", (D / "rtl/m5_heat_ctl.sv").read_text())
    assert math.ceil((80 + 273.15) / 503.975 * 65536) == 45923      # the 80 C code is the one the formula of m4_xadc.sv gives


class Die:
    """A fake harness: registers of m5_regs for the sweep, a clock that advances with every access and sleep, and a first-order die temperature."""

    TAMB, K, TAU = 29.0, 1.9, 60.0          # idle die temperature, C per bank, time constant in seconds

    def __init__(self, ref, thr_amb=381.0, slope=0.15, block=2, hang_over_c=None):
        self.ref, self.thr_amb, self.slope, self.block = ref, thr_amb, slope, block
        self.now = 0.0
        self.temp = self.TAMB
        self.want = 0
        self.ot = self.tmo = False
        self.last_heat_write = -1e9
        self.req = self.cur = (1 << 16) | (10 << 8) | 4
        self.go = self.done = 0
        self.busy = 0
        self.heat_writes = []
        self.max_banks_ever = 0

    # ---- time
    def advance(self, dt):
        end = self.now + dt
        while self.now < end:
            h = min(0.25, end - self.now)
            self.now += h
            if self.want and self.now - self.last_heat_write > 5.0:      # the RTL's keepalive
                self.want = 0
                self.tmo = True
            banks = self.banks()
            self.max_banks_ever = max(self.max_banks_ever, banks)
            target = self.TAMB + self.K * banks
            self.temp += (target - self.temp) * h / self.TAU
            if self.temp >= 80.0:
                self.ot = True

    def banks(self):
        return 0 if (self.ot or self.tmo) else bin(self.want).count("1")

    def mhz(self):
        d, m, o = (self.cur >> 16) & 0xFF, (self.cur >> 8) & 0xFF, self.cur & 0xFF
        return 100.0 * m / (d * o)

    def thr(self):
        return self.thr_amb * (1.0 - self.slope / 100.0 * (self.temp - self.TAMB))

    # ---- registers
    def write(self, a, v):
        self.advance(0.01)
        r = a - B
        if r == 0:
            self.go = v & 1
            if v & 4:
                self.cur = self.req
                self.busy = 1
                self.done = 0
            self.done = 1 if self.go else 0
        elif r == 8:
            self.req = v & 0xFFFFFF
        elif r == 0x12:
            self.heat_writes.append((self.now, v))
            if v >> 31 & 1:
                self.ot = self.tmo = False
            self.want = v & 0xFFFF
            self.last_heat_write = self.now

    def read(self, a):
        self.advance(0.01)
        r = a - B
        f = self.mhz()
        bad = self.block == 2 and f > self.thr()
        if r == 0:
            return self.go
        if r == 1:
            busy = 8 if self.busy else 0
            self.busy = 0
            return self.done | 2 | busy
        if r == 2:
            return int(self.ref["sig"], 16) ^ (0x1234 if bad else 0)
        if r == 3:
            return self.ref["nfold"]
        if r == 4:
            return int(round(f * 1000))
        if r == 5:
            return self.block << 24
        if r == 6:
            return self.cur
        if r == 7:
            return 1 << 22 if self.block == 2 else 1 << 21
        if r == 9:
            return 17 if bad else 0
        if r in (10, 11, 12):
            return 0
        if r == 13:
            return 0xFF000000 if bad else 0
        if r == 14:
            return int((self.temp + 273.15) / 503.975 * 65536)
        if r == 15:
            return int(1.005 / 3.0 * 65536)
        if r == 16:
            return int(1.8 / 3.0 * 65536)
        if r == 0x12:
            return (16 << 24) | (1 << 18) | (int(self.tmo) << 17) | (int(self.ot) << 16) | (0 if (self.ot or self.tmo) else self.want)
        if r == 0x13:
            return (0x0295 << 16) | 2048
        return 0


@pytest.fixture
def env(monkeypatch):
    ref = {"sig": "36d3467f", "nfold": 4096}
    die = Die(ref)
    monkeypatch.setattr(s4, "_ref", lambda row: ref)
    monkeypatch.setattr(sweep, "_ref", lambda row: ref)
    for mod in (sweep, s4):
        monkeypatch.setattr(mod, "TIME", lambda: die.now)
    monkeypatch.setattr(sweep, "SLEEP", die.advance)
    return die


CFG = dict(row="add128", build="add128_h", block=2, impl=0, ncyc=1 << 22, build_dmo=[1, 10, 4])


def test_ambient_stage_and_heater_stays_off(env, monkeypatch):
    monkeypatch.setenv("B295_STAGES", "amb")
    r = sweep.run_stages(env, CFG)
    assert r["pass"], r.get("why")
    st = r["stages"]["amb"]
    assert st["settle"]["settled"] and st["settle"]["banks"] == 0
    assert 380.0 <= st["summary"]["f_first_mhz"] <= 385.0 and st["summary"]["f_clean_mhz"] < st["summary"]["f_first_mhz"]
    assert st["up"][0]["mhz"] == 100.0 and len(st["up"]) < len(sweep.grid("add128"))
    assert env.max_banks_ever == 0 and r["heater_is_off"]


def test_mid_stage_holds_the_target_and_the_failure_clock_falls(env, monkeypatch):
    monkeypatch.setenv("B295_STAGES", "amb,mid")
    r = sweep.run_stages(env, CFG)
    assert r["pass"], r.get("why")
    amb, mid = r["stages"]["amb"], r["stages"]["mid"]
    assert mid["settle"]["settled"] and abs(mid["settle"]["temp_c"] - sweep.MID_TARGET_C) <= 1.5, mid["settle"]
    assert mid["settle"]["spread_c"] <= 1.0
    assert mid["summary"]["f_first_mhz"] < amb["summary"]["f_first_mhz"]
    assert r["heater_is_off"] and r["heater_off"]["banks_running"] == 0


def test_hot_stage_has_down_sweep_cooling_control_and_ends_off(env, monkeypatch):
    monkeypatch.setenv("B295_STAGES", "hot")
    r = sweep.run_stages(env, CFG)
    assert r["pass"], r.get("why")
    h = r["stages"]["hot"]
    assert h["settle"]["banks"] == sweep.NB and h["settle"]["temp_c"] > 50.0
    assert h["summary_down"]["highest_clean_mhz"] is not None and h["down_stop"] == "bottom of the grid"
    assert h["cooling_off"]["banks_running"] == 0 and h["cooling"]
    # the cooling sweep starts hot and the die falls during it
    assert h["conditions_cooling"]["temp_c_max"] > h["conditions_cooling"]["temp_c_min"]
    assert h["cooling_from_mhz"] == 330.0 and h["cooling"][0]["mhz"] >= 330.0     # amendment 4: the control starts near the failure
    assert h["at_first_fail"]["temp_c"] > 50.0
    assert h["summary"]["f_first_mhz"] < 381.0


def test_over_temperature_stops_the_heater_and_the_stage(env, monkeypatch):
    env.K = 5.0                                                  # 16 banks would reach 109 C
    monkeypatch.setenv("B295_STAGES", "hot")
    r = sweep.run_stages(env, CFG)
    assert r["aborted"] and "75" in r["aborted"]
    assert r["heater_is_off"] and env.temp < 80.0 and not env.ot
    assert "abort" in r["stages"]["hot"] and not r["pass"]


def test_keepalive_is_rewritten_during_a_long_sweep(env, monkeypatch):
    monkeypatch.setenv("B295_STAGES", "hot")
    r = sweep.run_stages(env, CFG)
    assert not env.tmo and not env.ot                            # the RTL's 5 s keepalive never ran out while the heater was on
    gaps = [b[0] - a[0] for a, b in zip(env.heat_writes, env.heat_writes[1:])]
    assert max(gaps[:-3]) < 5.0 and r["pass"]


def test_heater_register_wrong_bitstream_is_refused(env):
    env.block = 0
    r = sweep.run_stages(env, CFG)
    assert not r["pass"] and "wrong bitstream" in r["why"] and env.max_banks_ever == 0


def test_hold_time_limit_cuts_the_run_and_leaves_the_heater_off(env, monkeypatch):
    monkeypatch.setenv("B295_STAGES", "mid,hot")
    monkeypatch.setenv("B295_HOLD_S", "200")
    r = sweep.run_stages(env, CFG)
    assert r["heater_is_off"] and not r["pass"] and env.want == 0


def test_grids_follow_the_preregistration():
    g = sweep.grid("add128")
    assert [x[0] for x in g[:3]] == [100.0, pytest.approx(101.587, abs=1e-3), 103.125]
    assert len(g) == 75 and g[3][0] == 300.0 and g[-1][0] <= 420.0
    assert 381.25 in [round(x[0], 3) for x in g]
    a = sweep.grid("adcd")
    assert len(a) == 3 + 26 and a[-1][0] == pytest.approx(457.143, abs=1e-3)
    for f, m, d, o in g + a:
        assert 600 <= 100 * m / d <= 1200 and abs(100.0 * m / (d * o) - f) < 1e-6
