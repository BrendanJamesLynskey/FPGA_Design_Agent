"""cocotb bench for fir32_core (register port + filter), checked against model.py
and an independent in-bench FIR reference built from data/coeffs.hex.

Reading chosen where the spec leaves two readings (no gap-report note in the request):
 * a push while BUSY lands either in the same run (before the input FIFO drained) or
   in the next run; the sweep test accepts exactly these two outcomes and checks that
   no sample is lost and the order is kept.
 * after a partial run (output FIFO full) BUSY reads 0 (spec default).
"""
import random
import sys
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, Timer

DESIGN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN))
import model  # noqa: E402
from model import Model  # noqa: E402

CTRL, IN_PUSH, OUT_POP, STATUS, SAT, DONE = 0x10, 0x14, 0x18, 0x1C, 0x20, 0x24
DEPTH = 1024


def load_coeffs():
    out = []
    for line in (DESIGN / "data" / "coeffs.hex").read_text().split():
        v = int(line, 16) & 0xFFFF
        out.append(v - 0x10000 if v & 0x8000 else v)
    return out


def s16(v):
    v &= 0xFFFF
    return v - 0x10000 if v & 0x8000 else v


class Ref:
    """Independent FIR reference straight from the spec formula."""

    def __init__(self):
        self.h = load_coeffs()
        assert len(self.h) == 32
        self.hist = [0] * 32
        self.sat = 0

    def feed(self, xs):
        outs = []
        for x in xs:
            self.hist = [s16(x)] + self.hist[:-1]
            s = sum(a * b for a, b in zip(self.h, self.hist))
            y = (s + 0x4000) >> 15
            if y > 0x7FFF:
                y = 0x7FFF
                self.sat += 1
            elif y < -0x8000:
                y = -0x8000
                self.sat += 1
            outs.append(y & 0xFFFF)
        return outs


def seed_rng():
    seed = getattr(cocotb, "RANDOM_SEED", 1)
    return random.Random(seed)


def sat_pattern(positive):
    h = load_coeffs()
    out = []
    for i in range(32):
        pos = h[31 - i] >= 0
        if positive:
            out.append(0x7FFF if pos else 0x8000)
        else:
            out.append(0x8000 if pos else 0x7FFF)
    return out


def start_clock(sig, period_ps, delay_ps=0):
    async def go():
        if delay_ps:
            await Timer(delay_ps, "ps")
        try:
            c = Clock(sig, period_ps, unit="ps")
        except TypeError:
            c = Clock(sig, period_ps, units="ps")
        await c.start()
    cocotb.start_soon(go())


