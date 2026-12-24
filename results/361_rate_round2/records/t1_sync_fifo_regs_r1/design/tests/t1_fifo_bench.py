"""cocotb bench for t1_sync_fifo_regs: every register access goes through the test shell's UART
(shell protocol 1.1, window base 0x80) and every value is compared with model.Model."""
import random
import sys
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, RisingEdge

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402

CPB = 8  # shortened CLKS_PER_BIT (same value passed to the DUT in the pytest entry and to the model)
WIN = 0x80
DESIGN_ID_VALUE = 0x4649464F  # "FIFO", MSB first


def _xor(bs):
    r = 0
    for b in bs:
        r ^= b
    return r


class Bench:
    def __init__(self, dut):
        self.dut = dut
        self.clk = dut.CLK100MHZ
        self.m = model.Model(CLKS_PER_BIT=CPB, TIMEOUT_CYCLES=0, BUILD_STAMP=0)
        self.rx = []
        self.trace = None
        self.rng = random.Random(getattr(cocotb, "RANDOM_SEED", 1) or 1)

    async def start(self):
        d = self.dut
        d.CPU_RESETN.value = 0
        d.UART_TXD_IN.value = 1
        cocotb.start_soon(Clock(self.clk, 10, "ns").start())
        await ClockCycles(self.clk, 5)
        d.CPU_RESETN.value = 1
        await ClockCycles(self.clk, 20)
        self.m.reset()
        cocotb.start_soon(self._monitor())
        cocotb.start_soon(self._sampler())

    async def _sampler(self):
        while True:
            await RisingEdge(self.clk)
            if self.trace is not None:
                try:
                    self.trace.append(int(self.dut.UART_RXD_OUT.value))
                except ValueError:
                    self.trace.append(-1)

    async def _monitor(self):
        rxd = self.dut.UART_RXD_OUT
        while True:
            await FallingEdge(rxd)
            await ClockCycles(self.clk, CPB // 2)
            if int(rxd.value) != 0:
                continue
            v = 0
            for i in range(8):
                await ClockCycles(self.clk, CPB)
                v |= int(rxd.value) << i
            await ClockCycles(self.clk, CPB)
            assert int(rxd.value) == 1, "UART response framing error (stop bit low)"
            self.rx.append(v)

    async def send_byte(self, b):
        bits = [0] + [(b >> i) & 1 for i in range(8)] + [1]
        for bit in bits:
            self.dut.UART_TXD_IN.value = bit
            await ClockCycles(self.clk, CPB)

    async def xact(self, cmd, addr, data=0):
        self.rx.clear()
        body = bytes([cmd, addr]) + (data & 0xFFFFFFFF).to_bytes(4, "little")
        for b in bytes([0xA5]) + body + bytes([_xor(body)]):
            await self.send_byte(b)
        n = 0
        while len(self.rx) < 7:
            await ClockCycles(self.clk, CPB)
            n += 1
            assert n < 400, "no response from the shell"
        await ClockCycles(self.clk, 2 * CPB)  # let the response finish
        resp = bytes(self.rx[:7])
        assert len(self.rx) == 7, f"response longer than 7 bytes: {self.rx}"
        assert resp[0] == 0x5A, f"bad response sync {resp.hex()}"
        assert _xor(resp[1:6]) == resp[6], f"bad response checksum {resp.hex()}"
        return resp[1], int.from_bytes(resp[2:6], "little")

    async def chk_led(self):
        exp = self.m.step()["LED"]
        got = int(self.dut.LED.value)
        assert got == exp, f"LED {got:#06x} expected {exp:#06x}"

    async def rd(self, off):
        exp = self.m.read_reg(off)
        st, d = await self.xact(1, WIN + off)
        assert st == 0, f"read of offset {off:#x} status {st}"
        assert d == exp, f"read offset {off:#x}: got {d:#x} expected {exp:#x}"
        await self.chk_led()
        return d

    async def wr(self, off, val):
        self.m.write_reg(off, val)
        st, _ = await self.xact(2, WIN + off, val)
        assert st == 0, f"write of offset {off:#x} status {st}"
        await self.chk_led()

    async def shell_rd(self, addr):
        st, d = await self.xact(1, addr)
        assert st == 0
        return d

    async def reset_pulse(self, hold=3):
        await FallingEdge(self.clk)
        self.dut.CPU_RESETN.value = 0
        self.m.step({"CPU_RESETN": 0})
        await ClockCycles(self.clk, 3)
        assert int(self.dut.LED.value) == 0, "LED not 0 within 2 clocks of reset"
        await ClockCycles(self.clk, hold)
        self.dut.CPU_RESETN.value = 1
        self.m.step({"CPU_RESETN": 1})
        await ClockCycles(self.clk, 20)

    async def push(self, v=None):
        if v is None:
            v = self.rng.getrandbits(32)
        await self.wr(0, v)


async def make():
    return None


async def _setup(dut):
    b = Bench(dut)
    await b.start()
    return b


async def af_pass(b, T, up):
    await b.wr(5, T)
    await b.rd(4)
    for _ in range(16):
        if up:
            await b.push()
        else:
            await b.rd(1)
        await b.rd(4)


# req: REQ-19, REQ-20, REQ-21, REQ-23, REQ-25, REQ-26, REQ-27, REQ-28, REQ-06, REQ-05, REQ-13
@cocotb.test()
async def test_smoke_reset_values(dut):
    b = await _setup(dut)
    assert int(dut.LED.value) == 0
    assert await b.shell_rd(0x00) == DESIGN_ID_VALUE
    for off in range(6):
        await b.rd(off)  # model expects reset values: FLAGS 1 (UNDERFLOW from the POP read comes after), AF 12
    assert (await b.rd(4)) & 0x300 == 0x200  # POP on empty set UNDERFLOW and the read left it set
    assert (await b.rd(5)) == 12


# req: REQ-24, REQ-25
@cocotb.test()
async def test_baud_and_design_id(dut):
    b = await _setup(dut)
    b.trace = []
    d = await b.shell_rd(0x00)
    tr = b.trace
    b.trace = None
    assert d == DESIGN_ID_VALUE, f"design id {d:#x}"
    # run lengths of the response frame: every low run (start bit and data zeros) is a whole number of bit
    # times and the shortest is one bit time (CLKS_PER_BIT clocks; 868 clocks at 100 MHz is 115200 baud).
    # High runs are not checked: the idle gaps between bytes and the cut-off tail are not bit-aligned.
    runs = []
    cur, n = tr[0], 0
    for s in tr:
        if s == cur:
            n += 1
        else:
            runs.append((cur, n))
            cur, n = s, 1
    low = [n for (v, n) in runs[1:] if v == 0]
    assert low and min(low) == CPB, f"shortest low run {min(low) if low else None} != {CPB}"
    for r in low:
        assert r % CPB == 0, f"run of {r} clocks is not a multiple of {CPB}"


# req: REQ-01, REQ-02, REQ-03, REQ-04, REQ-05, REQ-06, REQ-07, REQ-12, REQ-13, REQ-14, REQ-15, REQ-18
@cocotb.test()
async def test_fifo_order_full_empty(dut):
    b = await _setup(dut)
    for _ in range(2):
        await b.rd(2)  # HEAD on empty: 0
    for i in range(16):
        await b.push((i * 37 + 11) & 0xFF | (0xAB00 if i % 2 else 0))
        await b.rd(2)
        await b.rd(3)
        await b.rd(4)
    # overflow: byte discarded, level stays 16
    await b.push(0xEE)
    await b.push(0xDD)
    await b.rd(3)
    await b.rd(4)
    await b.rd(2)
    for _ in range(16):
        await b.rd(1)
    await b.rd(3)
    await b.rd(4)
    await b.rd(1)  # POP on empty returns 0
    await b.rd(1)
    await b.rd(2)
    await b.rd(4)


# req: REQ-01, REQ-02, REQ-03, REQ-05, REQ-06, REQ-07
@cocotb.test()
async def test_wraparound(dut):
    b = await _setup(dut)
    for k in (10, 7, 16, 3, 13):
        for _ in range(k):
            await b.push()
        await b.rd(3)
        for _ in range(k):
            await b.rd(1)
        await b.rd(4)


# req: REQ-14, REQ-15, REQ-16, REQ-17, REQ-12, REQ-13
@cocotb.test()
async def test_sticky_flags(dut):
    b = await _setup(dut)
    await b.rd(1)            # UNDERFLOW set
    for _ in range(17):
        await b.push()       # OVERFLOW set on the 17th
    for off in (4, 2, 3, 5, 0, 4):
        await b.rd(off)      # reads never clear (exact value compared with the model)
    for v in (0x0, 0x7, 0xFF, 0xFFFFFCFF):  # 0 bits and non-sticky bits leave both flags alone
        await b.wr(4, v)
        await b.rd(4)
    await b.wr(4, 0x100)     # clear OVERFLOW only
    await b.rd(4)
    await b.push()           # full again: OVERFLOW set again, UNDERFLOW still set
    await b.rd(4)
    await b.wr(4, 0x200)     # clear UNDERFLOW only
    await b.rd(4)
    await b.rd(4)
    await b.wr(4, 0x300)     # clear both
    await b.rd(4)
    for _ in range(16):
        await b.rd(1)
    await b.rd(1)            # UNDERFLOW again
    await b.rd(4)
    await b.wr(4, 0x100)     # clearing OVERFLOW (already 0) leaves UNDERFLOW
    await b.rd(4)
    await b.wr(4, 0x200)
    await b.rd(4)


# req: REQ-19, REQ-20, REQ-21, REQ-18
@cocotb.test()
async def test_reset_behaviour(dut):
    b = await _setup(dut)
    await b.rd(1)
    for _ in range(17):
        await b.push()
    await b.wr(5, 5)
    await b.rd(4)
    await b.reset_pulse(hold=3)
    for off in (3, 4, 5, 2):
        await b.rd(off)
    assert (await b.rd(5)) == 12
    # second reset with a short pulse and a partly filled FIFO
    for _ in range(4):
        await b.push()
    await b.wr(5, 0x1F)
    await b.reset_pulse(hold=0)
    for off in (3, 4, 5, 2):
        await b.rd(off)


# req: REQ-08, REQ-11, REQ-21
@cocotb.test()
async def test_af_thresh_low_group(dut):
    b = await _setup(dut)
    await b.rd(5)
    await b.rd(4)
    for _ in range(16):   # reset threshold 12: boundary at level 12
        await b.push()
        await b.rd(4)
    await b.wr(5, 0)
    await b.rd(4)
    for _ in range(16):
        await b.rd(1)
        await b.rd(4)
    await af_pass(b, 16, True)
    await af_pass(b, 1, False)


# req: REQ-08, REQ-11
@cocotb.test()
async def test_af_thresh_high_group(dut):
    b = await _setup(dut)
    await af_pass(b, 17, True)
    await af_pass(b, 31, False)
    await af_pass(b, 15, True)
    await af_pass(b, 2, False)


# req: REQ-09, REQ-10, REQ-22, REQ-11
@cocotb.test()
async def test_af_readback(dut):
    b = await _setup(dut)
    for v in (0, 1, 12, 16, 17, 0x1F, 0x20, 0x21, 0x3F, 0xFFFFFFE0, 0xFFFFFFFF, 0x80000005, 0x100, 0x55, 0xA):
        await b.wr(5, v)
        got = await b.rd(5)
        assert got == v & 0x1F, f"AF_THRESH write {v:#x} read {got:#x}"
        assert got >> 5 == 0
        await b.rd(4)


# req: REQ-23
@cocotb.test()
async def test_unmapped_and_ro_writes(dut):
    b = await _setup(dut)
    for _ in range(3):
        await b.push()
    for off in (0, 6, 7, 0x10, 0x40, 0x7E, 0x7F):
        await b.rd(off)       # PUSH reads 0, unmapped reads 0
    for off in (1, 2, 3, 6, 7, 0x20, 0x7F):
        await b.wr(off, 0xFFFFFFFF)   # ignored
    for off in (3, 2, 4, 5):
        await b.rd(off)
    await b.rd(1)
    await b.rd(3)


# req: REQ-18
@cocotb.test()
async def test_led_bar(dut):
    b = await _setup(dut)
    assert int(dut.LED.value) == 0
    for i in range(16):
        await b.push()
        assert int(dut.LED.value) == (1 << (i + 1)) - 1
    await b.push()  # overflow: bar stays full
    assert int(dut.LED.value) == 0xFFFF
    for i in range(16):
        await b.rd(1)
        assert int(dut.LED.value) == (1 << (15 - i)) - 1


# req: REQ-01, REQ-02, REQ-03, REQ-04, REQ-05, REQ-06, REQ-07, REQ-08, REQ-09, REQ-10, REQ-11, REQ-12, REQ-13, REQ-14, REQ-15, REQ-16, REQ-17, REQ-18, REQ-19, REQ-20, REQ-21, REQ-23
@cocotb.test()
async def test_random_traffic(dut):
    b = await _setup(dut)
    r = b.rng
    N = 120
    for i in range(N):
        phase = 0 if i < 45 else (1 if i < 90 else 2)
        w_push = (10, 2, 5)[phase]
        w_pop = (1, 10, 5)[phase]
        ops = (["push"] * w_push + ["pop"] * w_pop + ["head"] * 2 + ["level"] * 2 + ["flags"] * 3
               + ["af_wr"] * 1 + ["af_rd"] + ["clr"] * 2 + ["unmapped"])
        if r.random() < 0.02:
            ops = ["reset"]
        op = r.choice(ops)
        if op == "push":
            await b.push()
        elif op == "pop":
            await b.rd(1)
        elif op == "head":
            await b.rd(2)
        elif op == "level":
            await b.rd(3)
        elif op == "flags":
            await b.rd(4)
        elif op == "af_wr":
            await b.wr(5, r.choice([0, 1, 16, 17, 31, r.getrandbits(32), r.randrange(0, 20)]))
            await b.rd(4)
        elif op == "af_rd":
            await b.rd(5)
        elif op == "clr":
            await b.wr(4, r.choice([0, 0x100, 0x200, 0x300, r.getrandbits(32)]))
            await b.rd(4)
        elif op == "unmapped":
            off = r.choice([0, 6, 0x30, 0x7F])
            if r.random() < 0.5:
                await b.rd(off)
            else:
                await b.wr(r.choice([1, 2, 3, off]), r.getrandbits(32))
        elif op == "reset":
            await b.reset_pulse(hold=r.randrange(0, 4))
            await b.rd(4)
