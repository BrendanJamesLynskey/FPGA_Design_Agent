"""Brief 353, items 3 and 4: bring-up of a DE10-Lite design over the test shell's UART, with a fake programmer and a fake serial port. Written before the code."""
from __future__ import annotations

import hashlib
import json
import shutil
import uuid
from pathlib import Path

import pytest

from flow import bringup, hw
from flow.quartus import project as qp
from flow.quartus import serial_port as sp
from flow.tests import de10_fakes as f

ROOT = Path(__file__).resolve().parents[2]
DID = 0x44453130          # "DE10"
HW_TEST = '''import pytest
from shell.host import protocol as p
from shell.host.fpga_shell import FpgaShell
pytestmark = pytest.mark.hw


def test_window(request):
    with FpgaShell.open(request.config.getoption("--hw-port"), timeout_s=0.5) as sh:
        assert sh.identify()["build_stamp"] == int(request.config.getoption("--hw-stamp"), 16)
        sh.write(p.WINDOW_BASE, 7)
        assert sh.read(p.WINDOW_BASE) == {want}
'''


def make_design(d: Path) -> dict:
    """A design with a finished (synthetic) build, as run_quartus.sh leaves it."""
    (d / "rtl").mkdir(parents=True)
    (d / "tests").mkdir()
    (d / "rtl" / "top.sv").write_text("module top (input logic MAX10_CLK1_50);\n  fpga_shell #(.DESIGN_ID(32'h4445_3130)) u ();\nendmodule\n")
    (d / "design.sdc").write_text("# clock\n")
    (d / "tests" / "test_d_hw.py").write_text(HW_TEST.format(want=7))
    (d / "build.yaml").write_text(f"top: top\npart: {f.DEVICE}\nboard: de10_lite\nsources: [{d}/rtl/*.sv]\nconstraints: [{d}/design.sdc]\ngenerics: {{}}\n")
    b = d / "build" / "base"
    b.mkdir(parents=True)
    (b / "top.sof").write_bytes(f.sof_bytes())
    sha, src = hashlib.sha256(f.sof_bytes()).hexdigest(), qp.sources_sha256([d / "rtl" / "top.sv", d / "design.sdc"])
    (b / "prepare.json").write_text(json.dumps({"top": "top", "board": "de10_lite", "part": f.DEVICE, "sources_sha256": src, "build_stamp": src[:8], "generics": {"BUILD_STAMP": str(int(src[:8], 16))}}))
    (b / "gates.json").write_text(json.dumps({"vendor": "quartus", "pass": True, "bitstream": {"file": "top.sof", "sha256": sha}}))
    return {"sha": sha, "stamp": int(src[:8], 16)}


@pytest.fixture
def bench(tmp_path, monkeypatch):
    d = ROOT / "runs" / f"_pytest_{uuid.uuid4().hex[:8]}" / "d353"
    info = make_design(d)
    boards = []

    def start(design_id=DID, stamp=None, mode="ok", entry=True, port=None, **scenario):
        t = f.fake_tools(tmp_path, **scenario)
        b = f.FakeBoard(t.loaded, design_id, info["stamp"] if stamp is None else stamp, mode)
        boards.append(b)
        monkeypatch.setenv("FDA_QUARTUS_PGM_BIN", str(t.bin))
        monkeypatch.setenv("BOARD_LOCK", str(tmp_path / "board.lock"))
        monkeypatch.setattr(sp, "list_ports", lambda: [b.port(**(port or {}))])
        bf = tmp_path / "boards.yaml"
        bf.write_text(json.dumps({"boards": {"de10_lite": {"cable": f.CABLE, "uart": b.path, "power_source": "usb"}} if entry else {}}))
        monkeypatch.setattr(hw, "BOARDS_FILE", bf)
        monkeypatch.setattr(hw, "HwServer", lambda *a, **k: pytest.fail("a Vivado hardware server was started for a Quartus board"))
        t.board = b

        def run(*extra, sha=None):
            rc = bringup.main([str(d), "--board", "de10_lite", "--results-dir", str(tmp_path / "res"), "--approved-sha256", sha or info["sha"], *extra])
            r = json.loads((tmp_path / "res" / "d353_bringup.json").read_text())
            assert (rc == 0) == r["pass"] and not (tmp_path / "board.lock").exists()
            assert b.path not in json.dumps(r) and "FAKEPICO" not in json.dumps(r)
            return r
        t.run, t.d = run, d
        return t
    yield start
    for b in boards:
        b.close()
    shutil.rmtree(d.parent, ignore_errors=True)


def failed(r, step, *words, loaded=False, design_fault=False):
    assert not r["pass"] and r["failed_step"] == step and list(r["steps"])[-1] == step, r
    assert all(w in r["why"] for w in words), r["why"]
    assert r["image_loaded"] is loaded and r["design_fault"] is design_fault