class Env:
    def __init__(self, dut):
        self.dut = dut
        self.m = Model()
        self.has_dp = hasattr(dut, "clk_dp")
        self.ratio = 10 if self.has_dp else 1

    async def start(self):
        d = self.dut
        d.rst.value = 1
        d.h_we.value = 0
        d.h_re.value = 0
        d.h_addr.value = 0
        d.h_wdata.value = 0
        start_clock(d.clk, 10000)
        if self.has_dp:
            start_clock(d.clk_dp, 1000, 300)
        await RisingEdge(d.clk)
        await self.tick(8)
        d.rst.value = 0
        await self.tick(12)
        self.m.reset()

    async def reset(self, n=4):
        self.dut.rst.value = 1
        await self.tick(n)
        self.dut.rst.value = 0
        await self.tick(12)
        self.m.reset()

    async def tick(self, n=1):
        for _ in range(n):
            await RisingEdge(self.dut.clk)
        await Timer(2, "ns")

    async def wr(self, off, val, model=True):
        d = self.dut
        d.h_addr.value = off
        d.h_wdata.value = val & 0xFFFFFFFF
        d.h_we.value = 1
        await self.tick()
        d.h_we.value = 0
        if model:
            self.m.write_reg(off, val)

    async def rd(self, off):
        d = self.dut
        d.h_addr.value = off
        d.h_re.value = 1
        await self.tick()
        d.h_re.value = 0
        await self.tick()
        return int(d.h_rdata.value)

    async def rd_chk(self, off, what=""):
        v = await self.rd(off)
        exp = self.m.read_reg(off)
        assert v == exp, f"read {off:#x} {what}: rtl {v:#x} model {exp:#x}"
        return v

    async def push(self, v):
        await self.wr(IN_PUSH, v)

    async def wait_idle(self, limit=80000):
        n = 0
        while True:
            s = await self.rd(STATUS)
            n += 2
            if not (s & 1):
                return n
            assert n < limit, "BUSY stuck at 1"

    async def run(self):
        await self.wr(CTRL, 2)
        await self.tick(3)
        await self.wait_idle()
        await self.tick(10)
        while self.m.busy:
            self.m.step()

    async def settle_model(self):
        await self.wait_idle()
        await self.tick(10)
        while self.m.busy:
            self.m.step()

    async def clear(self):
        await self.wr(CTRL, 1)
        await self.tick(6)

    async def full_check(self, what=""):
        await self.rd_chk(STATUS, what)
        await self.rd_chk(SAT, what)
        await self.rd_chk(DONE, what)

    async def pop_n(self, n, ref_outs=None):
        got = []
        for i in range(n):
            v = await self.rd_chk(OUT_POP, f"pop {i}")
            assert v & 0x80000000, f"pop {i} not valid"
            got.append(v & 0xFFFF)
        if ref_outs is not None:
            assert got == ref_outs, "outputs differ from independent reference"
        return got

    async def pop_all(self):
        got = []
        while True:
            v = await self.rd_chk(OUT_POP, "pop_all")
            if not v & 0x80000000:
                assert v == 0
                return got
            got.append(v & 0xFFFF)

    async def pop_raw_all(self):
        """Pop without the model (for tests that bypass model bookkeeping)."""
        got = []
        while True:
            v = await self.rd(OUT_POP)
            if not v & 0x80000000:
                assert v == 0
                return got
            got.append(v & 0xFFFF)


async def setup(dut):
    env = Env(dut)
    await env.start()
    return env


def rand_sample(rng):
    c = rng.random()
    if c < 0.1:
        return 0
    if c < 0.2:
        return rng.choice([0x7FFF, 0x8000, 0xFFFF, 1])
    if c < 0.5:
        return rng.randrange(0x10000)
    return s16(rng.randrange(-3000, 3000)) & 0xFFFF


# req: REQ-24, REQ-37, REQ-20, REQ-30, REQ-51, REQ-25, REQ-29, REQ-27
@cocotb.test()
async def test_reset_values_and_ids(dut):
    env = await setup(dut)
    assert await env.rd(0x000) == 0x20940001
    b1 = await env.rd(0x004)
    await env.tick(3)
    assert await env.rd(0x004) == b1  # BUILD is constant (value checked on hardware)
    assert await env.rd(0x008) == 0
    for off in (CTRL, IN_PUSH, OUT_POP, STATUS, SAT, DONE):
        assert await env.rd(off) == 0, f"reset value of {off:#x}"
    if hasattr(dut, "sfp_tx_disable"):
        assert int(dut.sfp_tx_disable.value) == 1
    # RO registers ignore writes
    await env.wr(0x000, 0xFFFFFFFF, model=False)
    await env.wr(0x004, 0xFFFFFFFF, model=False)
    assert await env.rd(0x000) == 0x20940001
    assert await env.rd(0x004) == b1


# req: REQ-26, REQ-37, REQ-21, REQ-20, REQ-19, REQ-34
@cocotb.test()
async def test_scratch_rw(dut):
    env = await setup(dut)
    rng = seed_rng()
    pats = [0, 0xFFFFFFFF, 0xA5A5A5A5, 0x5A5A5A5A, 0x80000000, 1]
    pats += [1 << i for i in range(32)] + [rng.getrandbits(32) for _ in range(20)]
    for p in pats:
        await env.wr(0x008, p)
        # read in the very next clock: the write has taken effect
        assert await env.rd(0x008) == p, f"scratch {p:#x}"
    await env.tick(20)
    assert await env.rd(0x008) == pats[-1]
    await env.full_check("after scratch")


