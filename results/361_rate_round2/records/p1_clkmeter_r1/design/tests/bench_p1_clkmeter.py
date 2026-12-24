import random
import sys
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, Timer

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402

PARAMS = {"LED0_HALF_PERIOD_CYCLES": 40, "LED1_HALF_PERIOD_CYCLES": 100}

ID, BUILD, SCRATCH, GATE_LEN, CTRL, STATUS, COUNT, GATE_ACTUAL, MEAS_DONE = (
    0x00, 0x04, 0x08, 0x10, 0x14, 0x18, 0x1C, 0x20, 0x24)
DEFAULT_GATE = 156250000


class Env:
    def __init__(self, dut):
        self.dut = dut
        self.m = model.Model(**PARAMS)
        self.live = False
        self.ctrl_age = 99
        self.cycles = 0
        self.addr = 0
        self.wdata = 0

    async def tick(self, we=0, re=0, addr=None, wdata=None, rst=0):
        d = self.dut
        if addr is not None:
            self.addr = addr
        if wdata is not None:
            self.wdata = wdata
        d.rst.value = rst
        d.h_we.value = we
        d.h_re.value = re
        d.h_addr.value = self.addr
        d.h_wdata.value = self.wdata
        await RisingEdge(d.clk)
        await Timer(1, "ns")
        self.cycles += 1
        self.ctrl_age += 1
        if we and (self.addr & 0xFFF) == CTRL:
            self.ctrl_age = 0
        out = self.m.step({"h_we": we, "h_re": re, "h_addr": self.addr,
                           "h_wdata": self.wdata})
        if self.live:
            sfp = getattr(d, "sfp_tx_disable", None)
            if sfp is not None:
                assert int(sfp.value) == 1, "sfp_tx_disable must be 1"
            if self.m.led_en == 0 and self.ctrl_age >= 3:
                assert int(d.led.value) == 0, "LEDs must be 0 while LED_EN=0"
        return out

    async def idle(self, n):
        for _ in range(n):
            await self.tick()

    async def write(self, addr, val):
        await self.tick(we=1, addr=addr, wdata=val)
        await self.tick()  # takes effect the clock after h_we

    async def read(self, addr, cmp=True):
        await self.tick(re=1, addr=addr)
        await self.tick()
        await self.tick()
        v = int(self.dut.h_rdata.value)
        if cmp:
            exp = self.m.rdata
            assert v == exp, f"read 0x{addr:03x}: rtl {v:#x} model {exp:#x}"
        return v

    async def reset(self, n=8):
        self.live = False
        for _ in range(n):
            await self.tick(rst=1)
        self.m.reset()
        self.ctrl_age = 99
        await self.tick()
        self.live = True


async def new_env(dut):
    cocotb.start_soon(Clock(dut.clk, 6400, "ps").start())
    cocotb.start_soon(Clock(dut.c3_clk, 40, "ns").start())
    dut.rst.value = 1
    dut.h_we.value = 0
    dut.h_re.value = 0
    dut.h_addr.value = 0
    dut.h_wdata.value = 0
    await Timer(50, "ns")
    env = Env(dut)
    await env.reset()
    return env


async def wait_done(env, gate, extra=0):
    """Poll STATUS until DONE and not BUSY; returns RTL status."""
    limit = 2 * gate + 400 + extra
    t0 = env.cycles
    while env.cycles - t0 < limit:
        s = await env.read(STATUS, cmp=False)
        if (s & 3) == 2:
            return s
    raise AssertionError("measurement did not complete")


async def check_results(env, gate, prev_meas):
    assert env.m.done == 1
    cnt = await env.read(COUNT, cmp=False)
    act = await env.read(GATE_ACTUAL)
    md = await env.read(MEAS_DONE)
    assert act == gate
    assert md == prev_meas + 1
    assert abs(cnt - env.m.count) <= 2, f"COUNT {cnt} model {env.m.count}"
    assert abs(cnt - gate * 4 / 25) <= 2
    return cnt


