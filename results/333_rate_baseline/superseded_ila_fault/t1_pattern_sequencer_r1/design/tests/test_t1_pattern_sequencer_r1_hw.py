"""Board bring-up tests for t1_pattern_sequencer (run with pytest -m hw)."""
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from model import Model  # noqa: E402
from shell.host import protocol as p  # noqa: E402
from shell.host.fpga_shell import FpgaShell  # noqa: E402

pytestmark = pytest.mark.hw

B = p.WINDOW_BASE
CTRL, LENGTH, INDEX, STATUS, LOOPS, ENTRY0 = 0, 1, 2, 3, 4, 0x10
DESIGN_ID = 0x50534551  # "PSEQ"


def _restore(sh):
    sh.write(B + CTRL, 0)
    sh.write(B + LENGTH, 4)
    for i in range(16):
        sh.write(B + ENTRY0 + i, 0)


@pytest.fixture(scope="module")
def board(request):
    sh = FpgaShell.open(request.config.getoption("--hw-port"), timeout_s=0.2)
    sh.retries = 3
    try:
        yield sh
    finally:
        try:
            _restore(sh)
        finally:
            sh.port.close()


def rd(sh, off):
    return sh.read(B + off)


def wr(sh, off, val):
    sh.write(B + off, val)


def test_design_id(board):
    assert board.read(p.REG_DESIGN_ID) == DESIGN_ID


def test_build_stamp(request, board):
    stamp = int(request.config.getoption("--hw-stamp"), 16)
    assert board.read(p.REG_BUILD_STAMP) == stamp


def test_reset_values(board):
    _restore(board)
    m = Model()
    for off in (CTRL, LENGTH, INDEX, STATUS, LOOPS):
        assert rd(board, off) == m.read_reg(off), f"offset {off}"
    for i in range(16):
        assert rd(board, ENTRY0 + i) == 0


def test_length_rules(board):
    m = Model()
    for v in (1, 16, 7, 0, 17, 31, 18):
        wr(board, LENGTH, v)
        m.write_reg(LENGTH, v)
        assert rd(board, LENGTH) == m.read_reg(LENGTH), f"after write {v}"
    wr(board, LENGTH, 4)


def test_entry_readback_and_unmapped(board):
    m = Model()
    vals = {0: (0xFFFF, 255), 1: (0x0001, 0), 7: (0x5A5A, 17), 15: (0x8000, 1)}
    for i, (pat, dur) in vals.items():
        v = pat | (dur << 16) | 0xAB000000
        wr(board, ENTRY0 + i, v)
        m.write_reg(ENTRY0 + i, v)
    for i in range(16):
        assert rd(board, ENTRY0 + i) == m.read_reg(ENTRY0 + i), f"entry {i}"
    for off in (0x05, 0x0F, 0x20, 0x7F):
        assert rd(board, off) == 0
        wr(board, off, 0xFFFFFFFF)
        assert rd(board, off) == 0
    wr(board, INDEX, 3)
    assert rd(board, INDEX) == 0
    for i in range(16):
        wr(board, ENTRY0 + i, 0)


def test_oneshot_pass(board):
    wr(board, CTRL, 0)
    wr(board, LENGTH, 2)
    wr(board, ENTRY0, (2 << 16) | 0x0001)
    wr(board, ENTRY0 + 1, (2 << 16) | 0x0002)
    loops0 = rd(board, LOOPS)
    wr(board, CTRL, 0b11)
    time.sleep(0.1)
    assert rd(board, STATUS) == 0b100
    assert rd(board, INDEX) == 1
    assert rd(board, LOOPS) == (loops0 + 1) & 0xFFFF
    assert rd(board, CTRL) == 0b10
    wr(board, CTRL, 0)
    assert rd(board, STATUS) == 0
    assert rd(board, CTRL) == 0


def test_loop_mode_runs_and_stops(board):
    wr(board, CTRL, 0)
    wr(board, LENGTH, 2)
    wr(board, ENTRY0, (1 << 16) | 0x0001)
    wr(board, ENTRY0 + 1, (1 << 16) | 0x0002)
    wr(board, CTRL, 1)
    time.sleep(0.05)
    assert rd(board, STATUS) == 1
    a = rd(board, LOOPS)
    time.sleep(0.05)
    b = rd(board, LOOPS)
    assert a != b
    wr(board, CTRL, 0)
    assert rd(board, STATUS) == 0
    assert rd(board, CTRL) == 0
    wr(board, LENGTH, 4)
    wr(board, ENTRY0, 0)
    wr(board, ENTRY0 + 1, 0)
