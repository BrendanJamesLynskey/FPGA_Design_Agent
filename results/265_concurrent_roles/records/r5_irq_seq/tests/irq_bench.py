import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402

import cocotb  # noqa: E402
from cocotb.clock import Clock  # noqa: E402
from cocotb.triggers import RisingEdge, Timer  # noqa: E402

ID = 0xA5000001


class Env:
    def __init__(self, dut):
        self.dut = dut
        self.m = model.Model()
        self.cur = None

    async def start(self):
        cocotb.start_soon(Clock(self.dut.clk, 10, unit="ns").start())
        self.dut.rst.value = 1
        self.drive()
        await self.cycle(rst=1)
        await self.cycle(rst=1)

    def drive(self, rst=0, we=0, re=0, addr=0, wdata=0, irq=0):
        d = self.dut
        d.rst.value = rst
        d.bus_we.value = we
        d.bus_re.value = re
        d.bus_addr.value = addr
        d.bus_wdata.value = wdata
        d.irq_in.value = irq
        self.cur = dict(rst=rst, bus_we=we, bus_re=re, bus_addr=addr,
                        bus_wdata=wdata, irq_in=irq)

    async def cycle(self, rst=0, we=0, re=0, addr=0, wdata=0, irq=0):
        self.drive(rst, we, re, addr, wdata, irq)
        await RisingEdge(self.dut.clk)
        exp = self.m.step(self.cur)
        await Timer(1, unit="ns")
        self.check(exp)
        return exp

    def check(self, exp):
        got_r = int(self.dut.bus_rdata.value)
        got_i = int(self.dut.irq_out.value)
        assert got_r == exp["bus_rdata"], (
            f"bus_rdata {got_r:#x} != {exp['bus_rdata']:#x} inputs {self.cur}")
        assert got_i == exp["irq_out"], f"irq_out {got_i} != {exp['irq_out']} {self.cur}"

    async def comb_check(self, re, addr):
        """Change read inputs without an edge; rdata must follow combinationally."""
        self.drive(**{"rst": 0, "we": 0, "re": re, "addr": addr,
                      "wdata": 0, "irq": 0})
        await Timer(1, unit="ns")
        exp = self.m.read_reg(addr) if re else 0
        got = int(self.dut.bus_rdata.value)
        assert got == exp, f"comb rdata {got:#x} != {exp:#x} re={re} addr={addr}"

    async def read(self, addr):
        e = await self.cycle(re=1, addr=addr)
        return e["bus_rdata"]

    async def write(self, addr, data, irq=0):
        await self.cycle(we=1, addr=addr, wdata=data, irq=irq)

    async def read_all(self):
        vals = []
        for a in range(8):
            vals.append(await self.read(a))
        return vals


async def setup(dut):
    env = Env(dut)
    await env.start()
    return env


# req: REQ-01, REQ-17
@cocotb.test()
async def test_reset_values(dut):
    env = await setup(dut)
    assert await env.read_all() == [0, 0, 0, ID, 0, 0, 0, 0]
    # dirty everything, then reset with bus activity
    await env.write(2, 0xF)
    await env.write(0, 1)
    await env.cycle(irq=0xF)
    assert int(dut.irq_out.value) == 1
    await env.cycle(rst=1, we=1, addr=2, wdata=0xF, irq=0xF)
    assert int(dut.irq_out.value) == 0
    assert await env.read_all() == [0, 0, 0, ID, 0, 0, 0, 0]
    # single-clock reset again
    await env.write(2, 0xA)
    await env.write(0, 1)
    await env.cycle(irq=0x5)
    await env.cycle(rst=1)
    await env.cycle()
    assert int(dut.irq_out.value) == 0
    assert await env.read_all() == [0, 0, 0, ID, 0, 0, 0, 0]


# req: REQ-02, REQ-05, REQ-06, REQ-16, REQ-18, REQ-19
@cocotb.test()
async def test_read_map_and_re_low(dut):
    env = await setup(dut)
    await env.write(0, 0xFFFFFFFF)
    await env.write(2, 0xFFFFFFFF)
    await env.cycle(irq=0xF)
    vals = await env.read_all()
    assert vals == [1, 0xF, 0xF, ID, 0, 0, 0, 0], vals
    # bus_re low: always 0 for every address
    for a in range(8):
        await env.cycle(re=0, addr=a)
        assert int(dut.bus_rdata.value) == 0
    # combinational response to address and re changes, no clock
    for a in range(8):
        await env.comb_check(1, a)
        await env.comb_check(0, a)
    await env.cycle()


# req: REQ-03, REQ-04
@cocotb.test()
async def test_write_ignored_regions(dut):
    env = await setup(dut)
    await env.write(0, 1)
    await env.write(2, 0x6)
    await env.cycle(irq=0x3)
    before = await env.read_all()
    for a in (3, 4, 5, 6, 7):
        for d in (0xFFFFFFFF, 0, 0x5A5A5A5A, 0xF):
            await env.write(a, d)
            assert await env.read_all() == before
    # also with irq arriving at the same time
    await env.write(3, 0xFFFFFFFF, irq=0x4)
    await env.write(7, 0xFFFFFFFF, irq=0x8)
    await env.read_all()


# req: REQ-08, REQ-09, REQ-18, REQ-19
@cocotb.test()
async def test_ctrl_mask_write(dut):
    env = await setup(dut)
    for d in (1, 0, 0xFFFFFFFE, 0xFFFFFFFF, 0x2, 0x3, 0x80000001, 0):
        await env.write(0, d)
        assert await env.read(0) == (d & 1)
    for d in (0xF, 0, 0xFFFFFFF0, 0xFFFFFFFF, 0x5, 0xA, 0x10, 0x80000003, 0):
        await env.write(2, d)
        assert await env.read(2) == (d & 0xF)
    # independence: writing one leaves the other
    await env.write(0, 1)
    await env.write(2, 0x9)
    await env.write(0, 0)
    assert await env.read(2) == 9
    await env.write(2, 0)
    await env.write(0, 1)
    assert await env.read(0) == 1


