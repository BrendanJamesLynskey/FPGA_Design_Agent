"""Board bring-up tests for t1_debounce_bank (run with pytest -m hw).

All switches at 0 and BTNC released: the clean levels stay 0, so the model's
reset state is the expected state. Registers are compared with model.py.
"""
import sys
from pathlib import Path

import pytest

DESIGN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN))

from model import Model  # noqa: E402
from shell.host import protocol as p  # noqa: E402
from shell.host.fpga_shell import FpgaShell  # noqa: E402

pytestmark = pytest.mark.hw

B = p.WINDOW_BASE


def _restore(sh):
    sh.write(B + 2, 0xFFFF)
    sh.write(B + 3, 0x0000)
    sh.write(B + 1, 0xFFFF)
    for off in range(4, 8):
        sh.write(B + off, 0)


@pytest.fixture(scope="module")
def board(request):
    sh = FpgaShell.open(request.config.getoption("--hw-port"), timeout_s=0.2)
    sh.hw_stamp = request.config.getoption("--hw-stamp")
    try:
        yield sh
    finally:
        try:
            _restore(sh)
        finally:
            sh.port.close()


@pytest.fixture()
def model():
    return Model()


def test_design_id_and_stamp(board):
    assert board.read(p.REG_DESIGN_ID) == 0x44424E4B
    stamp = board.hw_stamp
    if stamp:
        assert board.read(p.REG_BUILD_STAMP) == int(str(stamp), 16)


def test_reset_values(board, model):
    _restore(board)
    for off in range(8):
        assert board.read(B + off) == model.read_reg(off), "offset %d" % off


def test_rise_fall_en_readback(board, model):
    for off, val in ((2, 0x5AA5), (3, 0xA55A)):
        board.write(B + off, val)
        model.write_reg(off, val)
        assert board.read(B + off) == model.read_reg(off) == val
    _restore(board)
    model.reset()
    assert board.read(B + 2) == 0xFFFF
    assert board.read(B + 3) == 0


def test_edges_zero_write_and_count_clear(board, model):
    _restore(board)
    board.write(B + 1, 0)
    model.write_reg(1, 0)
    assert board.read(B + 1) == model.read_reg(1)
    for off in range(4, 8):
        board.write(B + off, 0xFFFFFFFF)
        model.write_reg(off, 0xFFFFFFFF)
        assert board.read(B + off) == model.read_reg(off) == 0
    assert board.read(B + 1) == model.read_reg(1)


def test_unmapped_and_readonly(board, model):
    for off in (0x08, 0x09, 0x0F, 0x10, 0x44, 0x7F):
        assert board.read(B + off) == 0
        board.write(B + off, 0xFFFFFFFF)
        assert board.read(B + off) == 0
    # a write to LEVEL is ignored
    board.write(B + 0, 0xFFFF)
    assert board.read(B + 0) == model.read_reg(0)
    for off in range(8):
        assert board.read(B + off) == model.read_reg(off)


def test_leave_reset_values(board, model):
    _restore(board)
    for off in range(8):
        assert board.read(B + off) == model.read_reg(off)
