import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import hw_checks  # noqa: E402

pytestmark = pytest.mark.hw


def _results(board):
    return hw_checks.run(board)


def _check(board, names):
    res = [r for r in _results(board) if r[0] in names]
    assert res, f"no result for {names}"
    bad = [r for r in res if not r[1]]
    assert not bad, bad


def test_id_register(board):
    assert board.rd(0x000) == hw_checks.DESIGN_ID


def test_reset_state(board):
    _check(board, {"clear_status_zero", "ctrl_reads_0", "pop_empty_0"})


def test_filter_matches_model(board):
    _check(board, {"impulse_idle", "impulse_match", "samples_done_40",
                   "chunks_idle", "chunks_match", "sat_count", "samples_done"})


def test_status_and_final_clear(board):
    _check(board, {"status_in_count", "final_clear"})