# req: REQ-23, REQ-36, REQ-20
@cocotb.test()
async def test_unmapped_and_ro(dut):
    env = await setup(dut)
    await env.wr(0x008, 0x12345678)
    await env.push(0x1111)
    await env.run()
    await env.push(0x2222)
    unmapped = [0x00C, 0x028, 0x02C, 0x030, 0x03C, 0x040, 0x080, 0x0FC, 0x100,
                0x200, 0x400, 0x800, 0xC00, 0xFFC]
    for a in unmapped:
        await env.wr(a, 0xFFFFFFFF, model=False)
    for a in unmapped:
        assert await env.rd(a) == 0, f"unmapped {a:#x} read"
    # writes to read-only registers must not alter state or pop
    for a in (OUT_POP, STATUS, SAT, DONE):
        await env.wr(a, 0xFFFFFFFF, model=False)
    assert await env.rd(0x008) == 0x12345678
    await env.full_check("after unmapped")
    await env.rd_chk(CTRL)
    await env.rd_chk(IN_PUSH)
    await env.pop_n(1)
    await env.rd_chk(OUT_POP, "empty")
    await env.full_check("end")


# req: REQ-22, REQ-35
@cocotb.test()
async def test_rdata_hold_latency(dut):
    env = await setup(dut)
    d = dut
    for k in range(5):
        await env.push(0x100 + k)
    # read STATUS; h_rdata valid within 2 clocks and held until next h_re
    d.h_addr.value = STATUS
    d.h_re.value = 1
    await env.tick()
    d.h_re.value = 0
    await env.tick()
    exp = env.m.read_reg(STATUS)
    assert int(d.h_rdata.value) == exp, "rdata not valid 2 clocks after h_re"
    for i in range(24):
        await env.tick()
        if i == 5:  # state changes while the value is held
            await env.wr(IN_PUSH, 0x777)
            await env.wr(0x008, 0xABCD)
        assert int(d.h_rdata.value) == exp, f"rdata changed while holding at {i}"
    # a different register read replaces it
    assert await env.rd(0x000) == 0x20940001
    for _ in range(10):
        await env.tick()
        assert int(d.h_rdata.value) == 0x20940001
    # back-to-back reads: each result valid 2 clocks after its h_re
    d.h_addr.value = 0x008
    d.h_re.value = 1
    await env.tick()
    d.h_addr.value = 0x000
    await env.tick()
    d.h_re.value = 0
    assert int(d.h_rdata.value) in (0xABCD, 0x20940001)
    await env.tick()
    assert int(d.h_rdata.value) == 0x20940001


# req: REQ-01, REQ-02, REQ-03, REQ-09, REQ-17
@cocotb.test()
async def test_impulse_step_response(dut):
    env = await setup(dut)
    ref = Ref()
    assert [s16(c) for c in env.m.h] == ref.h, "model coefficients differ from coeffs.hex"
    for amp in (0x7FFF, 0x8000, 0x4000, 1):
        seq = [amp] + [0] * 63
        for x in seq:
            await env.push(x)
        await env.run()
        await env.full_check("impulse")
        await env.pop_n(64, ref.feed(seq))
        await env.clear()
        ref = Ref()
    # step response, history from reset (samples before the first are 0)
    seq = [0x2000] * 80
    for x in seq:
        await env.push(x)
    await env.run()
    await env.pop_n(80, ref.feed(seq))
    await env.full_check("step")
    # negative step on top of existing history (no clear)
    seq = [0xE000] * 80
    for x in seq:
        await env.push(x)
    await env.run()
    await env.pop_n(80, ref.feed(seq))
    await env.full_check("step2")


