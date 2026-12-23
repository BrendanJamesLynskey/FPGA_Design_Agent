"""Board bring-up tests for the Gray stepper, over the test shell's UART (run: pytest -m hw)."""
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from model import Model  # noqa: E402

pytestmark = pytest.mark.hw

GRAY, BIN, CTRL, RATE, STEPS = 0, 1, 2, 3, 4
DESIGN_ID_GRAY = 0x47524159


def _p():
    from shell.host import protocol as p
    return p


@pytest.fixture(scope="module")
def board(request):
    from shell.host.fpga_shell import FpgaShell
    sh = FpgaShell.open(request.config.getoption("--hw-port"), timeout_s=0.2)
    sh.hw_stamp = request.config.getoption("--hw-stamp")
    yield sh
    try:
        _restore(sh)
    finally:
        sh.port.close()


def rd(sh, off):
    return sh.read(_p().WINDOW_BASE + off)


def wr(sh, off, v):
    sh.write(_p().WINDOW_BASE + off, v)


def _restore(sh):
    wr(sh, CTRL, 0)
    wr(sh, RATE, 250)
    wr(sh, BIN, 0)


def gray(b):
    return b ^ (b >> 1)


def test_reset_values(board):
    """Run first, after CPU_RESETN: all registers at reset (REQ-14..18, 38)."""
    m = Model()
    for off in (GRAY, BIN, RATE, STEPS):
        assert rd(board, off) == m.read_reg(off), f"offset {off}"
    assert rd(board, CTRL) & 1 == 0


def test_design_id(board):
    p = _p()
    assert board.read(p.REG_DESIGN_ID) == DESIGN_ID_GRAY
    stamp = getattr(board, "hw_stamp", None)
    if stamp:
        assert board.read(p.REG_BUILD_STAMP) == int(str(stamp), 16)


def test_bin_gray(board):
    m = Model()
    steps0 = rd(board, STEPS)
    for v in (0x155, 0x2AA, 0x3FF, 0x001, 0x400, 0xFFFFFC01, 0):
        wr(board, BIN, v)
        m.write_reg(BIN, v)
        assert rd(board, BIN) == m.read_reg(BIN)
        assert rd(board, GRAY) == m.read_reg(GRAY) == gray(v & 0x3FF)
        assert rd(board, STEPS) == steps0
    wr(board, BIN, 0)


def test_rate_ctrl_and_ro(board):
    m = Model()
    for v in (65535, 250, 0x12345):
        wr(board, RATE, v)
        m.write_reg(RATE, v)
        assert rd(board, RATE) == m.read_reg(RATE)
    wr(board, RATE, 250)
    wr(board, BIN, 0x155)
    wr(board, CTRL, 0x100)       # bit 8 is read-only
    assert rd(board, CTRL) & 1 == 0
    wr(board, GRAY, 0x2AA)       # read-only, may raise a shell error status
    for off in (GRAY, STEPS):
        try:
            wr(board, off, 0x2AA)
        except Exception:
            pass
    for off in (0x05, 0x7F):
        try:
            wr(board, off, 0x55)
        except Exception:
            pass
        assert rd(board, off) == 0
    assert rd(board, BIN) == 0x155
    assert rd(board, GRAY) == gray(0x155)
    wr(board, BIN, 0)


def test_dir_bit_follows_switch(board):
    """With SW[15] down (setup step 1) CTRL[8] reads 0; no other bits set."""
    c = rd(board, CTRL)
    assert c & 0x100 == 0, "SW[15] must be down for this test"
    assert c & ~0x101 == 0


def test_auto_mode_steps(board):
    wr(board, BIN, 0)
    wr(board, RATE, 1)           # one step per 1 ms
    steps0 = rd(board, STEPS)
    wr(board, CTRL, 1)
    time.sleep(0.1)
    assert rd(board, CTRL) & 1 == 1  # LED[15] mirrors AUTO
    wr(board, CTRL, 0)
    steps = rd(board, STEPS)
    b = rd(board, BIN)
    n = (steps - steps0) & 0xFFFF
    assert n > 0, "STEPS did not grow"
    assert b == n & 0x3FF, "BIN != STEPS mod 1024 (SW[15] up?)"
    assert rd(board, GRAY) == gray(b)
    time.sleep(0.01)
    assert rd(board, STEPS) == steps, "steps continued with AUTO off"
    _restore(board)
