"""cocotb bench for t1_sync_fifo_regs_top: every access goes through the test shell
(UART frames, shell/PROTOCOL.md) and is checked against model.py.

Reading chosen for the one open point: shell accesses are serialised (spec assumption), so a
push and a pop never coincide; the bench never issues two window accesses in one clock.
The UART runs at CLKS_PER_BIT = 8 here (the run's parameters) to keep the bench fast.
"""
import random
import sys
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, RisingEdge

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402

PARAMS = dict(CLKS_PER_BIT=8, TIMEOUT_CYCLES=2000)
CPB = PARAMS["CLKS_PER_BIT"]
WIN = 0x80
DESIGN_ID = 0x4649464F  # "FIFO", MSB first
SHELL_VERSION = 0x00010001

# register offsets
PUSH, POP, HEAD, LEVEL, FLAGS, AF = range(6)


def _clock(sig):
    try:
        return Clock(sig, 10, unit="ns")
    except TypeError:
        return Clock(sig, 10, units="ns")


class Env:
    def __init__(self, dut):
        self.dut = dut
        self.clk = dut.CLK100MHZ
        self.m = model.Model(**PARAMS)

    async def start(self):
        cocotb.start_soon(_clock(self.clk).start())
        self.dut.UART_TXD_IN.value = 1
        self.dut.CPU_RESETN.value = 0
        await ClockCycles(self.clk, 5)
        self.dut.CPU_RESETN.value = 1
        await ClockCycles(self.clk, 5)
        self.m = model.Model(**PARAMS)
        self.m.step({"CPU_RESETN": 0})
        self.m.step({"CPU_RESETN": 1, "UART_TXD_IN": 1})

    async def reset_pulse(self, cycles=3):
        await FallingEdge(self.clk)  # asynchronous reset, away from the clock edge
        self.dut.CPU_RESETN.value = 0
        await ClockCycles(self.clk, cycles)
        self.m.step({"CPU_RESETN": 0})
        assert int(self.dut.LED.value) == 0, "LED not 0 during reset"
        await FallingEdge(self.clk)
        self.dut.CPU_RESETN.value = 1
        await ClockCycles(self.clk, 5)
        self.m.step({"CPU_RESETN": 1})

    # ---- UART ----
    async def send_byte(self, b):
        for bit in [0] + [(b >> i) & 1 for i in range(8)] + [1]:
            self.dut.UART_TXD_IN.value = bit
            await ClockCycles(self.clk, CPB)

    async def wait_start(self, limit):
        for _ in range(limit):
            await RisingEdge(self.clk)
            if int(self.dut.UART_RXD_OUT.value) == 0:
                return
        raise AssertionError("no start bit from UART_RXD_OUT")

    async def recv_byte(self):
        await self.wait_start(40 * CPB * 10)
        await ClockCycles(self.clk, CPB + CPB // 2)
        v = 0
        for i in range(8):
            v |= int(self.dut.UART_RXD_OUT.value) << i
            await ClockCycles(self.clk, CPB)
        assert int(self.dut.UART_RXD_OUT.value) == 1, "stop bit low"
        return v

    async def recv_frame(self):
        return [await self.recv_byte() for _ in range(7)]

    async def send_request(self, cmd, addr, data=0):
        body = [cmd, addr] + list(data.to_bytes(4, "little"))
        chk = 0
        for b in body:
            chk ^= b
        for b in [0xA5] + body + [chk]:
            await self.send_byte(b)

    async def txn(self, cmd, addr, data=0):
        # the receiver runs while the request goes out: the response may start before the
        # request's last stop bit has finished
        rx = cocotb.start_soon(self.recv_frame())
        await self.send_request(cmd, addr, data)
        resp = await rx
        assert resp[0] == 0x5A, f"bad response sync {resp}"
        c = 0
        for b in resp[1:6]:
            c ^= b
        assert c == resp[6], f"bad response checksum {resp}"
        return resp[1], int.from_bytes(bytes(resp[2:6]), "little")

    async def check_idle(self):
        await ClockCycles(self.clk, 4)
        out = self.m.step()
        got = int(self.dut.LED.value)
        assert got == out["LED"], f"LED {got:016b} expected {out['LED']:016b} (level {len(self.m.q)})"
        assert int(self.dut.UART_RXD_OUT.value) == out["UART_RXD_OUT"] == 1

    async def rd(self, off):
        st, data = await self.txn(1, WIN + off)
        assert st == 0, f"read {off}: shell status {st}"
        exp = self.m.read_reg(off)
        assert data == exp, f"read reg {off}: got {data:#x} expected {exp:#x}"
        await self.check_idle()
        return data

    async def wr(self, off, val):
        st, _ = await self.txn(2, WIN + off, val)
        assert st == 0, f"write {off}: shell status {st}"
        self.m.write_reg(off, val)
        await self.check_idle()

    async def shell_read(self, addr):
        st, data = await self.txn(1, addr)
        assert st == 0
        return data


# req: REQ-29, REQ-30, REQ-31, REQ-32, REQ-33, REQ-34
# (REQ-34 timing closure is proven by the post_route:setup analysis gate; this test runs the
# design at the 100 MHz-period clock and checks it responds correctly through the shell.)
@cocotb.test()
async def test_top_ports_present(dut):
    for n in ("CLK100MHZ", "CPU_RESETN", "UART_TXD_IN", "UART_RXD_OUT", "LED"):
        assert hasattr(dut, n), f"port {n} missing"
    env = Env(dut)
    await env.start()
    assert len(dut.LED) == 16
    await env.rd(FLAGS)


# req: REQ-11, REQ-10, REQ-22, REQ-23, REQ-24, REQ-25, REQ-28, REQ-06, REQ-21, REQ-14, REQ-13
@cocotb.test()
async def test_smoke_reset_values(dut):
    env = Env(dut)
    await env.start()
    assert await env.shell_read(0x00) == DESIGN_ID
    assert await env.shell_read(0x01) == SHELL_VERSION
    assert await env.rd(FLAGS) == 1
    assert await env.rd(LEVEL) == 0
    assert await env.rd(AF) == 12
    assert await env.rd(HEAD) == 0
    assert await env.rd(PUSH) == 0
    assert int(dut.LED.value) == 0


# req: REQ-26, REQ-27, REQ-30
@cocotb.test()
async def test_uart_baud_timing(dut):
    env = Env(dut)
    await env.start()

    async def measure():
        await env.wait_start(40 * CPB * 10)
        n = 1
        while True:
            await RisingEdge(env.clk)
            if int(dut.UART_RXD_OUT.value) == 1:
                return n
            n += 1

    mon = cocotb.start_soon(measure())
    await env.send_request(1, 0x00)
    n = await mon
    # response byte 0 is 0x5A: start(0) + bit0(0) are low for two bit times
    assert abs(n - 2 * CPB) <= 1, f"start+bit0 low for {n} clocks, expected {2 * CPB}"
    await ClockCycles(env.clk, 20 * CPB * 10)


# req: REQ-01, REQ-02, REQ-03, REQ-04, REQ-05, REQ-06, REQ-07, REQ-10, REQ-11, REQ-12, REQ-13, REQ-21
@cocotb.test()
async def test_fifo_order_fill_drain(dut):
    env = Env(dut)
    await env.start()
    data = [0x00, 0xFF, 0x55, 0xAA, 0x01, 0x80, 0x7F, 0xFE] + [0x10 + i for i in range(8)]
    for i, d in enumerate(data):
        await env.wr(PUSH, d)
        f = await env.rd(FLAGS)
        assert (f & 2) == (2 if i == 15 else 0)
        assert (f & 1) == 0
        if i in (0, 1, 7, 11, 12, 15):
            assert await env.rd(LEVEL) == i + 1
        if i in (0, 8):
            assert await env.rd(HEAD) == data[0]
    assert await env.rd(HEAD) == data[0]
    assert await env.rd(LEVEL) == 16
    for i, d in enumerate(data):
        assert await env.rd(POP) == d
        if i in (0, 3, 14, 15):
            assert await env.rd(LEVEL) == 15 - i
    assert await env.rd(FLAGS) == 1


# req: REQ-15, REQ-17, REQ-19, REQ-20, REQ-04, REQ-02
@cocotb.test()
async def test_overflow_and_clear(dut):
    env = Env(dut)
    await env.start()
    assert await env.rd(POP) == 0  # sets UNDERFLOW
    for i in range(16):
        await env.wr(PUSH, 0x30 + i)
    await env.wr(PUSH, 0xEE)  # discarded, OVERFLOW
    assert (await env.rd(FLAGS)) & 0x300 == 0x300
    assert await env.rd(LEVEL) == 16
    await env.wr(PUSH, 0xEF)
    await env.wr(FLAGS, 0)  # write of 0 changes nothing
    assert (await env.rd(FLAGS)) & 0x300 == 0x300
    await env.wr(FLAGS, 0x7)  # read-only bits ignored
    assert (await env.rd(FLAGS)) == 0x306
    await env.wr(FLAGS, 0x100)  # clears only OVERFLOW
    assert (await env.rd(FLAGS)) & 0x300 == 0x200
    await env.wr(PUSH, 0xEE)  # set again
    assert (await env.rd(FLAGS)) & 0x300 == 0x300
    await env.wr(FLAGS, 0x200)  # clears only UNDERFLOW
    assert (await env.rd(FLAGS)) & 0x300 == 0x100
    await env.wr(FLAGS, 0x300)
    assert (await env.rd(FLAGS)) & 0x300 == 0
    await env.wr(PUSH, 0xEE)
    for i in range(16):  # the discarded bytes never entered
        assert await env.rd(POP) == 0x30 + i
    assert (await env.rd(FLAGS)) & 0x300 == 0x100  # sticky across pops


# req: REQ-16, REQ-18, REQ-08, REQ-09, REQ-20, REQ-19, REQ-07
@cocotb.test()
async def test_underflow_and_head_empty(dut):
    env = Env(dut)
    await env.start()
    assert await env.rd(HEAD) == 0
    assert await env.rd(FLAGS) == 1  # HEAD of empty: no UNDERFLOW
    assert await env.rd(POP) == 0
    assert await env.rd(FLAGS) == 0x201
    assert await env.rd(HEAD) == 0
    assert await env.rd(FLAGS) == 0x201
    await env.wr(FLAGS, 0x100)  # other flag untouched
    assert await env.rd(FLAGS) == 0x201
    await env.wr(FLAGS, 0)
    assert await env.rd(FLAGS) == 0x201
    await env.wr(FLAGS, 0x200)
    assert await env.rd(FLAGS) == 1
    assert await env.rd(HEAD) == 0
    assert await env.rd(FLAGS) == 1
    await env.wr(PUSH, 0x42)
    assert await env.rd(HEAD) == 0x42
    assert await env.rd(LEVEL) == 1  # HEAD leaves LEVEL
    assert await env.rd(POP) == 0x42
    assert await env.rd(FLAGS) == 1


# req: REQ-13, REQ-14, REQ-25, REQ-11, REQ-12
@cocotb.test()
async def test_af_thresh_sweep(dut):
    env = Env(dut)
    await env.start()
    for v in (0, 1, 31, 16, 17, 5):
        await env.wr(AF, v)
        assert await env.rd(AF) == v
    await env.wr(AF, 0xFFFFFFE5)  # only bits [4:0] kept
    assert await env.rd(AF) == 5
    for lvl in range(17):
        if lvl:
            await env.wr(PUSH, 0x60 + lvl)
        for t in (lvl, lvl + 1):  # exactly at and just above the level
            await env.wr(AF, t)
            f = await env.rd(FLAGS)
            assert ((f >> 2) & 1) == (1 if lvl >= t else 0), (lvl, t, f)
    await env.wr(AF, 0)  # always set
    assert (await env.rd(FLAGS)) & 4 == 4
    await env.wr(AF, 31)  # never set, even full
    assert (await env.rd(FLAGS)) & 6 == 2


# req: REQ-22, REQ-23, REQ-24, REQ-25, REQ-21, REQ-11
@cocotb.test()
async def test_reset_midstate(dut):
    env = Env(dut)
    await env.start()
    assert await env.rd(POP) == 0  # UNDERFLOW
    for i in range(16):
        await env.wr(PUSH, 0x90 + i)
    await env.wr(PUSH, 1)  # OVERFLOW
    await env.wr(AF, 5)
    assert await env.rd(FLAGS) == 0x306
    await env.reset_pulse()
    assert int(dut.LED.value) == 0
    assert await env.rd(FLAGS) == 1
    assert await env.rd(LEVEL) == 0
    assert await env.rd(AF) == 12
    assert await env.rd(HEAD) == 0
    # works normally after reset
    await env.wr(PUSH, 0x11)
    assert await env.rd(LEVEL) == 1
    assert await env.rd(POP) == 0x11
    # reset with partial fill
    await env.wr(PUSH, 0x22)
    await env.wr(PUSH, 0x33)
    await env.reset_pulse(cycles=1)
    assert await env.rd(LEVEL) == 0
    assert await env.rd(FLAGS) == 1


# req: REQ-04, REQ-07, REQ-10, REQ-05, REQ-03
@cocotb.test()
async def test_window_unmapped_and_ro_writes(dut):
    env = Env(dut)
    await env.start()
    await env.wr(PUSH, 0xA1)
    await env.wr(PUSH, 0xA2)
    for off in (POP, HEAD, LEVEL):  # writes to RO registers ignored
        st, _ = await env.txn(2, WIN + off, 0x55)
        assert st == 0
        await env.check_idle()
        assert await env.rd(LEVEL) == 2
    for off in (6, 7, 0x10, 0x7F):  # unmapped read 0, writes ignored
        assert await env.rd(off) == 0
        await env.wr(off, 0xFFFFFFFF)
    assert await env.rd(LEVEL) == 2
    assert await env.rd(HEAD) == 0xA1
    assert await env.rd(PUSH) == 0
    assert await env.rd(LEVEL) == 2
    assert await env.rd(POP) == 0xA1
    assert await env.rd(POP) == 0xA2


# req: REQ-01, REQ-02, REQ-03, REQ-04, REQ-05, REQ-06, REQ-07, REQ-08, REQ-09, REQ-10, REQ-11, REQ-12, REQ-13, REQ-14, REQ-15, REQ-16, REQ-17, REQ-18, REQ-19, REQ-20, REQ-21
@cocotb.test()
async def test_random_traffic(dut):
    env = Env(dut)
    await env.start()
    rng = random.Random(cocotb.RANDOM_SEED)
    push_heavy = True
    for n in range(90):
        if n % 25 == 0:
            push_heavy = not push_heavy
        w = (
            [("push", 8), ("pop", 2)] if push_heavy else [("push", 2), ("pop", 8)]
        ) + [("head", 2), ("level", 2), ("flags", 3), ("af", 2), ("rdaf", 1), ("clr", 2), ("unm", 1), ("rowr", 1)]
        r = rng.uniform(0, sum(x for _, x in w))
        for op, x in w:
            r -= x
            if r <= 0:
                break
        if op == "push":
            await env.wr(PUSH, rng.choice([0, 0xFF, rng.randrange(256), rng.getrandbits(32)]))
        elif op == "pop":
            await env.rd(POP)
        elif op == "head":
            await env.rd(HEAD)
        elif op == "level":
            await env.rd(LEVEL)
        elif op == "flags":
            await env.rd(FLAGS)
        elif op == "af":
            await env.wr(AF, rng.choice([0, 1, 12, 15, 16, 17, 31, rng.getrandbits(32)]))
        elif op == "rdaf":
            await env.rd(AF)
        elif op == "clr":
            await env.wr(FLAGS, rng.choice([0, 0x100, 0x200, 0x300, 0x7, rng.getrandbits(32)]))
        elif op == "unm":
            await env.rd(rng.randrange(6, 0x80))
        else:
            await env.wr(rng.choice([POP, HEAD, LEVEL]), rng.getrandbits(32))
    await env.rd(FLAGS)
    await env.rd(LEVEL)
