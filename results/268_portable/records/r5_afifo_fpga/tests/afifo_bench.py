"""cocotb bench for async_fifo: scoreboard (queue of accepted writes) plus the reference model.

Sampling convention: control inputs are decided at the FALLING edge of the own clock (outputs are stable
then) and the accept/ignore decision is committed at the next RISING edge using the flag values seen at the
falling edge, i.e. the values "before the edge".

Agents are retired gracefully (generation counter): an agent that has driven an enable always commits its
operation at the following rising edge, so the scoreboard never misses an operation the RTL accepted.
"""
import os
import random
import sys
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, RisingEdge, Timer

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402
from model import Model  # noqa: E402

DEPTH = int(os.environ.get("AF_DEPTH", "8"))
WIDTH = 8
LAG = 5  # edges of the flag's own clock (spec: at most 4 after the opposite-side event, plus phase edge)


def stop(task):
    for n in ("cancel", "kill"):
        f = getattr(task, n, None)
        if f is not None:
            try:
                f()
            except Exception:
                pass
            return


def bit(sig):
    return int(sig.value)


class Bench:
    def __init__(self, dut, wp=10000, rp=10000, roff=3000, seed=None):
        self.dut = dut
        self.wp, self.rp, self.roff = wp, rp, roff
        base = getattr(cocotb, "RANDOM_SEED", 1)
        self.rng = random.Random((base if seed is None else seed) * 7919 + wp + rp)
        self.q = []
        self.log_w = []
        self.log_r = []
        self.err = []
        self.pw = 0.0
        self.pr = 0.0
        self.wbudget = None
        self.rbudget = None
        self.tasks = []
        self.agents = []
        self.gen = 0
        self.stats = dict(full_wr_attempt=0, empty_rd_attempt=0, writes=0, reads=0, empty_with_data=0)
        dut.wr_rst.value = 1
        dut.rd_rst.value = 1
        dut.wr_en.value = 0
        dut.rd_en.value = 0
        dut.wr_data.value = 0

    def start_clocks(self):
        d = self.dut
        self.tasks.append(cocotb.start_soon(Clock(d.wr_clk, self.wp, "ps").start()))

        async def late():
            await Timer(self.roff, "ps")
            await Clock(d.rd_clk, self.rp, "ps").start()

        self.tasks.append(cocotb.start_soon(late()))

    def stop_agents(self):
        # graceful: running agents finish their pending commit at the next rising edge, then exit
        self.gen += 1
        self.agents = []

    def shutdown(self):
        self.stop_agents()
        for t in self.tasks:
            stop(t)
        self.tasks = []

    def check(self):
        assert not self.err, "scoreboard errors: %s" % self.err[:5]

    # ---------------- agents ----------------
    async def _wr_agent(self, gen):
        d = self.dut
        while True:
            await FallingEdge(d.wr_clk)
            if gen != self.gen:
                return
            full = bit(d.full)
            if len(self.q) >= DEPTH and not full:
                self.err.append("full low with %d entries" % len(self.q))
            en = (self.wbudget is None or self.wbudget > 0) and self.rng.random() < self.pw
            data = self.rng.getrandbits(WIDTH)
            d.wr_en.value = int(en)
            d.wr_data.value = data
            if en and self.wbudget is not None:
                self.wbudget -= 1
            await RisingEdge(d.wr_clk)
            if en and full:
                self.stats["full_wr_attempt"] += 1
            if en and not full:
                if len(self.q) >= DEPTH:
                    self.err.append("write accepted with FIFO occupied")
                self.q.append(data)
                self.log_w.append(data)
                self.stats["writes"] += 1

    async def _rd_agent(self, gen):
        d = self.dut
        while True:
            await FallingEdge(d.rd_clk)
            if gen != self.gen:
                return
            empty = bit(d.empty)
            if not self.q and not empty:
                self.err.append("empty low with no entry (read before written)")
            if empty and self.q:
                self.stats["empty_with_data"] += 1
            if not empty and self.q:
                got = bit(d.rd_data)
                if got != self.q[0]:
                    self.err.append("rd_data %02x != head %02x" % (got, self.q[0]))
            en = (self.rbudget is None or self.rbudget > 0) and self.rng.random() < self.pr
            d.rd_en.value = int(en)
            if en and self.rbudget is not None:
                self.rbudget -= 1
            await RisingEdge(d.rd_clk)
            if en and empty:
                self.stats["empty_rd_attempt"] += 1
            if en and not empty:
                if not self.q:
                    self.err.append("read accepted with no entry")
                else:
                    self.log_r.append(self.q.pop(0))
                    self.stats["reads"] += 1

    def start_agents(self, pw=0.5, pr=0.5, wbudget=None, rbudget=None):
        self.pw, self.pr, self.wbudget, self.rbudget = pw, pr, wbudget, rbudget
        self.stop_agents()
        self.agents = [cocotb.start_soon(self._wr_agent(self.gen)), cocotb.start_soon(self._rd_agent(self.gen))]

    # ---------------- reset ----------------
    async def _rel(self, clk, rst, n):
        for _ in range(n):
            await RisingEdge(clk)
        await FallingEdge(clk)
        rst.value = 0

    async def _flag_after(self, clk, sig, n):
        for _ in range(n):
            await RisingEdge(clk)
        await FallingEdge(clk)
        return bit(sig)

    async def reset(self, nw=2, nr=2):
        """Reset both sides (hold nw wr_clk / nr rd_clk cycles); flags must be right 4 cycles after the later release."""
        d = self.dut
        self.stop_agents()
        # let agents commit their last operation before the scoreboard is cleared
        await RisingEdge(d.wr_clk)
        await RisingEdge(d.rd_clk)
        await Timer(1, "ps")
        d.wr_en.value = 0
        d.rd_en.value = 0
        d.wr_rst.value = 1
        d.rd_rst.value = 1
        self.q.clear()
        a = cocotb.start_soon(self._rel(d.wr_clk, d.wr_rst, nw))
        b = cocotb.start_soon(self._rel(d.rd_clk, d.rd_rst, nr))
        await a
        await b
        # both released now (the later release just happened)
        fa = cocotb.start_soon(self._flag_after(d.wr_clk, d.full, 4))
        fb = cocotb.start_soon(self._flag_after(d.rd_clk, d.empty, 4))
        full = await fa
        empty = await fb
        assert empty == 1, "empty not high 4 cycles after later reset release"
        assert full == 0, "full not low 4 cycles after later reset release"

    async def drain(self, limit=2000):
        """Stop writing, read everything, wait until the scoreboard is empty."""
        self.pw = 0.0
        self.pr = 1.0
        self.rbudget = None
        n = 0
        while self.q and n < limit:
            await ClockCycles(self.dut.rd_clk, 1)
            n += 1
        assert not self.q, "FIFO did not drain: %d entries stuck" % len(self.q)
        await ClockCycles(self.dut.rd_clk, 8)
        assert bit(self.dut.empty) == 1


