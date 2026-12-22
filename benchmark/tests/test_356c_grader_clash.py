"""Brief 356 C: a file clash between the design and the grader is not a failed design, and never a pass.

The Python half (no simulator): which module definitions are taken out of a design's files, what stays, and how a grade that never ran is told
apart from a design that failed. The Icarus half is test_356c_grader_clash_rtl.py.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from benchmark.tools import run_task

ROOT = Path(__file__).resolve().parents[2]
QSPI = ROOT / "benchmark" / "tasks" / "t2_qspi_sfdp"

STUBS = """\
`ifndef SYNTHESIS
module xpm_cdc_single #(parameter int DEST_SYNC_FF = 4) (input logic src_in, dest_clk, output logic dest_out);
    always_ff @(posedge dest_clk) dest_out <= src_in;
endmodule

// module STARTUPE2 in a comment is not a definition
module STARTUPE2 #(parameter PROG_USR = "endmodule") (input logic USRCCLKO, input logic USRCCLKTS);
`ifdef SOMETHING
    wire a;
`endif
endmodule : STARTUPE2

module other; STARTUPE2 u (.USRCCLKO(1'b0), .USRCCLKTS(1'b0)); endmodule
`endif
"""


def _rtl(tmp_path: Path, **files: str) -> Path:
    d = tmp_path / "rtl"
    d.mkdir()
    for n, t in files.items():
        (d / n.replace("__", ".")).write_text(t)
    return d


def test_only_the_clashing_module_is_taken_out(tmp_path: Path) -> None:
    rtl = _rtl(tmp_path, stubs__sv=STUBS, top__sv="module t2_qspi_sfdp_top; endmodule\n")
    srcs, replaced = run_task.use_grader_modules(run_task.sources(QSPI, rtl), rtl, tmp_path / "work")
    assert replaced == [{"module": "STARTUPE2", "design_file": "stubs.sv", "grader_file": "STARTUPE2.v"}]
    kept = next(s for s in srcs if s.name == "stubs.sv")
    assert kept.parent != rtl and rtl / "top.sv" in srcs                # a file with no clash is compiled where it is
    assert set(run_task.modules_in(kept.read_text())) == {"xpm_cdc_single", "other"}
    assert "STARTUPE2 u (" in kept.read_text()                          # the instance stays: it now gets the grader's module
    assert kept.read_text().count("\n") == STUBS.count("\n")             # line numbers in messages still hold
    for d in ("`ifndef", "`ifdef", "`endif"):
        assert kept.read_text().count(d) == STUBS.count(d)
    assert (rtl / "stubs.sv").read_text() == STUBS                      # the design's own file is never written


def test_no_clash_leaves_the_sources_as_they_were(tmp_path: Path) -> None:
    srcs = run_task.sources(QSPI, QSPI / "ref" / "rtl")
    assert run_task.use_grader_modules(srcs, QSPI / "ref" / "rtl", tmp_path / "work") == (srcs, [])
    assert not (tmp_path / "work").exists()


@pytest.mark.parametrize("text", ["module \\STARTUPE2 (input a); endmodule\n", "macromodule STARTUPE2; endmodule\n",
                                  "module automatic STARTUPE2; endmodule\n", "module/**/STARTUPE2; endmodule\n"])
def test_other_spellings_of_the_same_module_are_taken_out_too(tmp_path: Path, text: str) -> None:
    rtl = _rtl(tmp_path, s__sv=text)
    _, replaced = run_task.use_grader_modules(run_task.sources(QSPI, rtl), rtl, tmp_path / "work")
    assert [r["module"] for r in replaced] == ["STARTUPE2"]


def test_a_shell_module_is_the_graders_too(tmp_path: Path) -> None:
    rtl = _rtl(tmp_path, sync2__sv="module sync2; endmodule\n", mine__sv="module mine; endmodule\n")
    srcs, replaced = run_task.use_grader_modules(run_task.sources(QSPI, rtl), rtl, tmp_path / "work")
    assert [r["module"] for r in replaced] == ["sync2"]
    assert run_task.modules_in((tmp_path / "work" / "sync2.sv").read_text()) == [] and tmp_path / "work" / "sync2.sv" in srcs


@pytest.mark.parametrize("result,grade", [
    ({"built": True, "tests": {"a": True}, "pass": True}, "passed"),
    ({"built": True, "tests": {"a": True, "b": False}, "pass": False}, "failed"),
    ({"built": True, "tests": {}, "pass": False}, "not graded"),
    ({"built": False, "tests": {}, "pass": False}, "not graded"),
    ({"built": False, "tests": {}, "pass": False, "design_fault": "its own RTL does not compile"}, "failed"),
])
def test_the_grade_of_a_result(result: dict, grade: str) -> None:
    assert run_task.grade_of(result) == grade
    assert run_task.grade_of({**result, "grade": grade}) == grade


def test_a_score_file_from_before_is_read_the_same_way() -> None:
    """The recorded file of the December run: built false, no tests, no `grade` key."""
    old = json.loads('{"task": "t2_qspi_sfdp", "built": false, "tests": {}, "pass": false, "error": "build failed: x"}')
    assert run_task.grade_of(old) == "not graded"


def test_every_reader_keeps_the_two_cases_apart() -> None:
    """A live reader that turns the result into its own record carries the grade on, not only `pass`. The drivers of finished sets
    (results/36_*, results/42_*, benchmark/v2/runs/) are records of what was run, with the old scorer pinned, and stay as they were."""
    for f in ("agent/graph/closure_task.py", "benchmark/drills/lib/grade_fsm.py", "benchmark/tools/check_task.py", "flow/vhdl_score.py"):
        assert "grade_of(" in (ROOT / f).read_text() or '"grade"' in (ROOT / f).read_text(), f
    assert "use_grader_modules(" in (ROOT / "benchmark/drills/lib/sim_enable_check.py").read_text()
    from tools import run_record
    assert run_record.hidden_result({"score": {"pass": False, "tests": {}, "grade": "not graded"}})[0] == run_record.UNKNOWN
    assert run_record.hidden_result({"score": {"pass": False, "tests": {"a": False}, "grade": "failed"}})[0] is False
    assert run_record.hidden_result({"score": {"pass": False, "tests_passed": 0, "tests_total": 0}})[0] is False      # an old record keeps its outcome


def test_a_mutant_that_was_never_graded_is_not_called_killed(tmp_path: Path, monkeypatch) -> None:
    from benchmark.tools import check_task
    monkeypatch.setattr(run_task, "run", lambda *a, **k: {"built": False, "tests": {}, "pass": False, "grade": "not graded"})
    r = check_task.check(ROOT / "benchmark" / "tasks" / "t1_gray_stepper", "icarus", {"mutants"}, tmp_path)
    assert r["mutants_total"] and r["mutants_killed"] == 0
