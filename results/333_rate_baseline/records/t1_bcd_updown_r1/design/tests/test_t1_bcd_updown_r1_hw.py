"""Board bring-up tests for t1_bcd_updown (run with: pytest -m hw --hw-port P --hw-stamp HEX).

No button is pressed here; SW[2:1] is read back and checked against the reference model.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from model import Model  # noqa: E402

from shell.host import protocol as p  # noqa: E402
from shell.host.fpga_shell import FpgaShell, ShellError  # noqa: E402

pytestmark = pytest.mark.hw

DESIGN_ID = 0x42434455  # "BCDU"


def _w(sh, off, v):
    sh.write(p.WINDOW_BASE + off, v)


def _r(sh, off):
    return sh.read(p.WINDOW_BASE + off)


@pytest.fixture(scope="module")
def board(request):
    sh = FpgaShell.open(request.config.getoption("--hw-port"), timeout_s=0.2)
    sh.hw_stamp = request.config.getoption("--hw-stamp")
    try:
        yield sh
    finally:
        try:
            _w(sh, 0, 0)
            _w(sh, 2, 0)
        finally:
            sh.port.close()


@pytest.fixture(autouse=True)
def _restore(board):
    yield
    _w(board, 0, 0)
    _w(board, 2, 0)


def _model_with_sw(step):
    m = Model()
    m.inp["SW"] = {1: 0, 2: 2, 5: 4, 10: 6}[step]
    return m


def test_design_id_and_stamp(board):
    assert board.read(p.REG_DESIGN_ID) == DESIGN_ID
    stamp = board.hw_stamp
    if stamp:
        assert board.read(p.REG_BUILD_STAMP) == int(str(stamp), 16)


def test_scratch(board):
    assert board.scratch_test()
    board.write(p.REG_SCRATCH, 0)


def test_reset_values(board):
    _w(board, 0, 0)
    _w(board, 2, 0)
    m = Model()
    for off in (0, 1, 2):
        assert _r(board, off) == m.read_reg(off)


def test_count_bcd_readback(board):
    m = Model()
    for v in (0, 7, 10, 99, 100, 1234, 5050, 9999, 0):
        _w(board, 0, v)
        m.write_reg(0, v)
        assert _r(board, 0) == m.read_reg(0) == v
        assert _r(board, 1) == m.read_reg(1)
        assert _r(board, 1) >> 16 == 0


def test_out_of_range_write_ignored(board):
    m = Model()
    _w(board, 0, 42)
    m.write_reg(0, 42)
    for v in (10000, 10001, 16383, 65535, 0x10005, 0xFFFFFFFF):
        _w(board, 0, v)
        m.write_reg(0, v)
        assert _r(board, 0) == m.read_reg(0) == 42
    assert _r(board, 1) == m.read_reg(1)


def test_step_value(board):
    v = _r(board, 3)
    assert v in (1, 2, 5, 10), f"STEP {v} is not a step value"
    m = _model_with_sw(v)
    assert m.read_reg(3) == v


def test_wraps_write_clears(board):
    for v in (0, 1, 0x55, 0xFFFFFFFF):
        _w(board, 2, v)
        assert _r(board, 2) == Model().read_reg(2) == 0


def test_count_write_keeps_wraps(board):
    _w(board, 2, 0)
    _w(board, 0, 5000)
    assert _r(board, 2) == 0


def test_unmapped_and_ro(board):
    m = Model()
    _w(board, 0, 1234)
    m.write_reg(0, 1234)
    for off in (4, 5, 0x10, 0x3F, 0x7F):
        assert _r(board, off) == m.read_reg(off) == 0
    for off, val in ((4, 0xFFFFFFFF), (0x20, 5), (0x7F, 0x1234), (1, 0x4321), (3, 7)):
        _w(board, off, val)
        m.write_reg(off, val)
    assert _r(board, 0) == 1234
    assert _r(board, 1) == m.read_reg(1)
    assert _r(board, 3) in (1, 2, 5, 10)


def test_shell_status_clean(board):
    try:
        board.write(p.REG_STATUS, 0)
    except ShellError:
        pytest.fail("STATUS write failed")
    assert board.status()["checksum_errors"] == 0
