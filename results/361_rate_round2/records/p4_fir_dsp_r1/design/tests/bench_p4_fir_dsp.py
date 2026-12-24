import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402

import cocotb  # noqa: E402
from cocotb.triggers import FallingEdge, Timer  # noqa: E402

COEFS = []
for _l in (Path(__file__).resolve().parents[1] / "data" / "coeffs.hex").read_text().split():
    _v = int(_l, 16)
    COEFS.append(_v - 0x10000 if _v & 0x8000 else _v)

ID = 0x20940001
CTRL, PUSH, POP, STATUS, SAT, DONE, SCR = 0x10, 0x14, 0x18, 0x1C, 0x20, 0x24, 0x08


def s16(v):
    v &= 0xFFFF
    return v - 0x10000 if v & 0x8000 else v


class Env:
    def __init__(self, dut):
        self.dut = dut
        self.m = model.Model()
        self.rng = random.Random(cocotb.RANDOM_SEED)

    async def start(self):
        d = self.dut
        for n in ("h_we", "h_re", "h_addr", "h_wdata", "rst"):
            getattr(d, n).value = 0
        cocotb.start_soon(self._clocks())
        d.rst.value = 1
        for _ in range(6):
            await self.tick()
        d.rst.value = 0
        for _ in range(3):
            await self.tick()
        self.m.reset()

    async def _clocks(self):
        d = self.dut
        has_dp = hasattr(d, "clk_dp")
        c = 0
        v = 0
        vdp = 0
        d.clk.value = 0
        if has_dp:
            d.clk_dp.value = 0
        while True:
            await Timer(2, "ns")
            c += 1
            vdp ^= 1
            if has_dp:
                d.clk_dp.value = vdp
            if c % 10 == 0:
                v ^= 1
                d.clk.value = v

    async def tick(self):
        await FallingEdge(self.dut.clk)

    async def write(self, a, v):
        d = self.dut
        d.h_addr.value = a
        d.h_wdata.value = v & 0xFFFFFFFF
        d.h_we.value = 1
        await self.tick()
        d.h_we.value = 0

    async def read(self, a):
        d = self.dut
        d.h_addr.value = a
        d.h_re.value = 1
        await self.tick()
        d.h_re.value = 0
        await self.tick()
        return int(d.h_rdata.value)

    # write both DUT and model
    async def mw(self, a, v):
        await self.write(a, v)
        self.m.write_reg(a, v)

    async def mr(self, a, msg=""):
        got = await self.read(a)
        exp = self.m.read_reg(a)
        assert got == exp, f"{msg} read 0x{a:03x}: dut 0x{got:08x} model 0x{exp:08x}"
        return got

    def mdrain(self):
        n = 0
        while self.m.busy:
            self.m.step()
            n += 1
            assert n < 10000

    async def settle(self):
        """Poll STATUS until it equals the model's status (model drained)."""
        self.mdrain()
        exp = self.m.read_reg(STATUS)
        v = None
        for _ in range(4000):
            v = await self.read(STATUS)
            if v == exp:
                return
        raise AssertionError(f"STATUS never reached 0x{exp:08x}, last 0x{v:08x}")

    async def run(self):
        await self.mw(CTRL, 2)
        await self.settle()

    async def clear(self):
        await self.mw(CTRL, 1)
        self.mdrain()

    async def push(self, xs):
        for x in xs:
            await self.mw(PUSH, x & 0xFFFF)

    async def pop(self, n):
        out = []
        for _ in range(n):
            out.append(await self.mr(POP, "pop"))
        return out

    async def check_regs(self, tag=""):
        await self.mr(0x000, tag)
        await self.mr(SCR, tag)
        await self.mr(CTRL, tag)
        await self.mr(PUSH, tag)
        await self.mr(STATUS, tag)
        await self.mr(SAT, tag)
        await self.mr(DONE, tag)

    def rnd_sample(self):
        r = self.rng.random()
        if r < 0.1:
            return self.rng.choice([0, 1, 0xFFFF, 0x7FFF, 0x8000, 0x8001])
        return self.rng.getrandbits(16)

    async def check_leds(self):
        led = int(self.dut.led.value)
        exp = (1 if self.m.outf else 0) << 1
        assert led == exp | self.m.busy, f"led {led} expected {exp | self.m.busy}"
        if hasattr(self.dut, "sfp_tx_disable"):
            assert int(self.dut.sfp_tx_disable.value) == 1


