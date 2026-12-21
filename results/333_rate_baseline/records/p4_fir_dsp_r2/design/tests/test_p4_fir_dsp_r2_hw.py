"""Board bring-up tests for p4_fir_dsp over the JTAG register bus (run only with the board)."""
import pytest

import hw_checks

pytestmark = pytest.mark.hw


def test_design_id(board):
    assert board.rd(0x000) == hw_checks.DESIGN_ID


def test_scratch(board):
    for v in (0, 0xFFFFFFFF, 0xA5A55A5A, 0x12345678):
        board.wr(0x008, v)
        assert board.rd(0x008) == v
    board.wr(0x008, 0)


def test_fir_checks(board):
    try:
        results = hw_checks.run(board)
    finally:
        hw_checks.restore(board)
    bad = [r for r in results if not r[1]]
    assert not bad, bad
