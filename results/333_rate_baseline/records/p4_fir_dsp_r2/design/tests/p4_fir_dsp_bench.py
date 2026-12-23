"""cocotb bench for p4_fir_dsp_core: register port h_* checked against model.py and a
spec-derived FIR reference (data/coeffs.hex).

Readings named here (the spec leaves them open):
 * h_rdata is sampled 2 clocks after the clock edge that sampled h_re (the bound of REQ-28).
 * SAT_COUNT counts an output when it is clipped or equals 0x7FFF / 0x8000 (as the model does);
   stimuli never produce an unclipped output exactly on a bound, so both readings agree.
 * Unaligned addresses are not exercised (aliasing of the low two bits is not specified).
 * IN_PUSH while BUSY: processed in the same run if it arrives before the input FIFO has been
   drained; the exact drain instant is not observable, so the sweep asserts the invariant
   (same run or next run, monotone in the push delay, order preserved) and, for a 1000-sample
   run, that a push 0..50 clocks after RUN is processed in that run.
"""
import sys
import random
from collections import deque
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402

import cocotb  # noqa: E402
from cocotb.clock import Clock  # noqa: E402
from cocotb.triggers import RisingEdge, Timer, ClockCycles  # noqa: E402

DESIGN_DIR = Path(__file__).resolve().parents[1]
CO = [int(t, 16) for t in (DESIGN_DIR / "data" / "coeffs.hex").read_text().split()]
CO = [c - 0x10000 if c & 0x8000 else c for c in CO]
assert len(CO) == 32 and all(CO[k] == CO[31 - k] for k in range(32))

ID_VALUE = 0x20940001
A_CTRL, A_PUSH, A_POP, A_STATUS, A_SAT, A_DONE = 0x10, 0x14, 0x18, 0x1C, 0x20, 0x24
FIFO = 1024


def s16(v):
    v &= 0xFFFF
    return v - 0x10000 if v & 0x8000 else v


class Ref:
    """Spec-derived reference FIR (REQ-01): exact sum, +0x4000, >>>15, saturate16."""

    def __init__(self):
        self.hist = [0] * 32
        self.sat = 0
        self.n = 0

    def feed(self, x):
        x = s16(x)
        self.hist = [x] + self.hist[:31]
        acc = sum(c * v for c, v in zip(CO, self.hist))
        y = (acc + 0x4000) >> 15
        if y > 0x7FFF:
            y = 0x7FFF
            self.sat += 1
        elif y < -0x8000:
            y = -0x8000
            self.sat += 1
        elif y == 0x7FFF or y == -0x8000:
            self.sat += 1
        self.n += 1
        return y & 0xFFFF


def gen_sample(rnd):
    k = rnd.random()
    if k < 0.25:
        return rnd.randint(-32768, 32767)
    if k < 0.5:
        return rnd.randint(-2000, 2000)
    if k < 0.6:
        return rnd.choice([32767, -32768, 0, 1, -1])
    if k < 0.8:
        return rnd.choice([32767, -32768])
    return rnd.randint(-20000, 20000)


def get_seed():
    return int(getattr(cocotb, "RANDOM_SEED", 1) or 1)


