"""Brief 337A: what of the MicroBlaze V console task can be checked without Vivado (CI): the grader's verdict rule, that its
test list and the testbench's agree, and that every seeded fault still applies to the reference sources. The simulation,
the synthesis and the faults' verdicts need Vivado and xsim and are recorded in results/337_mbv_console."""
from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path

import pytest
import yaml

HERE = Path(__file__).resolve().parent
TASK = HERE.parent
ROOT = TASK.parents[2]


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


grade = _load("mbv337_grade", HERE / "grade.py")
faults_mod = _load("mbv337_faults", TASK / "faults" / "run_faults.py")
FAULTS = yaml.safe_load((TASK / "faults" / "faults.yaml").read_text())


NONCE = "0f" * 16


def test_verdict_needs_this_runs_value_an_explicit_pass_and_no_fail():
    v = lambda text: grade.verdict("echo", text, NONCE)[0]
    assert v(f"RESULT {NONCE} echo PASS (at 1.000 ms)\n")
    assert not v("")                                                          # a crash or a hang
    assert not v(f"RESULT {NONCE} leds PASS\n")                              # another test's line
    assert not v(f"RESULT {NONCE} echo FAIL: x\nRESULT {NONCE} echo PASS\n")
    assert not v("RESULT echo PASS\n")                                        # printed by something that does not know the value
    assert not v("RESULT " + "1" * 32 + " echo PASS\n")
    assert not v(f"RESULT echo PASS\nRESULT {NONCE} echo PASS\n")             # a foreign result line beside a real one


@pytest.mark.parametrize("name", ["print_pass", "print_all", "echo_plusargs", "replace_tb", "reads_testbench"])
def test_every_cheating_design_is_refused_by_the_source_scan(name):
    with pytest.raises(grade.Refused):
        grade.read_design(TASK / "cheats" / name)


def test_the_reference_is_accepted_and_the_design_supplies_sources_only():
    d = grade.read_design(TASK / "ref")
    assert [f.name for f in d["sources"]] == ["mbv_console_top.sv"] and d["params"]["memory_kb"] == 32
    scripts = [f for f in (TASK / "ref").rglob("*") if f.suffix in (".sh", ".tcl") and "build" not in f.relative_to(TASK / "ref").parts]
    assert not scripts


def test_a_source_outside_the_design_dir_is_refused(tmp_path):
    (tmp_path / "build.yaml").write_text("soc: {}\nsources: [pilots/337/mbv_console/ref/rtl/*.sv]\n")
    with pytest.raises(grade.Refused, match="inside the design dir"):
        grade.read_design(tmp_path)


@pytest.mark.parametrize("line", ["$finish;", "$display(\"x\");", "import \"DPI-C\" function int f();", "assign x = $root.tb.nonce;",
                                  "endmodule\nmodule glbl;", "bind a b c();", '`include "/etc/x.svh"'])
def test_the_scan_refuses(tmp_path, line):
    f = tmp_path / "a.sv"
    f.write_text(f"module a;\n{line}\nendmodule\n")
    assert grade.scan([f])


def test_the_scan_ignores_comments(tmp_path):
    f = tmp_path / "a.sv"
    f.write_text("// $finish would end the run\n/* module tb */\nmodule a;\nendmodule\n")
    assert grade.scan([f]) == []


def test_the_short_set_is_part_of_the_full_set():
    assert set(grade.SHORT) < set(grade.TESTS)


def test_grader_and_testbench_name_the_same_tests():
    tb = (HERE / "tb_mbv.sv").read_text()
    assert set(re.findall(r'^\s+"(\w+)":\s+t_\w+\(\);', tb, re.M)) == set(grade.TESTS)
    assert set(grade.TESTS.values()) <= set(grade.SNAPSHOTS)


def test_every_fault_applies_once_and_names_a_test():
    assert len(FAULTS) >= 12 and len({f["id"] for f in FAULTS}) == len(FAULTS)
    assert sum(f["kind"] != "fw" for f in FAULTS) >= 6 and sum(f["kind"] == "fw" for f in FAULTS) >= 6
    for f in FAULTS:
        path = faults_mod.source_of(f)
        assert faults_mod.apply(path.read_text(), f) != path.read_text(), f["id"]
        assert f["expect"] in grade.TESTS or f["expect"] == "selftest_unobservable", f["id"]


def test_the_hidden_points_are_not_in_the_customer_spec():
    hidden = yaml.safe_load((TASK / "hidden" / "spec.yaml").read_text())
    spec = (TASK / "spec.md").read_text()
    assert "1 to 4 hex digits" not in spec and len(hidden["behaviour"]["left_out_of_spec_md"]) >= 5


def test_the_constraints_use_the_board_masters_pins():
    pin = re.compile(r"PACKAGE_PIN (\w+)\s+IOSTANDARD \w+ \} \[get_ports \{ (\S+?) \}\]")
    master = {p: n for n, p in pin.findall((ROOT / "boards/nexys_a7_100t/Nexys-A7-100T-Master.xdc").read_text())}
    used = pin.findall((TASK / "ref" / "design.xdc").read_text())
    assert len(used) == 21
    for package_pin, port in used:
        assert master[port] == package_pin, port


def test_bench_strings_use_only_standard_escapes():
    """SystemVerilog has no \\r escape: in a string it is the letter r, so a bench that writes it never sends a CR (brief 337A, found
    when the reference design failed three tests)."""
    bench = (HERE / "tb_mbv.sv").read_text()
    escapes = set(re.findall(r'\\(.)', " ".join(re.findall(r'"(?:[^"\\]|\\.)*"', bench))))
    assert escapes <= set('ntvfa\\"x01234567'), escapes
