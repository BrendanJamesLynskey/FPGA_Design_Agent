"""Board bring-up tests for t2_i2c_cmd_master (ADT7420 at 0x48 on the Nexys A7 bus)."""
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from shell.host import protocol as p  # noqa: E402
from shell.host.fpga_shell import FpgaShell  # noqa: E402
from model import Model  # noqa: E402

pytestmark = pytest.mark.hw

CMD, STATUS, RXDATA, INFO = 0, 1, 2, 3
OP_START, OP_WRITE, OP_READ, OP_STOP = 1, 2, 3, 4
ID_I2CM = 0x4932434D


def rd(sh, off):
    return sh.read(p.WINDOW_BASE + off)


def wr(sh, off, val):
    sh.write(p.WINDOW_BASE + off, val)


def wait_idle(sh, timeout=2.0):
    t = time.time() + timeout
    while time.time() < t:
        st = rd(sh, STATUS)
        if not st & 1:
            return st
    raise AssertionError("BUSY stuck at 1")


def cmd(sh, op, data=0, nack=0):
    wr(sh, CMD, (op & 7) | ((data & 0xFF) << 8) | ((nack & 1) << 16))
    return wait_idle(sh)


def to_reset(sh):
    st = wait_idle(sh)
    if st & 4:
        cmd(sh, OP_STOP)


@pytest.fixture(scope="module")
def board(request):
    sh = FpgaShell.open(request.config.getoption("--hw-port"), timeout_s=0.2)
    sh.stamp = int(str(request.config.getoption("--hw-stamp")), 16)
    try:
        to_reset(sh)
        yield sh
    finally:
        try:
            to_reset(sh)
        finally:
            sh.port.close()


def test_design_id_and_stamp(board):
    assert board.read(p.REG_DESIGN_ID) == ID_I2CM
    assert board.read(p.REG_BUILD_STAMP) == board.stamp


def test_registers_vs_model(board):
    m = Model()
    m.reset()
    assert rd(board, INFO) == m.read_reg(INFO) == 250
    assert rd(board, CMD) == m.read_reg(CMD) == 0
    for off in (4, 5, 0x10, 0x7F):
        assert rd(board, off) == m.read_reg(off) == 0
    wr(board, INFO, 0x1234)
    wr(board, 4, 0xFFFFFFFF)
    assert rd(board, INFO) == 250
    assert rd(board, STATUS) & ~0x2 == 0 or rd(board, STATUS) & 4 == 0


def test_start_stop_owned(board):
    st = cmd(board, OP_START)
    assert st & 4, "OWNED after START"
    st = cmd(board, OP_STOP)
    assert st & 4 == 0


def test_busy_seen(board):
    cmd(board, OP_START)
    wr(board, CMD, OP_WRITE | (0x90 << 8))
    seen = rd(board, STATUS) & 1
    wait_idle(board)
    cmd(board, OP_STOP)
    assert seen == 1, "BUSY 1 while a byte (~90 us x2 frames) runs"


def test_write_ack_from_sensor(board):
    cmd(board, OP_START)
    st = cmd(board, OP_WRITE, 0x90)
    cmd(board, OP_STOP)
    assert st & 2 == 0, "ADT7420 must ACK its address"


def test_write_nack_no_device(board):
    cmd(board, OP_START)
    st = cmd(board, OP_WRITE, 0x10)
    cmd(board, OP_STOP)
    assert st & 2 == 2, "no device at 0x08: NACK"
    assert rd(board, STATUS) == 2, "NACK stays after STOP, OWNED clear"
    # clear NACK with an acknowledged write
    cmd(board, OP_START)
    cmd(board, OP_WRITE, 0x90)
    cmd(board, OP_STOP)
    assert rd(board, STATUS) == 0


def test_read_id_register(board):
    cmd(board, OP_START)
    assert cmd(board, OP_WRITE, 0x90) & 2 == 0
    assert cmd(board, OP_WRITE, 0x0B) & 2 == 0
    assert cmd(board, OP_START) & 4
    assert cmd(board, OP_WRITE, 0x91) & 2 == 0
    cmd(board, OP_READ, 0, nack=1)
    rx = rd(board, RXDATA)
    cmd(board, OP_STOP)
    assert rx >> 3 == 0x19, f"ID register 0x{rx:02X}"
    assert rd(board, RXDATA) == rx


def test_cmd_ignored_while_busy(board):
    cmd(board, OP_START)
    wr(board, CMD, OP_WRITE | (0x90 << 8))
    wr(board, CMD, OP_STOP)  # ignored if still busy
    st = wait_idle(board)
    assert st & 4, "STOP written while BUSY was ignored (still OWNED)"
    cmd(board, OP_STOP)
    assert rd(board, STATUS) & 4 == 0


def test_leave_reset_state(board):
    to_reset(board)
    assert rd(board, STATUS) & 5 == 0