class Bench:
    def __init__(self, dut):
        self.dut = dut
        self.m = model.Model()
        self.ref = Ref()
        self.expect = deque()
        self.pending = []
        self.nin = 0

    # ---------------- clocks, reset
    async def start(self):
        d = self.dut
        cocotb.start_soon(Clock(d.clk, 40, "ns").start())
        if hasattr(d, "clk_dp"):
            cocotb.start_soon(Clock(d.clk_dp, 4, "ns").start())
        d.h_we.value = 0
        d.h_re.value = 0
        d.h_addr.value = 0
        d.h_wdata.value = 0
        d.rst.value = 1
        if hasattr(d, "rst_dp"):
            d.rst_dp.value = 1
        cocotb.start_soon(self._sfp_monitor())
        await ClockCycles(d.clk, 2)
        await self.reset()

    async def _sfp_monitor(self):
        d = self.dut
        if not hasattr(d, "sfp_tx_disable"):
            return
        await ClockCycles(d.clk, 3)
        while True:
            await RisingEdge(d.clk)
            await Timer(1, "ns")
            assert int(d.sfp_tx_disable.value) == 1, "sfp_tx_disable must be 1 at all times"

    async def reset(self, n=8):
        d = self.dut
        d.rst.value = 1
        if hasattr(d, "rst_dp"):
            d.rst_dp.value = 1
        d.h_we.value = 0
        d.h_re.value = 0
        await ClockCycles(d.clk, n)
        d.rst.value = 0
        if hasattr(d, "rst_dp"):
            d.rst_dp.value = 0
        await ClockCycles(d.clk, 12)
        self.m.reset()
        self.ref = Ref()
        self.expect.clear()
        self.pending = []
        self.nin = 0

    async def idle(self, n):
        if n > 0:
            await ClockCycles(self.dut.clk, n)

    # ---------------- raw bus
    async def wr(self, addr, val):
        d = self.dut
        d.h_we.value = 1
        d.h_addr.value = addr
        d.h_wdata.value = val & 0xFFFFFFFF
        await RisingEdge(d.clk)
        d.h_we.value = 0

    async def rd(self, addr, raw=False):
        d = self.dut
        d.h_re.value = 1
        d.h_addr.value = addr
        await RisingEdge(d.clk)
        d.h_re.value = 0
        await RisingEdge(d.clk)
        await RisingEdge(d.clk)
        await Timer(1, "ns")
        if raw:
            return str(d.h_rdata.value)
        return int(d.h_rdata.value)

    # ---------------- model-mirrored operations
    async def push(self, x, upper=0):
        await self.wr(A_PUSH, ((upper & 0xFFFF) << 16) | (x & 0xFFFF))
        self.m.write_reg(A_PUSH, ((upper & 0xFFFF) << 16) | (x & 0xFFFF))
        if self.nin < FIFO:
            self.nin += 1
            self.pending.append(x)

    async def push_many(self, xs):
        for x in xs:
            await self.push(x)

    def mrun(self):
        self.m.write_reg(A_CTRL, 2)
        for _ in range(20000):
            if not (self.m.read_reg(A_STATUS) & 1):
                break
            self.m.step()
        else:
            raise AssertionError("model never finished")

    async def wait_idle(self, maxpoll=2500, pre=2):
        await self.idle(pre)
        n = 0
        for _ in range(maxpoll):
            st = await self.rd(A_STATUS)
            n += 3
            if not (st & 1):
                break
        else:
            raise AssertionError("BUSY never dropped")
        await self.idle(6)
        return n

    async def run(self):
        await self.wr(A_CTRL, 2)
        el = await self.wait_idle()
        self.mrun()
        for x in self.pending:
            self.expect.append(self.ref.feed(x))
        self.pending = []
        self.nin = 0
        return el

    async def clear(self):
        await self.wr(A_CTRL, 1)
        self.m.write_reg(A_CTRL, 1)
        await self.idle(6)
        self.ref = Ref()
        self.expect.clear()
        self.pending = []
        self.nin = 0

    async def pop(self):
        v = await self.rd(A_POP)
        mv = self.m.read_reg(A_POP)
        if self.expect:
            exp = 0x80000000 | self.expect.popleft()
        else:
            exp = 0
        assert mv == exp, f"model {mv:#x} vs reference {exp:#x}"
        assert v == exp, f"OUT_POP {v:#010x} expected {exp:#010x}"
        return v

    async def pop_all(self, extra_empty=1):
        n = len(self.expect)
        for _ in range(n):
            await self.pop()
        for _ in range(extra_empty):
            await self.pop()

    def exp_status(self):
        return (self.nin << 4) | (len(self.expect) << 20)

    async def check_status(self):
        v = await self.rd(A_STATUS)
        assert v == self.exp_status(), f"STATUS {v:#010x} expected {self.exp_status():#010x}"
        assert v == self.m.read_reg(A_STATUS)

    async def check_counts(self):
        sat = await self.rd(A_SAT)
        done = await self.rd(A_DONE)
        assert sat == self.m.read_reg(32) == self.ref.sat, f"SAT {sat} model {self.m.read_reg(32)} ref {self.ref.sat}"
        assert done == self.m.read_reg(36) == self.ref.n, f"DONE {done} ref {self.ref.n}"

    async def check_all_zero(self):
        assert await self.rd(0x00) == ID_VALUE
        assert await self.rd(0x08) == 0
        assert await self.rd(A_CTRL) == 0
        assert await self.rd(A_STATUS) == 0
        assert await self.rd(A_SAT) == 0
        assert await self.rd(A_DONE) == 0
        assert await self.rd(A_POP) == 0