# req: REQ-01, REQ-13, REQ-14
@cocotb.test()
async def test_saturation_counts(dut):
    env = await setup(dut)
    ref = Ref()
    seq = sat_pattern(True) + [0] * 40 + sat_pattern(False) + [0] * 40 + sat_pattern(True) * 2
    for x in seq:
        await env.push(x)
    await env.run()
    assert env.m.sat >= 3, "stimulus does not saturate in the model"
    outs = ref.feed(seq)
    assert 0x7FFF in outs and 0x8000 in outs
    await env.full_check("sat")
    assert await env.rd(SAT) == ref.sat
    assert await env.rd(DONE) == len(seq)
    await env.pop_n(len(seq), outs)
    seq2 = sat_pattern(False)
    for x in seq2:
        await env.push(x)
    await env.run()
    outs2 = ref.feed(seq2)
    await env.full_check("sat2")
    assert await env.rd(SAT) == ref.sat
    await env.pop_n(len(seq2), outs2)


# req: REQ-01, REQ-10, REQ-17, REQ-09, REQ-13, REQ-14, REQ-15, REQ-57
@cocotb.test()
async def test_random_stream_chunks(dut):
    env = await setup(dut)
    rng = seed_rng()
    ref = Ref()
    total = 0
    for chunk in range(10):
        seq = []
        while len(seq) < 1000:
            if rng.random() < 0.01 and len(seq) <= 940:
                seq += sat_pattern(rng.random() < 0.5)
            else:
                seq.append(rand_sample(rng))
        seq = seq[:1000]
        for x in seq:
            # high half-word is ignored by IN_PUSH
            await env.push((rng.getrandbits(16) << 16) | x)
        await env.run()
        outs = ref.feed(seq)
        total += len(seq)
        await env.rd_chk(STATUS, f"chunk {chunk}")
        await env.pop_n(len(seq), outs)
    await env.full_check("stream end")
    assert await env.rd(DONE) == total == 10000
    assert await env.rd(SAT) == ref.sat


# req: REQ-07, REQ-08, REQ-31, REQ-41, REQ-42, REQ-43, REQ-44, REQ-14, REQ-32, REQ-33
@cocotb.test()
async def test_fifo_full_partial_runs(dut):
    env = await setup(dut)
    ref = Ref()
    stream = [(i * 37 + 11) & 0xFFFF for i in range(DEPTH)]
    for x in stream:
        await env.push(x)
    # input FIFO full: extra pushes ignored
    for k in range(6):
        await env.push(0xDEAD + k)
    st = await env.rd_chk(STATUS)
    assert (st >> 4) & 0xFFF == DEPTH
    await env.run()
    outs = ref.feed(stream)
    await env.full_check("full run")
    st = await env.rd(STATUS)
    assert (st >> 20) == DEPTH and (st >> 4) & 0xFFF == 0 and st & 1 == 0
    assert await env.rd(DONE) == DEPTH
    # output FIFO full: RUN does nothing, BUSY stays 0
    extra = [(i * 91 + 5) & 0xFFFF for i in range(10)]
    for x in extra:
        await env.push(x)
    await env.wr(CTRL, 2)
    await env.tick(60)
    await env.full_check("run with full output")
    assert (await env.rd(STATUS)) & 1 == 0
    # pop 4, run: only 4 processed, 6 stay in input FIFO
    await env.pop_n(4, outs[:4])
    await env.run()
    outs += ref.feed(extra[:4])
    await env.full_check("partial run")
    st = await env.rd(STATUS)
    assert st & 1 == 0 and (st >> 4) & 0xFFF == 6 and (st >> 20) == DEPTH
    assert await env.rd(DONE) == DEPTH + 4
    rest = await env.pop_all()
    assert rest == outs[4:], "output FIFO content/order"
    assert len(rest) == DEPTH
    # remaining 6 samples processed by the next run, in order
    await env.run()
    outs6 = ref.feed(extra[4:])
    await env.full_check("tail run")
    assert await env.pop_all() == outs6
    # out FIFO has room for only part of a full input FIFO
    await env.clear()
    ref = Ref()
    rng = random.Random(5)
    s1 = [rand_sample(rng) for _ in range(1000)]
    for x in s1:
        await env.push(x)
    await env.run()
    o1 = ref.feed(s1)
    s2 = [(i * 7) & 0xFFFF for i in range(DEPTH)]
    for x in s2:
        await env.push(x)
    await env.run()  # room = 24
    o2 = ref.feed(s2[:24])
    await env.full_check("room 24")
    st = await env.rd(STATUS)
    assert (st >> 20) == DEPTH and (st >> 4) & 0xFFF == DEPTH - 24
    assert await env.pop_all() == o1 + o2


