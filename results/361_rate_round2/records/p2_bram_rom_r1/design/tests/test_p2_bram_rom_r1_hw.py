"""Board bring-up tests (need the board and an approved programming)."""
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[1]))
for _p in HERE.parents:
    if (_p / "flow").is_dir():
        sys.path.insert(0, str(_p))
        break

import hw_checks  # noqa: E402

pytestmark = pytest.mark.hw


def _results(board, prefix):
    res = [r for r in hw_checks.run(board) if r[0].startswith(prefix)]
    assert res, "no check named " + prefix
    bad = [r for r in res if not r[1]]
    assert not bad, bad


def test_id_and_reset_values(board):
    _results(board, "ID")
    _results(board, "MARCH_")


def test_rom_and_ram(board):
    _results(board, "ROM")
    _results(board, "RAM")


def test_march_runs(board):
    _results(board, "pass1")
    _results(board, "fault run")
