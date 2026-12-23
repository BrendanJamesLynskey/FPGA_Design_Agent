"""Board bring-up tests for t1_bcd_updown (run with: pytest -m hw --hw-port P --hw-stamp HEX).

Every answer is compared with the reference model (model.py). Buttons cannot be pressed by the host,
so the tests use shell writes; the manual button checks are in BRINGUP.md.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from model import Model  # noqa: E402
from shell.host import protocol as p  # noqa: E402
from shell.host.fpga_shell import FpgaShell  # noqa: E402

pytestmark = pytest.mark.hw

DESIGN_ID = 0x42434455  # "BCDU"
W = p.WINDOW_BASE


@pytest.fixture(scope="module")
def board(request):
    sh = FpgaShell.open(request.config.getoption("--hw-port"), timeout_s=0.2)
    sh.stamp = int(str(request.config.getoption("--hw-stamp")) or "0", 16)
    try:
        yield sh
    finally:
        try:
            sh.write(W + 0, 0)
            sh.write(W + 2, 0)
        finally:
            sh.port.close()


def _rd(sh, off):
    return sh.read(W + off)


def _wr(sh, off, v):
    sh.write(W + off, v)


def _clean(sh):
    _wr(sh, 0, 0)
    _wr(sh, 2, 0)


def test_design_id(board):
    assert board.read(p.REG_DESIGN_ID) == DESIGN_ID


def test_build_stamp(board):
    assert board.read(p.REG_BUILD_STAMP) == board.stamp


def test_reset_values(board):
    _clean(board)
    m = Model()
    m.reset()
    for off in (0, 1, 2):
        assert _rd(board, off) == m.read_reg(off)


def test_count_write_read(board):
    m = Model()
    for v in (0, 7, 42, 999, 1234, 5000, 9990, 9999):
        _wr(board, 0, v)
        m.write_reg(0, v)
        assert _rd(board, 0) == m.read_reg(0)
        assert _rd(board, 1) == m.read_reg(1)
    assert _rd(board, 1) == 0x9999
    _clean(board)


def test_count_out_of_range_ignored(board):
    m = Model()
    for bad in (10000, 10001, 0x3FFF, 0xFFFFFFFF):
        _wr(board, 0, 777)
        m.write_reg(0, 777)
        _wr(board, 0, bad)
        m.write_reg(0, bad)
        assert _rd(board, 0) == m.read_reg(0) == 777
    _clean(board)


def test_wraps_write_clears_count_write_keeps(board):
    _clean(board)
    for v in (0, 1, 0xFFFFFFFF):
        _wr(board, 2, v)
        assert _rd(board, 2) == 0
    _wr(board, 0, 1234)
    assert _rd(board, 2) == 0
    _clean(board)


def test_step_matches_switches(board):
    # SW[2:1] is set by hand; the reading must be one of 1, 2, 5, 10 (the model gives the same set).
    got = _rd(board, 3)
    allowed = {Model().read_reg(3)}
    for sw in (0, 2, 4, 6):
        m = Model()
        m.step({"SW": sw})
        allowed.add(m.read_reg(3))
    assert got in allowed


def test_readonly_and_unmapped(board):
    m = Model()
    _wr(board, 0, 4321)
    m.write_reg(0, 4321)
    step = _rd(board, 3)
    for off, v in ((1, 0xFFFF), (3, 7), (4, 0x55), (0x10, 1), (0x7F, 0xFFFFFFFF)):
        _wr(board, off, v)
    assert _rd(board, 0) == 4321
    assert _rd(board, 1) == m.read_reg(1)
    assert _rd(board, 3) == step
    for off in (4, 5, 0x10, 0x7F):
        assert _rd(board, off) == m.read_reg(off) == 0
    _clean(board)


def test_leave_reset_values(board):
    _clean(board)
    assert _rd(board, 0) == 0
    assert _rd(board, 2) == 0
    assert _rd(board, 1) == 0
