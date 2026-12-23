"""Board bring-up tests for the pattern sequencer (run with: pytest -m hw ... --hw-port P --hw-stamp HEX)."""
import sys
import time
from pathlib import Path

import pytest

_here = Path(__file__).resolve().parent
sys.path.insert(0, str(_here.parent))
for _p in _here.parents:
    if (_p / "shell").is_dir():
        sys.path.insert(0, str(_p))
        break

from shell.host import protocol as p  # noqa: E402
from shell.host.fpga_shell import FpgaShell  # noqa: E402
from model import Model  # noqa: E402

pytestmark = pytest.mark.hw

B = p.WINDOW_BASE
CTRL, LENGTH, INDEX, STATUS, LOOPS, ENTRY0 = 0x00, 0x01, 0x02, 0x03, 0x04, 0x10


def _restore(sh):
    sh.write(B + CTRL, 0)
    sh.write(B + LENGTH, 4)
    for i in range(16):
        sh.write(B + ENTRY0 + i, 0)


@pytest.fixture(scope="module")
def board(request):
    sh = FpgaShell.open(request.config.getoption("--hw-port"), timeout_s=0.2)
    sh.hw_stamp = request.config.getoption("--hw-stamp")
    try:
        sh.write(B + CTRL, 0)
        yield sh
    finally:
        try:
            _restore(sh)
        finally:
            sh.port.close()


def rd(sh, off):
    return sh.read(B + off)


def wr(sh, off, v):
    sh.write(B + off, v)


def test_design_id(board):
    assert board.read(p.REG_DESIGN_ID) == 0x50534551


def test_build_stamp(board):
    assert board.read(p.REG_BUILD_STAMP) == int(board.hw_stamp, 16)


def test_idle_registers(board):
    m = Model()
    wr(board, CTRL, 0)
    assert rd(board, CTRL) == m.read_reg(CTRL) == 0
    assert rd(board, STATUS) == m.read_reg(STATUS) == 0
    assert rd(board, 0x05) == 0
    assert rd(board, 0x20) == 0


def test_length_rules(board):
    m = Model()
    for v in list(range(1, 17)) + [0, 17, 31, 18]:
        m.write_reg(LENGTH, v)
        wr(board, LENGTH, v)
        assert rd(board, LENGTH) == m.read_reg(LENGTH), v
    wr(board, LENGTH, 4)


def test_entries_rw(board):
    m = Model()
    for i in range(16):
        v = ((i * 0x1111) & 0xFFFF) | (((i * 7 + 1) & 0xFF) << 16) | (0xA5 << 24)
        m.write_reg(ENTRY0 + i, v)
        wr(board, ENTRY0 + i, v)
    for i in range(16):
        got = rd(board, ENTRY0 + i)
        assert got == m.read_reg(ENTRY0 + i)
        assert got >> 24 == 0
    for i in range(16):
        wr(board, ENTRY0 + i, 0)


def test_ro_write_ignored(board):
    wr(board, CTRL, 0)
    before = [rd(board, o) for o in (STATUS, INDEX, LOOPS)]
    for o in (STATUS, INDEX, LOOPS):
        wr(board, o, 0xFFFF)
    assert [rd(board, o) for o in (STATUS, INDEX, LOOPS)] == before


def test_oneshot_run(board):
    wr(board, CTRL, 0)
    wr(board, LENGTH, 2)
    wr(board, ENTRY0, (1 << 16) | 0x0005)
    wr(board, ENTRY0 + 1, (1 << 16) | 0x000A)
    loops0 = rd(board, LOOPS)
    wr(board, CTRL, 0b11)
    time.sleep(0.1)
    assert rd(board, STATUS) == 0b100
    assert rd(board, INDEX) == 1
    assert rd(board, LOOPS) == (loops0 + 1) & 0xFFFF
    wr(board, CTRL, 0)
    assert rd(board, STATUS) == 0
    wr(board, LENGTH, 4)
    wr(board, ENTRY0, 0)
    wr(board, ENTRY0 + 1, 0)


def test_start_stop_running(board):
    m = Model()
    wr(board, CTRL, 0)
    wr(board, LENGTH, 2)
    wr(board, ENTRY0, 0x0001)      # DUR 0 = 256 ms, one sparse LED
    wr(board, ENTRY0 + 1, 0x0002)
    wr(board, CTRL, 1)
    m.write_reg(CTRL, 1)
    assert rd(board, STATUS) == 1
    assert rd(board, INDEX) == 0
    wr(board, CTRL, 1)             # second START: no restart
    assert rd(board, STATUS) == 1
    assert rd(board, INDEX) == 0
    wr(board, CTRL, 0)
    assert rd(board, STATUS) == 0
    assert rd(board, CTRL) == 0
    wr(board, LENGTH, 4)
    wr(board, ENTRY0, 0)
    wr(board, ENTRY0 + 1, 0)