async def make(dut, wp=10000, rp=10000, roff=3000, seed=None, nw=2, nr=2):
    b = Bench(dut, wp, rp, roff, seed)
    b.start_clocks()
    await Timer(wp * 2 + roff, "ps")
    await b.reset(nw, nr)
    return b


# ===================================================================================================
# req: REQ-10
@cocotb.test()
async def test_reset_flags(dut):
    """Resets of 2 cycles released simultaneously, wr first, rd first: empty high, full low within 4 cycles."""
    b = await make(dut, 10000, 14000, 2000)
    for nw, nr in ((2, 2), (2, 7), (7, 2), (3, 3)):
        b.start_agents(0.7, 0.2)
        await ClockCycles(dut.wr_clk, 40)
        assert len(b.q) > 0
        await b.reset(nw, nr)  # also checks the flags; entries are discarded
        assert bit(dut.empty) == 1 and bit(dut.full) == 0
        b.start_agents(0.5, 0.5)
        await ClockCycles(dut.wr_clk, 100)
        await b.drain()
        b.check()
        assert b.stats["reads"] > 0
    b.shutdown()


# req: REQ-10
@cocotb.test()
async def test_model_reset_state(dut):
    """The model and the RTL agree on the post-reset flag state."""
    m = Model(WIDTH=WIDTH, DEPTH=DEPTH)
    m.reset()
    out = m.step({"wr_rst": 0, "rd_rst": 0, "wr_en": 0, "rd_en": 0})
    b = await make(dut)
    assert bit(dut.empty) == out["empty"] == 1
    assert bit(dut.full) == out["full"] == 0
    b.shutdown()