# req: REQ-39, REQ-40, REQ-59
@cocotb.test()
async def test_run_empty_and_busy_ignored(dut):
    env = await setup(dut)
    ref = Ref()
    a = [0x1000, 0x2000, 0x7000]
    for x in a:
        await env.push(x)
    await env.run()
    oa = ref.feed(a)
    # RUN with empty input FIFO, output FIFO non-empty
    for _ in range(3):
        await env.wr(CTRL, 2)
        await env.tick(40)
        await env.full_check("empty run")
        assert (await env.rd(STATUS)) & 1 == 0
    b = [0x7000, 0x7000, 0x8000, 5]
    for x in b:
        await env.push(x)
    await env.run()
    ob = ref.feed(b)  # history untouched by the empty runs
    await env.full_check("after empty runs")
    assert await env.pop_all() == oa + ob
    # RUN while BUSY is ignored
    rng = random.Random(9)
    seq = [rand_sample(rng) for _ in range(800)]
    for x in seq:
        await env.push(x)
    await env.wr(CTRL, 2)
    await env.tick(3)
    for _ in range(4):
        await env.wr(CTRL, 2, model=False)
        await env.tick(1)
    await env.wr(CTRL, 2, model=False)
    await env.settle_model()
    oc = ref.feed(seq)
    await env.full_check("busy run")
    assert await env.rd(DONE) == len(a) + len(b) + 800
    # no phantom run remembered: new samples just sit in the input FIFO
    for x in (1, 2, 3):
        await env.push(x)
    await env.tick(200)
    await env.full_check("no phantom run")
    st = await env.rd(STATUS)
    assert st & 1 == 0 and (st >> 4) & 0xFFF == 3
    assert await env.pop_all() == oc
    await env.run()
    ref.feed([1, 2, 3])
    await env.full_check("last")


# req: REQ-12
@cocotb.test()
async def test_ctrl_selfclear(dut):
    env = await setup(dut)
    for v in (2, 1, 3):
        await env.wr(CTRL, v, model=False)
        assert await env.rd(CTRL) == 0, f"CTRL after write {v}"
    await env.wr(CTRL, 2, model=False)
    await env.tick(10)
    assert await env.rd(CTRL) == 0
    for x in (5, 6, 7):
        await env.push(x)
    await env.wr(CTRL, 2)
    assert await env.rd(CTRL) == 0
    await env.settle_model()
    assert await env.rd(CTRL) == 0
    await env.wr(CTRL, 1)
    assert await env.rd(CTRL) == 0
    await env.tick(10)
    await env.full_check("ctrl end")


