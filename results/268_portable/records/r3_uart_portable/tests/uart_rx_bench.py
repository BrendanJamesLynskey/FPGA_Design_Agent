"""cocotb bench for uart_rx: lock-step against model.Model with +-3 clock tolerance on pulse timing."""
import os
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402

import cocotb  # noqa: E402
from cocotb.clock import Clock  # noqa: E402
from cocotb.triggers import RisingEdge, Timer  # noqa: E402

TOL = 3  # clocks: spec allows +-2 plus one for the synchroniser/registering


def get_cpb(dut):
    try:
        return int(dut.CLKS_PER_BIT.value)
    except Exception:
        return int(os.environ.get("UART_CPB", "16"))


class Bench:
    def __init__(self, dut):
        self.dut = dut
        self.cpb = get_cpb(dut)
        self.m = model.Model(CLKS_PER_BIT=self.cpb)
        self.t = 0
        self.rx = 1
        self.d = []
        self.mo = []
        self.rsts = []
        self.frames = []  # (lo, hi, kind)
        self.rng = random.Random(getattr(cocotb, "RANDOM_SEED", 1))

    async def start(self):
        self.dut.rx.value = 1
        self.dut.rst.value = 1
        try:
            clk = Clock(self.dut.clk, 10, unit="ns")
        except TypeError:
            clk = Clock(self.dut.clk, 10, units="ns")
        cocotb.start_soon(clk.start())
        await Timer(2, "ns")
        for _ in range(3):
            await self.cycle(1, 1)
        await self.cycle(1, 0)

    async def cycle(self, rx=None, rst=0):
        if rx is not None:
            self.rx = rx
        self.dut.rx.value = self.rx
        self.dut.rst.value = rst
        await RisingEdge(self.dut.clk)
        await Timer(1, "ns")
        v = int(self.dut.valid.value)
        e = int(self.dut.frame_err.value)
        d = int(self.dut.data.value)
        o = self.m.step({"rx": self.rx, "rst": rst})
        t = self.t
        self.t += 1
        assert not (v and e), f"valid and frame_err both high at {t}"
        if rst:
            assert v == 0 and e == 0 and d == 0, f"outputs not clear during reset at {t}: {v} {e} {d}"
        if self.d:
            pv, pe, _ = self.d[-1]
            assert not (v and pv), f"valid longer than one clock at {t}"
            assert not (e and pe), f"frame_err longer than one clock at {t}"
        self.d.append((v, e, d))
        self.mo.append((o["valid"], o["frame_err"], o["data"]))
        self.rsts.append(rst)

    async def hold(self, n, rx=1):
        for _ in range(n):
            await self.cycle(rx)

    async def levels(self, lv):
        for x in lv:
            await self.cycle(x)

    def frame_levels(self, byte, stop=1, bitlen=None, stoplen=None):
        c = self.cpb
        bl = bitlen if bitlen is not None else c
        sl = stoplen if stoplen is not None else c
        lv = [0] * bl
        for i in range(8):
            lv += [(byte >> i) & 1] * bl
        lv += [stop] * sl
        return lv

    def register(self, kind):
        c = self.cpb
        s = self.t
        self.frames.append((s + 9 * c + c // 2 - 3, s + 10 * c + 2, kind))

    async def send_frame(self, byte, stop=1, stoplen=None, register=True):
        if register:
            self.register("v" if stop else "e")
        await self.levels(self.frame_levels(byte, stop, None, stoplen))

    async def send_narrow(self, byte, stop=1):
        """Each bit is correct only in the window centre+-2 (inverse elsewhere): samples must be within +-2."""
        c = self.cpb
        w = range(c // 2 - 2, c // 2 + 3)
        self.register("v" if stop else "e")
        lv = [0] * c
        for i in range(8):
            b = (byte >> i) & 1
            lv += [b if k in w else 1 - b for k in range(c)]
        if stop:
            lv += [1] * c
        else:
            lv += [0 if k in w else 1 for k in range(c)]
        await self.levels(lv)

    async def settle(self, n=None):
        await self.hold(n if n is not None else 2 * self.cpb + 8)

    @staticmethod
    def events(rec):
        ev = []
        for t, (v, e, d) in enumerate(rec):
            if v:
                ev.append((t, "v", d))
            if e:
                ev.append((t, "e", d))
        return ev

    def check(self):
        de = self.events(self.d)
        me = self.events(self.mo)
        assert [x[1] for x in de] == [x[1] for x in me], f"event kinds differ: dut {de} model {me}"
        for a, b in zip(de, me):
            assert abs(a[0] - b[0]) <= TOL, f"pulse timing: dut {a} model {b}"
            if a[1] == "v":
                assert a[2] == b[2], f"byte: dut {a} model {b}"
        # data changes only together with a valid pulse
        for t in range(1, len(self.d)):
            if self.d[t][2] != self.d[t - 1][2] and not self.rsts[t]:
                nv = self.d[t + 1][0] if t + 1 < len(self.d) else 0
                assert self.d[t][0] or nv, f"data changed without valid at {t}"
        # stop-bit window for clean frames
        for lo, hi, kind in self.frames:
            hit = [x for x in de if x[1] == kind and lo <= x[0] <= hi]
            assert hit, f"no {kind} pulse in window {lo}..{hi}; events {de}"
        assert self.d[-1][2] == self.mo[-1][2], "final data differs from model"
