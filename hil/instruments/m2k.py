"""ADALM2000 (M2K) through libm2k (brief 30): scope, signal generator, 16-channel logic analyser and pattern generator.
This module has NOT been run against hardware (brief 365 installed libm2k 0.9.1 under the user's home and proved only the
import and the no-device case; hil/m2k_install.sh). The decode and measurement it feeds are tested on synthetic data
(logic_decode.py). For listening to a board, use hil/m2k_listen.py, which refuses every output.

Levels (Analog Devices' revision C schematic and HDL; docs/m2k_listen.md): the 16 digital pins are on a Zynq bank with a
FIXED 3.3 V supply (there is no settable digital supply and the user supplies V+/V- do not change them), each through a
220 ohm PTC with Schottky clamps to that 3.3 V and ground; input high at least 2.0 V, low at most 0.8 V. Analogue inputs
about 1 Mohm, +-25 V (high-gain +-2.5 V range), 12 bit, 100 MS/s. The generator outputs +-5 V: never to a 3.3 V pin.
"""
from __future__ import annotations

from hil.instruments import logic_decode as ld


def open_m2k(uri: str | None = None):
    import libm2k                                              # type: ignore[import-not-found]
    ctx = libm2k.m2kOpen(uri) if uri else libm2k.m2kOpen()
    if ctx is None:
        raise RuntimeError("no M2K found")
    return ctx


def logic_capture(ctx, fs: float = 10e6, n: int = 100_000, channels: int = 16) -> list[list[int]]:
    """n samples of the 16 digital inputs, as one list of 0/1 per channel."""
    import libm2k                                              # type: ignore[import-not-found]
    d = ctx.getDigital()
    d.setSampleRateIn(int(fs))
    d.setDirection(0x0000)                                     # all inputs
    d.enableAllOut(False)
    raw = d.getSamples(n)
    return [[(w >> ch) & 1 for w in raw] for ch in range(channels)]


def scope_capture(ctx, fs: float = 1e6, n: int = 16384, vrange_high: bool = False) -> tuple[list[float], list[float]]:
    a = ctx.getAnalogIn()
    a.setSampleRate(int(fs))
    a.enableChannel(0, True)
    a.enableChannel(1, True)
    import libm2k                                              # type: ignore[import-not-found]
    a.setRange(0, libm2k.PLUS_MINUS_25V if vrange_high else libm2k.PLUS_MINUS_2_5V)
    a.setRange(1, libm2k.PLUS_MINUS_25V if vrange_high else libm2k.PLUS_MINUS_2_5V)
    s = a.getSamples(n)
    return list(s[0]), list(s[1])


def decode_uart(ctx, ch: int, baud: float, fs: float = 10e6, n: int = 200_000) -> list[int]:
    return ld.uart(logic_capture(ctx, fs, n)[ch], fs, baud)