# req: REQ-11, REQ-54, REQ-55, REQ-56
@cocotb.test()
async def test_clear_idle(dut):
    env = await setup(dut)
    seq = sat_pattern(True) + sat_pattern(False)
    for x in seq:
        await env.push(x)
    await env.run()
    assert env.m.sat > 0 and env.m.done > 0
    for x in (9, 8, 7, 6, 5):
        await env.push(x)
    st = await env.rd(STATUS)
    assert (st >> 20) == len(seq) and (st >> 4) & 0xFFF == 5
    await env.clear()
    st = await env.rd_chk(STATUS)
    assert st == 0
    assert await env.rd(SAT) == 0
    assert await env.rd(DONE) == 0
    assert await env.rd(OUT_POP) == 0
    # filter history zeroed: response equals a fresh filter
    ref = Ref()
    seq = [0x7FFF] + [0] * 50
    for x in seq:
        await env.push(x)
    await env.run()
    await env.pop_n(len(seq), ref.feed(seq))
    await env.full_check("post-clear")
    await env.clear()
    await env.full_check("clear empty")


# req: REQ-49, REQ-60, REQ-11, REQ-54, REQ-55, REQ-56
@cocotb.test()
async def test_clear_while_busy(dut):
    env = await setup(dut)
    rng = seed_rng()
    for off in (1, 2, 3, 5, 8, 13, 40):
        seq = sat_pattern(True) * 2
        seq += [rand_sample(rng) for _ in range(600)]
        for x in seq:
            await env.push(x)
        await env.wr(CTRL, 2)
        await env.tick(off)
        await env.wr(CTRL, 1, model=False)
        env.m.reset()
        await env.tick(6)
        # stopped at once and everything cleared
        st = await env.rd(STATUS)
        assert st == 0, f"STATUS after clear at +{off}: {st:#x}"
        assert await env.rd(SAT) == 0
        assert await env.rd(DONE) == 0
        await env.tick(300)
        assert await env.rd(STATUS) == 0, "run continued after CLEAR"
        assert await env.rd(DONE) == 0
        assert await env.rd(OUT_POP) == 0
        # history is zero again
        ref = Ref()
        s = [0x7FFF, 0x1234] + [0] * 5
        for x in s:
            await env.push(x)
        await env.run()
        await env.pop_n(len(s), ref.feed(s))
        await env.full_check(f"after clear at +{off}")
        await env.clear()
    # CLEAR and RUN together while BUSY
    for x in sat_pattern(True) * 10:
        await env.push(x)
    await env.wr(CTRL, 2)
    await env.tick(3)
    await env.wr(CTRL, 3, model=False)
    env.m.reset()
    await env.tick(200)
    assert await env.rd(STATUS) == 0
    assert await env.rd(DONE) == 0


# req: REQ-50
@cocotb.test()
async def test_clear_wins_over_run(dut):
    env = await setup(dut)
    for x in range(10):
        await env.push(x + 100)
    await env.wr(CTRL, 3)  # model: CLEAR wins
    await env.tick(100)
    await env.full_check("clear+run")
    assert await env.rd(STATUS) == 0
    for x in range(10):
        await env.push(x + 100)
    await env.wr(CTRL, 1)
    await env.wr(CTRL, 2)  # run after clear: nothing to run
    await env.tick(100)
    await env.full_check("clear then run")
    assert await env.rd(STATUS) == 0
    await env.wr(CTRL, 3)
    await env.tick(50)
    assert await env.rd(STATUS) == 0
    ref = Ref()
    await env.push(0x4000)
    await env.run()
    await env.pop_n(1, ref.feed([0x4000]))


