"""Board bring-up tests for p3_crc_engine (run on hardware over the JTAG register bus)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import hw_checks  # noqa: E402

pytestmark = pytest.mark.hw


def _results(board):
    return hw_checks.run(board)


def _named(board, prefix):
    sel = [r for r in _results(board) if r[0].startswith(prefix)]
    assert sel, "no checks named " + prefix
    bad = [r for r in sel if not r[1]]
    assert not bad, bad


def test_id_and_init(board):
    _named(board, "id_register")
    _named(board, "crc_after_init")
    _named(board, "ctrl_reads_zero")


def test_messages(board):
    _named(board, "crc_len")
    _named(board, "bytes_len")
    _named(board, "busy_len")


def test_tail_and_ro(board):
    _named(board, "push_n_len0")
    _named(board, "tail_len_mask")
    _named(board, "ro_ignored")
    _named(board, "unmapped_zero")
