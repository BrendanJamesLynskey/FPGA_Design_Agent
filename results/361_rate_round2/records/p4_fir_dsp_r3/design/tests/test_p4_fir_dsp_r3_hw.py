"""Board bring-up tests (hardware): run the hw_checks over the board's register bus."""
import sys
from pathlib import Path

import pytest

DESIGN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN))

import hw_checks  # noqa: E402

pytestmark = pytest.mark.hw


def _bus(board):
    return getattr(board, "bus", board)


def test_id_register(board):
    assert _bus(board).rd(0x000) == hw_checks.DESIGN_ID


def test_scratch_readback(board):
    bus = _bus(board)
    bus.wr(0x008, 0xA5A55A5A)
    assert bus.rd(0x008) == 0xA5A55A5A
    bus.wr(0x008, 0)


def test_fir_checks(board):
    results = hw_checks.run(_bus(board))
    bad = [(n, d) for n, ok, d in results if not ok]
    assert not bad, bad