# req: REQ-01, REQ-02, REQ-07, REQ-09, REQ-12, REQ-14, REQ-06, REQ-05
@cocotb.test()
async def test_fill_exact_depth(dut):
    """Write until full with nothing read: exactly DEPTH stored; extra writes ignored; read back in order == model."""
    b = await make(dut, 10000, 10000, 3000)
    b.start_agents(1.0, 0.0)
    await ClockCycles(dut.wr_clk, DEPTH + 40)
    assert len(b.q) == DEPTH, "stored %d entries, expected %d" % (len(b.q), DEPTH)
    assert bit(dut.full) == 1
    assert b.stats["full_wr_attempt"] > 20  # writes were attempted while full
    b.check()
    m = Model(WIDTH=WIDTH, DEPTH=DEPTH)
    m.reset()
    accepted = []
    res = m.step({"wr_rst": 0, "rd_rst": 0, "wr_en": 0, "rd_en": 0})
    for d in b.log_w:
        if res["full"]:
            break
        res = m.step({"wr_en": 1, "wr_data": d, "rd_en": 0})
        accepted.append(d)
    assert len(accepted) == DEPTH and res["full"] == 1
    exp = []
    for _ in range(8):
        res = m.step({"wr_en": 0, "rd_en": 0})
    for _ in range(DEPTH + 2):
        if not res["empty"]:
            exp.append(res["rd_data"])
        res = m.step({"wr_en": 0, "rd_en": 1})
    assert exp == b.log_w[:DEPTH]
    b.pw = 0.0
    b.pr = 1.0
    await b.drain()
    b.check()
    assert b.log_r == exp, "read order/content differs from model"
    assert bit(dut.full) == 0
    b.shutdown()


# req: REQ-03, REQ-04, REQ-11
@cocotb.test()
async def test_read_when_empty(dut):
    """rd_en held high while empty changes no state; later writes read back in order."""
    b = await make(dut, 12000, 10000, 1000)
    b.start_agents(0.0, 1.0)
    await ClockCycles(dut.rd_clk, 30)
    assert b.stats["empty_rd_attempt"] >= 25
    for n in (1, 3, 1, DEPTH):
        b.wbudget = n
        b.pw = 1.0
        await ClockCycles(dut.wr_clk, n + 3)
        await ClockCycles(dut.rd_clk, 18)
        assert not b.q
    assert b.log_r == b.log_w and len(b.log_w) == 1 + 3 + 1 + DEPTH
    b.check()
    b.shutdown()


# req: REQ-03, REQ-06
@cocotb.test()
async def test_fwft_head_visible(dut):
    """Two writes: empty goes low, rd_data shows the oldest with no read; a pop exposes the next word."""
    b = await make(dut, 10000, 10000, 5000)
    b.start_agents(1.0, 0.0, wbudget=2)
    await ClockCycles(dut.wr_clk, 4)
    await ClockCycles(dut.rd_clk, 8)
    await FallingEdge(dut.rd_clk)
    assert bit(dut.empty) == 0
    assert bit(dut.rd_data) == b.log_w[0]
    assert len(b.q) == 2
    b.pr = 1.0
    b.rbudget = 1
    await ClockCycles(dut.rd_clk, 3)
    await FallingEdge(dut.rd_clk)
    assert len(b.q) == 1
    assert bit(dut.empty) == 0
    assert bit(dut.rd_data) == b.log_w[1]
    b.rbudget = None
    await ClockCycles(dut.rd_clk, 8)
    assert not b.q
    b.check()
    b.shutdown()


