"""Board bring-up tests for t1_bcd_updown (run with pytest -m hw)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from model import Model  # noqa: E402
from shell.host import protocol as p  # noqa: E402
from shell.host.fpga_shell import FpgaShell  # noqa: E402

pytestmark = pytest.mark.hw

W = p.WINDOW_BASE


@pytest.fixture(scope="module")
def board(request):
    sh = FpgaShell.open(request.config.getoption("--hw-port"), timeout_s=0.2)
    sh.build_stamp_expected = request.config.getoption("--hw-stamp")
    try:
        yield sh
    finally:
        try:
            sh.write(W + 0, 0)
            sh.write(W + 2, 0)
        finally:
            sh.port.close()


def _model():
    m = Model()
    m.reset()
    m.step({"SW": 0})
    return m


def test_design_id_and_stamp(board):
    assert board.read(p.REG_DESIGN_ID) == 0x42434455  # "BCDU"
    stamp = board.build_stamp_expected
    if stamp:
        assert board.read(p.REG_BUILD_STAMP) == int(str(stamp), 16)


def test_count_write_read_and_bcd(board):
    m = _model()
    for v in (0, 1, 9, 10, 99, 100, 999, 1000, 1234, 5678, 9999, 0):
        board.write(W + 0, v)
        m.write_reg(0, v)
        assert board.read(W + 0) == m.read_reg(0)
        assert board.read(W + 1) == m.read_reg(1)
    assert board.read(W + 2) == m.read_reg(2) == 0


def test_out_of_range_write_ignored(board):
    m = _model()
    board.write(W + 0, 1234)
    m.write_reg(0, 1234)
    for bad in (10000, 10001, 16383, 0xFFFFFFFF):
        board.write(W + 0, bad)
        m.write_reg(0, bad)
        assert board.read(W + 0) == m.read_reg(0) == 1234
    board.write(W + 0, 0)


def test_wraps_clear_and_step(board):
    m = _model()
    board.write(W + 2, 0x5A)
    m.write_reg(2, 0x5A)
    assert board.read(W + 2) == m.read_reg(2) == 0
    # SW[2:1] = 00 per BRINGUP.md setup
    assert board.read(W + 3) == m.read_reg(3) == 1


def test_ro_writes_ignored(board):
    m = _model()
    board.write(W + 0, 4321)
    m.write_reg(0, 4321)
    for off in (1, 3):
        board.write(W + off, 0x1111)
        m.write_reg(off, 0x1111)
    assert board.read(W + 0) == m.read_reg(0)
    assert board.read(W + 1) == m.read_reg(1)
    assert board.read(W + 3) == m.read_reg(3)
    board.write(W + 0, 0)


def test_unmapped_reads_zero(board):
    m = _model()
    for off in (0x04, 0x05, 0x10, 0x40, 0x7F):
        assert board.read(W + off) == m.read_reg(off) == 0
        board.write(W + off, 0xDEADBEEF)
    assert board.read(W + 0) == 0


def test_leave_reset_values(board):
    board.write(W + 0, 0)
    board.write(W + 2, 0)
    assert board.read(W + 0) == 0
    assert board.read(W + 1) == 0
    assert board.read(W + 2) == 0