def impulse_stream(amp, total=48):
    return [amp] + [0] * (total - 1)


# =====================================================================================
# req: REQ-54, REQ-53, REQ-46, REQ-31, REQ-36, REQ-48, REQ-25
@cocotb.test()
async def test_reset_values(dut):
    b = Bench(dut)
    await b.start()
    await b.check_all_zero()
    assert await b.rd(0x04, raw=True) == await b.rd(0x04, raw=True)
    assert b.m.read_reg(0) == ID_VALUE


# req: REQ-54, REQ-53, REQ-46, REQ-14, REQ-02
@cocotb.test()
async def test_reset_midstate(dut):
    b = Bench(dut)
    await b.start()
    rnd = random.Random(7)
    await b.push_many([gen_sample(rnd) for _ in range(20)])
    await b.wr(0x08, 0xCAFEBABE)
    await b.run()
    for _ in range(3):
        await b.pop()
    await b.push_many([gen_sample(rnd) for _ in range(4)])
    await b.reset()  # rst while FIFOs are non-empty, SAT/DONE non-zero, scratch non-zero
    await b.check_all_zero()
    # history must be zero again: impulse equals a fresh filter
    await b.push_many(impulse_stream(32767, 40))
    await b.run()
    await b.pop_all()
    await b.check_counts()


# req: REQ-23, REQ-25, REQ-26, REQ-31, REQ-33, REQ-46, REQ-29, REQ-30
@cocotb.test()
async def test_register_map(dut):
    b = Bench(dut)
    await b.start()
    assert await b.rd(0x000) == ID_VALUE
    build0 = await b.rd(0x004, raw=True)
    # all 32 bits of SCRATCH
    for v in (0, 0xFFFFFFFF, 0xA5A5A5A5, 0x5A5A5A5A, 0x12345678, 0x80000000, 1):
        await b.wr(0x008, v)
        assert await b.rd(0x008) == v
    scratch = 0x0F1E2D3C
    await b.wr(0x008, scratch)
    # set up non-trivial state, then write all-ones to every read-only register: no effect
    await b.push_many([1000, -2000, 32767, -32768, 5])
    await b.run()
    await b.push_many([7, 8])
    st = await b.rd(A_STATUS)
    for a in (0x000, 0x004, A_POP, A_STATUS, A_SAT, A_DONE):
        await b.wr(a, 0xFFFFFFFF)
    assert await b.rd(0x000) == ID_VALUE
    assert await b.rd(0x004, raw=True) == build0
    assert await b.rd(0x008) == scratch
    assert await b.rd(A_STATUS) == st == b.exp_status()
    await b.check_counts()
    # registers at their offsets, 4-byte steps: STATUS value tells FIFO counts, so CTRL/IN_PUSH/
    # OUT_POP/STATUS/SAT/DONE are all exercised at the offsets
    await b.pop_all()
    await b.run()
    await b.pop_all()
    await b.check_counts()
    await b.check_status()