async def setup(dut):
    e = Env(dut)
    await e.start()
    return e


# req: REQ-32, REQ-35, REQ-40, REQ-20, REQ-16, REQ-11, REQ-38, REQ-36, REQ-41, REQ-42, REQ-43, REQ-39
@cocotb.test()
async def test_reset_state(dut):
    e = await setup(dut)
    assert await e.read(0x000) == ID
    assert await e.read(SCR) == 0
    assert await e.read(CTRL) == 0
    assert await e.read(STATUS) == 0
    assert await e.read(SAT) == 0
    assert await e.read(DONE) == 0
    assert await e.read(POP) == 0
    assert await e.read(PUSH) == 0
    await e.read(0x004)  # BUILD: value is a hardware word, only read
    await e.check_leds()
    assert int(dut.led.value) == 0


# req: REQ-34, REQ-26, REQ-30, REQ-31, REQ-32, REQ-25
@cocotb.test()
async def test_scratch_ro_unmapped(dut):
    e = await setup(dut)
    for v in (0xFFFFFFFF, 0x12345678, 0x80000000, 1, 0):
        await e.mw(SCR, v)
        assert await e.read(SCR) == v
    await e.mw(SCR, 0xA5A5A5A5)
    build = await e.read(0x004)
    # writes to RO registers ignored
    for a in (0x000, 0x004, POP, STATUS, SAT, DONE):
        await e.write(a, 0xFFFFFFFF)
        e.m.write_reg(a, 0xFFFFFFFF) if a in (POP,) else None
    await e.check_regs("after RO writes")
    assert await e.read(0x000) == ID
    assert await e.read(0x004) == build
    assert await e.read(SCR) == 0xA5A5A5A5
    # unmapped addresses read 0 and ignore writes
    for a in (0x00C, 0x02C, 0x030, 0x040, 0x100, 0x7FC, 0xFFC, 0x018 + 0x400):
        a &= 0xFFF
        await e.write(a, 0xFFFFFFFF)
        assert await e.read(a) == 0, f"unmapped 0x{a:03x}"
    await e.write(0x00C, 0x55)
    assert await e.read(SCR) == 0xA5A5A5A5
    await e.check_regs("after unmapped writes")
    assert await e.read(STATUS) == 0


# req: REQ-27, REQ-28, REQ-29, REQ-24
@cocotb.test()
async def test_bus_timing(dut):
    e = await setup(dut)
    d = dut
    # write takes effect 1 clk after h_we: back-to-back read sees the new value
    for v in (0xDEADBEEF, 0x0, 0xFFFFFFFF, 0x13572468):
        await e.write(SCR, v)
        assert await e.read(SCR) == v
    # holds until the next h_re, also while other registers change
    await e.write(SCR, 0xCAFE0001)
    got = await e.read(SCR)
    assert got == 0xCAFE0001
    for i in range(6):
        if i == 2:
            await e.write(SCR, 0x77)  # no h_re: h_rdata must not change
        else:
            await e.tick()
        assert int(d.h_rdata.value) == 0xCAFE0001
    # value is shown within 2 clocks for every register after h_re
    await e.write(PUSH, 0x1234)
    for a, exp in ((0x000, ID), (SCR, 0x77), (STATUS, 1 << 4), (CTRL, 0), (0x02C, 0)):
        d.h_addr.value = a
        d.h_re.value = 1
        await e.tick()
        d.h_re.value = 0
        await e.tick()
        assert int(d.h_rdata.value) == exp, f"0x{a:03x}"
        for _ in range(4):
            await e.tick()
            assert int(d.h_rdata.value) == exp


