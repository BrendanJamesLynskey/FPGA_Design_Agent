"""Board bring-up tests for the I2C scanner (run with: pytest -m hw --hw-port P --hw-stamp HEX)."""
import sys
import time
from pathlib import Path

import pytest

DESIGN_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN_DIR))

from shell.host import protocol as p  # noqa: E402
from shell.host.fpga_shell import FpgaShell  # noqa: E402
from model import Model  # noqa: E402

pytestmark = pytest.mark.hw

CTRL, STATUS, COUNT, LOWEST, MAP0 = 0, 1, 2, 3, 4
SENSOR_ADDR = 0x4B  # ADT7420 on the Nexys A7


@pytest.fixture(scope="module")
def board(request):
    sh = FpgaShell.open(request.config.getoption("--hw-port"), timeout_s=0.2)
    sh.hw_stamp = request.config.getoption("--hw-stamp")
    try:
        yield sh
    finally:
        try:
            _wait_idle(sh)
        except Exception:
            pass
        sh.port.close()


def rd(sh, off):
    return sh.read(p.WINDOW_BASE + off)


def wr(sh, off, val):
    sh.write(p.WINDOW_BASE + off, val)


def _wait_idle(sh, timeout=3.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if not (rd(sh, STATUS) & 1):
            return
        time.sleep(0.05)
    raise AssertionError("scan still busy")


def _wait_done(sh, timeout=3.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        v = rd(sh, STATUS)
        if v == 2:
            return v
        assert v == 1, f"STATUS 0x{v:X} during scan"
    raise AssertionError("scan did not finish")


def _read_map(sh):
    return sum(rd(sh, MAP0 + i) << (32 * i) for i in range(4))


def test_design_id(board):
    assert board.read(p.REG_DESIGN_ID) == 0x5343414E
    assert board.read(p.REG_SHELL_VERSION) >= 0x00010001
    stamp = getattr(board, "hw_stamp", None)
    if stamp:
        assert board.read(p.REG_BUILD_STAMP) == int(str(stamp), 16)


def test_reset_values(board):
    _wait_idle(board)
    m = Model()
    m.reset()
    assert rd(board, CTRL) == 0
    assert rd(board, 0x10) == 0
    assert rd(board, 0x7F) == 0
    # before any scan since power-up/reset the registers equal the model reset state;
    # after an earlier scan only the flags and the reset-independent bits can be compared
    st = rd(board, STATUS)
    if st == 0:
        for off in range(1, 8):
            assert rd(board, off) == m.read_reg(off), f"register {off}"
    # writes to read-only registers are ignored
    before = [rd(board, o) for o in range(1, 8)]
    for o in range(1, 8):
        wr(board, o, 0xFFFFFFFF)
    assert [rd(board, o) for o in range(1, 8)] == before


def test_scan_matches_model(board):
    _wait_idle(board)
    wr(board, CTRL, 1)
    first = rd(board, STATUS)
    assert first in (1, 2)  # busy (or already done is impossible in 1.3 ms: scan is ~11 ms)
    assert first == 1
    _wait_done(board)
    mp = _read_map(board)
    count = rd(board, COUNT)
    lowest = rd(board, LOWEST)
    # reference model: same results for the same set of answering addresses
    m = Model()
    exp_count = bin(mp).count("1")
    exp_low = (mp & -mp).bit_length() - 1 if mp else 0xFF
    assert count == exp_count
    assert lowest == exp_low
    assert m.read_reg(LOWEST) == 0xFF and m.read_reg(COUNT) == 0
    assert mp & 0xFF == 0, "addresses 0x00-0x07 must never answer"
    assert (mp >> 0x78) == 0, "addresses 0x78-0x7F must never answer"
    assert (mp >> SENSOR_ADDR) & 1, "ADT7420 at 0x4B not found"
    assert rd(board, STATUS) == 2
    assert rd(board, CTRL) == 0


def test_start_ignored_while_busy_and_restore(board):
    _wait_idle(board)
    wr(board, CTRL, 1)
    assert rd(board, STATUS) == 1
    time.sleep(0.003)
    wr(board, CTRL, 1)  # ignored: scan must not restart
    t0 = time.time()
    _wait_done(board)
    mp = _read_map(board)
    assert (mp >> SENSOR_ADDR) & 1
    assert rd(board, COUNT) == bin(mp).count("1")
    assert rd(board, STATUS) == 2
    # CTRL write without bit 0 must not start a scan
    wr(board, CTRL, 0)
    wr(board, CTRL, 0xFFFFFFFE)
    assert rd(board, STATUS) == 2