# req: REQ-45, REQ-46, REQ-47, REQ-48
@cocotb.test()
async def test_push_while_busy(dut):
    env = await setup(dut)
    ref = Ref()
    # (a) pushes shortly after RUN of a long run are processed in the same run
    base = [(i * 13 + 1) & 0xFFFF for i in range(1000)]
    for x in base:
        await env.wr(IN_PUSH, x, model=False)
    await env.wr(CTRL, 2, model=False)
    await env.tick(2)
    mk = [0x0123, 0x0456]
    for x in mk:
        await env.wr(IN_PUSH, x, model=False)
    await env.wait_idle()
    await env.tick(10)
    st = await env.rd(STATUS)
    assert st & 1 == 0 and (st >> 4) & 0xFFF == 0 and (st >> 20) == 1002, f"{st:#x}"
    assert await env.rd(DONE) == 1002
    assert await env.pop_raw_all() == ref.feed(base + mk)
    # (b) sweep of the push position relative to the end of a short run: a pushed
    # sample is either in the same run or waits for the next run, never lost
    for d in range(0, 16):
        await env.wr(CTRL, 1, model=False)
        await env.tick(6)
        ref = Ref()
        first = [0x1000 + d, 0x2000]
        for x in first:
            await env.wr(IN_PUSH, x, model=False)
        await env.wr(CTRL, 2, model=False)
        await env.tick(d)
        marker = 0x3000 + d
        await env.wr(IN_PUSH, marker, model=False)
        await env.tick(40)
        await env.wait_idle()
        await env.tick(10)
        st = await env.rd(STATUS)
        n_in, n_out = (st >> 4) & 0xFFF, st >> 20
        assert st & 1 == 0
        assert (n_in, n_out) in ((0, 3), (1, 2)), f"d={d} status {st:#x}"
        if n_in == 1:
            await env.wr(CTRL, 2, model=False)
            await env.tick(3)
            await env.wait_idle()
            await env.tick(10)
        exp = ref.feed(first + [marker])
        assert await env.pop_raw_all() == exp, f"d={d} outputs"
    # (c) full input FIFO while BUSY: a push the clock after RUN is rejected
    for d in range(0, 4):
        await env.wr(CTRL, 1, model=False)
        await env.tick(6)
        ref = Ref()
        stream = [(i * 3 + d) & 0xFFFF for i in range(DEPTH)]
        for x in stream:
            await env.wr(IN_PUSH, x, model=False)
        await env.wr(CTRL, 2, model=False)
        await env.tick(d)
        await env.wr(IN_PUSH, 0xBEEF, model=False)
        await env.tick(20)
        await env.wait_idle()
        await env.tick(10)
        st = await env.rd(STATUS)
        n_in, n_out = (st >> 4) & 0xFFF, st >> 20
        if d == 0 and env.has_dp:
            assert (n_in, n_out) == (0, DEPTH), f"push into full FIFO accepted: {st:#x}"
        assert n_in + n_out in (DEPTH, DEPTH + 1) and n_out <= DEPTH
        exp = ref.feed(stream[:n_out])
        assert await env.pop_raw_all() == exp
    await env.wr(CTRL, 1, model=False)


# req: REQ-05
@cocotb.test()
async def test_throughput(dut):
    env = await setup(dut)
    for n in (200, 1000):
        for i in range(n):
            await env.push(i * 5)
        await env.wr(CTRL, 2)
        clocks = 1
        while True:
            s = await env.rd(STATUS)
            clocks += 2
            if clocks > 2 and not s & 1:
                break
            assert clocks < 5000 + 2 * n, "run too slow"
        # one sample per clk_dp cycle (ratio clk_dp/clk_25) plus fixed pipeline latency
        limit = n // env.ratio + 80
        assert clocks <= limit, f"{n} samples took {clocks} clk_25 cycles (> {limit})"
        await env.tick(10)
        while env.m.busy:
            env.m.step()
        await env.full_check("throughput")
        await env.pop_all()
        await env.clear()


# req: REQ-16, REQ-32, REQ-33, REQ-15, REQ-57, REQ-30
@cocotb.test()
async def test_status_fields(dut):
    env = await setup(dut)
    for n in range(1, 301):
        await env.push(n * 3)
        if n in (1, 2, 3, 16, 17, 255, 256, 300):
            st = await env.rd_chk(STATUS, f"in count {n}")
            assert (st >> 4) & 0xFFF == n and st & 1 == 0 and st >> 20 == 0
    await env.wr(CTRL, 2)
    await env.tick(1)
    st = await env.rd(STATUS)
    assert st & 1 == 1, "BUSY not set right after RUN of 300 samples"
    await env.settle_model()
    st = await env.rd_chk(STATUS)
    assert st & 1 == 0 and st >> 20 == 300 and (st >> 4) & 0xFFF == 0
    for k in range(1, 301):
        v = await env.rd_chk(OUT_POP, f"pop {k}")
        assert v >> 31 == 1 and v & 0x7FFF0000 == 0
        if k in (1, 2, 100, 299, 300):
            st = await env.rd_chk(STATUS, f"out count after {k} pops")
            assert st >> 20 == 300 - k
    assert await env.rd(OUT_POP) == 0
    assert await env.rd(OUT_POP) == 0
    await env.full_check("status end")


