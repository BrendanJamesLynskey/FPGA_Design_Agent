"""Brief 359: an assertion that fails at run time is not a compile error.

Verilator prints one as ``%Error: <file>:<line>: Assertion failed in <scope>``, and ``classify_sim`` read every ``%Error`` as a compile error, so the
failure was "certainly" the RTL role's and the Verifier, who may have written the assertion, was never told. The texts are recorded runs of a small
neutral design and checker (results/359_assertion_owner/capture.py); no simulator and no model call here. The tests that reach the repeat hints read
the private prompts."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
import yaml

from agent.graph import repair
from flow import traceability as TR
from flow import verif_gates as G

ROOT = Path(__file__).resolve().parents[2]
RUNS = json.loads((Path(__file__).parent / "fixtures" / "359_assertion_outputs.json").read_text())
FAILED_ASSERT = ["verilator/immediate", "verilator/immediate_msg", "verilator/property", "verilator/property_msg", "verilator/error",
                 "verilator/fatal", "verilator/in_rtl", "icarus/fatal", "icarus/assert_fatal"]
COMPILE_ERROR = ["verilator/syntax", "icarus/syntax", "verilator/unknown_module", "icarus/unknown_module", "verilator-lint/width"]


def _ev(case: str) -> dict:
    r = RUNS[case]
    return {"lint": {"ok": True}, "standards_fails": [], "constants": None, "contract": {"ok": True},
            "simulate": {"ok": False, "first_failure": r["first_failure"], "text": r["text"]},
            "verif": {"reached": "V2"}, "verif_level": "V2", "spec_test": {}}


@pytest.mark.parametrize("case", FAILED_ASSERT)
def test_a_failed_run_time_assertion_is_a_mismatch(case):
    r = RUNS[case]
    assert not r["ok"] and repair.classify_sim(r["first_failure"], r["text"]) == ("rtl", "mismatch")


@pytest.mark.parametrize("case", COMPILE_ERROR)
def test_a_compile_error_stays_code(case):
    r = RUNS[case]
    assert not r["ok"] and repair.classify_sim(r["first_failure"], r["text"]) == ("rtl", "code")


def test_a_compile_error_beside_a_failed_assertion_stays_code():
    both = RUNS["verilator/syntax"]["text"] + "\n" + RUNS["verilator/property"]["log_errors"][0]
    assert repair.classify_sim(None, both) == ("rtl", "code")


def test_a_stop_with_no_failed_assertion_stays_code():
    assert repair.classify_sim(None, "%Error: /work/design/rtl/pulse.sv:7: Verilog $stop\nAborting...") == ("rtl", "code")


def test_icarus_does_not_fail_a_test_on_error_or_a_plain_assert():
    """Recorded, not changed: only ``$fatal`` fails an Icarus run, so there is nothing to route."""
    for case in ("icarus/error", "icarus/assert"):
        assert RUNS[case]["ok"] and RUNS[case]["log_errors"][0].startswith("ERROR:")


@pytest.mark.parametrize("case", FAILED_ASSERT)
def test_the_first_failure_is_the_rtl_roles_alone(case):
    owners, sig = repair.stage2_owners(_ev(case), repeat=0)
    assert list(owners) == ["rtl"] and "tests:" not in sig


@pytest.mark.parametrize("case", FAILED_ASSERT)
def test_from_the_second_equal_failure_the_verifier_hears(case):
    events: list[dict] = []
    owners, _ = repair.stage2_owners(_ev(case), repeat=1, events=events)
    assert list(owners) == ["tests", "rtl"] and [e["event"] for e in events] == ["p1_hint_sent"]
    assert list(repair.stage2_owners(_ev(case), repeat=2)[0]) == ["model", "tests", "rtl"]


@pytest.mark.parametrize("case", COMPILE_ERROR)
def test_a_compile_error_never_reaches_the_verifier(case):
    assert list(repair.stage2_owners(_ev(case), repeat=3)[0]) == ["rtl"]


@pytest.mark.parametrize("case,file,line,scope", [
    ("verilator/property", "verif/checkers/pulse_checker.sv", 3, "pulse_top.u_checker.A_never_two"),
    ("verilator/immediate_msg", "verif/checkers/pulse_checker.sv", 4, "pulse_top.u_checker.A_never_two"),
    ("verilator/fatal", "verif/checkers/pulse_checker.sv", 4, "pulse_top.u_checker"),
    ("icarus/fatal", "verif/checkers/pulse_checker.sv", 4, None),
])
def test_both_roles_are_told_which_bench_assertion_failed(case, file, line, scope):
    owners, _ = repair.stage2_owners(_ev(case), repeat=1)
    for text in (owners["rtl"][0], owners["tests"][0]):
        assert f"failed assertion in {file} line {line}" in text
        assert scope is None or f"({scope})" in text


def test_an_assertion_in_the_rtl_is_not_called_a_bench_assertion():
    owners, _ = repair.stage2_owners(_ev("verilator/in_rtl"), repeat=1)
    assert "failed assertion in" not in owners["rtl"][0] + owners["tests"][0]


# ---- can the Verifier pass by deleting or weakening the assertion? --------------------------------------------------------------------------
T1 = ROOT / "designs" / "t1_dimmer_counter"
BLANK = "`V_SAME(A_SC_BLANK, 1'b1, (~an & $past(blank)) == 8'd0)"


def _t1(tmp_path: Path, checker_edit, drop_from_plan: bool = False) -> dict:
    """The V1 checks of a copy of T1 with one assertion edited, as the plan-and-traceability gate reads it."""
    d = tmp_path / "t1"
    shutil.copytree(T1, d, ignore=shutil.ignore_patterns("build", "__pycache__"))
    chk = d / "verif" / "checkers" / "scan_checker.sv"
    assert BLANK in chk.read_text()
    chk.write_text(checker_edit(chk.read_text()))
    plan = d / "verif" / "testplan.yaml"
    data = yaml.safe_load(plan.read_text().replace("designs/t1_dimmer_counter/", f"{d}/"))
    data["design_rtl"] = f"{d}/rtl/"
    if drop_from_plan:
        for r in data["requirements"]:
            r["assertions"] = [a for a in r.get("assertions", []) if a != "A_SC_BLANK"]
    plan.write_text(yaml.safe_dump(data, sort_keys=False))
    return G.evaluate(d, tmp_path / "noruns", [], tmp_path / "noformal", None, None)["stages"]["V1"]["checks"]


def test_a_deleted_assertion_the_testplan_names_fails_v1(tmp_path):
    c = _t1(tmp_path, lambda t: t.replace(BLANK, ""))["unresolved_references"]
    assert not c["pass"] and any("A_SC_BLANK" in x for x in c["value"])


def test_gap_an_assertion_deleted_from_checker_and_testplan_passes_v1(tmp_path):
    c = _t1(tmp_path, lambda t: t.replace(BLANK, ""), drop_from_plan=True)
    assert c["unresolved_references"]["pass"] and c["requirements_without_a_check"]["pass"]


def test_gap_a_weakened_assertion_passes_v1(tmp_path):
    c = _t1(tmp_path, lambda t: t.replace(BLANK, "`V_SAME(A_SC_BLANK, 1'b1, 1'b1)"))
    assert c["unresolved_references"]["pass"] and c["requirements_without_a_check"]["pass"]


def test_gap_traceability_hashes_only_the_first_line_of_an_assertion(tmp_path):
    f = tmp_path / "c.sv"

    def sha(body: str) -> str:
        f.write_text(f"module c(input logic clk, input logic a);\n{body}\nendmodule\n")
        return TR.checker_artefacts(tmp_path, set())[0]["source_sha256"]

    base = sha("A_x: assert property (@(posedge clk)\n    a);")
    assert sha("A_x: assert property (@(posedge clk) 1'b1\n    );") != base
    assert sha("A_x: assert property (@(posedge clk)\n    1'b1);") == base


_A = "[1250] %Error: chk.sv:24: Assertion failed in top.u_chk.A_x: 'assert' failed."
_S = "%Error: /work/design/verif/checkers/chk.sv:24: Verilog $stop"


@pytest.mark.parametrize("ff,output", [
    ({"test": "t", "message": [_A, _S]}, _A + "\n" + _S + "\n" + "z" * 5900),       # the 6000-character window starts inside the assertion line
    ({}, _A + "\n" + _S + "\n" + "z" * (6000 - len(_S) - 2)),                       # no parsed failure; the window starts at the $stop line
    ({"test": "t", "log_errors": [_S]}, _A + "\n" + _S),                            # the assertion is only in the log
    ({"test": "t", "message": [_A]}, _S),                                           # the $stop is only in the log
])
def test_a_cut_log_does_not_part_the_stop_from_its_assertion(ff, output):
    assert repair.classify_sim(ff, output) == ("rtl", "mismatch")


def test_a_compile_error_beside_a_cut_assertion_stays_code():
    bad = "%Error: /work/design/rtl/top.sv:9:3: syntax error, unexpected ';'"
    assert repair.classify_sim({}, _A + "\n" + _S + "\n" + "z" * 5000 + "\n" + bad)[1] == "code"
    assert repair.classify_sim({"test": "t", "message": [_A]}, _S.replace(":24:", ":25:"))[1] == "code"