# req: REQ-01, REQ-03, REQ-08, REQ-02, REQ-19
@cocotb.test()
async def test_impulse_response(dut):
    e = await setup(dut)
    # independent check of the coefficients from data/coeffs.hex
    assert len(COEFS) == 32 and all(COEFS[k] == COEFS[31 - k] for k in range(32))
    xs = [32767] + [0] * 39
    await e.push(xs)
    await e.run()
    out = await e.pop(40)
    exp = [0x80000000 | (((COEFS[k] * 32767 + 0x4000) >> 15) & 0xFFFF) if k < 32 else 0x80000000
           for k in range(40)]
    assert out == exp
    # unit impulse of 0x4000
    await e.clear()
    await e.write(CTRL, 1)
    await e.push([0x4000] + [0] * 33)
    await e.run()
    out = await e.pop(34)
    exp = [0x80000000 | (((COEFS[k] * 0x4000 + 0x4000) >> 15) & 0xFFFF) if k < 32 else 0x80000000
           for k in range(34)]
    assert out == exp
    assert await e.read(POP) == 0


# req: REQ-03, REQ-08, REQ-23
@cocotb.test()
async def test_step_response(dut):
    e = await setup(dut)
    await e.push([0x4000] * 100)
    await e.run()
    await e.pop(100)
    await e.clear()
    await e.write(CTRL, 1)
    await e.push([-0x8000 & 0xFFFF] * 64 + [0x7FFF] * 64)
    await e.run()
    await e.pop(128)
    await e.check_regs("step")


# req: REQ-10, REQ-03
@cocotb.test()
async def test_saturation(dut):
    e = await setup(dut)
    pos = [32767 if c >= 0 else -32767 for c in COEFS]
    neg = [-v for v in pos]
    seq = pos + [0] * 32 + neg + [0] * 32 + [32767, -32768] * 10 + [-32768] * 40 + [32767] * 40
    await e.push([v & 0xFFFF for v in seq])
    await e.run()
    assert e.m.sat >= 2, "stimulus must saturate in the model"
    await e.mr(SAT, "sat")
    await e.pop(len(seq))
    await e.mr(STATUS)
    await e.mr(SAT)
    await e.clear()
    await e.write(CTRL, 1)
    assert await e.read(SAT) == 0


# req: REQ-09, REQ-23, REQ-08, REQ-22, REQ-47, REQ-04, REQ-05, REQ-52
@cocotb.test()
async def test_chunked_random_10000(dut):
    e = await setup(dut)
    total = 0
    for chunk in range(10):
        xs = [e.rnd_sample() for _ in range(1000)]
        await e.push(xs)
        await e.run()
        out = await e.pop(1000)
        assert all(o & 0x80000000 for o in out)
        total += 1000
        assert await e.read(DONE) == total
        await e.mr(SAT)
        await e.mr(STATUS)


# req: REQ-09
@cocotb.test()
async def test_history_persists_small_chunks(dut):
    e = await setup(dut)
    for _ in range(80):
        n = e.rng.randint(1, 5)
        await e.push([e.rnd_sample() for _ in range(n)])
        await e.run()
        await e.pop(n)
    await e.mr(DONE)


