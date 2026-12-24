"""Board bring-up tests for t2_adt7420_alarm (run with pytest -m hw on the programmed board)."""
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

CTRL, STATUS, THIGH, TLOW, TEMP, MAX, MIN, SAMPLES = range(8)
BUSY, CONFIGURED, VALID, NACK, ALARM = 1, 2, 4, 8, 16
DESIGN_ID = 0x54414C4D


def _rd(sh, off):
    return sh.read(p.WINDOW_BASE + off)


def _wr(sh, off, v):
    sh.write(p.WINDOW_BASE + off, v)


def _wait_idle(sh, timeout_s=3.0):
    t0 = time.time()
    while time.time() - t0 < timeout_s:
        if not _rd(sh, STATUS) & BUSY:
            return True
        time.sleep(0.02)
    return False


def _wait_status(sh, mask, want, timeout_s):
    t0 = time.time()
    while time.time() - t0 < timeout_s:
        if (_rd(sh, STATUS) & mask) == want:
            return True
        time.sleep(0.1)
    return False


@pytest.fixture(scope="module")
def board(request):
    sh = FpgaShell.open(request.config.getoption("--hw-port"), timeout_s=0.2)
    sh.hw_stamp = request.config.getoption("--hw-stamp")
    yield sh
    try:
        _wait_idle(sh)
        _wr(sh, THIGH, 8192)
        _wr(sh, TLOW, 1280)
        _wr(sh, CTRL, 1)
        _wait_idle(sh)
    finally:
        sh.port.close()


def test_01_identity(board):
    assert board.read(p.REG_DESIGN_ID) == DESIGN_ID
    assert board.read(p.REG_SHELL_VERSION) == p.SHELL_VERSION
    stamp = getattr(board, "hw_stamp", None)
    if stamp:
        assert board.read(p.REG_BUILD_STAMP) == int(str(stamp), 16)


def test_02_reset_values_and_unmapped(board):
    m = Model()
    assert _wait_idle(board)
    assert _rd(board, CTRL) == 0
    assert _rd(board, THIGH) == m.read_reg(THIGH)
    assert _rd(board, TLOW) == m.read_reg(TLOW)
    for off in range(8, 0x80):
        assert _rd(board, off) == 0, "offset 0x%02X" % off
    before = [_rd(board, o) for o in (THIGH, TLOW, STATUS)]
    for off in (0x08, 0x20, 0x7F):
        _wr(board, off, 0xFFFFFFFF)
        assert _rd(board, off) == 0
    assert [_rd(board, o) for o in (THIGH, TLOW, STATUS)] == before
    st = _rd(board, STATUS)
    assert st >> 5 == 0
    assert not st & NACK


def test_03_limit_registers(board):
    m = Model()
    for off, v in ((THIGH, 0x1234), (TLOW, 0x0321), (THIGH, 0xFFFFFFFF), (TLOW, 0x12345678)):
        _wr(board, off, v)
        m.write_reg(off, v)
        assert _rd(board, off) == m.read_reg(off)
    # RO registers ignore writes
    for off in (STATUS, TEMP, MAX, MIN, SAMPLES):
        before = _rd(board, off)
        if off == STATUS:
            continue  # BUSY/ALARM may legitimately change
        try:
            _wr(board, off, 0xFFFF)
        except Exception:
            pass
        assert _rd(board, off) == before
    _wr(board, THIGH, 0x2000)
    _wr(board, TLOW, 0x0500)
    assert _rd(board, THIGH) == 0x2000 and _rd(board, TLOW) == 0x0500


def test_04_configure_and_readings(board):
    _wr(board, THIGH, 0x2000)
    _wr(board, TLOW, 0x0500)
    _wr(board, CTRL, 1)
    t0 = time.time()
    assert _wait_idle(board, 3.0)
    assert time.time() - t0 < 1.0
    st = _rd(board, STATUS)
    assert st & CONFIGURED, "not configured: 0x%X" % st
    assert not st & NACK, "NACK: sensor missing at 0x4B?"
    assert not st & VALID
    assert _rd(board, MAX) == 0 and _rd(board, MIN) == 0 and _rd(board, SAMPLES) == 0
    time.sleep(1.3)
    st = _rd(board, STATUS)
    assert st & VALID and not st & NACK
    assert _rd(board, SAMPLES) >= 1
    temp, mx, mn = _rd(board, TEMP), _rd(board, MAX), _rd(board, MIN)
    assert 0x0000 <= temp <= 0x2D00, "TEMP 0x%04X" % temp
    assert mn <= temp <= mx
    time.sleep(1.0)
    n = _rd(board, SAMPLES)
    assert n >= 2
    temp2, mx, mn = _rd(board, TEMP), _rd(board, MAX), _rd(board, MIN)
    assert mn <= temp2 <= mx
    assert abs(temp2 - temp) < 2 * 128
    assert _rd(board, SAMPLES) >> 16 == 0


def test_05_alarm_and_led_bit(board):
    st = _rd(board, STATUS)
    assert not st & ALARM, "alarm at room temperature"
    assert st >> 5 == 0
    _wr(board, THIGH, 0x0100)
    _wr(board, TLOW, 0x0000)
    _wr(board, CTRL, 1)
    assert _wait_idle(board)
    assert _wait_status(board, ALARM, ALARM, 2.0), "ALARM never set"
    _wr(board, THIGH, 0x2000)
    _wr(board, TLOW, 0x0500)
    _wr(board, CTRL, 1)
    assert _wait_idle(board)
    assert _wait_status(board, ALARM, 0, 2.0), "ALARM never cleared"
    assert not _rd(board, STATUS) & NACK
