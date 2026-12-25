"""Board bring-up tests for t1_sync_fifo_regs: every answer is compared with model.Model."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from model import Model  # noqa: E402
from shell.host import protocol as p  # noqa: E402
from shell.host.fpga_shell import FpgaShell  # noqa: E402

pytestmark = pytest.mark.hw

W = p.WINDOW_BASE
DESIGN_ID = 0x4649464F


def _restore(sh):
    for _ in range(17):
        sh.read(W + 1)
    sh.write(W + 4, 0x300)
    sh.write(W + 5, 12)


class Env:
    def __init__(self, sh, stamp):
        self.sh = sh
        self.stamp = stamp
        self.m = Model()

    def fresh(self):
        _restore(self.sh)
        self.m.reset()

    def rd(self, off):
        exp = self.m.read_reg(off)
        got = self.sh.read(W + off)
        assert got == exp, f"offset {off:#x}: got {got:#x}, expected {exp:#x}"
        return got

    def wr(self, off, val):
        self.m.write_reg(off, val)
        self.sh.write(W + off, val)


@pytest.fixture(scope="module")
def board(request):
    port = request.config.getoption("--hw-port")
    stamp = int(str(request.config.getoption("--hw-stamp")), 16)
    sh = FpgaShell.open(port, timeout_s=0.2)
    env = Env(sh, stamp)
    yield env
    try:
        _restore(sh)
    finally:
        sh.port.close()


def test_design_id_and_stamp(board):
    assert board.sh.read(p.REG_DESIGN_ID) == DESIGN_ID
    assert board.sh.read(p.REG_BUILD_STAMP) == board.stamp


def test_reset_values(board):
    board.fresh()
    for off in (3, 4, 5, 2):
        board.rd(off)
    assert board.sh.read(W + 5) == 12


def test_push_pop_order(board):
    board.fresh()
    for b in (0x11, 0x22, 0x33, 0xFE):
        board.wr(0, b)
    assert board.rd(3) == 4
    assert board.rd(2) == 0x11
    for exp in (0x11, 0x22, 0x33, 0xFE):
        assert board.rd(1) == exp
    assert board.rd(3) == 0
    board.rd(4)


def test_af_thresh(board):
    board.fresh()
    for v in (0, 3, 12, 16, 17, 31):
        board.wr(5, v)
        assert board.rd(5) == v
    board.wr(5, 0xFFFFFFE3)
    assert board.rd(5) == 3
    for T in (0, 3, 5, 6, 31):
        board.wr(5, T)
        for _ in range(5):
            board.wr(0, 0x55)
        board.rd(4)
        for _ in range(5):
            board.rd(1)
    board.fresh()


def test_overflow_and_leds_full(board):
    board.fresh()
    for i in range(17):
        board.wr(0, i)
    assert board.rd(3) == 16
    assert board.rd(4) & 0x302 == 0x302
    board.wr(4, 0x200)
    assert board.rd(4) & 0x100
    board.wr(4, 0x100)
    assert not board.rd(4) & 0x100
    for _ in range(16):
        board.rd(1)
    board.rd(3)
    board.fresh()


def test_underflow(board):
    board.fresh()
    assert board.rd(1) == 0
    assert board.rd(4) & 0x200
    board.wr(4, 0x100)
    assert board.rd(4) & 0x200
    board.wr(4, 0x200)
    assert not board.rd(4) & 0x200
    board.fresh()


def test_unmapped_reads(board):
    board.fresh()
    for off in (0, 6, 7, 0x20, 0x7F):
        assert board.rd(off) == 0
    board.fresh()
