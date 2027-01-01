"""Brief 530: a name used above its declaration is refused before a Vivado build (flow/declared_first.py). Each refused form is planted and
has a clean twin. The messages are xvlog 2026.1's own, recorded, so the judging runs in CI; the last tests run xvlog itself where Vivado is."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import uuid
from pathlib import Path

import pytest

from flow import declared_first as D
from flow.version_pin import vivado_path

ROOT = Path(__file__).resolve().parents[2]
XVLOG = Path(vivado_path()).parent / "xvlog"
needs_xvlog = pytest.mark.skipif(not XVLOG.is_file(), reason="needs Vivado's xvlog (the build PC)")
needs_runner = pytest.mark.skipif(shutil.which("systemd-run") is None, reason="needs systemd-run")

PLANTED = {   # name: (source, xvlog 2026.1's message on it, line of the use)
    "var__assign": (
        "module sub(input logic i, output logic o); assign o = i; endmodule\nmodule top(input logic clk, input logic a, output logic y);\n  assign y = a ^ x;\n  logic x = 1'b0;\nendmodule\n",
        "ERROR: [VRFC 10-3380] identifier 'x' is used before its declaration [{f}:3]",
        3),
    "net__always": (
        'module sub(input logic i, output logic o); assign o = i; endmodule\nmodule top(input logic clk, input logic a, output logic y);\n  logic q;\n  always_ff @(posedge clk) q <= a ^ x;\n  assign y = q;\n  wire x = a;\nendmodule\n',
        "ERROR: [VRFC 10-3380] identifier 'x' is used before its declaration [{f}:4]",
        4),
    "net_bare__port": (
        'module sub(input logic i, output logic o); assign o = i; endmodule\nmodule top(input logic clk, input logic a, output logic y);\n  sub i_sub (.i(x), .o(y));\n  wire x;\n  assign x = a;\nendmodule\n',
        "ERROR: [VRFC 10-2938] 'x' is already implicitly declared on line 3 [{f}:4]",
        3),
    "param__width": (
        'module sub(input logic i, output logic o); assign o = i; endmodule\nmodule top(input logic clk, input logic a, output logic y);\n  logic [W-1:0] v;\n  localparam W = 2;\n  assign v = {a,a}; assign y = v[0];\nendmodule\n',
        "ERROR: [VRFC 10-3380] identifier 'W' is used before its declaration [{f}:3]",
        3),
    "param__instparam": (
        'module psub #(parameter P=0)(input logic i, output logic o); assign o=i; endmodule\nmodule sub(input logic i, output logic o); assign o = i; endmodule\nmodule top(input logic clk, input logic a, output logic y);\n  psub #(.P(Q)) i (.i(a), .o(y));\n  localparam Q = 1;\nendmodule\n',
        "ERROR: [VRFC 10-3380] identifier 'Q' is used before its declaration [{f}:4]",
        4),
    "param__port": (
        "module sub(input logic i, output logic o); assign o = i; endmodule\nmodule top(input logic clk, input logic a, output logic y);\n  sub i_sub (.i(X), .o(y));\n  parameter X = 1'b1;\nendmodule\n",
        "ERROR: [VRFC 10-2934] 'X' is already declared [{f}:4]",
        3),
    "lparam__assign": (
        "module sub(input logic i, output logic o); assign o = i; endmodule\nmodule top(input logic clk, input logic a, output logic y);\n  assign y = a ^ X;\n  localparam X = 1'b1;\nendmodule\n",
        "ERROR: [VRFC 10-3380] identifier 'X' is used before its declaration [{f}:3]",
        3),
    "enum__always": (
        'module sub(input logic i, output logic o); assign o = i; endmodule\nmodule top(input logic clk, input logic a, output logic y);\n  logic q;\n  always_ff @(posedge clk) q <= a ^ E1;\n  assign y = q;\n  typedef enum logic {E0, E1} e_t;\nendmodule\n',
        "ERROR: [VRFC 10-3380] identifier 'E1' is used before its declaration [{f}:4]",
        4),
    "typedef__assign": (
        'module sub(input logic i, output logic o); assign o = i; endmodule\nmodule top(input logic clk, input logic a, output logic y);\n  wire t_t s = a;\n  assign y = s;\n  typedef logic t_t;\nendmodule\n',
        "ERROR: [VRFC 10-3762] type 't_t' is used before its declaration [{f}:3]",
        3),
    "genvar__genblk": (
        'module sub(input logic i, output logic o); assign o = i; endmodule\nmodule top(input logic clk, input logic a, output logic y);\n  if (1) begin : h\n    for (i = 0; i < 1; i++) begin : g\n      assign y = a;\n    end\n  end\n  genvar i;\nendmodule\n',
        "ERROR: [VRFC 10-3365] generate loop index 'i' is not defined as a genvar [{f}:4]",
        4),
    "implwire__port_out": (
        'module sub(input logic i, output logic o); assign o = i; endmodule\nmodule top(input logic clk, input logic a, output logic y);\n  sub i_sub (.i(a), .o(x));\n  assign y = x;\n  wire x;\nendmodule\n',
        "ERROR: [VRFC 10-2938] 'x' is already implicitly declared on line 3 [{f}:5]",
        3),
    "impllogic__assign_lhs": (
        'module sub(input logic i, output logic o); assign o = i; endmodule\nmodule top(input logic clk, input logic a, output logic y);\n  assign x = a;\n  assign y = x;\n  logic x;\nendmodule\n',
        "ERROR: [VRFC 10-2938] 'x' is already implicitly declared on line 3 [{f}:5]",
        3),
    "var__inblock": (
        'module sub(input logic i, output logic o); assign o = i; endmodule\nmodule top(input logic clk, input logic a, output logic y);\n  logic q;\n  always_ff @(posedge clk) begin : b\n    q <= t ^ a;\n  end\n  logic t = 0;\n  assign y = q;\nendmodule\n',
        "ERROR: [VRFC 10-3380] identifier 't' is used before its declaration [{f}:5]",
        5),
}
# allowed forms: xvlog 2026.1 accepts each
TWINS = {
    "var__assign__below": "module sub(input logic i, output logic o); assign o = i; endmodule\nmodule top(input logic clk, input logic a, output logic y);\n  logic x = 1'b0;\n  assign y = a ^ x;\nendmodule\n",
    "param__port__below": "module sub(input logic i, output logic o); assign o = i; endmodule\nmodule top(input logic clk, input logic a, output logic y);\n  parameter X = 1'b1;\n  sub i_sub (.i(X), .o(y));\nendmodule\n",
    "enum__assign__below": 'module sub(input logic i, output logic o); assign o = i; endmodule\nmodule top(input logic clk, input logic a, output logic y);\n  typedef enum logic {E0, E1} e_t;\n  assign y = a ^ E1;\nendmodule\n',
    "typedef__assign__below": 'module sub(input logic i, output logic o); assign o = i; endmodule\nmodule top(input logic clk, input logic a, output logic y);\n  typedef logic t_t;\n  wire t_t s = a;\n  assign y = s;\nendmodule\n',
    "genvar__assign__below": 'module sub(input logic i, output logic o); assign o = i; endmodule\nmodule top(input logic clk, input logic a, output logic y);\n  genvar i;\n  for (i = 0; i < 1; i = i + 1) begin : g\n    assign y = a;\n  end\nendmodule\n',
    "net__port__below": 'module sub(input logic i, output logic o); assign o = i; endmodule\nmodule top(input logic clk, input logic a, output logic y);\n  wire x = a;\n  sub i_sub (.i(x), .o(y));\nendmodule\n',
    "func__assign__above": 'module sub(input logic i, output logic o); assign o = i; endmodule\nmodule top(input logic clk, input logic a, output logic y);\n  assign y = a ^ f(a);\n  function automatic logic f(input logic v); return ~v; endfunction\nendmodule\n',
    "func__localconst__above": "module sub(input logic i, output logic o); assign o = i; endmodule\nmodule top(input logic clk, input logic a, output logic y);\n  localparam logic P = f(1'b0);\n  assign y = a ^ P;\n  function automatic logic f(input logic v); return ~v; endfunction\nendmodule\n",
    "var__genblk__above": "module sub(input logic i, output logic o); assign o = i; endmodule\nmodule top(input logic clk, input logic a, output logic y);\n  if (1) begin : g\n    assign y = a ^ x;\n  end\n  logic x = 1'b0;\nendmodule\n",
    "param__genblk__above": "module sub(input logic i, output logic o); assign o = i; endmodule\nmodule top(input logic clk, input logic a, output logic y);\n  if (1) begin : g\n    assign y = a ^ X;\n  end\n  parameter X = 1'b1;\nendmodule\n",
    "typedef__genblk__above": 'module sub(input logic i, output logic o); assign o = i; endmodule\nmodule top(input logic clk, input logic a, output logic y);\n  if (1) begin : g\n    t_t s;\n    assign s = a;\n    assign y = s;\n  end\n  typedef logic t_t;\nendmodule\n',
    "implwire__genblk__above": 'module sub(input logic i, output logic o); assign o = i; endmodule\nmodule top(input logic clk, input logic a, output logic y);\n  if (1) begin : g\n    assign x = a;\n    assign y = x;\n  end\n  wire x;\nendmodule\n',
    "var__hier__above": 'module sub(input logic i, output logic o); assign o = i; endmodule\nmodule top(input logic clk, input logic a, output logic y);\n  assign y = a ^ g.x;\n  if (1) begin : g\n    logic x = 0;\n  end\nendmodule\n',
}


@pytest.mark.parametrize("name", PLANTED)
def test_a_recorded_refusal_names_the_file_line_and_mend(tmp_path, name):
    source, recorded, line = PLANTED[name]
    f = tmp_path / "top.sv"
    f.write_text(source)
    found = D.findings(recorded.replace("{f}", str(f)))
    assert [x["line"] for x in found] == [line], found
    said = D.message(found[0], tmp_path)
    assert said.startswith(f"top.sv:{line}: ") and said.endswith(f"declare it above line {line}"), said


@pytest.mark.parametrize("recorded", [
    "ERROR: [VRFC 10-2934] 'a' is already declared [{f}:2]",                         # a true duplicate, no earlier use
    "ERROR: [VRFC 10-3365] generate loop index 'i' is not defined as a genvar [{f}:3]",      # no genvar anywhere
    "ERROR: [VRFC 10-4982] syntax error near 'endmodule' [{f}:3]"], ids=["duplicate", "no_genvar", "syntax"])
def test_xvlogs_other_refusals_are_left_to_the_build(tmp_path, recorded):
    f = tmp_path / "top.sv"
    f.write_text("logic a;\nlogic a;\nfor (i = 0; i < 1; i++) begin end\n")
    assert D.findings(recorded.replace("{f}", str(f))) == []


def test_a_known_file_is_excused_only_while_unchanged(tmp_path):
    """Every listed file is still the listed one; a changed copy, and a file not listed, are not excused."""
    import yaml
    table = yaml.safe_load((ROOT / "flow" / "declared_first_known.yaml").read_text())
    for rel in table:
        assert D.known(str(ROOT / rel)), f"{rel} was edited: move the declaration up and delete its entry"
        copy = tmp_path / rel
        copy.parent.mkdir(parents=True)
        shutil.copy(ROOT / rel, copy)
        assert D.known(str(copy), tmp_path)
        copy.write_text(copy.read_text() + "\n")
        assert not D.known(str(copy), tmp_path)
    assert not D.known(str(ROOT / "flow" / "declared_first.py"))


@needs_xvlog
@pytest.mark.parametrize("name", PLANTED)
def test_xvlog_refuses_the_planted_form(tmp_path, name):
    source, _, line = PLANTED[name]
    (tmp_path / "top.sv").write_text(source)
    assert [x["line"] for x in D.findings(D.run([tmp_path / "top.sv"], str(XVLOG)))] == [line]


@needs_xvlog
def test_xvlog_allows_every_twin(tmp_path):
    for name, source in TWINS.items():
        (tmp_path / f"{name}.sv").write_text(source)
        out = D.run([tmp_path / f"{name}.sv"], str(XVLOG))
        assert "ERROR" not in out and D.findings(out) == [], (name, out)


@pytest.fixture
def design():
    """A copy of a design with no build, inside the repository because flow/prepare.py names files relative to it."""
    top = ROOT / "runs" / f"_pytest_530_{uuid.uuid4().hex[:8]}"
    shutil.copytree(ROOT / "designs" / "t1_dimmer_counter", top / "d", ignore=shutil.ignore_patterns("build", "__pycache__"))
    yield top / "d"
    shutil.rmtree(top)


def _script(path: Path, text: str) -> Path:
    path.write_text("#!/bin/sh\n" + text)
    path.chmod(0o755)
    return path


@needs_runner
@pytest.mark.parametrize("planted", [True, False], ids=["planted", "twin"])
def test_run_vivado_stops_before_vivado(design, tmp_path, planted):
    """A stand-in xvlog beside a stand-in vivado: the planted message stops the script before Vivado; without it the script goes on."""
    rtl = D.sources(design)[0]                          # a file build.yaml names
    rel = rtl.relative_to(ROOT)
    ran = tmp_path / "vivado.txt"
    vivado = _script(tmp_path / "vivado", f'echo run >>"{ran}"\nexit 1\n')
    said = f"ERROR: [VRFC 10-3380] identifier 'cnt' is used before its declaration [{rtl}:7]"
    _script(tmp_path / "xvlog", f'echo "{said}"\nexit 1\n' if planted else "exit 0\n")
    env = {**os.environ, "VIVADO": str(vivado), "PYTHON": sys.executable, "FDA_VIVADO_THREADS": "1", "MIN_AVAIL_GB": "0",
           "FDA_TEST_VIVADO_RUNNING": "0", "FDA_STOP_AFTER": "synth"}
    (design / "build" / "base").mkdir(parents=True)
    (design / "build" / "base" / "run.json").write_text('{"exit_code": 0}')      # an earlier good build
    r = subprocess.run([str(ROOT / "flow" / "run_vivado.sh"), str(design), "base"], cwd=ROOT, env=env, capture_output=True, text=True, timeout=180)
    stopped = f"{rel}:7: 'cnt' is used above its declaration" in r.stderr and "declare it above line 7" in r.stderr
    assert stopped == planted, r.stdout + r.stderr
    assert ("so Vivado was not run" in r.stderr) == planted and (not planted or (r.returncode == 1 and not ran.exists()))
    assert not planted or not (design / "build" / "base" / "run.json").exists()             # not read as this build's result