async def measure(env, gate, led_en=0):
    await env.write(GATE_LEN, gate)
    prev = await env.read(MEAS_DONE)
    await env.tick(we=1, addr=CTRL, wdata=1 | (led_en << 1))
    await env.idle(2)
    s = await env.read(STATUS, cmp=False)
    assert s == 1, f"BUSY=1, DONE=0 expected after START, got {s}"
    await wait_done(env, gate)
    await env.idle(4)
    return await check_results(env, gate, prev)


# req: REQ-24, REQ-26, REQ-03, REQ-13, REQ-20, REQ-14, REQ-29, REQ-36
@cocotb.test()
async def test_reset_values(dut):
    env = await new_env(dut)
    assert await env.read(ID) == 0x20910001
    assert await env.read(SCRATCH) == 0
    assert await env.read(GATE_LEN) == DEFAULT_GATE
    assert await env.read(CTRL) == 0
    assert await env.read(STATUS) == 0
    assert await env.read(COUNT) == 0
    assert await env.read(GATE_ACTUAL) == 0
    assert await env.read(MEAS_DONE) == 0
    await env.read(BUILD, cmp=False)
    await env.idle(300)  # LED_EN reset 0: LEDs stay 0 (checked every tick)
    assert int(dut.led.value) == 0


# req: REQ-34, REQ-21, REQ-22, REQ-32, REQ-23, REQ-33, REQ-24, REQ-14
@cocotb.test()
async def test_register_access(dut):
    env = await new_env(dut)
    for v in (0xA5A5A5A5, 0, 0xFFFFFFFF, 0x12345678):
        # write then read in the very next clock: write has taken effect
        await env.tick(we=1, addr=SCRATCH, wdata=v)
        await env.tick(re=1, addr=SCRATCH)
        await env.idle(2)
        assert int(dut.h_rdata.value) == v
        assert await env.read(SCRATCH) == v
    # holds until next h_re
    await env.read(SCRATCH)
    v = int(dut.h_rdata.value)
    for a in (ID, GATE_LEN, 0x100):
        await env.tick(addr=a)
    await env.tick(we=1, addr=SCRATCH, wdata=0x77)
    await env.idle(6)
    assert int(dut.h_rdata.value) == v
    # RO registers ignore writes
    for a in (ID, BUILD, STATUS, COUNT, GATE_ACTUAL, MEAS_DONE):
        before = await env.read(a, cmp=False)
        await env.write(a, 0xDEADBEEF)
        assert await env.read(a) == before
    # unmapped: read 0, write ignored, nothing changes
    await env.write(SCRATCH, 0x55AA55AA)
    await env.write(GATE_LEN, 4321)
    for a in (0x00C, 0x028, 0x02C, 0x040, 0x0FC, 0x100, 0x400, 0x800, 0xFFC):
        await env.write(a, 0xFFFFFFFF)
        assert await env.read(a) == 0
    assert await env.read(SCRATCH) == 0x55AA55AA
    assert await env.read(GATE_LEN) == 4321
    assert await env.read(CTRL) == 0
    assert await env.read(ID) == 0x20910001
    assert await env.read(STATUS) == 0
    assert await env.read(MEAS_DONE) == 0


# req: REQ-04, REQ-37, REQ-41, REQ-38, REQ-03
@cocotb.test()
async def test_gate_len_clamp(dut):
    env = await new_env(dut)
    assert await env.read(GATE_LEN) == DEFAULT_GATE
    for w, exp in ((0, 1000), (1, 1000), (5, 1000), (999, 1000), (1000, 1000),
                   (1001, 1001), (0xFFFFFFFF, 0xFFFFFFFF), (2000, 2000),
                   (0x80000000, 0x80000000), (3, 1000)):
        await env.write(GATE_LEN, w)
        assert await env.read(GATE_LEN) == exp
        assert env.m.gate_len == exp


# req: REQ-04, REQ-37
@cocotb.test()
async def test_clamped_gate_runs_1000(dut):
    env = await new_env(dut)
    await env.write(GATE_LEN, 10)
    assert await env.read(GATE_LEN) == 1000
    await env.tick(we=1, addr=CTRL, wdata=1)
    await wait_done(env, 1000)
    assert await env.read(GATE_ACTUAL) == 1000