# req: REQ-07, REQ-08
@cocotb.test()
async def test_flag_latency(dut):
    """empty falls and full falls within a few cycles of the opposite-side event."""
    b = await make(dut, 10000, 16000, 2500)
    b.start_agents(1.0, 0.0, wbudget=1)
    while not b.q:
        await RisingEdge(dut.wr_clk)
    n = 0
    while True:
        await RisingEdge(dut.rd_clk)
        await FallingEdge(dut.rd_clk)
        n += 1
        if bit(dut.empty) == 0:
            break
        assert n <= LAG, "empty still high %d rd cycles after write" % n
    # pop it, then fill and free one slot
    b.pr, b.rbudget = 1.0, None
    await ClockCycles(dut.rd_clk, 4)
    b.pr = 0.0
    b.pw, b.wbudget = 1.0, DEPTH
    await ClockCycles(dut.wr_clk, DEPTH + 10)
    assert len(b.q) == DEPTH and bit(dut.full) == 1
    cnt = len(b.q)
    b.rbudget, b.pr = 1, 1.0
    while len(b.q) == cnt:
        await RisingEdge(dut.rd_clk)
    n = 0
    while True:
        await RisingEdge(dut.wr_clk)
        await FallingEdge(dut.wr_clk)
        n += 1
        if bit(dut.full) == 0:
            break
        assert n <= LAG + 1, "full still high %d wr cycles after read" % n
    b.check()
    b.shutdown()


# req: REQ-05, REQ-11, REQ-12, REQ-01, REQ-03
@cocotb.test()
async def test_clock_ratios(dut):
    """Directed traffic at ratios 1:5 .. 5:1 and odd ratios, saturated and light load."""
    ratios = [(10000, 50000), (10000, 30000), (10000, 10000), (30000, 10000), (50000, 10000),
              (14000, 10000), (10000, 14000), (10000, 36000)]
    for i, (wp, rp) in enumerate(ratios):
        b = await make(dut, wp, rp, (i * 1300) % wp + 500, seed=i + 1)
        for pw, pr in ((1.0, 1.0), (1.0, 0.1), (0.1, 1.0), (0.5, 0.5)):
            b.start_agents(pw, pr)
            await ClockCycles(dut.wr_clk, 120)
            b.check()
        await b.drain()
        b.check()
        assert b.log_r == b.log_w, "lost or duplicated data at %d:%d" % (wp, rp)
        assert b.stats["reads"] > 30
        b.shutdown()
        await Timer(100000, "ps")


# req: REQ-05, REQ-01, REQ-02, REQ-03, REQ-04, REQ-06, REQ-07, REQ-08, REQ-11, REQ-12
@cocotb.test()
async def test_random_traffic(dut):
    """Constrained-random clocks, phases and load phases; scoreboard and flag checks on every cycle."""
    seed = getattr(cocotb, "RANDOM_SEED", 1)
    r = random.Random(seed ^ 0x5A5A)
    for it in range(3):
        wp = r.choice([10000, 14000, 20000, 30000, 50000])
        rp = r.choice([10000, 16000, 20000, 30000, 50000])
        if max(wp, rp) / min(wp, rp) > 5:
            rp = wp
        b = await make(dut, wp, rp, r.randrange(500, 9500, 2), seed=seed + it)
        for _ in range(12):
            b.start_agents(r.choice([0.0, 0.1, 0.5, 0.9, 1.0]), r.choice([0.0, 0.1, 0.5, 0.9, 1.0]))
            await ClockCycles(dut.wr_clk, r.randrange(30, 120))
            b.check()
        await b.drain()
        b.check()
        assert b.log_r == b.log_w
        b.shutdown()
        await Timer(100000, "ps")


# req: REQ-10, REQ-05, REQ-12
@cocotb.test()
async def test_reset_with_data(dut):
    """A reset with entries inside discards them; the FIFO works normally afterwards."""
    b = await make(dut, 10000, 10000, 4000)
    for k in range(3):
        b.start_agents(1.0, 0.0)
        await ClockCycles(dut.wr_clk, DEPTH + 5)
        assert len(b.q) == DEPTH
        await b.reset(2 + k, 2)
        b.log_w.clear()
        b.log_r.clear()
        b.start_agents(0.6, 0.6)
        await ClockCycles(dut.wr_clk, 150)
        await b.drain()
        b.check()
        assert b.log_r == b.log_w and b.log_r
    b.shutdown()


# structural: logs the traffic counters of one run
@cocotb.test()
async def test_traffic_stats(dut):
    b = await make(dut)
    b.start_agents(1.0, 0.3)
    await ClockCycles(dut.wr_clk, 200)
    dut._log.info("stats %s", b.stats)
    await b.drain()
    b.check()
    b.shutdown()
