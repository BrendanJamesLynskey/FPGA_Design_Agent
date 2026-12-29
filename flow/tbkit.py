"""Helpers for a cocotb input sequence that a model writes (brief 461): clock, reset, the test shell's UART host, open-drain and tri-state pins.
Infrastructure only. ``flow/witness.py`` gives it the ports, the clock and the parameters through the environment."""
import json, os
import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, Timer, with_timeout

P = json.loads(os.environ.get("TB_PARAMS", "{}"))     # every parameter's value in this build
_M = json.loads(os.environ.get("TB_META", "{}"))      # ports, clock and reset names
RECORD = os.environ.get("TB_RECORD", "witness.json")

def val(sig) -> int:
    """The signal as an unsigned integer; fails the test if it holds x or z."""
    s = str(sig.value)
    assert all(c in "01" for c in s), f"signal {sig._name} is not resolved: {s}"
    return int(s, 2)

async def cycles(dut, n: int):
    if n > 0:
        await ClockCycles(getattr(dut, _M["clock"]), n)

def start_clock(dut):
    cocotb.start_soon(Clock(getattr(dut, _M["clock"]), 10, unit="ns").start())

def idle_inputs(dut):
    """All inputs 0, the serial input 1, the reset released, every inout released."""
    for name, direction, width in _M["ports"]:
        if name == _M["clock"]:
            continue
        if direction == "input":
            v = 1 if name == _M.get("uart_in") else 0
            if name == _M.get("reset"):
                v = 1 if _M.get("reset_low", True) else 0
            getattr(dut, name).value = v
        elif direction == "inout":
            getattr(dut, name + "_oe").value = 0
            getattr(dut, name + "_out").value = 0

async def reset(dut, hold: int = 20, after: int = 20):
    """Assert the reset for `hold` clocks, release it, wait `after` clocks."""
    sig = getattr(dut, _M["reset"])
    low = _M.get("reset_low", True)
    sig.value = 0 if low else 1
    await cycles(dut, hold)
    sig.value = 1 if low else 0
    await cycles(dut, after)

async def setup(dut):
    """Start the clock, idle the inputs, reset the design. Call this first in every test."""
    idle_inputs(dut)
    start_clock(dut)
    await cycles(dut, 2)
    if _M.get("reset"):
        await reset(dut)

def drive(dut, port: str, value: int):
    """Drive an inout pin from the test (for a push-pull device)."""
    getattr(dut, port + "_out").value = value
    getattr(dut, port + "_oe").value = 1

def release(dut, port: str):
    """Stop driving an inout pin; it floats to the board's pull-up (reads 1) unless the design drives it."""
    getattr(dut, port + "_oe").value = 0

def pull_low(dut, port: str):
    """Open-drain: hold an inout pin low (an I2C device acknowledging or sending a 0)."""
    drive(dut, port, 0)

class ShellError(AssertionError):
    pass

class Uart:
    """The host side of the test shell's serial protocol, at CLKS_PER_BIT clocks a bit."""
    def __init__(self, dut):
        self.dut = dut
        self.cpb = int(P["CLKS_PER_BIT"])
        self.rx, self.tx = getattr(dut, _M["uart_in"]), getattr(dut, _M["uart_out"])      # the design's receive and transmit pins

    async def send_byte(self, b: int):
        for bit in [0] + [(b >> i) & 1 for i in range(8)] + [1]:
            self.rx.value = bit
            await cycles(self.dut, self.cpb)

    async def _recv(self, n: int):
        out, tx, c = [], self.tx, self.cpb
        for _ in range(n):
            while str(tx.value) != "1":
                await cycles(self.dut, 1)
            await FallingEdge(tx)
            await cycles(self.dut, c + c // 2)
            b = 0
            for i in range(8):
                b |= val(tx) << i
                await cycles(self.dut, c)
            out.append(b)
        return out

    async def request(self, cmd: int, addr: int, data: int = 0):
        """Send one frame; return (status, data). Fails if no whole answer comes."""
        body = [cmd, addr] + [(data >> (8 * i)) & 0xFF for i in range(4)]
        chk = 0
        for b in body:
            chk ^= b
        rx = cocotb.start_soon(self._recv(7))
        for b in [0xA5] + body + [chk]:
            await self.send_byte(b)
        try:
            r = await with_timeout(rx, 10 * (self.cpb * 10 * 10 + 2000), "ns")
        except Exception as e:
            rx.cancel()
            raise ShellError(f"no answer from the shell to cmd {cmd} addr 0x{addr:02X}: {type(e).__name__}")
        await cycles(self.dut, 2 * self.cpb)
        if r[0] != 0x5A:
            raise ShellError(f"bad response start byte 0x{r[0]:02X}")
        return r[1], r[2] | r[3] << 8 | r[4] << 16 | r[5] << 24

    async def read(self, addr: int) -> int:
        st, d = await self.request(1, addr)
        if st:
            raise ShellError(f"read 0x{addr:02X}: status {st}")
        return d

    async def write(self, addr: int, value: int):
        st, _ = await self.request(2, addr, value)
        if st:
            raise ShellError(f"write 0x{addr:02X}: status {st}")

    async def rreg(self, offset: int) -> int:
        """Read the design register at this offset of the register table."""
        return await self.read(0x80 + offset)

    async def wreg(self, offset: int, value: int):
        await self.write(0x80 + offset, value)
