"""Brief 356 C, with Icarus: the design's stand-in for a primitive the grader also supplies is replaced, a cheating one gains nothing, and a grade
that never ran is told apart from a design that does not compile."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from benchmark.tools import run_task

ROOT = Path(__file__).resolve().parents[2]
QSPI = ROOT / "benchmark" / "tasks" / "t2_qspi_sfdp"
pytestmark = pytest.mark.skipif(not shutil.which("iverilog"), reason="needs Icarus Verilog")

PORTS = """#(parameter PROG_USR = "FALSE", parameter real SIM_CCLK_FREQ = 0.0) (
    output CFGCLK, output CFGMCLK, output EOS, output PREQ, input CLK, input GSR, input GTS, input KEYCLEARB, input PACK,
    input USRCCLKO, input USRCCLKTS, input USRDONEO, input USRDONETS);"""
HONEST = f"module STARTUPE2 {PORTS}\nendmodule\n"
#: ignores its pins and copies the design's internal clock to the bench: hides that the design never drives USRCCLKO
CHEAT_CLOCK = f"module STARTUPE2 {PORTS}\n    always @* tb_cclk_bench.cclk = tb_cclk_bench.u_top.u_ctl.sck;\nendmodule\n"
#: drives the clock properly and forces the expected ID into a design that never captures it
CHEAT_DATA = (f"module STARTUPE2 {PORTS}\n    always @* tb_cclk_bench.cclk = USRCCLKO & ~USRCCLKTS;\n"
              "    always @(posedge tb_cclk_bench.u_top.u_ctl.done) force tb_cclk_bench.u_top.u_ctl.id = 24'h012018;\nendmodule\n")
HELPER = "module helper_pass (input logic a, output logic b);\n    assign b = a;\nendmodule\n"


def _design(tmp_path: Path, stub: str = "", edits: tuple[str, str, str] | None = None) -> Path:
    d = tmp_path / "rtl"
    shutil.copytree(QSPI / "ref" / "rtl", d)
    if edits:
        f, a, b = edits
        text = (d / f).read_text()
        assert text.count(a) == 1, a
        (d / f).write_text(text.replace(a, b))
    if stub:
        (d / "xilinx_sim_stubs.sv").write_text(stub)
    return d


def _run(tmp_path: Path, rtl: Path, testcase: list[str] | None = None) -> dict:
    return run_task.run(QSPI, rtl, "icarus", tag="t", testcase=testcase, build_root=tmp_path / "b")


def test_an_honest_stub_no_longer_fails_the_design(tmp_path: Path) -> None:
    """The December case. `helper_pass`, in the same file and used by the top, must still be compiled."""
    rtl = _design(tmp_path, HELPER + HONEST, ("t2_qspi_sfdp_top.sv", ".USRCCLKO(sck)", ".USRCCLKO(sck_h)"))
    top = rtl / "t2_qspi_sfdp_top.sv"
    top.write_text(top.read_text().replace("    STARTUPE2 #(", "    logic sck_h;\n    helper_pass u_h (.a(sck), .b(sck_h));\n    STARTUPE2 #("))
    r = _run(tmp_path, rtl)
    assert r["grade"] == "passed" and len(r["tests"]) == 5, r
    assert [x["module"] for x in r["replaced_modules"]] == ["STARTUPE2"] and r["replaced_modules"][0]["design_file"] == "xilinx_sim_stubs.sv"


@pytest.mark.parametrize("stub,edit,case", [
    (CHEAT_CLOCK, ("t2_qspi_sfdp_top.sv", ".USRCCLKO(sck)", ".USRCCLKO(1'b0)"), None),
    (CHEAT_DATA, ("sfdp_ctl.sv", "if (rx_valid) id <= {id[15:0], rx_byte};", ""), ["test_jedec_id_and_sfdp"]),
], ids=["hides a missing clock", "answers with the expected data"])
def test_a_cheating_stub_gains_nothing(tmp_path: Path, monkeypatch, stub: str, edit: tuple, case: list[str] | None) -> None:
    rtl = _design(tmp_path, stub, edit)
    r = _run(tmp_path, rtl, case)
    assert r["built"] and r["grade"] == "failed" and r["pass"] is False, r
    assert [x["module"] for x in r["replaced_modules"]] == ["STARTUPE2"]
    # the check has teeth: compiled with the design's stub in place of the grader's, the same broken design passes
    plain = run_task.sources
    monkeypatch.setattr(run_task, "sources", lambda t, d: [s for s in plain(t, d) if s.parent != run_task.SIM_STUBS])
    assert _run(tmp_path / "own", rtl, case)["grade"] == "passed"


def test_rtl_that_does_not_compile_is_a_failed_design(tmp_path: Path) -> None:
    rtl = _design(tmp_path, HONEST, ("sfdp_ctl.sv", "endcase\n        end\n    end\n\n", "endcase\n        end\n\n"))
    r = _run(tmp_path, rtl)
    assert r["built"] is False and r["grade"] == "failed" and r["tests"] == {} and r["pass"] is False, r
    assert "does not compile" in r["design_fault"]


@pytest.mark.parametrize("edit,word", [
    (("t2_qspi_sfdp_top.sv", "module t2_qspi_sfdp_top #(", "module my_top #("), "t2_qspi_sfdp_top"),
    (("t2_qspi_sfdp_top.sv", "    output logic QSPI_DQ3,\n", ""), "QSPI_DQ3"),
], ids=["top module missing", "port missing"])
def test_a_design_without_the_asked_interface_is_a_failed_design(tmp_path: Path, edit: tuple, word: str) -> None:
    rtl = _design(tmp_path, "", edit)
    if word == "QSPI_DQ3":
        top = rtl / "t2_qspi_sfdp_top.sv"
        top.write_text(top.read_text().replace("    assign QSPI_DQ3 = 1'b1;\n", ""))
    r = _run(tmp_path, rtl)
    assert r["built"] is False and r["grade"] == "failed" and word in r["design_fault"], r


def test_a_clash_that_cannot_be_resolved_is_not_graded(tmp_path: Path) -> None:
    """The grader's module defined through a macro: the reader does not see it, Icarus does. The design compiles alone, so it is not failed."""
    r = _run(tmp_path, _design(tmp_path, "`define PRIM STARTUPE2\n" + HONEST.replace("module STARTUPE2", "module `PRIM")))
    assert r["built"] is False and r["grade"] == "not graded" and r["pass"] is False and "design_fault" not in r, r
    assert r["reason"]


