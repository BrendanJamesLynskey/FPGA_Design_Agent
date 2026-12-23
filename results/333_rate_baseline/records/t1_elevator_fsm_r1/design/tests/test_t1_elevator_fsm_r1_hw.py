"""Board bring-up tests for the lift controller (run with pytest -m hw). Order matters."""
import sys
import time
from pathlib import Path

import pytest

DESIGN_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN_DIR))

from shell.host import protocol as p  # noqa: E402
from shell.host.fpga_shell import FpgaShell  # noqa: E402
from model import Model  # noqa: E402

pytestmark = pytest.mark.hw

FLOOR, DIR, PENDING, STATE, MOVES = 0, 1, 2, 3, 4
IDLE, MOVING, DOOR = 0, 1, 2


@pytest.fixture(scope="module")
def board(request):
    sh = FpgaShell.open(request.config.getoption("--hw-port"), timeout_s=0.2)
    sh.hw_stamp = request.config.getoption("--hw-stamp")
    yield sh
    try:
        _restore(sh)
    finally:
        sh.port.close()


def rd(sh, off):
    return sh.read(p.WINDOW_BASE + off)


def wr(sh, off, v):
    sh.write(p.WINDOW_BASE + off, v)


def wait_state(sh, want, timeout_s):
    t0 = time.time()
    while time.time() - t0 < timeout_s:
        if rd(sh, STATE) == want:
            return True
    return False


def wait_idle(sh, timeout_s=15.0):
    t0 = time.time()
    while time.time() - t0 < timeout_s:
        if rd(sh, STATE) == IDLE and rd(sh, PENDING) == 0:
            return True
        time.sleep(0.1)
    return False


def _restore(sh):
    wait_idle(sh)
    if rd(sh, FLOOR) != 0:
        wr(sh, PENDING, 1)
        time.sleep(0.2)
        wait_idle(sh, 30.0)


def test_identity(board):
    ident = board.identify()
    assert ident["design_id"] == int.from_bytes(b"ELEV", "big")
    assert (ident["shell_version"] >> 16) == 1
    assert ident["build_stamp"] == int(str(board.hw_stamp), 16)


def test_reset_values(board):
    m = Model()
    m.reset()
    for off in range(5):
        assert rd(board, off) == m.read_reg(off), f"reg {off}"


def test_unmapped_and_ro_writes(board):
    for off in (5, 0x10, 0x7F):
        assert rd(board, off) == 0
    before = [rd(board, o) for o in range(5)]
    for off in (FLOOR, MOVES, 0x20):
        wr(board, off, 0xF)
    assert [rd(board, o) for o in range(5)] == before


def test_call_up_and_travel(board):
    m0 = rd(board, MOVES)
    wr(board, PENDING, 0b0010)
    assert wait_state(board, MOVING, 0.5)
    assert wait_state(board, DOOR, 2.5)
    assert rd(board, FLOOR) == 1
    assert rd(board, PENDING) == 0
    assert rd(board, MOVES) == m0 + 1
    assert rd(board, DIR) == 0
    assert wait_state(board, IDLE, 3.0)


def test_call_down_reverses(board):
    m0 = rd(board, MOVES)
    wr(board, PENDING, 0b0001)
    assert wait_state(board, MOVING, 0.5)
    assert rd(board, DIR) == 1
    assert wait_state(board, DOOR, 2.5)
    assert rd(board, FLOOR) == 0
    assert rd(board, MOVES) == m0 + 1
    assert wait_state(board, IDLE, 3.0)
    assert rd(board, DIR) == 1


def test_idle_call_at_floor_opens_door(board):
    fl, mv = rd(board, FLOOR), rd(board, MOVES)
    wr(board, PENDING, 1 << fl)
    assert wait_state(board, DOOR, 0.5)
    assert rd(board, FLOOR) == fl
    assert rd(board, MOVES) == mv
    assert wait_state(board, IDLE, 3.0)


def test_final_restore(board):
    _restore(board)
    assert rd(board, STATE) == IDLE
    assert rd(board, PENDING) == 0
    assert rd(board, FLOOR) == 0