# req: REQ-06, REQ-07, REQ-18, REQ-45, REQ-46, REQ-47, REQ-48, REQ-17, REQ-21, REQ-36
@cocotb.test()
async def test_fifo_full_and_partial_run(dut):
    e = await setup(dut)
    await e.push([e.rnd_sample() for _ in range(1024)])
    await e.write(PUSH, 0x5555)  # 1025th push is ignored when full
    await e.mr(STATUS, "in full")
    assert (await e.read(STATUS)) >> 4 & 0xFFF == 1024
    await e.run()
    st = await e.mr(STATUS, "out full")
    assert st >> 20 == 1024 and (st >> 4) & 0xFFF == 0 and st & 1 == 0
    await e.check_leds()
    # input full again, output full: no room, nothing is processed, BUSY not held
    await e.push([e.rnd_sample() for _ in range(1024)])
    await e.run()
    st = await e.mr(STATUS, "no room")
    assert (st >> 4) & 0xFFF == 1024 and st & 1 == 0
    await e.mr(DONE)
    assert await e.read(DONE) == 1024
    # room for 100: only 100 are processed, rest stays
    out1 = await e.pop(100)
    await e.run()
    st = await e.mr(STATUS, "partial")
    assert (st >> 4) & 0xFFF == 924 and st >> 20 == 1024
    assert await e.read(DONE) == 1124
    # drain everything, outputs in order, none lost or overwritten
    rest = []
    while True:
        st = await e.read(STATUS)
        if st >> 20:
            rest += await e.pop(st >> 20)
        if (st >> 4) & 0xFFF == 0:
            break
        await e.run()
    await e.mr(STATUS)
    await e.mr(DONE)
    await e.mr(SAT)
    assert e.m.sat == await e.read(SAT)


# req: REQ-44, REQ-15, REQ-45
@cocotb.test()
async def test_run_while_busy_ignored(dut):
    e = await setup(dut)
    await e.push([e.rnd_sample() for _ in range(1000)])
    await e.write(CTRL, 2)
    e.m.write_reg(CTRL, 2)
    for _ in range(3):  # RUN during BUSY: ignored
        await e.write(CTRL, 2)
        e.m.write_reg(CTRL, 2)
    assert (await e.read(STATUS)) & 1 == 1
    assert int(dut.led.value) & 1 == 1
    await e.settle()
    await e.pop(1000)
    # no deferred run: samples pushed afterwards stay in the input FIFO
    await e.push([1, 2, 3, 4, 5])
    for _ in range(60):
        await e.tick()
    await e.mr(STATUS, "no deferred run")
    assert (await e.read(STATUS)) >> 4 & 0xFFF == 5
    await e.run()
    await e.pop(5)
    await e.mr(DONE)


# req: REQ-49, REQ-50
@cocotb.test()
async def test_push_while_busy_same_run(dut):
    e = await setup(dut)
    await e.push([e.rnd_sample() for _ in range(900)])
    await e.write(CTRL, 2)
    e.m.write_reg(CTRL, 2)
    await e.tick()
    extra = [e.rnd_sample() for _ in range(3)]
    for x in extra:  # arrive early in the run: input FIFO not drained yet
        await e.write(PUSH, x)
        e.m.inf.append(x)
    await e.settle()
    st = await e.read(STATUS)
    assert (st >> 4) & 0xFFF == 0, "early push processed in same run"
    assert await e.read(DONE) == 903
    await e.pop(903)
    await e.mr(SAT)


# req: REQ-49, REQ-51, REQ-50, REQ-08
@cocotb.test()
async def test_push_every_clock_during_run(dut):
    e = await setup(dut)
    # one push per clock across the whole run, incl. the clock the FIFO drains
    for gap in (0, 1, 2):
        xs = [e.rnd_sample() for _ in range(300)]
        await e.push(xs[:100])
        await e.write(CTRL, 2)
        e.m.write_reg(CTRL, 2)
        for x in xs[100:]:
            await e.write(PUSH, x)
            e.m.inf.append(x)
            for _ in range(gap):
                await e.tick()
        # model: everything is queued in order; DUT drains in one or more runs
        for _ in range(4000):
            st = await e.read(STATUS)
            if st & 1 == 0:
                if (st >> 4) & 0xFFF == 0:
                    break
                await e.write(CTRL, 2)  # leftover from a late push: next run
        e.m.busy = 1
        e.mdrain()
        while e.m.inf:
            e.m.busy = 1
            e.mdrain()
        await e.mr(STATUS)
        await e.mr(DONE)
        await e.mr(SAT)
        n = e.m.read_reg(STATUS) >> 20
        await e.pop(n)