# req: REQ-33, REQ-46
@cocotb.test()
async def test_scratch(dut):
    b = Bench(dut)
    await b.start()
    assert await b.rd(0x008) == 0
    rnd = random.Random(get_seed() + 11)
    for _ in range(25):
        v = rnd.getrandbits(32)
        await b.wr(0x008, v)
        assert await b.rd(0x008) == v
    await b.wr(0x008, 0xFFFFFFFF)
    await b.reset()
    assert await b.rd(0x008) == 0


# req: REQ-27, REQ-28, REQ-45, REQ-25, REQ-19
@cocotb.test()
async def test_bus_timing(dut):
    b = Bench(dut)
    await b.start()
    d = dut
    # write takes effect the clock after h_we: read in the very next clock sees it
    await b.wr(0x008, 0x11111111)
    assert await b.rd(0x008) == 0x11111111
    await b.wr(0x008, 0x22222222)
    await b.wr(0x008, 0x33333333)
    assert await b.rd(0x008) == 0x33333333
    # h_rdata holds the value until the next h_re: other writes and datapath activity do not move it
    await b.wr(0x008, 0xAAAA5555)
    assert await b.rd(0x008) == 0xAAAA5555
    await b.wr(0x008, 0x0BADF00D)
    await b.push_many([100, 200, 300])
    await b.wr(A_CTRL, 2)
    for _ in range(20):
        await RisingEdge(d.clk)
        await Timer(1, "ns")
        assert int(d.h_rdata.value) == 0xAAAA5555, "h_rdata must hold until the next h_re"
    await b.wait_idle()
    b.mrun()
    for x in b.pending:
        b.expect.append(b.ref.feed(x))
    b.pending = []
    b.nin = 0
    # one pop per h_re: three consecutive h_re clocks pop three outputs
    await b.push_many([1000 * i - 5000 for i in range(8)])
    await b.run()
    n_before = len(b.expect)
    d.h_addr.value = A_POP
    d.h_re.value = 1
    for _ in range(3):
        await RisingEdge(d.clk)
    d.h_re.value = 0
    last = 0
    for _ in range(3):
        last = b.m.read_reg(A_POP)
        b.expect.popleft()
    await ClockCycles(d.clk, 4)
    await Timer(1, "ns")
    assert int(d.h_rdata.value) == last, f"after 3 pops h_rdata {int(d.h_rdata.value):#x} vs {last:#x}"
    assert len(b.expect) == n_before - 3
    await b.check_status()
    await b.pop_all()
    # read at most 2 clocks after h_re: ID, checked after exactly 2 edges (rd() samples there)
    assert await b.rd(0x000) == ID_VALUE


# req: REQ-29, REQ-30, REQ-26
@cocotb.test()
async def test_unmapped(dut):
    b = Bench(dut)
    await b.start()
    await b.wr(0x008, 0x13572468)
    await b.push_many([4000, -4000, 123, 32767, -32768])
    await b.run()
    await b.push_many([9, 8, 7])
    unm = [0x00C, 0x028, 0x02C, 0x030, 0x03C, 0x040, 0x080, 0x0FC, 0x100, 0x110, 0x114, 0x118,
           0x11C, 0x120, 0x124, 0x200, 0x408, 0x410, 0x414, 0x418, 0x41C, 0x800, 0x808, 0xC10,
           0xC18, 0xFFC]
    for a in unm:
        assert await b.rd(a) == 0, f"unmapped read {a:#x}"
    await b.check_status()  # no read popped anything
    for a in unm:
        await b.wr(a, 0xFFFFFFFF)  # includes CLEAR|RUN-looking data at aliases of CTRL
        await b.wr(a, 3)
    await b.idle(10)
    assert await b.rd(0x008) == 0x13572468
    await b.check_status()
    await b.check_counts()
    await b.pop_all()
    await b.run()
    await b.pop_all()
    await b.check_counts()


