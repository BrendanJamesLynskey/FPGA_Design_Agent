"""Board bring-up tests (need the board: marked hw)."""
import pytest

pytestmark = pytest.mark.hw

ID_REG, SEL, STATUS, B_DIV, GATE_LEN = 0x00, 0x10, 0x14, 0x18, 0x1C
FREQ_CTRL, FREQ_STATUS, FREQ_COUNT = 0x20, 0x24, 0x28
MUX_ERRS, SW_COUNT = 0x2C, 0x34


def _rd(board, a):
    f = getattr(board, "rd", None) or board.read
    return f(a)


def _wr(board, a, v):
    f = getattr(board, "wr", None) or board.write
    f(a, v)


def _wait(board, addr, mask, want, tries=2000):
    for _ in range(tries):
        if (_rd(board, addr) & mask) == want:
            return True
    return False


def test_design_id(board):
    assert _rd(board, ID_REG) == 0x20960001


def test_reset_values(board):
    assert _rd(board, B_DIV) == 1
    assert _rd(board, GATE_LEN) == 25000000
    assert _rd(board, SEL) == 0
    assert _rd(board, STATUS) == 0


def test_freq_clock_a(board):
    _wr(board, GATE_LEN, 2500)
    _wr(board, FREQ_CTRL, 1)
    assert _wait(board, FREQ_STATUS, 3, 2)
    assert abs(_rd(board, FREQ_COUNT) - 2500) <= 8
    _wr(board, GATE_LEN, 25000000)


def test_switch_and_count(board):
    c0 = _rd(board, SW_COUNT)
    _wr(board, SEL, 1)
    assert _wait(board, STATUS, 3, 2)
    _wr(board, SEL, 0)
    assert _wait(board, STATUS, 3, 0)
    assert _rd(board, SW_COUNT) - c0 == 2
    assert _rd(board, MUX_ERRS) == 0
