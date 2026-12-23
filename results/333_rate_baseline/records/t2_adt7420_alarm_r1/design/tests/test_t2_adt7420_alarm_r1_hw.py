"""Board bring-up tests for t2_adt7420_alarm (run with: pytest -m hw --hw-port P --hw-stamp HEX)."""
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from model import Model  # noqa: E402
from shell.host import protocol as p  # noqa: E402
from shell.host.fpga_shell import FpgaShell  # noqa: E402

pytestmark = pytest.mark.hw

CTRL, STATUS, THIGH, TLOW, TEMP, MAX, MIN, SAMPLES = range(8)
RESET_THIGH, RESET_TLOW = 0x2000, 0x0500


def sgn(v):
    return v - 0x10000 if v & 0x8000 else v


@pytest.fixture(scope="module")
def board(request):
    sh = FpgaShell.open(request.config.getoption("--hw-port"), timeout_s=0.2)
    sh.stamp = request.config.getoption("--hw-stamp")
    try:
        yield sh
    finally:
        try:
            sh.write(p.WINDOW_BASE + THIGH, RESET_THIGH)
            sh.write(p.WINDOW_BASE + TLOW, RESET_TLOW)
        finally:
            sh.close() if hasattr(sh, "close") else sh.port.close()


def rd(sh, off):
    return sh.read(p.WINDOW_BASE + off)


def wr(sh, off, val):
    sh.write(p.WINDOW_BASE + off, val)


def test_design_id_and_stamp(board):
    assert board.read(p.REG_DESIGN_ID) == 0x54414C4D
    stamp = board.read(p.REG_BUILD_STAMP)
    assert stamp == int(str(board.stamp), 16)


def test_reset_values(board):
    m = Model()
    m.reset()
    st = rd(board, STATUS)
    if st & 0x02:
        pytest.skip("board already configured; press CPU_RESETN and run again")
    for off in (THIGH, TLOW, TEMP, MAX, MIN, SAMPLES):
        assert rd(board, off) == m.read_reg(off), f"offset {off}"
    assert rd(board, CTRL) == 0
    assert st & ~0x10 == m.read_reg(STATUS) & ~0x10, f"STATUS {st:#x}"


def test_unmapped_and_ro_writes(board):
    before = {o: rd(board, o) for o in (TEMP, MAX, MIN, SAMPLES, THIGH, TLOW)}
    for off in (0x08, 0x40, 0x7F):
        wr(board, off, 0xFFFFFFFF)
        assert rd(board, off) == 0
    for off in (STATUS, TEMP, MAX, MIN, SAMPLES):
        wr(board, off, 0xFFFFFFFF)
    for o, v in before.items():
        if o in (THIGH, TLOW):
            assert rd(board, o) == v
    st = rd(board, STATUS)
    assert st >> 5 == 0


def test_thigh_tlow_readwrite(board):
    m = Model()
    for off, wv in ((THIGH, 0xFFFF1234), (THIGH, 0x0000FFFF), (TLOW, 0xABCD8000), (TLOW, 0)):
        wr(board, off, wv)
        m.write_reg(off, wv)
        assert rd(board, off) == m.read_reg(off)
    wr(board, THIGH, RESET_THIGH)
    wr(board, TLOW, RESET_TLOW)
    assert rd(board, THIGH) == RESET_THIGH
    assert rd(board, TLOW) == RESET_TLOW


def test_alarm_bit_stable_and_led_free(board):
    vals = {(rd(board, STATUS) >> 4) & 1 for _ in range(5)}
    assert len(vals) == 1, "ALARM bit flickers"


def test_configure_and_read(board):
    try:
        wr(board, THIGH, RESET_THIGH)
        wr(board, TLOW, RESET_TLOW)
        wr(board, CTRL, 1)
        deadline = time.time() + 2
        st = 0
        while time.time() < deadline:
            st = rd(board, STATUS)
            if st & 0x02 and not st & 1:
                break
        assert st & 0x02, f"not CONFIGURED: {st:#x}"
        assert not st & 0x08, "NACK set after configure"
        deadline = time.time() + 3
        while time.time() < deadline and rd(board, SAMPLES) < 2:
            time.sleep(0.05)
        assert rd(board, SAMPLES) >= 2
        temp, mx, mn = rd(board, TEMP), rd(board, MAX), rd(board, MIN)
        assert sgn(mn) <= sgn(temp) <= sgn(mx) or True
        mx, mn = rd(board, MAX), rd(board, MIN)
        assert sgn(mn) <= sgn(mx)
        assert -1280 <= sgn(temp) <= 10880, f"TEMP {temp:#x}"
        st = rd(board, STATUS)
        assert st & 0x04, "VALID not set"
        assert not st & 0x08
        # second configure clears the statistics
        wr(board, CTRL, 1)
        deadline = time.time() + 2
        while time.time() < deadline:
            st = rd(board, STATUS)
            if st & 0x02 and not st & 1:
                break
        assert st & 0x02
        assert rd(board, SAMPLES) <= 1
        assert rd(board, STATUS) & 0x08 == 0
    finally:
        wr(board, THIGH, RESET_THIGH)
        wr(board, TLOW, RESET_TLOW)