# req: REQ-12, REQ-13, REQ-14, REQ-16
@cocotb.test()
async def test_clear(dut):
    e = await setup(dut)
    pos = [(32767 if c >= 0 else -32767) & 0xFFFF for c in COEFS]
    await e.push(pos + pos + [5, 6, 7])
    await e.run()
    assert e.m.sat > 0
    await e.push([1, 2, 3])  # leave data in both FIFOs
    await e.mw(CTRL, 1)
    assert await e.read(CTRL) == 0
    await e.mr(STATUS, "clear")
    await e.mr(SAT)
    await e.mr(DONE)
    assert await e.read(STATUS) == 0
    assert await e.read(SAT) == 0 and await e.read(DONE) == 0
    assert await e.read(POP) == 0
    # history zeroed: outputs equal a fresh filter
    await e.push([0x1000, 0, 0, 0] + [0] * 32)
    await e.run()
    await e.pop(36)
    await e.mr(DONE)
    # RUN self-clears, CTRL reads 0 also while busy
    await e.push([e.rnd_sample() for _ in range(300)])
    await e.write(CTRL, 2)
    e.m.write_reg(CTRL, 2)
    assert await e.read(CTRL) == 0
    await e.settle()
    await e.pop(300)
    await e.write(CTRL, 0xFFFFFFFC)  # other bits do nothing
    assert await e.read(CTRL) == 0
    assert await e.read(STATUS) == 0


# req: REQ-36, REQ-38, REQ-21
@cocotb.test()
async def test_leds_status(dut):
    e = await setup(dut)
    await e.check_leds()
    await e.push([e.rnd_sample() for _ in range(1000)])
    await e.write(CTRL, 2)
    e.m.write_reg(CTRL, 2)
    for _ in range(3):
        await e.tick()
    assert int(dut.led.value) & 1 == 1, "led0 = BUSY"
    await e.settle()
    await e.check_leds()
    assert int(dut.led.value) == 2
    await e.pop(999)
    assert int(dut.led.value) == 2
    await e.pop(1)
    await e.tick()
    assert int(dut.led.value) == 0
    await e.mr(STATUS)


# req: REQ-03, REQ-08, REQ-09, REQ-10, REQ-12, REQ-14, REQ-17, REQ-19, REQ-20, REQ-22, REQ-30, REQ-31, REQ-34, REQ-47, REQ-48
@cocotb.test()
async def test_random_ops(dut):
    e = await setup(dut)
    rng = e.rng
    for it in range(250):
        op = rng.choice(["push", "push", "run", "run", "pop", "pop", "scr", "regs", "unm", "clear", "burst"])
        if op == "push":
            await e.push([e.rnd_sample() for _ in range(rng.randint(1, 60))])
        elif op == "burst":
            await e.push([rng.choice([0x7FFF, 0x8000]) for _ in range(rng.randint(30, 200))])
        elif op == "run":
            await e.run()
        elif op == "pop":
            n = len(e.m.outf) + rng.randint(0, 2)
            n = min(n, rng.randint(1, 80))
            await e.pop(n)
        elif op == "scr":
            v = rng.choice([0, 0xFFFFFFFF, rng.getrandbits(32)])
            await e.mw(SCR, v)
            await e.mr(SCR)
        elif op == "regs":
            await e.check_regs(f"it{it}")
        elif op == "unm":
            a = rng.choice([0x00C, 0x02C, 0x030, 0x044, 0x3FC, 0x800, 0xFFC])
            await e.write(a, rng.getrandbits(32))
            assert await e.read(a) == 0
        elif op == "clear" and rng.random() < 0.4:
            await e.clear()
            await e.mr(STATUS)
    await e.run()
    await e.check_regs("end")
    while e.m.outf:
        await e.pop(len(e.m.outf))
        await e.run()
    await e.check_regs("end2")
