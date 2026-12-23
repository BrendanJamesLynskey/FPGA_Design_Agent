"""Board bring-up tests for t2_sevenseg_marquee, over the UART test shell (run with pytest -m hw)."""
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

BASE = p.WINDOW_BASE
MAPPED = [0, 1, 2, 3] + list(range(0x10, 0x20))


def _restore(sh):
    for off, val in ((0, 0), (1, 8), (2, 0), (3, 7)):
        sh.write(BASE + off, val)
    for i in range(16):
        sh.write(BASE + 0x10 + i, 0)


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


@pytest.fixture()
def clean(board):
    _restore(board)
    yield board
    _restore(board)


def _both(sh, m, off, val):
    sh.write(BASE + off, val)
    m.write_reg(off, val)


# req: REQ-15
def test_design_id(board):
    assert board.read(p.REG_DESIGN_ID) == 0x4D415251
    assert board.read(p.REG_SHELL_VERSION) >= 0x00010001


# req: REQ-24
def test_reset_values(clean):
    m = Model()
    for off in MAPPED:
        assert clean.read(BASE + off) == m.read_reg(off), "offset 0x%02X" % off
    for off in (0x04, 0x0F, 0x20, 0x7F):
        assert clean.read(BASE + off) == 0


# req: REQ-08, REQ-02, REQ-03
def test_round_trip(clean):
    m = Model()
    for off, val in ((1, 5), (2, 7), (3, 2), (0, 2), (0x10, 0xA5), (0x1F, 0x81), (0x13, 0xFF)):
        _both(clean, m, off, val)
    assert m.read_reg(2) == 2
    for off in MAPPED:
        assert clean.read(BASE + off) == m.read_reg(off), "offset 0x%02X" % off
    for off in (0x05, 0x0F, 0x20, 0x7F):
        clean.write(BASE + off, 0xFFFFFFFF)
        assert clean.read(BASE + off) == 0
    for off in MAPPED:
        assert clean.read(BASE + off) == m.read_reg(off), "after unmapped write 0x%02X" % off


# req: REQ-08
def test_length_clamp_and_pos_mod(clean):
    m = Model()
    for length in (1, 3, 16):
        _both(clean, m, 1, length)
        _both(clean, m, 2, 0xF)
        assert clean.read(BASE + 2) == m.read_reg(2)
    _both(clean, m, 3, 0xFFFFFFFF)
    assert clean.read(BASE + 3) == 7


def test_scroll_moves_pos(clean):
    """Scrolling at 0.25 s per step: POS moves in the chosen direction; then stop."""
    clean.write(BASE + 3, 0)
    clean.write(BASE + 0, 1)
    time.sleep(1.0)
    clean.write(BASE + 0, 0)
    pos = clean.read(BASE + 2)
    assert 1 <= pos <= 7, "POS %d after forward scroll" % pos
    clean.write(BASE + 2, 0)
    clean.write(BASE + 0, 3)
    time.sleep(1.0)
    clean.write(BASE + 0, 0)
    pos = clean.read(BASE + 2)
    assert 1 <= pos <= 7, "POS %d after backward scroll" % pos
    assert pos >= 4, "POS %d: backward scroll from 0 must land high" % pos