# req: REQ-10, REQ-11, REQ-12, REQ-13, REQ-16
@cocotb.test()
async def test_status_set_clear(dut):
    env = await setup(dut)
    for i in range(4):
        await env.cycle(irq=1 << i)
        assert await env.read(1) == (1 << i)
        await env.cycle()
        assert await env.read(1) == (1 << i)  # stays set
        await env.write(1, 1 << i)
        assert await env.read(1) == 0
    # all set; clear subsets
    await env.cycle(irq=0xF)
    await env.cycle()
    assert await env.read(1) == 0xF
    await env.write(1, 0x0)  # clears nothing
    assert await env.read(1) == 0xF
    await env.write(1, 0xFFFFFFF0)  # upper bits clear nothing
    assert await env.read(1) == 0xF
    await env.write(1, 0x5)
    assert await env.read(1) == 0xA
    await env.write(1, 0x2)
    assert await env.read(1) == 0x8
    await env.write(1, 0xFFFFFFFF)
    assert await env.read(1) == 0
    # new event wins: each bit, with other bits clearing
    for i in range(4):
        await env.cycle(irq=0xF)
        await env.cycle()
        await env.write(1, 0xF, irq=1 << i)
        assert await env.read(1) == (1 << i)
        await env.write(1, 0xF)
        # irq on a bit not being cleared simply sets it
        await env.write(1, 1 << ((i + 1) % 4), irq=1 << i)
        assert await env.read(1) == (1 << i)
        await env.write(1, 0xF)
    # irq held across clear: stays set
    for _ in range(3):
        await env.cycle(we=1, addr=1, wdata=0xF, irq=0xF)
    assert await env.read(1) == 0xF
    # read with irq on same edge, and read has no side effects
    await env.write(1, 0xF)
    await env.cycle(re=1, addr=1, irq=0x2)
    assert await env.read(1) == 2


# req: REQ-07, REQ-15
@cocotb.test()
async def test_reads_no_side_effect(dut):
    env = await setup(dut)
    await env.write(2, 0x3)
    await env.write(0, 1)
    await env.cycle(irq=0x1)
    for _ in range(3):
        before = await env.read_all()
        after = await env.read_all()
        assert before == after
    # read of STATUS while we=1 in other address etc. handled by model comparisons
    for a in range(8):
        await env.cycle(re=1, addr=a, wdata=0xFFFFFFFF)
    assert await env.read(1) == 1
    assert int(dut.irq_out.value) == 1


# req: REQ-14, REQ-15
@cocotb.test()
async def test_irq_out_logic(dut):
    env = await setup(dut)
    for en in (0, 1):
        for mask in range(16):
            for st in (0x1, 0x2, 0x4, 0x8, 0xF, 0x0):
                await env.cycle(rst=1)
                await env.write(0, en)
                await env.write(2, mask)
                if st:
                    await env.cycle(irq=st)
                    await env.cycle()
                exp_irq = 1 if (en and (st & mask)) else 0
                assert int(dut.irq_out.value) == exp_irq
    # zero-extra-clock: irq_out changes in the cycle of the register change
    await env.cycle(rst=1)
    await env.write(2, 0x4)
    await env.cycle(irq=0x4)  # status set -> irq still 0 (enable low)
    assert int(dut.irq_out.value) == 0
    await env.write(0, 1)  # enable rises at this edge
    assert int(dut.irq_out.value) == 1
    await env.write(0, 0)
    assert int(dut.irq_out.value) == 0
    await env.write(0, 1)
    assert int(dut.irq_out.value) == 1
    await env.write(2, 0)  # mask clears
    assert int(dut.irq_out.value) == 0
    await env.write(2, 4)
    assert int(dut.irq_out.value) == 1
    await env.write(1, 0x4)  # status clears
    assert int(dut.irq_out.value) == 0
    await env.write(1, 0x4, irq=0x4)  # new event wins: stays high after
    assert int(dut.irq_out.value) == 1
    await env.cycle(rst=1)
    assert int(dut.irq_out.value) == 0


# req: REQ-01, REQ-02, REQ-03, REQ-04, REQ-05, REQ-06, REQ-07, REQ-08, REQ-09, REQ-10, REQ-11, REQ-12, REQ-13, REQ-14, REQ-15, REQ-16, REQ-17, REQ-18, REQ-19
@cocotb.test()
async def test_random_traffic(dut):
    env = await setup(dut)
    rnd = random.Random(cocotb.RANDOM_SEED)
    cls = [0, 1, 0xFFFFFFFF, 0xF, 0xFFFFFFF0, None]
    for n in range(6000):
        phase = (n // 1000) % 3
        we = int(rnd.random() < (0.4 if phase != 1 else 0.7))
        re = int(rnd.random() < 0.6)
        addr = rnd.randrange(8) if rnd.random() < 0.3 else rnd.randrange(4)
        c = rnd.choice(cls)
        wdata = rnd.getrandbits(32) if c is None else c
        irq = rnd.getrandbits(4) if rnd.random() < (0.3 if phase != 2 else 0.05) else 0
        rst = int(rnd.random() < 0.01)
        await env.cycle(rst=rst, we=we, re=re, addr=addr, wdata=wdata, irq=irq)
        if rnd.random() < 0.05:
            await env.comb_check(rnd.randrange(2), rnd.randrange(8))