# req: REQ-12, REQ-41, REQ-01, REQ-02, REQ-38, REQ-52, REQ-57, REQ-58, REQ-09, REQ-16, REQ-03
@cocotb.test()
async def test_filter_impulse_step(dut):
    b = Bench(dut)
    await b.start()
    # impulse (REQ-12): first output = first input of the run; one output per input, in order
    await b.push_many(impulse_stream(32767, 48))
    await b.run()
    outs = list(b.expect)
    assert len(outs) == 48
    for k in range(32):  # coefficient identity, tap 0 first (REQ-38): y = h*32767 >> 15 (+round)
        assert s16(outs[k]) in (CO[k], CO[k] - 1), f"tap {k}"
    await b.pop_all()
    await b.check_counts()
    await b.clear()
    await b.push_many(impulse_stream(-32768, 48))
    await b.run()
    await b.pop_all()
    await b.clear()
    # step (REQ-41), positive and negative, plus a run with the opposite sign continuing the history
    await b.push_many([32767] * 80)
    await b.run()
    await b.pop_all()
    await b.push_many([-32768] * 80)
    await b.run()
    await b.pop_all()
    await b.check_counts()
    await b.clear()
    await b.push_many([12000] * 70)
    await b.run()
    await b.pop_all()
    await b.check_counts()


# req: REQ-17, REQ-03, REQ-01
@cocotb.test()
async def test_in_push_bits(dut):
    b = Bench(dut)
    await b.start()
    rnd = random.Random(get_seed() + 5)
    xs = [0x8000 - 0x10000, -1, 32767, 1, 0, -32768, 255, -256]
    for x in xs:
        await b.push(x, upper=rnd.getrandbits(16))  # bits 31:16 must be ignored
    await b.push_many([0] * 40)
    await b.run()
    await b.pop_all()
    await b.check_counts()


# req: REQ-10, REQ-14, REQ-02, REQ-09, REQ-01, REQ-22
@cocotb.test()
async def test_history_and_clear(dut):
    b = Bench(dut)
    await b.start()
    rnd = random.Random(get_seed() + 21)
    for _ in range(4):  # history persists across RUNs
        await b.push_many([gen_sample(rnd) for _ in range(rnd.randint(3, 60))])
        await b.run()
        await b.check_status()
    await b.pop_all()
    await b.check_counts()
    # CLEAR with data in both FIFOs
    await b.push_many([gen_sample(rnd) for _ in range(30)])
    await b.run()
    await b.push_many([gen_sample(rnd) for _ in range(10)])
    await b.clear()
    await b.check_all_zero()
    # first outputs after CLEAR only depend on the new samples (earlier samples are 0)
    await b.push_many([32767, -32768, 1000])
    await b.run()
    await b.pop_all()
    await b.check_counts()
    # CLEAR with empty FIFOs and RUN+CLEAR together (CLEAR wins / both end empty)
    await b.push_many([5, 6, 7])
    await b.wr(A_CTRL, 3)
    b.m.write_reg(A_CTRL, 3)
    await b.idle(10)
    b.ref = Ref()
    b.expect.clear()
    b.pending = []
    b.nin = 0
    await b.check_all_zero()


# req: REQ-11, REQ-01, REQ-10, REQ-13, REQ-22, REQ-09, REQ-57, REQ-58, REQ-06
@cocotb.test()
async def test_chunks_10000(dut):
    b = Bench(dut)
    await b.start()
    rnd = random.Random(get_seed() + 100)
    for chunk in range(10):
        xs = []
        for _ in range(1000):
            xs.append(rnd.randint(-32768, 32767) if rnd.random() < 0.85 else gen_sample(rnd))
        await b.push_many(xs)
        await b.run()
        await b.pop_all(extra_empty=0)
        await b.check_counts()
    assert b.ref.n == 10000
    await b.check_status()


