"""Board bring-up tests for t2_sevenseg_marquee (run with pytest -m hw)."""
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

CTRL, LENGTH, POS, DIM, MSG0 = 0x00, 0x01, 0x02, 0x03, 0x10
MSGB = [(i * 17 + 3) & 0xFF for i in range(16)]


def _restore(sh):
    sh.write(p.WINDOW_BASE + CTRL, 0)
    sh.write(p.WINDOW_BASE + LENGTH, 8)
    sh.write(p.WINDOW_BASE + POS, 0)
    sh.write(p.WINDOW_BASE + DIM, 7)
    for i in range(16):
        sh.write(p.WINDOW_BASE + MSG0 + i, 0)


@pytest.fixture(scope="module")
def board(request):
    sh = FpgaShell.open(request.config.getoption("--hw-port"), timeout_s=0.2)
    sh.stamp = request.config.getoption("--hw-stamp")
    try:
        _restore(sh)
    except Exception:
        pass
    yield sh
    try:
        _restore(sh)
    finally:
        sh.port.close()


class Pair:
    """Board plus reference model, written together and compared on every read."""

    def __init__(self, sh):
        self.sh = sh
        self.m = Model()

    def wr(self, off, v):
        self.sh.write(p.WINDOW_BASE + off, v)
        self.m.write_reg(off, v)

    def rd(self, off):
        v = self.sh.read(p.WINDOW_BASE + off)
        exp = self.m.read_reg(off)
        assert v == exp, f"reg 0x{off:02X}: board {v:#x} model {exp:#x}"
        return v


@pytest.fixture
def pair(board):
    _restore(board)
    pr = Pair(board)
    yield pr
    _restore(board)


# req: REQ-15
def test_design_id(board):
    assert board.read(p.REG_DESIGN_ID) == 0x4D415251
    stamp = board.stamp
    if stamp:
        assert board.read(p.REG_BUILD_STAMP) == int(str(stamp), 16)


# req: REQ-24, REQ-18, REQ-01
def test_reset_values(pair):
    for off in (CTRL, LENGTH, POS, DIM) + tuple(range(MSG0, MSG0 + 16)):
        pair.rd(off)
    assert pair.rd(LENGTH) == 8 and pair.rd(DIM) == 7 and pair.rd(CTRL) == 0


# req: REQ-01, REQ-02
def test_message_buffer(pair):
    for i, v in enumerate(MSGB):
        pair.wr(MSG0 + i, v)
    for i in range(16):
        assert pair.rd(MSG0 + i) == MSGB[i]
    pair.wr(MSG0, 0x1FF)
    pair.rd(MSG0)
    for off in (0x04, 0x08, 0x0F, 0x20, 0x40):
        assert pair.sh.read(p.WINDOW_BASE + off) == 0


# req: REQ-10, REQ-18
def test_register_rules(pair):
    for v in (1, 2, 3, 0xFF):
        pair.wr(CTRL, v)
        pair.rd(CTRL)
    pair.wr(CTRL, 0)
    for v in (0, 17, 31, 5, 16, 1, 8):
        pair.wr(LENGTH, v)
        pair.rd(LENGTH)
    pair.wr(LENGTH, 5)
    pair.wr(POS, 4)
    assert pair.rd(POS) == 4
    for v in (5, 6, 15):
        pair.wr(POS, v)
        assert pair.rd(POS) == 4
    pair.wr(POS, 0)
    pair.wr(LENGTH, 16)
    pair.wr(POS, 15)
    assert pair.rd(POS) == 15
    for v in range(8):
        pair.wr(DIM, v)
        assert pair.rd(DIM) == v
    pair.wr(DIM, 0x0D)
    pair.rd(DIM)


# req: REQ-24, REQ-18
def test_scroll_and_hold(pair):
    pair.wr(LENGTH, 16)
    pair.wr(POS, 0)
    t0 = time.monotonic()
    pair.sh.write(p.WINDOW_BASE + CTRL, 1)
    time.sleep(1.1)
    pair.sh.write(p.WINDOW_BASE + CTRL, 0)
    el = time.monotonic() - t0
    pos = pair.sh.read(p.WINDOW_BASE + POS)
    exp = el / 0.25
    assert exp - 1.5 <= pos <= exp + 1.5, f"POS {pos}, expected about {exp:.1f}"
    time.sleep(0.6)
    assert pair.sh.read(p.WINDOW_BASE + POS) == pos  # holds with SCROLL = 0
    # reverse
    pair.wr(POS, 8)
    t0 = time.monotonic()
    pair.sh.write(p.WINDOW_BASE + CTRL, 3)
    time.sleep(0.6)
    pair.sh.write(p.WINDOW_BASE + CTRL, 0)
    el = time.monotonic() - t0
    pos = pair.sh.read(p.WINDOW_BASE + POS)
    exp = 8 - el / 0.25
    assert exp - 1.5 <= pos <= exp + 1.5, f"POS {pos}, expected about {exp:.1f}"
    assert pos < 8
    pair.sh.write(p.WINDOW_BASE + CTRL, 0)
    pair.m.write_reg(CTRL, 0)


# req: REQ-24
def test_leaves_reset_values(board):
    _restore(board)
    m = Model()
    for off in (CTRL, LENGTH, POS, DIM) + tuple(range(MSG0, MSG0 + 16)):
        assert board.read(p.WINDOW_BASE + off) == m.read_reg(off)
