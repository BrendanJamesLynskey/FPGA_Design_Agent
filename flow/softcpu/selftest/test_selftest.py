"""The maintainers' bench of the known-good program (brief 337B2). It drives the design's top by the board's own port names (the constraint
file's, not the design's wiring): CLK100MHZ, CPU_RESETN, UART_TXD_IN, UART_RXD_OUT and, where the top has it, LED (bit i of LED is bit i of
the program's output). A port the top does not have is not checked."""
import os

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, RisingEdge, Timer, with_timeout


async def recv(dut, bit_ns):
    await with_timeout(FallingEdge(dut.UART_RXD_OUT), 3, "ms")
    await Timer(int(bit_ns * 1.5), unit="ns")
    v = 0
    for i in range(8):
        v |= int(dut.UART_RXD_OUT.value) << i
        await Timer(bit_ns, unit="ns")
    assert int(dut.UART_RXD_OUT.value) == 1, "no stop bit on UART_RXD_OUT (wrong baud rate, or the line is not the transmitter)"
    return v


async def send(dut, byte, bit_ns):
    for b in [0, *[(byte >> i) & 1 for i in range(8)], 1]:
        dut.UART_TXD_IN.value = b
        await Timer(bit_ns, unit="ns")


async def reset(dut):
    dut.CPU_RESETN.value = 0
    await Timer(2, unit="us")
    dut.CPU_RESETN.value = 1


def check_led(dut, want, when):
    if hasattr(dut, "LED"):
        w = len(dut.LED)
        got = int(dut.LED.value)
        assert got == want & ((1 << w) - 1), f"LED is 0x{got:04x} {when}, not 0x{want & ((1 << w) - 1):04x}"


@cocotb.test()
async def selftest(dut):
    bit_ns = int(round(1e9 / int(os.environ["FDA_SELFTEST_BAUD"])))
    dut.UART_TXD_IN.value = 1
    dut.CPU_RESETN.value = 0
    cocotb.start_soon(Clock(dut.CLK100MHZ, 10, unit="ns").start())
    for round_ in ("after power-up", "after the reset button"):
        await reset(dut)
        got = [await recv(dut, bit_ns), await recv(dut, bit_ns)]
        assert got == [0x53, 0x54], f"{round_}: received {got}, not 'ST'"
        check_led(dut, 0xA5C3, round_)
        rx = cocotb.start_soon(recv(dut, bit_ns))
        await send(dut, 0x5A, bit_ns)
        echo = await with_timeout(rx, 3, "ms")
        assert echo == 0x5A, f"{round_}: sent 0x5a, received 0x{echo:02x}"
        check_led(dut, 0x1234 ^ 0x5A, "after the byte 0x5a")
        # the reset button must stop the program: with it held, nothing is sent and the outputs are cleared
        dut.CPU_RESETN.value = 0
        await Timer(20, unit="us")
        check_led(dut, 0, "with the reset button held")
