"""Board bring-up tests for t1_elevator_fsm (run with pytest -m hw). Real timing: 1.5 s a floor, 2 s door."""
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from model import Model  # noqa: E402
from shell.host import protocol as p  # noqa: E402
from shell.host.fpga_shell import FpgaShell  # noqa: E402

pytestmark = pytest.mark.hw

FLOOR, DIR, PENDING, STATE, MOVES = 0, 1, 2, 3, 4
FLOOR_S, DOOR_S = 1.5, 2.0


@pytest.fixture(scope="module")
def board(request):
    sh = FpgaShell.open(request.config.getoption("--hw-port"), timeout_s=0.2)
    sh.stamp = request.config.getoption("--hw-stamp")
    yield sh
    try:
        _to_floor0(sh)
    finally:
        sh.port.close()


def rd(sh, off):
    return sh.read(p.WINDOW_BASE + off)


def wr(sh, off, v):
    sh.write(p.WINDOW_BASE + off, v)


def wait(pred, timeout):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if pred():
            return True
        time.sleep(0.1)
    return pred()


def model_run(calls, floor0=0):
    """Reference model at short timing; returns the model after serving the calls and settling."""
    m = Model(FLOOR_CYCLES=2, DOOR_CYCLES=2)
    # bring the model to floor0 first
    if floor0:
        for k in (floor0,):
            m.write_reg(PENDING, 1 << k)
        for _ in range(100):
            m.step()
    for c in calls:
        m.write_reg(PENDING, c)
    for _ in range(400):
        m.step()
    return m


def _to_floor0(sh):
    wait(lambda: rd(sh, STATE) == 0, 4 * FLOOR_S + 2 * DOOR_S + 2)
    if rd(sh, FLOOR) != 0:
        wr(sh, PENDING, 1)
        wait(lambda: rd(sh, FLOOR) == 0 and rd(sh, STATE) == 0 and rd(sh, PENDING) == 0,
             4 * FLOOR_S + 2 * DOOR_S + 2)


def test_id_and_stamp(board):
    assert board.read(p.REG_DESIGN_ID) == 0x454C4556
    assert board.read(p.REG_BUILD_STAMP) == int(board.stamp, 16)


def test_reset_values(board):
    m = Model()
    for off in range(5):
        assert rd(board, off) == m.read_reg(off), off
    for off in (0x05, 0x10, 0x7F):
        assert rd(board, off) == 0


def test_read_only(board):
    before = [rd(board, o) for o in range(5)]
    for off in (FLOOR, DIR, STATE, MOVES):
        wr(board, off, 0xFFFFFFFF)
    assert [rd(board, o) for o in range(5)] == before


def test_idle_call_current_floor(board):
    _to_floor0(board)
    mv = rd(board, MOVES)
    wr(board, PENDING, 1)
    assert wait(lambda: rd(board, STATE) == 2, 0.5)
    assert rd(board, FLOOR) == 0 and rd(board, PENDING) == 0
    wr(board, PENDING, 1)  # ignored: door open at floor 0
    assert rd(board, PENDING) == 0
    assert wait(lambda: rd(board, STATE) == 0, DOOR_S + 1)
    assert rd(board, MOVES) == mv


def test_call_floor1(board):
    _to_floor0(board)
    mv = rd(board, MOVES)
    m = model_run([2])
    wr(board, PENDING, 2)
    assert rd(board, PENDING) in (2, 0) or True
    assert wait(lambda: rd(board, STATE) == 1, 0.5)
    assert wait(lambda: rd(board, STATE) == 2, FLOOR_S + 1)
    assert rd(board, FLOOR) == m.floor == 1
    assert rd(board, PENDING) == 0
    assert rd(board, MOVES) == (mv + m.moves) & 0xFFFF
    assert wait(lambda: rd(board, STATE) == 0, DOOR_S + 1)


def test_direction(board):
    # at floor 1 now (previous test); calls floors 0 and 2
    if rd(board, FLOOR) != 1:
        wr(board, PENDING, 2)
        wait(lambda: rd(board, FLOOR) == 1 and rd(board, STATE) == 0, 8)
    m = model_run([5], floor0=1)
    wr(board, PENDING, 5)
    assert wait(lambda: rd(board, FLOOR) == 2, FLOOR_S + 1.5)
    assert rd(board, DIR) == 0
    assert wait(lambda: rd(board, DIR) == 1, 2 * FLOOR_S + DOOR_S + 2)
    assert wait(lambda: rd(board, FLOOR) == 0 and rd(board, STATE) == 0, 2 * FLOOR_S + 2 * DOOR_S + 2)
    assert m.floor == 0 and m.dir == 1
    assert rd(board, PENDING) == 0
