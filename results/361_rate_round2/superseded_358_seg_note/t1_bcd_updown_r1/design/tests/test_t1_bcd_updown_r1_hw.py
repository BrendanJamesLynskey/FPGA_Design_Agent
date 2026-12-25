"""Board bring-up tests for t1_bcd_updown over the test shell (run with pytest -m hw)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from model import Model  # noqa: E402
from shell.host import protocol as p  # noqa: E402
from shell.host.fpga_shell import FpgaShell, ShellError  # noqa: E402

pytestmark = pytest.mark.hw

DESIGN_ID = 0x42434455  # "BCDU"
COUNT = p.WINDOW_BASE + 0
BCD = p.WINDOW_BASE + 1
WRAPS = p.WINDOW_BASE + 2
STEP = p.WINDOW_BASE + 3


@pytest.fixture(scope="module")
def board(request):
    sh = FpgaShell.open(request.config.getoption("--hw-port"), timeout_s=0.2)
    sh.hw_stamp = request.config.getoption("--hw-stamp")
    try:
        sh.write(COUNT, 0)
        sh.write(WRAPS, 0)
        yield sh
    finally:
        try:
            sh.write(COUNT, 0)
            sh.write(WRAPS, 0)
        finally:
            sh.port.close()


def test_design_id(board):
    assert board.read(p.REG_DESIGN_ID) == DESIGN_ID


def test_build_stamp(board):
    stamp = board.hw_stamp
    assert board.read(p.REG_BUILD_STAMP) == int(str(stamp), 16)


def test_reset_values(board):
    board.write(COUNT, 0)
    board.write(WRAPS, 0)
    m = Model()
    for off, addr in ((0, COUNT), (1, BCD), (2, WRAPS)):
        assert board.read(addr) == m.read_reg(off)


def test_count_write_and_bcd(board):
    m = Model()
    for v in (1, 9, 10, 99, 100, 1234, 9999, 4321):
        board.write(COUNT, v)
        m.write_reg(0, v)
        assert board.read(COUNT) == m.read_reg(0)
        assert board.read(BCD) == m.read_reg(1)
    board.write(COUNT, 0)


def test_count_write_out_of_range_ignored(board):
    m = Model()
    board.write(COUNT, 1234)
    m.write_reg(0, 1234)
    for bad in (10000, 10001, 0xFFFF, 0xFFFFFFFF):
        board.write(COUNT, bad)
        m.write_reg(0, bad)
        assert board.read(COUNT) == m.read_reg(0) == 1234
    board.write(COUNT, 0)


def test_wraps_write_clears(board):
    board.write(WRAPS, 0x5A)
    assert board.read(WRAPS) == 0
    board.write(WRAPS, 0)


def test_step_valid(board):
    # the switches are set by the tester; the step must be one of the four values
    assert board.read(STEP) in (1, 2, 5, 10)


def test_ro_and_unmapped_ignored(board):
    m = Model()
    board.write(COUNT, 4321)
    m.write_reg(0, 4321)
    for off in (1, 3):
        board.write(p.WINDOW_BASE + off, 0xFFFF)
    assert board.read(COUNT) == 4321
    assert board.read(BCD) == m.read_reg(1)
    for off in (4, 0x10, 0x7F):
        board.write(p.WINDOW_BASE + off, 0xFFFFFFFF)
        assert board.read(p.WINDOW_BASE + off) == 0
    board.write(COUNT, 0)


def test_restore_reset_values(board):
    board.write(COUNT, 0)
    board.write(WRAPS, 0)
    assert board.read(COUNT) == 0
    assert board.read(BCD) == 0
    assert board.read(WRAPS) == 0