# req: REQ-01, REQ-02, REQ-05, REQ-08, REQ-09, REQ-15, REQ-16, REQ-31, REQ-07
@cocotb.test()
async def test_measurement(dut):
    env = await new_env(dut)
    for i, g in enumerate((1000, 1000, 2500, 1001, 1234)):
        await measure(env, g)
        assert await env.read(MEAS_DONE) == i + 1
        assert await env.read(STATUS) == 2
    assert await env.read(CTRL) == 0  # START self-clears
    await env.write(CTRL, 3)
    assert await env.read(CTRL) == 2  # START reads 0, LED_EN reads 1
    await env.write(CTRL, 0)
    assert await env.read(CTRL) == 0


# req: REQ-05, REQ-06, REQ-38, REQ-09, REQ-08, REQ-15
@cocotb.test()
async def test_start_and_gate_len_while_busy(dut):
    env = await new_env(dut)
    await env.write(GATE_LEN, 1500)
    await env.tick(we=1, addr=CTRL, wdata=1)
    await env.idle(3)
    t0 = env.cycles
    k = 0
    while env.cycles - t0 < 600:
        k += 1
        assert (await env.read(STATUS, cmp=False)) == 1
        await env.write(CTRL, 1)          # START while BUSY: no effect
        await env.write(GATE_LEN, 7000 + k)  # ignored while BUSY
        assert await env.read(GATE_LEN) == 1500
    await wait_done(env, 1500)
    await env.idle(4)
    assert await env.read(GATE_ACTUAL) == 1500
    assert await env.read(MEAS_DONE) == 1  # exactly one measurement
    await env.idle(1700)
    assert await env.read(STATUS) == 2     # no second measurement started
    assert await env.read(MEAS_DONE) == 1
    assert await env.read(GATE_LEN) == 1500
    # now not busy: GATE_LEN write accepted
    await env.write(GATE_LEN, 2222)
    assert await env.read(GATE_LEN) == 2222
    # START when not BUSY clears DONE and runs again
    await env.tick(we=1, addr=CTRL, wdata=1)
    await env.idle(2)
    assert (await env.read(STATUS, cmp=False)) == 1
    await wait_done(env, 2222)
    await env.idle(4)
    assert await env.read(GATE_ACTUAL) == 2222
    assert await env.read(MEAS_DONE) == 2


# req: REQ-02, REQ-08, REQ-15, REQ-16, REQ-31
@cocotb.test()
async def test_gate_duration(dut):
    env = await new_env(dut)
    dur = {}
    for g in (1000, 1500, 2237):
        await env.write(GATE_LEN, g)
        old = await env.read(STATUS, cmp=False)
        samples = []
        await env.tick(we=1, addr=CTRL, wdata=1)
        n = 0
        while True:
            await env.tick(re=1, addr=STATUS)
            n += 1
            samples.append(int(dut.h_rdata.value))
            if n > g + 100:
                break
        seq = list(samples)
        while seq and seq[0] == old and old != 1:
            seq.pop(0)
        # remaining samples: BUSY only (1) then DONE only (2); never 0 or 3
        assert set(seq) <= {1, 2}, f"STATUS sequence {set(seq)}"
        first2 = seq.index(2)
        assert 1 not in seq[first2:]
        dur[g] = n - len(seq) + first2 if False else first2
        dur[g] = first2 + (len(samples) - len(seq))
        assert g - 2 <= dur[g] <= g + 8, f"gate {g} took ~{dur[g]}"
        await env.idle(4)
    assert dur[1500] - dur[1000] == 500
    assert dur[2237] - dur[1500] == 737


