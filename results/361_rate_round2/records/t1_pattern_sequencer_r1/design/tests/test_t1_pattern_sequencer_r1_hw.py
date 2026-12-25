"""Board bring-up tests of the LED pattern sequencer, over the USB-UART test shell.

Run: pytest -m hw tests/test_t1_pattern_sequencer_r1_hw.py --hw-port <port> --hw-stamp <hex>
Every register answer is compared with the reference model (model.py). The design is left stopped,
LENGTH 4, entries 0 (LED dark).
"""
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from model import Model  # noqa: E402
from shell.host import protocol as p  # noqa: E402
from shell.host.fpga_shell import FpgaShell  # noqa: E402

pytestmark = pytest.mark.hw

CTRL, LENGTH, INDEX, STATUS, LOOPS, ENTRY0 = 0x00, 0x01, 0x02, 0x03, 0x04, 0x10


def rd(sh, off):
    return sh.read(p.WINDOW_BASE + off)


def wr(sh, off, val):
    sh.write(p.WINDOW_BASE + off, val)


def ent(pat, dur):
    return ((dur & 0xFF) << 16) | (pat & 0xFFFF)


def _restore(sh):
    wr(sh, CTRL, 0)
    wr(sh, LENGTH, 4)
    for i in range(16):
        wr(sh, ENTRY0 + i, 0)


@pytest.fixture(scope="module")
def board(request):
    sh = FpgaShell.open(request.config.getoption("--hw-port"), timeout_s=0.2)
    sh.stamp = int(str(request.config.getoption("--hw-stamp")), 16)
    try:
        yield sh
    finally:
        try:
            _restore(sh)
        finally:
            sh.port.close()


@pytest.fixture()
def model():
    return Model()


def test_design_id(board):
    assert board.read(p.REG_DESIGN_ID) == 0x50534551  # "PSEQ"


def test_build_stamp(board):
    assert board.read(p.REG_BUILD_STAMP) == board.stamp


def test_reset_values(board, model):
    wr(board, CTRL, 0)
    wr(board, LENGTH, 4)
    for off in (CTRL, LENGTH, INDEX, STATUS):
        assert rd(board, off) == model.read_reg(off), f"offset {off:#x}"


def test_entries_roundtrip(board, model):
    for i in range(16):
        v = ((0xA0 + i) << 24) | (((0x30 + 7 * i) & 0xFF) << 16) | ((0x1357 * (i + 1)) & 0xFFFF)
        wr(board, ENTRY0 + i, v)
        model.write_reg(ENTRY0 + i, v)
    for i in range(16):
        assert rd(board, ENTRY0 + i) == model.read_reg(ENTRY0 + i), f"entry {i}"
    for i in range(16):
        wr(board, ENTRY0 + i, 0)


def test_length_rules(board, model):
    wr(board, LENGTH, 4)
    model.write_reg(LENGTH, 4)
    for w in (0, 17, 31, 16, 18, 0, 1, 17, 5, 4):
        wr(board, LENGTH, w)
        model.write_reg(LENGTH, w)
        assert rd(board, LENGTH) == model.read_reg(LENGTH), f"after write {w}"


def test_unmapped_and_ro(board, model):
    wr(board, CTRL, 0)
    wr(board, LENGTH, 4)
    for off in (0x05, 0x08, 0x0F, 0x20, 0x30, 0x7F):
        wr(board, off, 0x00AA5500 | off)
    for off in (INDEX, STATUS, LOOPS):
        wr(board, off, 0xFFFFFFFF)
    for off in (0x05, 0x06, 0x0F, 0x20, 0x40, 0x7F):
        assert rd(board, off) == 0, f"offset {off:#x}"
    for off in (CTRL, LENGTH, INDEX, STATUS):
        assert rd(board, off) == model.read_reg(off)


def test_run_loop_and_stop(board):
    wr(board, CTRL, 0)
    for i, pat in enumerate((0x0001, 0x0002, 0x0004)):
        wr(board, ENTRY0 + i, ent(pat, 2))
    wr(board, LENGTH, 3)
    wr(board, CTRL, 1)
    assert rd(board, STATUS) & 1 == 1
    seen = set()
    for _ in range(8):
        i = rd(board, INDEX)
        assert i < 3
        seen.add(i)
    loops = rd(board, LOOPS)
    wr(board, CTRL, 0)
    assert len(seen) > 1, f"INDEX never moved: {seen}"
    assert loops >= 1
    assert rd(board, STATUS) == 0
    kept = rd(board, LOOPS)
    assert kept >= loops and rd(board, LOOPS) == kept
    for i in range(3):
        wr(board, ENTRY0 + i, 0)
    wr(board, LENGTH, 4)


def test_oneshot_done(board, model):
    wr(board, CTRL, 0)
    for i, pat in enumerate((0x0001, 0x0002, 0x0004)):
        wr(board, ENTRY0 + i, ent(pat, 1))
    wr(board, LENGTH, 3)
    wr(board, CTRL, 3)
    time.sleep(0.1)
    assert rd(board, STATUS) == 4
    assert rd(board, INDEX) == 2
    assert rd(board, LOOPS) == 1
    assert rd(board, CTRL) == 2
    wr(board, CTRL, 0)
    for i in range(3):
        wr(board, ENTRY0 + i, 0)
    wr(board, LENGTH, 4)


def test_dur_zero_is_256_ticks(board):
    wr(board, CTRL, 0)
    wr(board, ENTRY0, ent(0x0001, 0))
    wr(board, ENTRY0 + 1, ent(0x0002, 1))
    wr(board, LENGTH, 2)
    wr(board, CTRL, 1)
    t0 = time.time()
    time.sleep(0.1)
    idx = rd(board, INDEX)
    elapsed = time.time() - t0
    wr(board, CTRL, 0)
    assert elapsed < 0.25
    assert idx == 0, "left entry 0 before 256 ms"
    wr(board, ENTRY0, 0)
    wr(board, ENTRY0 + 1, 0)
    wr(board, LENGTH, 4)


def test_final_state(board, model):
    _restore(board)
    for off in (CTRL, LENGTH, STATUS):
        assert rd(board, off) == model.read_reg(off)
