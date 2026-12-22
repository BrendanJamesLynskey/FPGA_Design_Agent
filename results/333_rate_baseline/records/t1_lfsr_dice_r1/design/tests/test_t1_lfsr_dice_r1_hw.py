"""Board bring-up tests for t1_lfsr_dice (pytest -m hw, over the USB-UART test shell)."""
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

STATE, SEED, TAPS, ROLL, HISTORY, STEP, ROLLS = range(7)
BASE = p.WINDOW_BASE


@pytest.fixture(scope="module")
def board(request):
    sh = FpgaShell.open(request.config.getoption("--hw-port"), timeout_s=0.2)
    sh.retries = 3
    sh.stamp = int(str(request.config.getoption("--hw-stamp")), 16)
    try:
        yield sh
    finally:
        try:
            sh.write(BASE + TAPS, 0xB400)
            sh.write(BASE + SEED, 0xACE1)
        except Exception:
            pass
        sh.port.close()


def rd(sh, off):
    return sh.read(BASE + off)


def wr(sh, off, v):
    sh.write(BASE + off, v)


def run_burst(sh, m, n):
    wr(sh, STEP, n)
    m.write_reg(STEP, n)
    for _ in range(n + 4):
        m.step()
    deadline = time.time() + 5
    while rd(sh, STEP) != 0 and time.time() < deadline:
        pass


def test_design_id(board):
    assert board.read(p.REG_DESIGN_ID) == 0x44494345  # "DICE"


def test_build_stamp(board):
    assert board.read(p.REG_BUILD_STAMP) == board.stamp


def test_reset_values(board):
    m = Model()
    wr(board, SEED, 0xACE1)
    wr(board, TAPS, 0xB400)
    for off in (STATE, SEED, TAPS, STEP, 7, 0x7F):
        assert rd(board, off) == m.read_reg(off), f"offset {off:#x}"
    assert rd(board, STATE) == 0xACE1
    assert rd(board, TAPS) == 0xB400


def test_seed_and_step(board):
    m = Model()
    for seed in (0x1234, 0, 0xFFFF, 0xACE1):
        wr(board, SEED, seed)
        m.write_reg(SEED, seed)
        assert rd(board, STATE) == m.read_reg(STATE)
        assert rd(board, STATE) != 0
    for n in (1, 7, 1000):
        run_burst(board, m, n)
        assert rd(board, STEP) == 0
        assert rd(board, STATE) == m.read_reg(STATE), f"burst {n}"
    for off in (ROLL, HISTORY, ROLLS):
        assert rd(board, off) == m.read_reg(off)
    wr(board, SEED, 0xACE1)


def test_taps_write(board):
    wr(board, TAPS, 0xFFFFC0DE)
    assert rd(board, TAPS) == 0xC0DE
    wr(board, TAPS, 0xB400)
    assert rd(board, TAPS) == 0xB400


def test_ro_write_ignored(board):
    wr(board, SEED, 0xACE1)
    m = Model()
    before = {o: rd(board, o) for o in (STATE, ROLL, HISTORY, ROLLS)}
    for off, v in ((STATE, 0xBEEF), (ROLL, 5), (HISTORY, 0xFFFF), (ROLLS, 0x1234),
                   (7, 0xFFFF), (0x40, 1), (0x7F, 1)):
        wr(board, off, v)
    for o, v in before.items():
        assert rd(board, o) == v
    for off in (7, 0x10, 0x7F):
        assert rd(board, off) == 0
    assert rd(board, STATE) == m.read_reg(STATE) or before[ROLLS] != 0


def test_manual_button_roll(board):
    start = rd(board, ROLLS)
    print("Press BTNC once within 10 s")
    deadline = time.time() + 10
    while rd(board, ROLLS) == start and time.time() < deadline:
        time.sleep(0.05)
    if rd(board, ROLLS) == start:
        pytest.skip("BTNC not pressed")
    time.sleep(0.3)
    state, roll = rd(board, STATE), rd(board, ROLL)
    assert rd(board, ROLLS) == start + 1, "more than one roll from one press"
    assert 1 <= roll <= 6
    assert roll == state % 6 + 1
    assert rd(board, HISTORY) & 0xF == roll
    m = Model()
    m.state, m.roll = state, roll
    assert m.read_reg(ROLL) == roll