# req: REQ-10, REQ-11, REQ-12, REQ-13, REQ-39, REQ-42
@cocotb.test()
async def test_leds(dut):
    env = await new_env(dut)
    await env.write(CTRL, 2)
    samples = []
    for _ in range(3200):
        await env.tick()
        samples.append(int(dut.led.value))
    for bit, exp, name in ((1, 100, "led1"), (0, 250, "led0")):
        vals = [(s >> bit) & 1 for s in samples[5:]]
        assert 1 in vals and 0 in vals, f"{name} never toggles / active high"
        edges = [i for i in range(1, len(vals)) if vals[i] != vals[i - 1]]
        assert len(edges) >= 4
        iv = [b - a for a, b in zip(edges, edges[1:])]
        for x in iv[1:]:
            assert abs(x - exp) <= 2, f"{name} interval {x} expected {exp}"
        assert all(abs(x - exp) <= 2 for x in iv[1:])
    # LED_EN=0 forces both LEDs low (also checked every tick)
    await env.write(CTRL, 0)
    for _ in range(600):
        await env.tick()
        assert int(dut.led.value) == 0
    await env.write(CTRL, 2)
    seen = 0
    for _ in range(600):
        await env.tick()
        seen |= int(dut.led.value)
    assert seen == 3


# req: REQ-13, REQ-26, REQ-03, REQ-12
@cocotb.test()
async def test_reset_mid_operation(dut):
    env = await new_env(dut)
    await env.write(SCRATCH, 0xCAFE)
    await env.write(GATE_LEN, 1200)
    await env.write(CTRL, 3)
    await env.idle(50)
    await env.reset()
    assert await env.read(SCRATCH) == 0
    assert await env.read(GATE_LEN) == DEFAULT_GATE
    assert await env.read(CTRL) == 0
    assert await env.read(STATUS) == 0
    assert await env.read(COUNT) == 0
    assert await env.read(GATE_ACTUAL) == 0
    assert await env.read(MEAS_DONE) == 0
    for _ in range(300):
        await env.tick()
        assert int(dut.led.value) == 0


# req: REQ-01, REQ-05, REQ-06, REQ-08, REQ-09, REQ-12, REQ-14, REQ-21, REQ-23, REQ-33, REQ-37, REQ-38, REQ-34
@cocotb.test()
async def test_random_traffic(dut):
    env = await new_env(dut)
    rnd = random.Random(int(cocotb.RANDOM_SEED))
    gl_classes = [0, 1, 999, 1000, 1001, "small", "max", "rand"]
    mapped = [SCRATCH, GATE_LEN, CTRL, ID, BUILD, STATUS, COUNT, GATE_ACTUAL, MEAS_DONE]
    unmapped = [0x00C, 0x028, 0x02C, 0x030, 0x0FC, 0x100, 0x7FC, 0xFFC]

    def gl_value():
        c = rnd.choice(gl_classes)
        if c == "small":
            return rnd.randint(1000, 1800)
        if c == "max":
            return 0xFFFFFFFF
        if c == "rand":
            return rnd.getrandbits(32)
        return c

    async def static_op(in_busy):
        r = rnd.random()
        if r < 0.2:
            await env.write(SCRATCH, rnd.getrandbits(32))
        elif r < 0.4:
            await env.write(GATE_LEN, gl_value())
        elif r < 0.5:
            led = rnd.getrandbits(1) if not in_busy else env.m.led_en
            await env.write(CTRL, (led << 1) | (1 if in_busy else 0))
        elif r < 0.6:
            await env.write(rnd.choice(unmapped + [ID, BUILD, STATUS, COUNT]),
                            rnd.getrandbits(32))
        elif r < 0.7:
            assert await env.read(rnd.choice(unmapped)) == 0
        else:
            await env.read(rnd.choice([SCRATCH, GATE_LEN, CTRL, ID, GATE_ACTUAL, MEAS_DONE]))

    for _ in range(6):
        for _ in range(rnd.randint(5, 15)):
            await static_op(False)
        # make the gate short and start
        g = rnd.randint(1000, 1800)
        await env.write(GATE_LEN, g)
        assert await env.read(GATE_LEN) == g
        led = env.m.led_en
        prev = await env.read(MEAS_DONE)
        await env.tick(we=1, addr=CTRL, wdata=1 | (led << 1))
        await env.idle(2)
        assert (await env.read(STATUS, cmp=False)) == 1
        t0 = env.cycles
        while env.cycles - t0 < 400:
            await static_op(True)
            if rnd.random() < 0.2:
                assert (await env.read(STATUS, cmp=False)) == 1
        assert env.m.gate_len == g
        await wait_done(env, g)
        await env.idle(4)
        await check_results(env, g, prev)
