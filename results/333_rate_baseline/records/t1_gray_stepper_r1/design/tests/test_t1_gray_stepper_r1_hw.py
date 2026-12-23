"""Board bring-up tests for t1_gray_stepper_top (run with: pytest -m hw --hw-port P --hw-stamp HEX)."""
import sys
import time
from pathlib import Path

import pytest

DESIGN_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN_DIR))
for _p in [DESIGN_DIR, *DESIGN_DIR.parents]:
    if (_p / "shell").is_dir():
        sys.path.insert(0, str(_p))
        break

from model import Model  # noqa: E402
from shell.host import protocol as p  # noqa: E402
from shell.host.fpga_shell import FpgaShell  # noqa: E402

pytestmark = pytest.mark.hw

R_GRAY, R_BIN, R_CTRL, R_RATE, R_STEPS = 0, 1, 2, 3, 4


def rd(sh, off):
    return sh.read(p.WINDOW_BASE + off)


def wr(sh, off, val):
    sh.write(p.WINDOW_BASE + off, val)


def gray(b):
    return b ^ (b >> 1)


def _restore(sh):
    wr(sh, R_CTRL, 0)
    wr(sh, R_RATE, 250)
    wr(sh, R_BIN, 0)


@pytest.fixture(scope="module")
def board(request):
    sh = FpgaShell.open(request.config.getoption("--hw-port"), timeout_s=0.2)
    sh.hw_stamp = request.config.getoption("--hw-stamp")
    try:
        _restore(sh)
        yield sh
    finally:
        try:
            _restore(sh)
        finally:
            sh.port.close()


def test_design_id(board):
    assert board.read(p.REG_DESIGN_ID) == 0x47524159


def test_build_stamp(board):
    stamp = int(str(board.hw_stamp), 16)
    assert board.read(p.REG_BUILD_STAMP) == stamp


def test_reset_values(board):
    m = Model()
    _restore(board)
    for off in (R_GRAY, R_BIN, R_RATE):
        assert rd(board, off) == m.read_reg(off), f"register {off}"
    assert rd(board, R_CTRL) & 1 == m.read_reg(R_CTRL) & 1
    assert rd(board, R_CTRL) & ~0x101 == 0


def test_bin_write_and_gray(board):
    m = Model()
    for v in (0, 1, 0x3FF, 0x155, 0x2AA, 0x200, 0xFFFFFFFF, 0x400):
        wr(board, R_BIN, v)
        m.write_reg(R_BIN, v)
        assert rd(board, R_BIN) == m.read_reg(R_BIN) == v & 0x3FF
        assert rd(board, R_GRAY) == m.read_reg(R_GRAY) == gray(v & 0x3FF)
    wr(board, R_BIN, 0)


def test_ctrl_rate_fields(board):
    m = Model()
    wr(board, R_CTRL, 0)
    for v in (0xFFFF, 0x12345, 1, 0, 250):
        wr(board, R_RATE, v)
        m.write_reg(R_RATE, v)
        assert rd(board, R_RATE) == m.read_reg(R_RATE) == v & 0xFFFF
    # a CTRL write touches only bit 0; RATE is 0 or large enough that no step happens
    wr(board, R_RATE, 0)
    for v in (1, 0x100, 0x101, 0xFFFFFFFE, 0):
        wr(board, R_CTRL, v)
        assert rd(board, R_CTRL) & 1 == v & 1
        assert rd(board, R_CTRL) & ~0x101 == 0
    _restore(board)


def test_read_only_and_unmapped(board):
    wr(board, R_BIN, 0x2A)
    steps = rd(board, R_STEPS)
    wr(board, R_GRAY, 0x3FF)
    wr(board, R_STEPS, 0xFFFF)
    assert rd(board, R_GRAY) == gray(0x2A)
    assert rd(board, R_STEPS) == steps
    for o in (5, 6, 0x10, 0x40, 0x7F):
        assert rd(board, o) == 0
        wr(board, o, 0xFFFFFFFF)
        assert rd(board, o) == 0
    wr(board, R_BIN, 0)


def test_auto_steps_and_steps_counter(board):
    _restore(board)
    s0 = rd(board, R_STEPS)
    wr(board, R_RATE, 1)
    wr(board, R_CTRL, 1)
    time.sleep(0.1)
    wr(board, R_CTRL, 0)
    s1 = rd(board, R_STEPS)
    n = (s1 - s0) & 0xFFFF
    assert 20 <= n <= 150, f"{n} steps in about 0.1 s"
    m = Model()
    sw15 = (rd(board, R_CTRL) >> 8) & 1
    exp = (-n if sw15 else n) & 0x3FF
    m.write_reg(R_BIN, exp)
    assert rd(board, R_BIN) == m.read_reg(R_BIN)
    assert rd(board, R_GRAY) == m.read_reg(R_GRAY)
    assert rd(board, R_STEPS) == s1  # stopped
    _restore(board)


def test_rate_zero_stops(board):
    _restore(board)
    wr(board, R_RATE, 0)
    s0 = rd(board, R_STEPS)
    wr(board, R_CTRL, 1)
    time.sleep(0.05)
    assert rd(board, R_STEPS) == s0
    assert rd(board, R_BIN) == 0
    _restore(board)


def test_bin_write_keeps_steps(board):
    _restore(board)
    s0 = rd(board, R_STEPS)
    for v in (0x155, 0x3FF, 0):
        wr(board, R_BIN, v)
        assert rd(board, R_STEPS) == s0
    _restore(board)