# req: REQ-08, REQ-40, REQ-18, REQ-43, REQ-44, REQ-09, REQ-57, REQ-58
@cocotb.test()
async def test_fifo_capacity(dut):
    b = Bench(dut)
    await b.start()
    rnd = random.Random(get_seed() + 33)
    for _ in range(FIFO):
        await b.push(rnd.randint(-30000, 30000))
    assert b.nin == FIFO
    await b.check_status()  # input count 1024
    for _ in range(5):  # full: pushes ignored
        await b.push(0x7777)
    assert b.nin == FIFO
    await b.check_status()
    await b.run()
    await b.check_status()  # output count 1024, input count 0
    await b.check_counts()
    # pops reduce the output count one at a time
    for i in range(10):
        await b.pop()
        if i % 3 == 0:
            await b.check_status()
    # pushes ignored when full do not appear later
    await b.pop_all()
    await b.check_status()
    await b.check_counts()
    # refill and run a second time to full again (history persisted)
    for _ in range(FIFO):
        await b.push(rnd.randint(-32768, 32767))
    await b.push(1234)
    await b.run()
    await b.pop_all()
    await b.check_counts()


# req: REQ-19, REQ-20, REQ-42, REQ-57, REQ-58
@cocotb.test()
async def test_out_pop(dut):
    b = Bench(dut)
    await b.start()
    for _ in range(4):  # empty: returns 0, bit 31 clear, removes nothing
        v = await b.rd(A_POP)
        assert v == 0
    await b.check_status()
    await b.push_many([-1, 32767, -32768, 300, -300])
    await b.run()
    assert (await b.rd(A_STATUS)) >> 20 == 5
    for i in range(5):
        v = await b.pop()
        assert v & 0x80000000
        assert (v & 0x7FFF0000) == 0
    for _ in range(3):  # empty again: no underflow, no stale data
        assert await b.rd(A_POP) == 0
    await b.check_status()
    await b.push_many([4321])
    await b.run()
    await b.pop_all()
    await b.check_counts()


# req: REQ-21, REQ-43, REQ-44, REQ-16, REQ-06, REQ-49, REQ-09
@cocotb.test()
async def test_status_busy(dut):
    b = Bench(dut)
    await b.start()
    rnd = random.Random(get_seed() + 44)
    assert await b.rd(A_STATUS) == 0
    xs = [rnd.randint(-32768, 32767) for _ in range(1000)]
    await b.push_many(xs)
    st = await b.rd(A_STATUS)
    assert st == 1000 << 4, f"{st:#x}"
    await b.wr(A_CTRL, 2)
    st = await b.rd(A_STATUS)  # BUSY from the RUN write
    assert st & 1, "BUSY must be 1 right after the RUN write with 1000 samples queued"
    assert (st >> 20) < 1000
    n = 3
    while True:
        st = await b.rd(A_STATUS)
        n += 3
        if not (st & 1):
            break
        assert n < 4000
    # one sample per clk_dp cycle = 10 samples per bus clock: 1000 samples need ~100 clk
    assert n <= 160, f"1000 samples took {n} bus clocks; one sample per clk_dp cycle needs ~100"
    await b.idle(6)
    for x in xs:
        b.expect.append(b.ref.feed(x))
    b.pending = []
    b.nin = 0
    b.mrun()
    await b.check_status()  # BUSY 0, out 1000, in 0
    await b.pop_all()
    # RUN with an empty input FIFO ends and adds nothing
    await b.wr(A_CTRL, 2)
    await b.idle(30)
    assert await b.rd(A_STATUS) == 0
    await b.check_counts()


