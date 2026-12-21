"""Board bring-up tests for t1_gray_stepper_top (run with: pytest -m hw --hw-port P --hw-stamp HEX).

Every answer is compared with the reference model (model.py). The design is left at its reset values.
"""
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from model import Model  # noqa: E402
from shell.host import protocol as p  # noqa: E402
from shell.host.fpga_shell import FpgaShell  # noqa: E402

pytestmark = pytest.mark.hw

GRAY, BIN, CTRL, RATE, STEPS = 0, 1, 2, 3, 4


def _wr(sh, off, v):
    sh.write(p.WINDOW_BASE + off, v)


def _rd(sh, off):
    return sh.read(p.WINDOW_BASE + off)


def _restore(sh):
    _wr(sh, CTRL, 0)
    _wr(sh, BIN, 0)
    _wr(sh, RATE, 250)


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


def test_identity(board):
    assert board.read(p.REG_DESIGN_ID) == 0x47524159  # "GRAY"
    assert board.read(p.REG_SHELL_VERSION) >> 16 == 1
    stamp = board.hw_stamp
    if stamp:
        assert board.read(p.REG_BUILD_STAMP) == int(str(stamp), 16)


def test_reset_values(board):
    _restore(board)
    m = Model()
    for off in (GRAY, BIN, RATE, STEPS):
        assert _rd(board, off) == m.read_reg(off), f"offset {off}"
    assert _rd(board, CTRL) & 1 == 0
    assert _rd(board, RATE) == 250


def test_bin_and_gray(board):
    m = Model()
    steps0 = _rd(board, STEPS)
    for v in (0x3FF, 0x155, 0x2AA, 0x200, 1, 0, 0x345):
        _wr(board, BIN, v)
        m.write_reg(1, v)
        assert _rd(board, BIN) == m.read_reg(1)
        assert _rd(board, GRAY) == m.read_reg(0)
    # upper bits of wdata are dropped
    _wr(board, BIN, 0xFFFFFC05)
    m.write_reg(1, 0xFFFFFC05)
    assert _rd(board, BIN) == m.read_reg(1) == 5
    assert _rd(board, GRAY) == m.read_reg(0)
    assert _rd(board, STEPS) == steps0  # BIN writes are not steps
    _wr(board, BIN, 0)


def test_ctrl_and_dir(board):
    m = Model()
    _wr(board, RATE, 0)  # no automatic steps while AUTO is set
    m.write_reg(3, 0)
    _wr(board, CTRL, 1)
    m.write_reg(2, 1)
    v = _rd(board, CTRL)
    assert v & 1 == 1
    assert v & ~0x101 == 0
    d0 = (v >> 8) & 1
    # DIR is read-only: writing bit 8 must not change it
    _wr(board, CTRL, 0x101 if not d0 else 0x001)
    v2 = _rd(board, CTRL)
    assert (v2 >> 8) & 1 == d0
    assert v2 & 1 == 1
    _wr(board, CTRL, 0xFFFFFFFE)
    v3 = _rd(board, CTRL)
    assert v3 & 1 == 0 and (v3 >> 8) & 1 == d0 and v3 & ~0x101 == 0
    _wr(board, CTRL, 0)
    _wr(board, RATE, 250)


def test_rate_readback(board):
    m = Model()
    for v in (0, 1, 0xABCD, 0xFFFF, 250):
        _wr(board, RATE, v)
        m.write_reg(3, v)
        assert _rd(board, RATE) == m.read_reg(3)
    _wr(board, RATE, 0x12345678)
    assert _rd(board, RATE) == 0x5678
    _wr(board, RATE, 250)


def test_ignored_writes(board):
    _wr(board, BIN, 7)
    s = _rd(board, STEPS)
    _wr(board, GRAY, 0x3FF)
    assert _rd(board, BIN) == 7
    assert _rd(board, GRAY) == 7 ^ (7 >> 1)
    _wr(board, STEPS, 0xFFFF)
    assert _rd(board, STEPS) == s
    for off in (5, 6, 0x10, 0x7F):
        assert _rd(board, off) == 0
        _wr(board, off, 0xFFFFFFFF)
        assert _rd(board, off) == 0
    assert _rd(board, BIN) == 7
    _wr(board, BIN, 0)


def test_auto_steps(board):
    """RATE=1 (1 ms/step) for ~50 ms: a few tens of steps, BIN follows STEPS in the SW[15] direction."""
    _wr(board, BIN, 0)
    _wr(board, RATE, 1)
    s0 = _rd(board, STEPS)
    d = (_rd(board, CTRL) >> 8) & 1
    _wr(board, CTRL, 1)
    time.sleep(0.05)
    _wr(board, CTRL, 0)
    s1 = _rd(board, STEPS)
    n = (s1 - s0) & 0xFFFF
    assert n > 5, f"only {n} automatic steps"
    assert n < 200, f"{n} steps in about 50 ms"
    b = _rd(board, BIN)
    m = Model()
    m.write_reg(1, 0)
    expected = (-n if d else n) & 0x3FF
    assert b == expected, f"BIN {b} expected {expected} after {n} steps (DIR {d})"
    assert _rd(board, GRAY) == b ^ (b >> 1)
    # AUTO off: no further steps
    s2 = _rd(board, STEPS)
    time.sleep(0.01)
    assert _rd(board, STEPS) == s2
    _restore(board)


def test_final_reset_values(board):
    _restore(board)
    assert _rd(board, CTRL) & 1 == 0
    assert _rd(board, BIN) == 0
    assert _rd(board, GRAY) == 0
    assert _rd(board, RATE) == 250
