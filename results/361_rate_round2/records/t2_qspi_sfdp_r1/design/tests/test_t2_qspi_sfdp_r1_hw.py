"""Board bring-up tests for t2_qspi_sfdp (run with pytest -m hw)."""
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from shell.host import protocol as p  # noqa: E402
from shell.host.fpga_shell import FpgaShell  # noqa: E402
from model import Model  # noqa: E402

pytestmark = pytest.mark.hw

BASE = p.WINDOW_BASE
CTRL, STATUS, ID, SFDP0, SFDP1, SFDP2, SFDP3 = (BASE + i for i in range(7))
SIG = 0x50444653


@pytest.fixture(scope="module")
def board(request):
    sh = FpgaShell.open(request.config.getoption("--hw-port"), timeout_s=0.2)
    sh.hw_stamp = request.config.getoption("--hw-stamp")
    try:
        yield sh
    finally:
        sh.port.close()


def _wait_idle(sh, tries=200):
    for _ in range(tries):
        if not (sh.read(STATUS) & 1):
            return
        time.sleep(0.01)
    raise AssertionError("BUSY never cleared")


def _run(sh):
    sh.write(CTRL, 1)
    for _ in range(300):
        st = sh.read(STATUS)
        if st & 2:
            return st
        time.sleep(0.01)
    raise AssertionError("DONE never rose")


def _snapshot(sh):
    return {o: sh.read(BASE + o) for o in range(7)}


def _model_from(snap):
    """Reference model loaded with the flash data the board returned."""
    m = Model()
    m.reset()
    m.idreg = snap[2]
    m.sfdp = [snap[3], snap[4], snap[5], snap[6]]
    m.done = 1
    return m


def test_design_id_and_stamp(board):
    assert board.read(p.REG_DESIGN_ID) == 0x53464450
    stamp = getattr(board, "hw_stamp", None)
    if stamp:
        assert board.read(p.REG_BUILD_STAMP) == int(str(stamp), 16)


def test_ctrl_and_unmapped_read_zero(board):
    _wait_idle(board)
    assert board.read(CTRL) == 0
    for off in (7, 8, 0x10, 0x7F):
        assert board.read(BASE + off) == 0


def test_read_sequence_matches_model(board):
    _wait_idle(board)
    st = _run(board)
    assert st & 1 == 0 and st & 2 == 2
    snap = _snapshot(board)
    m = _model_from(snap)
    for o in range(7):
        if o == 0:
            assert snap[0] == 0
        else:
            assert snap[o] == m.read_reg(o), "reg %d: %x != model %x" % (o, snap[o], m.read_reg(o))
    assert snap[1] >> 3 == 0
    assert snap[2] >> 24 == 0
    assert snap[3] == SIG, "SFDP0 %08x" % snap[3]
    assert snap[1] & 4
    assert snap[2] != 0
    # SFDP header: bytes 4..7 hold minor/major revision
    assert snap[4] & 0xFF != 0xFF or snap[4] != 0xFFFFFFFF


def test_writes_ignored_and_repeat_stable(board):
    _wait_idle(board)
    before = _snapshot(board)
    for off in (1, 2, 3, 4, 5, 6, 7, 0x10, 0x7F):
        board.write(BASE + off, 0xFFFFFFFF)
    after = _snapshot(board)
    assert after == before
    _run(board)
    again = _snapshot(board)
    assert again == before


def test_zero_write_does_not_start(board):
    _wait_idle(board)
    board.write(CTRL, 0)
    board.write(CTRL, 0xFFFFFFFE)
    time.sleep(0.05)
    st = board.read(STATUS)
    assert st & 1 == 0
