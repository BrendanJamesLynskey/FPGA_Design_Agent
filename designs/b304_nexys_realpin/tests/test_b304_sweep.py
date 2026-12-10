"""Brief 304: the host sweep (designs/b304_nexys_realpin/sweep.py) against a model of the harness's registers, with a failure threshold (the error count and the rise-error word) and a hang."""
from __future__ import annotations

import json
from pathlib import Path

from designs.b304_nexys_realpin import sweep
from shell.host import protocol as p

B = p.WINDOW_BASE


class FakeHarness:
    """Registers of m6_regs with a test clock that fails (signature, error count and the rise-error word different) above `thr` MHz and hangs above `hang` MHz."""

    def __init__(self, ref, thr=300.0, hang=1e9, block=5, ncyc=1 << 20):
        self.ref, self.thr, self.hang, self.block, self.ncyc = ref, thr, hang, block, ncyc
        self.req = (1 << 16) | (10 << 8) | 5
        self.cur = self.req
        self.go = 0
        self.done = 0
        self.busy_polls = 0
        self.last = None
        self.reads = 0

    def mhz(self):
        d, m, o = (self.cur >> 16) & 0xFF, (self.cur >> 8) & 0xFF, self.cur & 0xFF
        return 100.0 * m / (d * o)

    def write(self, a, v):
        r = a - B
        if r == 0:
            self.go = v & 1
            if v & 4:
                self.cur = self.req
                self.busy_polls = 1
                self.done = 0
            if not self.go:
                self.done = 0 if self.mhz() < self.hang else self.done
            elif self.mhz() < self.hang:
                self.done = 1
        elif r == 8:
            self.req = v & 0xFFFFFF

    def read(self, a):
        r = a - B
        self.reads += 1
        f = self.mhz()
        bad = f > self.thr
        if r == 0:
            return self.go
        if r == 1:
            busy = 0x8 if self.busy_polls else 0
            self.busy_polls = 0
            return self.done | 2 | busy
        if r == 2:
            return int(self.ref["sig"], 16) ^ (0x1234 if f > self.thr else 0)
        if r == 3:
            return self.ref["nfold"]
        if r == 4:
            return int(round(f * 1000))
        if r == 5:
            return self.block << 24
        if r == 6:
            return self.cur
        if r == 7:
            return self.ncyc
        if r == 9:
            return 17 if bad else 0
        if r == 10:
            return 0
        if r in (11, 12, 13):
            return int(self.ref["sub"][r - 11], 16) ^ (0x55 if bad and r == 11 else 0)
        if r == 14:
            return int((30.0 + 273.15) / 503.975 * 65536)
        if r == 15:
            return int(1.005 / 3.0 * 65536)
        if r == 16:
            return int(1.8 / 3.0 * 65536)
        return 0


def test_sweep_finds_threshold(monkeypatch):
    ref = {"sig": "36d3467f", "nfold": 4096, "sub": ["00000000", "00000000", "00000003"]}
    monkeypatch.setattr(sweep, "_ref", lambda row: ref)
    sh = FakeHarness(ref, thr=300.0)
    cfg = dict(row="pad_fab", build="A_a", block=5, impl=0, ncyc=1 << 20, build_dmo=[1, 10, 5])
    r = sweep.run_load(sh, cfg)
    assert r["pass"], r.get("why")
    s = r["summary"]["up"]
    grid = sweep._grid()
    assert s["f_clean_mhz"] == max(g[0] for g in grid if g[0] <= 300.0) or s["f_clean_mhz"] == round(max(g[0] for g in grid if g[0] <= 300.0), 3)
    assert s["f_first_mhz"] > 300.0 and s["f_all_mhz"] == s["f_first_mhz"]
    assert r["up_stop"] == "two steps after the first all-fail step"
    failing = [x for x in r["up"] if x["nfail"]]
    assert failing and failing[0]["groups_wrong_union"] == [0] and failing[0]["errcnt_max"] == 17
    assert r["summary"]["down"]["highest_clean_mhz"] <= 300.0 + 1e-6


def test_top_of_grid_without_failure_and_void_step(monkeypatch):
    ref = {"sig": "36d3467f", "nfold": 4096, "sub": ["00000000", "00000000", "00000003"]}
    monkeypatch.setattr(sweep, "_ref", lambda row: ref)
    sh = FakeHarness(ref, thr=1e9)
    orig = sh.read

    def read(a):                                         # the first measurement of one step reads 3 % off, the repeat is right
        v = orig(a)
        if a - B == 4 and not getattr(sh, "flip", False) and abs(sh.mhz() - 200.0) < 1:
            sh.flip = True
            return int(v * 1.03)
        return v
    sh.read = read
    cfg = dict(row="pad_fab", build="A_a", block=5, impl=0, ncyc=1 << 20, build_dmo=[1, 10, 5])
    r = sweep.run_load(sh, cfg)
    assert r["pass"] and r["up_stop"] == "top of the grid"
    assert r["summary"]["up"]["f_first_mhz"] is None and r["summary"]["up"]["void_steps"] == 0
    assert any(x.get("attempts") == 2 for x in r["up"])


def test_hang_is_a_failure_and_recovers(monkeypatch):
    ref = {"sig": "36d3467f", "nfold": 4096, "sub": ["00000000", "00000000", "00000003"]}
    monkeypatch.setattr(sweep, "_ref", lambda row: ref)
    monkeypatch.setattr(sweep, "TIME", iter(range(0, 10**6)).__next__)    # a clock that runs one second per call, so time-outs are instant
    sh = FakeHarness(ref, thr=1e9, hang=400.0)
    cfg = dict(row="pad_fab", build="A_a", block=5, impl=0, ncyc=1 << 20, build_dmo=[1, 10, 5])
    r = sweep.run_load(sh, cfg)
    hung = [x for x in r["up"] if x["hung_runs"]]
    assert hung and hung[0]["nfail"] == sweep.NRUNS and r["summary"]["up"]["f_all_mhz"] >= 400.0
    assert r["pass"]


def test_wrong_bitstream_is_refused(monkeypatch):
    ref = {"sig": "36d3467f", "nfold": 4096, "sub": ["00000000", "00000000", "00000003"]}
    monkeypatch.setattr(sweep, "_ref", lambda row: ref)
    r = sweep.run_load(FakeHarness(ref, block=3), dict(row="pad_fab", build="x", block=5, impl=0, ncyc=1 << 20, build_dmo=[1, 10, 5]))
    assert not r["pass"] and "wrong bitstream" in r["why"]