# req: REQ-13, REQ-22, REQ-14
@cocotb.test()
async def test_sat_count(dut):
    b = Bench(dut)
    await b.start()
    sgn = [1 if c >= 0 else -1 for c in CO]
    pos = [32767 * sgn[31 - j] for j in range(32)]
    neg = [(-32768 if sgn[31 - j] > 0 else 32767) for j in range(32)]
    stream = pos + [0] * 40 + neg + [0] * 40 + pos + neg
    await b.push_many(stream)
    await b.run()
    assert b.ref.sat >= 3, "stimulus must saturate"
    await b.check_counts()
    await b.pop_all()
    rnd = random.Random(get_seed() + 55)
    await b.push_many([rnd.choice([32767, -32768]) for _ in range(300)])
    await b.run()
    await b.check_counts()
    await b.pop_all()
    await b.clear()
    await b.check_counts()
    assert await b.rd(A_SAT) == 0 and await b.rd(A_DONE) == 0
    # not saturating: count stays 0
    await b.push_many([100, -100, 50] * 5)
    await b.run()
    await b.check_counts()
    await b.pop_all()


# req: REQ-15, REQ-14, REQ-16
@cocotb.test()
async def test_ctrl_bits(dut):
    b = Bench(dut)
    await b.start()
    rnd = random.Random(get_seed() + 66)
    # self-clearing: CTRL reads 0 the clock after every write
    await b.push_many([gen_sample(rnd) for _ in range(40)])
    await b.wr(A_CTRL, 2)
    assert await b.rd(A_CTRL) == 0
    await b.wait_idle()
    b.mrun()
    for x in b.pending:
        b.expect.append(b.ref.feed(x))
    b.pending = []
    b.nin = 0
    await b.wr(A_CTRL, 1)
    assert await b.rd(A_CTRL) == 0
    b.m.write_reg(A_CTRL, 1)
    b.ref = Ref()
    b.expect.clear()
    await b.check_all_zero()
    # reserved bits alone do nothing
    await b.push_many([1, 2, 3])
    await b.wr(A_CTRL, 0xFFFFFFFC)
    assert await b.rd(A_CTRL) == 0
    await b.idle(30)
    await b.check_status()  # still 3 queued, nothing ran
    await b.wr(A_CTRL, 0)
    await b.idle(10)
    await b.check_status()
    await b.run()
    await b.pop_all()
    await b.check_counts()


# req: REQ-49, REQ-50, REQ-51, REQ-57, REQ-58, REQ-52
@cocotb.test()
async def test_push_while_busy(dut):
    b = Bench(dut)
    await b.start()
    rnd = random.Random(get_seed() + 77)
    ref = Ref()
    total_in = 0
    # (a) 1000-sample run, extra push 0..50 clocks after RUN: processed in the same run
    for delay in (0, 1, 5, 20, 50):
        xs = [rnd.randint(-32768, 32767) for _ in range(1000)]
        for x in xs:
            await b.wr(A_PUSH, x & 0xFFFF)
        await b.wr(A_CTRL, 2)
        await b.idle(delay)
        extra = rnd.randint(-32768, 32767)
        await b.wr(A_PUSH, extra & 0xFFFF)  # accepted: FIFO has room
        await b.wait_idle(pre=0)
        st = await b.rd(A_STATUS)
        assert (st >> 4) & 0xFFF == 0 and (st >> 20) == 1001, f"delay {delay}: status {st:#x}"
        exp = [ref.feed(x) for x in xs + [extra]]
        for e in exp:
            assert await b.rd(A_POP) == 0x80000000 | e
        assert await b.rd(A_POP) == 0
    # (b) short run, sweep the push delay across the end of the run: same run or next run
    late = False
    for delay in range(0, 14):
        xs = [rnd.randint(-32768, 32767) for _ in range(20)]
        for x in xs:
            await b.wr(A_PUSH, x & 0xFFFF)
        await b.wr(A_CTRL, 2)
        await b.idle(delay)
        extra = rnd.randint(-32768, 32767)
        await b.wr(A_PUSH, extra & 0xFFFF)
        await b.wait_idle(pre=0)
        st = await b.rd(A_STATUS)
        nin, nout = (st >> 4) & 0xFFF, st >> 20
        assert (nout, nin) in ((21, 0), (20, 1)), f"delay {delay}: out {nout} in {nin}"
        if nin == 1:
            late = True
        else:
            assert not late, "a later push cannot be in the same run when an earlier one was not"
        exp = [ref.feed(x) for x in xs]
        for e in exp:
            assert await b.rd(A_POP) == 0x80000000 | e
        if nin == 1:
            assert await b.rd(A_POP) == 0
            await b.wr(A_CTRL, 2)  # next run processes it
            await b.wait_idle()
            st = await b.rd(A_STATUS)
            assert (st >> 4) & 0xFFF == 0 and (st >> 20) == 1
        assert await b.rd(A_POP) == 0x80000000 | ref.feed(extra)
        assert await b.rd(A_POP) == 0
    # (c) push after BUSY dropped: waits for the next RUN
    await b.wr(A_PUSH, 77)
    await b.idle(30)
    st = await b.rd(A_STATUS)
    assert (st >> 4) & 0xFFF == 1 and (st >> 20) == 0 and not (st & 1)
    await b.wr(A_CTRL, 2)
    await b.wait_idle()
    assert await b.rd(A_POP) == 0x80000000 | ref.feed(77)
    assert await b.rd(A_SAT) == ref.sat
    assert await b.rd(A_DONE) == ref.n