# req: REQ-51, REQ-37, REQ-11, REQ-54, REQ-55, REQ-56
@cocotb.test()
async def test_reset_input(dut):
    env = await setup(dut)
    await env.wr(0x008, 0xCAFEBABE)
    seq = sat_pattern(True) + [1, 2, 3]
    for x in seq:
        await env.push(x)
    await env.run()
    for x in (4, 5, 6):
        await env.push(x)
    assert (await env.rd(SAT)) > 0
    await env.reset(5)
    assert await env.rd(0x008) == 0
    assert await env.rd(STATUS) == 0
    assert await env.rd(SAT) == 0
    assert await env.rd(DONE) == 0
    assert await env.rd(OUT_POP) == 0
    assert await env.rd(0x000) == 0x20940001
    ref = Ref()
    s = [0x7FFF] + [0] * 40
    for x in s:
        await env.push(x)
    await env.run()
    await env.pop_n(len(s), ref.feed(s))
    # reset in the middle of a run
    for x in sat_pattern(True) * 20:
        await env.push(x)
    await env.wr(CTRL, 2)
    await env.tick(3)
    await env.reset(5)
    await env.tick(200)
    assert await env.rd(STATUS) == 0
    assert await env.rd(DONE) == 0
    ref = Ref()
    await env.push(0x7FFF)
    await env.run()
    await env.pop_n(1, ref.feed([0x7FFF]))


# req: REQ-01, REQ-09, REQ-13, REQ-14, REQ-15, REQ-57, REQ-23, REQ-26, REQ-31, REQ-39, REQ-41, REQ-44, REQ-50, REQ-60
@cocotb.test()
async def test_random_ops(dut):
    env = await setup(dut)
    rng = seed_rng()
    for it in range(260):
        c = rng.random()
        if c < 0.30:
            n = rng.choice([1, 1, 2, 5, 20, 60])
            for _ in range(n):
                await env.push((rng.getrandbits(16) << 16) | rand_sample(rng))
        elif c < 0.45:
            await env.rd_chk(OUT_POP, "rnd pop")
        elif c < 0.55:
            await env.rd_chk(rng.choice([STATUS, SAT, DONE, CTRL, IN_PUSH]), "rnd status")
        elif c < 0.62:
            v = rng.getrandbits(32)
            await env.wr(0x008, v)
            await env.rd_chk(0x008)
        elif c < 0.68:
            a = rng.choice([0x00C, 0x028, 0x100, 0x7FC, 0xFFC])
            await env.wr(a, rng.getrandbits(32), model=False)
            assert await env.rd(a) == 0
        elif c < 0.85:
            await env.run()
            await env.full_check("rnd run")
        elif c < 0.89:
            for x in sat_pattern(rng.random() < 0.5):
                await env.push(x)
        elif c < 0.92:
            for _ in range(DEPTH + 3):
                await env.push(rand_sample(rng))
            await env.rd_chk(STATUS, "rnd fill")
        elif c < 0.96:
            await env.wr(CTRL, rng.choice([1, 3]))
            await env.tick(6)
            await env.full_check("rnd clear")
        else:
            await env.reset(rng.choice([2, 4]))
            await env.full_check("rnd reset")
    await env.run()
    await env.full_check("rnd end")
    await env.pop_all()