def test_the_whole_path_passes(bench):
    r = bench().run()
    assert r["pass"] and list(r["steps"]) == ["build_ok", "discover", "program_base", "identity", "uart_tests", "still_alive"]
    assert r["image_loaded"] is True and r["steps"]["uart_tests"]["tests"] == 1 and r["steps"]["program_base"]["checksum"] == "0x00123ABC"
    assert r["steps"]["identity"]["design_id"] == "0x44453130" and r["steps"]["identity"]["build_id"] == "not available"
    assert "sources" in r["steps"]["identity"]["proves"] and r["operating_conditions"].startswith("not read")


# ---- the seeded faults --------------------------------------------------------------------------------------------------------------------

def test_another_design_id(bench):
    failed(bench(design_id=0x4752_4159).run(), "identity", "0x47524159", "0x44453130", loaded=True)


def test_another_build_stamp(bench):
    failed(bench(stamp=0x1234).run(), "identity", "00001234", loaded=True)


def test_a_silent_uart(bench):
    t = bench(mode="silent")
    failed(t.run(), "identity", "no answer", "IO0", "IO1", loaded=True)
    assert t.board.rx                       # it was asked


def test_wrong_hash(bench):
    failed(bench().run(sha="0" * 64), "build_ok", "not the approved")


def test_no_approval(bench):
    t = bench()
    with pytest.raises(SystemExit):
        bringup.main([str(t.d), "--board", "de10_lite"])
    assert not t.calls()


def test_wrong_jtag_id_two_boards_and_no_board(bench):
    failed(bench(cables=[{"cable": f.CABLE, "ids": ["020F30DD"]}]).run(), "discover", "020F30DD")
    failed(bench(cables=[{"cable": f.CABLE, "ids": [f.IDCODE]}, {"cable": "USB-Blaster [1-6]", "ids": [f.IDCODE]}]).run(), "discover", "2 cables")
    failed(bench(cables=[]).run(), "discover", "no USB-Blaster")


def test_no_local_board_entry(bench):
    t = bench(entry=False)
    failed(t.run(), "discover", "de10_lite")
    assert not t.calls()


def test_a_programmer_without_its_success_line(bench):
    t = bench(omit="Configuration succeeded")
    r = t.run()
    failed(r, "program_base", "did not report", loaded=None)
    assert not t.board.rx                   # nothing after it ran


def test_another_boards_serial_port(bench):
    t = bench(port={"vid": 0x0403, "pid": 0x6010})
    failed(t.run(), "discover", "FT2232H")
    assert not t.board.rx and not [c for c in t.calls() if c[0] == "quartus_pgm"]


def test_a_renamed_pof(bench):
    t = bench()
    p = t.d / "build" / "base" / "top.sof"
    p.write_bytes(f.pof_bytes())
    failed(t.run(sha=hashlib.sha256(p.read_bytes()).hexdigest()), "build_ok", "not an SRAM image")


def test_changed_sources_a_failed_gate_and_a_missing_stamp(bench):
    t = bench()
    g = t.d / "build" / "base" / "gates.json"
    keep = g.read_text()
    g.write_text(json.dumps({**json.loads(keep), "pass": False}))
    failed(t.run(), "build_ok", "gates")
    g.write_text(keep)
    pr = t.d / "build" / "base" / "prepare.json"
    keep = pr.read_text()
    pr.write_text(json.dumps({**json.loads(keep), "generics": {}}))
    failed(t.run(), "build_ok", "BUILD_STAMP", design_fault=True)
    pr.write_text(keep)
    (t.d / "design.sdc").write_text("# edited\n")
    failed(t.run(), "build_ok", "sources")
    assert not t.calls()


def test_the_spec_and_the_rtl_must_agree_on_the_design_id(bench):
    t = bench()
    (t.d / "spec.yaml").write_text("design_id: 0x11111111\n")
    failed(t.run(), "build_ok", "0x11111111", design_fault=True)


def test_a_failing_design_test_is_the_designs(bench):
    t = bench()
    (t.d / "tests" / "test_d_hw.py").write_text(HW_TEST.format(want=8))
    failed(t.run(), "uart_tests", loaded=True, design_fault=True)


def test_a_board_that_goes_silent_during_the_tests_is_not_called_a_design_fault(bench):
    t = bench()
    (t.d / "tests" / "test_d_hw.py").write_text(HW_TEST.format(want="(p.WINDOW_BASE and sh.write(p.WINDOW_BASE + 0x7F, 0xDEAD))"))
    real = t.board.model.feed

    def feed(d):
        if b"\xad\xde" in d:
            t.board.mode = "silent"
            return b""
        return real(d)
    t.board.model.feed = feed
    failed(t.run(), "uart_tests", "no longer answers", loaded=True, design_fault=False)


def test_no_hardware_tests_is_a_failure_unless_the_caller_says_identity_only(bench):
    t = bench()
    (t.d / "tests" / "test_d_hw.py").unlink()
    failed(t.run(), "build_ok", "test_*_hw.py", design_fault=True)
    r = t.run("--identity-only")
    assert r["pass"] and r["identity_only"] is True and "uart_tests" not in r["steps"]


def test_the_vivado_transport_is_not_given_the_new_options():
    with pytest.raises(SystemExit):
        bringup.main(["designs/t1_dimmer_counter", "--board", "nexys_a7_100t", "--approved-sha256", "0" * 64])
