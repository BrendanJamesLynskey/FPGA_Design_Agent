"""Board bring-up tests for t1_lfsr_dice, over the UART test shell (run with pytest -m hw)."""
import sys
import time
from pathlib import Path

import pytest

DESIGN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN))

from model import Model  # noqa: E402
from shell.host import protocol as p  # noqa: E402
from shell.host.fpga_shell import FpgaShell, ShellError  # noqa: E402

pytestmark = pytest.mark.hw

W = p.WINDOW_BASE
DESIGN_ID = int.from_bytes(b"DICE", "big")
MASK = {0: 0xFFFF, 1: 0xFFFF, 2: 0xFFFF, 3: 7, 4: 0xFFFF, 5: 0xFFFF, 6: 0xFFFF}


def _reset_values(sh):
    sh.write(W + 1, 0xACE1)   # SEED: state 0xACE1, ends any burst
    sh.write(W + 2, 0xB400)   # TAPS


@pytest.fixture(scope="module")
def board(request):
    sh = FpgaShell.open(request.config.getoption("--hw-port"), timeout_s=0.2)
    sh.stamp = int(str(request.config.getoption("--hw-stamp") or "0"), 16)
    try:
        yield sh
    finally:
        try:
            _reset_values(sh)
        finally:
            sh.port.close()


def _wait_idle(sh, timeout=1.0):
    t = time.time()
    while time.time() - t < timeout:
        if sh.read(W + 5) == 0:
            return
        time.sleep(0.01)
    raise AssertionError("STEP did not return to 0")


def test_identity(board):
    assert board.read(p.REG_DESIGN_ID) == DESIGN_ID
    assert board.read(p.REG_BUILD_STAMP) == board.stamp


def test_scratch(board):
    assert board.scratch_test()
    board.write(p.REG_SCRATCH, 0)


def test_reset_values_and_unmapped(board):
    _reset_values(board)
    m = Model()
    for off in range(7):
        if off in (3, 4, 6):
            continue  # depend on rolls since reset (button); checked below for bounds
        assert board.read(W + off) == m.read_reg(off), f"reg {off}"
    assert board.read(W + 3) <= 6
    assert board.read(W + 4) & ~0xFFFF == 0
    for off in (7, 0x10, 0x7F):
        assert board.read(W + off) == 0


def test_seed_zero_and_ro_writes(board):
    board.write(W + 1, 0)
    assert board.read(W + 0) == 1
    assert board.read(W + 1) == 0
    ro = {off: board.read(W + off) for off in (3, 4, 6)}
    for off in (0, 3, 4, 6, 7, 0x20):
        board.write(W + off, 0xFFFF)
    assert board.read(W + 0) == 1
    for off, v in ro.items():
        assert board.read(W + off) == v
    _reset_values(board)


@pytest.mark.parametrize("taps,seed,n", [(0xB400, 0xACE1, 1), (0xB400, 0x1234, 37), (0x1234, 0x2469, 100),
                                         (0xB400, 0x8000, 100)])
def test_burst_matches_model(board, taps, seed, n):
    ro = {off: board.read(W + off) for off in (3, 4, 6)}
    board.write(W + 2, taps)
    board.write(W + 1, seed)
    board.write(W + 5, n)
    _wait_idle(board)
    m = Model()
    m.write_reg(2, taps)
    m.write_reg(1, seed)
    m.write_reg(5, n)
    for _ in range(n):
        m.step({"CPU_RESETN": 1, "BTNC": 0})
    assert board.read(W + 0) == m.read_reg(0)
    assert board.read(W + 0) != 0
    for off, v in ro.items():
        assert board.read(W + off) == v, f"reg {off} changed by a burst"
    _reset_values(board)


def test_seed_ends_burst(board):
    board.write(W + 5, 60000)
    board.write(W + 1, 0x1234)
    assert board.read(W + 5) == 0
    assert board.read(W + 0) == 0x1234
    _reset_values(board)


def test_leave_reset_values(board):
    _reset_values(board)
    assert board.read(W + 0) == 0xACE1
    assert board.read(W + 1) == 0xACE1
    assert board.read(W + 2) == 0xB400
    assert board.read(W + 5) == 0