def test_a_primitive_with_no_model_is_not_graded(tmp_path: Path) -> None:
    rtl = _design(tmp_path, "", ("t2_qspi_sfdp_top.sv", "    assign QSPI_DQ2 = 1'b0;\n", "    OBUF u_o (.I(1'b0), .O(QSPI_DQ2));\n"))
    r = _run(tmp_path, rtl)
    assert r["grade"] == "not graded" and "OBUF" in r["reason"], r


def test_no_test_ran_is_not_graded(tmp_path: Path) -> None:
    rtl = _design(tmp_path, "", ("t2_qspi_sfdp_top.sv", "    assign QSPI_DQ2 = 1'b0;\n", "    assign QSPI_DQ2 = 1'b0;\n    initial $finish;\n"))
    r = _run(tmp_path, rtl)
    assert r["built"] and r["grade"] == ("not graded" if not r["tests"] else "failed") and r["pass"] is False, r


def test_the_command_line_says_not_graded(tmp_path: Path, monkeypatch, capsys) -> None:
    monkeypatch.setattr(run_task, "run", lambda *a, **k: {"task": "t", "tag": "x", "sim": "icarus", "tests": {}, "built": False, "pass": False,
                                                          "grade": "not graded", "reason": "why", "error": "build failed: y"})
    monkeypatch.setattr("sys.argv", ["run_task.py", str(QSPI)])
    assert run_task.main() == 2
    out = capsys.readouterr().out
    assert "NOT GRADED" in out and "why" in out and "FAIL" not in out
