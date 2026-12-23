"""Board bring-up tests for the byte FIFO behind the test shell (run with pytest -m hw)."""
import sys
import time
from pathlib import Path

import pytest

DESIGN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN))

from model import Model  # noqa: E402

pytestmark = pytest.mark.hw

PUSH, POP, HEAD, LEVEL, FLAGS, AF = range(6)
DESIGN_ID = 0x4649464F  # "FIFO"


@pytest.fixture(scope="module")
def board(request):
    from shell.host.fpga_shell import FpgaShell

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


def _rd(sh, off):
    from shell.host import protocol as p
    return sh.read(p.WINDOW_BASE + off)


def _wr(sh, off, val):
    from shell.host import protocol as p
    sh.write(p.WINDOW_BASE + off, val)


def _restore(sh):
    n = 0
    while _rd(sh, LEVEL) and n < 40:
        _rd(sh, POP)
        n += 1
    _wr(sh, FLAGS, 0x300)
    _wr(sh, AF, 12)


def _rd_cmp(sh, m, off):
    exp = m.read_reg(off)
    got = _rd(sh, off)
    assert got == exp, f"reg {off}: got {got:#x} expected {exp:#x}"
    return got


def _wr_cmp(sh, m, off, val):
    _wr(sh, off, val)
    m.write_reg(off, val)


def _leds_ok(m):
    # LED bar cannot be read over the shell; level is checked through LEVEL.
    return (1 << len(m.q)) - 1


def test_design_id(board):
    from shell.host import protocol as p
    assert board.read(p.REG_DESIGN_ID) == DESIGN_ID


def test_build_stamp(board):
    from shell.host import protocol as p
    assert board.read(p.REG_BUILD_STAMP) == int(board.hw_stamp, 16)


def test_reset_values(board):
    _restore(board)
    m = Model()
    for off in (LEVEL, FLAGS, AF, HEAD):
        _rd_cmp(board, m, off)
    assert _rd(board, FLAGS) == 1
    assert _rd(board, AF) == 12


def test_push_pop_order(board):
    m = Model()
    data = [0x11, 0xA5, 0x00, 0xFF, 0x5A]
    for i, d in enumerate(data):
        _wr_cmp(board, m, PUSH, d)
        assert _rd_cmp(board, m, LEVEL) == i + 1
    assert _rd_cmp(board, m, HEAD) == data[0]
    _rd_cmp(board, m, FLAGS)
    for d in data:
        assert _rd_cmp(board, m, POP) == d
    assert _rd_cmp(board, m, LEVEL) == 0
    assert _rd(board, FLAGS) == 1


def test_af_threshold(board):
    m = Model()
    _wr_cmp(board, m, AF, 3)
    assert _rd_cmp(board, m, AF) == 3
    for i in range(5):
        _wr_cmp(board, m, PUSH, i)
        f = _rd_cmp(board, m, FLAGS)
        assert ((f >> 2) & 1) == (1 if i + 1 >= 3 else 0)
    for _ in range(5):
        _rd_cmp(board, m, POP)
    _wr_cmp(board, m, AF, 12)
    assert _rd_cmp(board, m, AF) == 12


def test_overflow_underflow(board):
    m = Model()
    _rd_cmp(board, m, POP)  # empty pop sets UNDERFLOW
    assert _rd_cmp(board, m, FLAGS) & 0x200
    _wr_cmp(board, m, FLAGS, 0x200)
    assert _rd_cmp(board, m, FLAGS) == 1
    for i in range(17):
        _wr_cmp(board, m, PUSH, i)
    f = _rd_cmp(board, m, FLAGS)
    assert f & 0x100 and f & 2
    assert _rd_cmp(board, m, LEVEL) == 16
    _wr_cmp(board, m, FLAGS, 0x100)
    assert not (_rd_cmp(board, m, FLAGS) & 0x100)
    for i in range(16):
        assert _rd_cmp(board, m, POP) == i
    assert _rd_cmp(board, m, FLAGS) == 1


def test_leave_reset_state(board):
    _restore(board)
    assert _rd(board, LEVEL) == 0
    assert _rd(board, FLAGS) == 1
    assert _rd(board, AF) == 12
