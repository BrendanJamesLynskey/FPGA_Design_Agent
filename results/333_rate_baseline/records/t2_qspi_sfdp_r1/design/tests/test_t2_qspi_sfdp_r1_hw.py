"""Board bring-up tests for t2_qspi_sfdp (run with: pytest -m hw --hw-port <port> --hw-stamp <hex>)."""
import sys
import time
from pathlib import Path

import pytest

DESIGN_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN_DIR))

from model import Model  # noqa: E402
from shell.host import protocol as p  # noqa: E402
from shell.host.fpga_shell import FpgaShell  # noqa: E402

pytestmark = pytest.mark.hw

CTRL, STATUS, ID, SFDP0 = 0, 1, 2, 3
SIG = 0x50444653


@pytest.fixture(scope="module")
def board(request):
    sh = FpgaShell.open(request.config.getoption("--hw-port"), timeout_s=0.2)
    sh.hw_stamp = request.config.getoption("--hw-stamp")
    yield sh
    sh.port.close()


def rd(sh, off):
    return sh.read(p.WINDOW_BASE + off)


def wr(sh, off, val):
    sh.write(p.WINDOW_BASE + off, val)


def wait_done(sh, timeout=2.0):
    end = time.time() + timeout
    while time.time() < end:
        st = rd(sh, STATUS)
        if st & 2:
            return st
        time.sleep(0.01)
    pytest.fail("DONE never set, STATUS=%#x" % rd(sh, STATUS))


def wait_idle(sh, timeout=2.0):
    end = time.time() + timeout
    while time.time() < end:
        if not rd(sh, STATUS) & 1:
            return
        time.sleep(0.01)


def test_identity(board):
    assert board.read(p.REG_DESIGN_ID) == Model().p["DESIGN_ID"] == 0x53464450
    stamp = getattr(board, "hw_stamp", None)
    if stamp:
        assert board.read(p.REG_BUILD_STAMP) == int(stamp, 16)


def test_reset_values(board):
    wait_idle(board)
    if rd(board, STATUS) & 2:
        pytest.skip("a run was already done on this bitstream")
    m = Model()
    m.reset()
    for off in range(0, 7):
        assert rd(board, off) == m.read_reg(off), "offset %d" % off


def test_run_reads_id_and_sfdp(board):
    wait_idle(board)
    time.sleep(0.05)
    wr(board, CTRL, 1)
    st = wait_done(board)
    m = Model()
    m.reset()
    m.done, m.sigok, m.busy = 1, 1, 0
    assert st == m.read_reg(STATUS) == 0b110
    ident = rd(board, ID)
    assert ident >> 24 == 0
    assert ident not in (0, 0xFFFFFF), "ID %#x" % ident
    assert rd(board, SFDP0) == SIG
    for off in range(4, 7):
        assert rd(board, SFDP0 + off - 3) is not None


def test_repeat_run_is_stable(board):
    wait_idle(board)
    ident = rd(board, ID)
    words = [rd(board, o) for o in range(3, 7)]
    wr(board, CTRL, 1)
    st = wait_done(board)
    assert st == 0b110
    assert rd(board, ID) == ident
    assert [rd(board, o) for o in range(3, 7)] == words
    assert words[0] == SIG


def test_unmapped_and_ro_writes_ignored(board):
    wait_idle(board)
    before = [rd(board, o) for o in range(0, 7)]
    wr(board, ID, 0xFFFFFFFF)
    wr(board, 0x20, 0xFFFFFFFF)
    wr(board, 0x07, 1)
    assert [rd(board, o) for o in range(0, 7)] == before
    assert before[0] == 0
    for off in (0x07, 0x18, 0x20, 0x7F):
        assert rd(board, off) == 0
