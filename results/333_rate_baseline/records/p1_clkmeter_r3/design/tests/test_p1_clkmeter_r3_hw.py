"""Board bring-up tests over the JTAG register bus (run only with the board attached)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import hw_checks  # noqa: E402

pytestmark = pytest.mark.hw


def _bus(board):
    return board


def _rd(board, a):
    return board.rd(a) if hasattr(board, "rd") else board.read(a)


def _wr(board, a, v):
    return board.wr(a, v) if hasattr(board, "wr") else board.write(a, v)


def test_id_register(board):
    assert _rd(board, 0x00) == hw_checks.DESIGN_ID


def test_scratch(board):
    _wr(board, 0x08, 0xA5A55A5A)
    assert _rd(board, 0x08) == 0xA5A55A5A
    _wr(board, 0x08, 0)


def test_hw_checks(board):
    try:
        res = hw_checks.run(board)
    finally:
        hw_checks.restore(board)
    bad = [r for r in res if not r[1]]
    assert not bad, bad
