"""Author's bench for uart_rx (held out of every run): validates the clean RTL against spec.md and kills the planted bugs. REQ ids = clause numbers of spec.md."""
import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, Timer

CPB = 16


async def setup(dut):
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    dut.rx.value = 1
    dut.rst.value = 1
    for _ in range(4):
        await RisingEdge(dut.clk)
    dut.rst.value = 0
    await Timer(1, unit="ns")


class Mon:
    def __init__(self, dut):
        self.dut, self.ev, self.t = dut, [], 0
        cocotb.start_soon(self.run())

    async def run(self):
        while True:
            await RisingEdge(self.dut.clk)
            await Timer(1, unit="ns")
            self.t += 1
            v, f = int(self.dut.valid.value), int(self.dut.frame_err.value)
            if v or f:
                self.ev.append((self.t, "valid" if v else "err", int(self.dut.data.value), v and f))


async def bits(dut, seq):
    for b in seq:
        dut.rx.value = b
        for _ in range(CPB):
            await RisingEdge(dut.clk)


def frame(byte, stop=1):
    return [0] + [(byte >> i) & 1 for i in range(8)] + [stop]


@cocotb.test()
async def t_reset_values(dut):
    await setup(dut)
    assert int(dut.data.value) == 0 and int(dut.valid.value) == 0 and int(dut.frame_err.value) == 0


@cocotb.test()
async def t_frames_with_gaps(dut):
    await setup(dut)
    m = Mon(dut)
    got = []
    for b in (0x55, 0xA5, 0x00, 0xFF, 0x81):
        n = len(m.ev)
        t0 = m.t
        await bits(dut, frame(b))
        await bits(dut, [1, 1])
        assert len(m.ev) == n + 1, f"{b:#x}: {len(m.ev) - n} pulses"
        t, k, d, both = m.ev[-1]
        assert k == "valid" and d == b and not both, (k, d, b)
        assert t0 + 9.5 * CPB - 1 <= t <= t0 + 10 * CPB + 4, (t - t0)
    assert len(m.ev) == 5


@cocotb.test()
async def t_back_to_back(dut):
    await setup(dut)
    m = Mon(dut)
    data = [0xA5, 0x5A, 0x01, 0x80, 0xFF, 0x00, 0x3C, 0xC3]
    seq = []
    for b in data:
        seq += frame(b)
    await bits(dut, seq + [1, 1])
    assert [e[2] for e in m.ev if e[1] == "valid"] == data, m.ev
    assert not [e for e in m.ev if e[1] == "err"]


@cocotb.test()
async def t_framing_error(dut):
    await setup(dut)
    m = Mon(dut)
    await bits(dut, frame(0x3C) + [1, 1])
    await bits(dut, frame(0xC3, stop=0))
    await bits(dut, [1, 1, 1])
    errs = [e for e in m.ev if e[1] == "err"]
    assert len(errs) == 1 and not errs[0][3], m.ev
    assert [e[2] for e in m.ev if e[1] == "valid"] == [0x3C], m.ev
    assert int(dut.data.value) == 0x3C


@cocotb.test()
async def t_glitch(dut):
    await setup(dut)
    m = Mon(dut)
    dut.rx.value = 0
    for _ in range(3):
        await RisingEdge(dut.clk)
    dut.rx.value = 1
    for _ in range(CPB * 12):
        await RisingEdge(dut.clk)
    assert not m.ev, m.ev
    await bits(dut, frame(0x42) + [1, 1])
    assert [e[2] for e in m.ev] == [0x42] and m.ev[0][1] == "valid"


@cocotb.test()
async def t_reset_mid_frame(dut):
    await setup(dut)
    m = Mon(dut)
    await bits(dut, frame(0xAA)[:5])
    dut.rst.value = 1
    await RisingEdge(dut.clk)
    await RisingEdge(dut.clk)
    dut.rst.value = 0
    dut.rx.value = 1
    for _ in range(CPB * 12):
        await RisingEdge(dut.clk)
    assert not m.ev and int(dut.data.value) == 0
    await bits(dut, frame(0x11) + [1, 1])
    assert [e[2] for e in m.ev] == [0x11]
