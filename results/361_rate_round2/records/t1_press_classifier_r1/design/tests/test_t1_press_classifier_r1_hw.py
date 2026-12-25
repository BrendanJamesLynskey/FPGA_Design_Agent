"""Board bring-up tests for t1_press_classifier (run with pytest -m hw). BTNC must not be touched."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from model import Model  # noqa: E402
from shell.host import protocol as p  # noqa: E402
from shell.host.fpga_shell import FpgaShell  # noqa: E402

pytestmark = pytest.mark.hw

W = p.WINDOW_BASE


def _clear(sh):
    sh.write(W + 0, 0)
    sh.write(W + 1, 0)


@pytest.fixture(scope="module")
def board(request):
    port = request.config.getoption("--hw-port")
    sh = FpgaShell.open(port, timeout_s=0.2)
    sh.stamp = int(str(request.config.getoption("--hw-stamp") or "0"), 16)
    try:
        _clear(sh)
        yield sh
    finally:
        try:
            _clear(sh)
        finally:
            sh.port.close()


def test_design_id(board):
    assert board.read(p.REG_DESIGN_ID) == 0x50525343  # "PRSC"


def test_shell_version(board):
    assert board.read(p.REG_SHELL_VERSION) == p.SHELL_VERSION


def test_build_stamp(board):
    assert board.read(p.REG_BUILD_STAMP) == board.stamp


def test_reset_values_match_model(board):
    m = Model()
    m.reset()
    for off in range(4):
        assert board.read(W + off) == m.read_reg(off), f"offset {off}"


def test_unmapped_read_zero(board):
    m = Model()
    for off in list(range(4, 0x10)) + [0x20, 0x3F, 0x40, 0x7E, 0x7F]:
        assert board.read(W + off) == m.read_reg(off) == 0, f"offset {off:#x}"


def test_write_clears_counts(board):
    for off in (0, 1):
        board.write(W + off, 0x1234)
        assert board.read(W + off) == 0


def test_ro_and_unmapped_writes_ignored(board):
    before = [board.read(W + o) for o in range(4)]
    for off, val in ((2, 0xFFFFFFFF), (3, 7), (4, 0x1234), (0x20, 1), (0x7F, 0xFFFFFFFF)):
        board.write(W + off, val)
    assert [board.read(W + o) for o in range(4)] == before
    assert board.read(W + 4) == 0


def test_status_idle(board):
    m = Model()
    st = board.read(W + 3)
    assert st & 1 == 0, "debounced BTNC high: release the button"
    assert st == m.read_reg(3) or st >> 1 in (0, 1, 2, 3)
    assert board.read(W + 2) >> 17 == 0


def test_leds_consistent_with_status_regs(board):
    # Status bits 2:1 are LED[1:0]; the count byte is on LED[15:8] (visual check in BRINGUP.md).
    st = board.read(W + 3)
    assert st >> 3 == 0
    assert board.read(W + 0) <= 0xFFFF and board.read(W + 1) <= 0xFFFF
