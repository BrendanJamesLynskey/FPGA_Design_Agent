"""Board bring-up tests for t1_lfsr_dice, over the test shell UART (pytest -m hw)."""
import sys
import time
from pathlib import Path

import pytest

DESIGN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN))

from model import Model  # noqa: E402
from shell.host import protocol as p  # noqa: E402
from shell.host.fpga_shell import FpgaShell  # noqa: E402

pytestmark = pytest.mark.hw

BASE = p.WINDOW_BASE
STATE, SEED, TAPS, ROLL, HIST, STEP, ROLLS = range(7)
DESIGN_ID = 0x44494345  # "DICE"


def _restore(sh):
    sh.write(BASE + SEED, 0xACE1)  # also ends any burst
    sh.write(BASE + TAPS, 0xB400)


@pytest.fixture(scope="module")
def board(request):
    sh = FpgaShell.open(request.config.getoption("--hw-port"), timeout_s=0.2)
    sh.retries = 3
    sh._stamp = request.config.getoption("--hw-stamp")
    try:
        yield sh
    finally:
        try:
            _restore(sh)
        finally:
            sh.port.close()


def _w(sh, m, off, val):
    sh.write(BASE + off, val)
    m.write_reg(off, val)


def _wait_idle(sh, tries=50):
    for _ in range(tries):
        if sh.read(BASE + STEP) == 0:
            return
        time.sleep(0.01)
    raise AssertionError("burst did not finish")


def test_design_id(board):
    ident = board.identify()
    assert ident["design_id"] == DESIGN_ID, hex(ident["design_id"])
    assert ident["shell_version"] >= 0x00010001
    stamp = board._stamp
    if stamp is not None and str(stamp) != "":
        assert ident["build_stamp"] == int(str(stamp), 16)


def test_reset_values(board):
    _restore(board)
    m = Model()
    for off in range(7):
        assert board.read(BASE + off) == m.read_reg(off), f"reg {off}"


def test_unmapped_read_zero(board):
    for off in (0x07, 0x08, 0x10, 0x7F):
        assert board.read(BASE + off) == 0, hex(off)


def test_step_burst(board):
    _restore(board)
    m = Model()
    _w(board, m, STEP, 100)
    time.sleep(0.01)
    _wait_idle(board)
    for _ in range(0):
        pass
    m.left = 0
    s = 0xACE1
    for _ in range(100):
        m._step_lfsr()
    assert board.read(BASE + STATE) == m.read_reg(STATE)
    assert board.read(BASE + STEP) == 0
    assert board.read(BASE + ROLL) == 0
    assert board.read(BASE + ROLLS) == 0
    assert board.read(BASE + HIST) == 0
    _restore(board)


def test_seed_taps_write(board):
    _restore(board)
    m = Model()
    _w(board, m, SEED, 0)
    assert board.read(BASE + SEED) == m.read_reg(SEED)
    assert board.read(BASE + STATE) == 1 == m.read_reg(STATE)
    _w(board, m, TAPS, 0x0F01)
    assert board.read(BASE + TAPS) == 0x0F01
    _w(board, m, TAPS, 0xB400)
    _w(board, m, SEED, 0xBEEF)
    assert board.read(BASE + STATE) == 0xBEEF
    _w(board, m, STEP, 5)
    time.sleep(0.01)
    _wait_idle(board)
    for _ in range(0):
        pass
    m.left = 0
    s = 0xBEEF
    m.s = s
    for _ in range(5):
        m._step_lfsr()
    assert board.read(BASE + STATE) == m.read_reg(STATE)
    _restore(board)


def test_zero_guard(board):
    _restore(board)
    sh = board
    sh.write(BASE + TAPS, 1)
    sh.write(BASE + SEED, 3)  # (3>>1)^1 = 0 -> 1
    sh.write(BASE + STEP, 1)
    _wait_idle(sh)
    assert sh.read(BASE + STATE) == 1
    _restore(sh)


def test_ro_writes_ignored(board):
    _restore(board)
    before = [board.read(BASE + o) for o in range(7)]
    for off, val in ((STATE, 0x1234), (ROLL, 5), (HIST, 0xFFFF), (ROLLS, 0x77), (0x07, 1), (0x7F, 3)):
        board.write(BASE + off, val)
    after = [board.read(BASE + o) for o in range(7)]
    assert before == after


def test_idle_after(board):
    _restore(board)
    m = Model()
    for off in range(7):
        assert board.read(BASE + off) == m.read_reg(off)
