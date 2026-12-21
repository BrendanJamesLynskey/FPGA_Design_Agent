"""Board bring-up tests for the lift controller (run with: pytest -m hw --hw-port P --hw-stamp HEX)."""
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from shell.host import protocol as p
from shell.host.fpga_shell import FpgaShell
from model import Model

pytestmark = pytest.mark.hw

FLOOR, DIR, PENDING, STATE, MOVES = 0, 1, 2, 3, 4
IDLE, MOVING, DOOR = 0, 1, 2
DESIGN_ID = 0x454C4556  # "ELEV"
FLOOR_S = 1.5
DOOR_S = 2.0


def rd(sh, off):
    return sh.read(p.WINDOW_BASE + off)


def wr(sh, off, val):
    sh.write(p.WINDOW_BASE + off, val)


def wait_state(sh, want, timeout):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if rd(sh, STATE) == want:
            return time.time() - t0
    raise AssertionError("STATE never became %d within %.1f s" % (want, timeout))


def wait_idle(sh, timeout=15.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if rd(sh, STATE) == IDLE and rd(sh, PENDING) == 0:
            return
    raise AssertionError("lift did not go idle")


@pytest.fixture(scope="module")
def board(request):
    sh = FpgaShell.open(request.config.getoption("--hw-port"), timeout_s=0.2)
    sh.stamp = request.config.getoption("--hw-stamp")
    yield sh
    try:
        wait_idle(sh, 20.0)
    finally:
        sh.port.close()


def test_design_id(board):
    assert board.read(p.REG_DESIGN_ID) == DESIGN_ID
    ver = board.read(p.REG_SHELL_VERSION)
    assert ver >= 0x00010000
    stamp = board.stamp
    if stamp:
        assert board.read(p.REG_BUILD_STAMP) == int(str(stamp), 16)


def test_reset_values(board):
    m = Model()
    for off in range(5):
        assert rd(board, off) == m.read_reg(off), "reg %d" % off


def test_unmapped_reads_zero(board):
    for off in (5, 0x10, 0x7F):
        assert rd(board, off) == 0


def test_ro_write_ignored(board):
    m = Model()
    for off, val in [(FLOOR, 3), (DIR, 1), (STATE, 2), (MOVES, 0xFFFF), (5, 0xF), (0x10, 0xFFFFFFFF)]:
        try:
            wr(board, off, val)
        except Exception:
            pass  # a status error is acceptable, the value must not change
    for off in range(5):
        assert rd(board, off) == m.read_reg(off)


def test_same_floor_call_opens_door(board):
    wr(board, PENDING, 1)
    t = wait_state(board, DOOR, 1.0)
    assert rd(board, FLOOR) == 0
    # a call for the floor whose door is open is not latched
    wr(board, PENDING, 1)
    assert rd(board, PENDING) == 0
    assert rd(board, STATE) == DOOR
    dt = wait_state(board, IDLE, 4.0)
    assert 0.5 < dt + t < 3.0
    assert rd(board, MOVES) == 0


def test_call_floor_one(board):
    wr(board, PENDING, 2)
    assert rd(board, PENDING) in (0, 2)
    wait_state(board, MOVING, 1.0)
    assert rd(board, PENDING) == 2
    dt = wait_state(board, DOOR, 4.0)
    assert 0.5 < dt < 2.5
    assert rd(board, FLOOR) == 1
    assert rd(board, PENDING) == 0
    assert rd(board, MOVES) == 1
    wait_idle(board)
    assert rd(board, FLOOR) == 1


def test_return_to_floor_zero(board):
    wr(board, PENDING, 1)
    wait_state(board, MOVING, 1.0)
    wait_state(board, DOOR, 4.0)
    wait_idle(board)
    assert rd(board, FLOOR) == 0
    assert rd(board, DIR) == 1
    assert rd(board, MOVES) == 2
    assert rd(board, PENDING) == 0
