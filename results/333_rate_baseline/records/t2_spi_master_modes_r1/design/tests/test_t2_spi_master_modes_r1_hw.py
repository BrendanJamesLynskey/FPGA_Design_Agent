"""Board bring-up tests for the SPI master (run with: pytest -m hw ... --hw-port P --hw-stamp HEX).

All frames use CTRL.LOOP=1 (JB3 ignored), so no Pmod is needed. Answers are compared with model.py.
"""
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

CTRL, DIV, TXDATA, RXDATA, STATUS = 0, 1, 2, 3, 4
CPOL, CPHA, LSB, W16, HOLD, LOOP = 1, 2, 4, 8, 16, 32


@pytest.fixture(scope="module")
def board(request):
    sh = FpgaShell.open(request.config.getoption("--hw-port"), timeout_s=0.2)
    sh.hw_stamp = request.config.getoption("--hw-stamp")
    try:
        yield sh
    finally:
        try:
            _restore(sh)
        finally:
            sh.port.close()


def rd(sh, off):
    return sh.read(p.WINDOW_BASE + off)


def wr(sh, off, v):
    sh.write(p.WINDOW_BASE + off, v)


def _restore(sh):
    wr(sh, CTRL, 0)
    wr(sh, DIV, 50)
    wr(sh, STATUS, 2)


def wait_idle(sh, timeout=2.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if rd(sh, STATUS) & 1 == 0:
            return
    raise AssertionError("BUSY stuck at 1")


def model_frame(m, tx):
    m.write_reg(TXDATA, tx)
    for _ in range(100000):
        m.step()
        if not m.busy:
            break
    assert not m.busy
    for _ in range(4):
        m.step()


def test_identity(board):
    assert board.read(p.REG_DESIGN_ID) == 0x5350494D
    stamp = board.hw_stamp
    if stamp:
        assert board.read(p.REG_BUILD_STAMP) == int(stamp, 16)


def test_reset_values(board):
    _restore(board)
    m = Model()
    for off in (CTRL, DIV, TXDATA, RXDATA):
        assert rd(board, off) == m.read_reg(off), off
    assert rd(board, STATUS) & 3 == 0


def test_unmapped(board):
    for off in (5, 6, 0x10, 0x3F, 0x7F):
        assert rd(board, off) == 0
    wr(board, 5, 0xFFFFFFFF)
    wr(board, 0x7F, 0xFFFFFFFF)
    m = Model()
    for off in (CTRL, DIV, TXDATA, RXDATA):
        assert rd(board, off) == m.read_reg(off)
    assert rd(board, 5) == 0


def test_div_writes(board):
    m = Model()
    for v in (0, 1, 2, 0, 1, 77, 50):
        wr(board, DIV, v)
        m.write_reg(DIV, v)
        assert rd(board, DIV) == m.read_reg(DIV), v


def test_ctrl_mask(board):
    wr(board, CTRL, 0xFFFFFFFF)
    assert rd(board, CTRL) == 0x3F
    wr(board, CTRL, 0)
    assert rd(board, CTRL) == 0


def test_loopback_modes(board):
    wr(board, DIV, 2)
    for cpol in (0, 1):
        for cpha in (0, 1):
            for lsb in (0, 1):
                for w16 in (0, 1):
                    ctrl = LOOP | cpol | (cpha << 1) | (lsb << 2) | (w16 << 3)
                    tx = 0x9C5A if w16 else 0xB3
                    m = Model()
                    m.write_reg(DIV, 2)
                    m.write_reg(CTRL, ctrl)
                    wr(board, CTRL, ctrl)
                    wr(board, STATUS, 2)
                    wr(board, TXDATA, tx)
                    wait_idle(board)
                    model_frame(m, tx)
                    assert rd(board, RXDATA) == m.read_reg(RXDATA) == tx, hex(ctrl)
                    st = rd(board, STATUS)
                    assert st == m.read_reg(STATUS) == 2, (hex(ctrl), st)
                    wr(board, STATUS, 2)
                    assert rd(board, STATUS) == 0
    _restore(board)


def test_cs_hold(board):
    wr(board, DIV, 2)
    wr(board, CTRL, LOOP | HOLD)
    wr(board, TXDATA, 0x5A)
    wait_idle(board)
    assert rd(board, STATUS) & 4, "CS_ACTIVE should stay 1"
    wr(board, CTRL, LOOP)
    assert rd(board, STATUS) & 4 == 0, "CS_ACTIVE should clear"
    _restore(board)


def test_leaves_reset_values(board):
    _restore(board)
    assert rd(board, CTRL) == 0
    assert rd(board, DIV) == 50
    assert rd(board, STATUS) & 3 == 0
