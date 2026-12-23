"""Parameters shared by the pytest entry, the cocotb bench and the model (small values keep the bench fast).

CLKS_PER_BIT 8        : a 15-byte shell transaction is about 1300 clocks instead of 130000.
TIMEOUT_CYCLES 4000   : still far above the 8 clocks x 10 bits = 80 clocks of a byte time.
SCROLL_CYCLES 700     : longer than the 570-clock response to a CTRL write, so the first step is after it.
REFRESH_BITS 4        : slot = 16 clocks, full scan = 128 clocks, lit time = (DIM+1)*2 clocks.
"""

PARAMS = dict(
    CLKS_PER_BIT=8,
    TIMEOUT_CYCLES=4000,
    BUILD_STAMP=0,
    SCROLL_CYCLES=700,
    REFRESH_BITS=4,
)
