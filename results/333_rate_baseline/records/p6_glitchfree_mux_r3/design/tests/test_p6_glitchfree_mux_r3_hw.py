"""Board bring-up tests over the JTAG register bus (run only with hardware)."""
import pytest

pytestmark = pytest.mark.hw

GATE_DEFAULT = 25000000


def test_id(board):
    assert board.read(0x000) == 0x20960001


def test_scratch(board):
    board.write(0x008, 0xA5A55A5A)
    assert board.read(0x008) == 0xA5A55A5A
    board.write(0x008, 0)


def test_b_div_and_gate_len(board):
    assert board.read(0x018) == 1
    board.write(0x01C, 0)
    assert board.read(0x01C) == 1000
    board.write(0x01C, GATE_DEFAULT)
    assert board.read(0x01C) == GATE_DEFAULT


def test_mux_errs_zero(board):
    assert board.read(0x02C) == 0