# req: REQ-01, REQ-09, REQ-10, REQ-13, REQ-14, REQ-19, REQ-20, REQ-21, REQ-22, REQ-29, REQ-30, REQ-33, REQ-43, REQ-44, REQ-57, REQ-58, REQ-17, REQ-18, REQ-42
@cocotb.test()
async def test_random_traffic(dut):
    b = Bench(dut)
    await b.start()
    rnd = random.Random(get_seed() * 7919 + 3)
    unm = [0x00C, 0x028, 0x03C, 0x100, 0x118, 0x410, 0xFFC]
    for it in range(260):
        op = rnd.choice(["push", "push", "push", "run", "run", "pop", "pop", "scr", "stat",
                         "unm", "id", "clear" if rnd.random() < 0.3 else "stat"])
        if op == "push":
            n = rnd.choice([1, 2, 5, 20, 64, 200, 600])
            mode = rnd.choice(["rand", "full", "dc", "zero", "mix"])
            dc = rnd.randint(-32768, 32767)
            for _ in range(n):
                if mode == "rand":
                    x = rnd.randint(-32768, 32767)
                elif mode == "full":
                    x = rnd.choice([32767, -32768])
                elif mode == "dc":
                    x = dc
                elif mode == "zero":
                    x = 0
                else:
                    x = gen_sample(rnd)
                await b.push(x, upper=rnd.getrandbits(16) if rnd.random() < 0.3 else 0)
        elif op == "run":
            if b.nin + len(b.expect) > FIFO:
                await b.pop_all(extra_empty=0)
            await b.run()
            await b.check_status()
            await b.check_counts()
        elif op == "pop":
            k = rnd.randint(1, len(b.expect) + 2)
            for _ in range(k):
                await b.pop()
        elif op == "scr":
            v = rnd.getrandbits(32)
            await b.wr(0x008, v)
            b.m.write_reg(8, v)
            assert await b.rd(0x008) == v
        elif op == "stat":
            await b.check_status()
        elif op == "unm":
            a = rnd.choice(unm)
            await b.wr(a, rnd.getrandbits(32))
            assert await b.rd(a) == 0
        elif op == "id":
            assert await b.rd(0x000) == ID_VALUE
        elif op == "clear":
            await b.clear()
            await b.check_all_zero()
    if b.nin + len(b.expect) > FIFO:
        await b.pop_all(extra_empty=0)
    await b.run()
    await b.pop_all()
    await b.check_status()
    await b.check_counts()
