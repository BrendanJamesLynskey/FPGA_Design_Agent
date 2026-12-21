"""Board bring-up tests (run only with the hardware marker)."""
import sys
from pathlib import Path

import pytest

DESIGN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN))

import hw_checks  # noqa: E402

pytestmark = pytest.mark.hw


def _results(board):
    return hw_checks.run(board)


def test_design_id(board):
    assert board.rd(0x0) == hw_checks.DESIGN_ID


def test_scratch(board):
    board.wr(0x8, 0xA5A55A5A)
    assert board.rd(0x8) == 0xA5A55A5A
    board.wr(0x8, 0)


def test_bring_up_checks(board):
    bad = [r for r in _results(board) if not r[1]]
    hw_checks.restore(board)
    assert not bad, str(bad)
