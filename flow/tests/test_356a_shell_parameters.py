"""Brief 356 A: the test shell's parameters belong to the test shell. Two December designs took ``TIMEOUT_CYCLES`` (how long the shell's serial link waits for the rest of a
frame) as a limit of their own I2C bus; a bench that shortens it to speed up the link then changes the design. STD-SHELL-01 reports such a use with its place."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from flow import shell_params as SP
from flow import standards_check as SC

ROOT = Path(__file__).resolve().parents[2]
TOP = """module top #(
    parameter int CLKS_PER_BIT = 868,
    parameter int TIMEOUT_CYCLES = 100_000,
    parameter int QUARTER = 250,
    parameter logic [31:0] BUILD_STAMP = 32'h0
) (input logic clk);
    // TIMEOUT_CYCLES in a comment is not a use
    fpga_shell #(.CLKS_PER_BIT(CLKS_PER_BIT), .TIMEOUT_CYCLES(TIMEOUT_CYCLES),
                 .DESIGN_ID(32'h1234), .BUILD_STAMP(BUILD_STAMP)) u_shell (.clk(clk));
    @CORE@
endmodule
"""
GOOD = "bus_core #(.QUARTER(QUARTER)) u_core (.clk(clk));"
BAD = "bus_core #(.QUARTER(QUARTER), .LIMIT(TIMEOUT_CYCLES)) u_core (.clk(clk));"


def uses(core: str, top: str = TOP) -> list[tuple[int, str, str]]:
    return [(u.line, u.name, u.shell_parameter) for u in SP.findings(top.replace("@CORE@", core), "top.sv")]


def test_the_table_is_the_shells_own_parameter_list() -> None:
    text = (ROOT / "shell" / "rtl" / "fpga_shell.sv").read_text()
    head = text[text.index("module fpga_shell"):text.index(") (")]
    assert set(re.findall(r"parameter\s+(?:int|logic\s*\[31:0\])\s+(\w+)", head)) == set(SP.SHELL_PARAMETERS)


def test_passing_the_parameter_to_the_shell_is_not_a_use() -> None:
    assert uses(GOOD) == []


@pytest.mark.parametrize("core", [BAD, "assign late = count >= TIMEOUT_CYCLES;", "localparam int TW = $clog2(TIMEOUT_CYCLES + 1);",
                                  "localparam int LIMIT = TIMEOUT_CYCLES;"])
def test_any_other_use_is_reported_with_its_place(core: str) -> None:
    assert uses(core) == [(10, "TIMEOUT_CYCLES", "TIMEOUT_CYCLES")]


def test_a_renamed_parameter_and_an_alias_are_followed() -> None:
    top = TOP.replace("parameter int TIMEOUT_CYCLES", "parameter int LINK_WAIT").replace(".TIMEOUT_CYCLES(TIMEOUT_CYCLES)", ".TIMEOUT_CYCLES(LINK_WAIT)")
    assert uses("assign late = count >= LINK_WAIT;", top) == [(10, "LINK_WAIT", "TIMEOUT_CYCLES")]
    top = TOP.replace(".TIMEOUT_CYCLES(TIMEOUT_CYCLES)", ".TIMEOUT_CYCLES(LW)").replace("    // TIMEOUT", "    localparam int LW = TIMEOUT_CYCLES; // TIMEOUT")
    assert uses(GOOD, top) == []
    assert uses("assign late = count >= TIMEOUT_CYCLES;", top) == [(10, "TIMEOUT_CYCLES", "TIMEOUT_CYCLES")]


def test_a_design_with_no_shell_or_its_own_timeout_is_not_reported() -> None:
    assert SP.findings("module wd #(parameter int TIMEOUT_CYCLES = 9) (input logic clk);\n assign x = c == TIMEOUT_CYCLES;\nendmodule\n", "wd.sv") == []
    assert uses("bus_core #(.TIMEOUT_CYCLES(5000)) u_core (.clk(clk));") == []
    top = TOP.replace(".CLKS_PER_BIT(CLKS_PER_BIT)", ".CLKS_PER_BIT(CLK_HZ / BAUD)").replace("parameter int CLKS_PER_BIT = 868", "parameter int CLK_HZ = 1, parameter int BAUD = 1")
    assert uses("assign tick = n == CLK_HZ;", top) == []


# --- the standards rule -------------------------------------------------------------------------------------------------------------------------

def design(tmp_path: Path, core: str, request: str = "The parameters `CLKS_PER_BIT`, `TIMEOUT_CYCLES` and `BUILD_STAMP` are on the top module.", answers: list | None = None) -> dict:
    d = tmp_path / "d"
    (d / "rtl").mkdir(parents=True)
    (d / "rtl" / "top.sv").write_text(TOP.replace("@CORE@", core))
    (d / "build.yaml").write_text(yaml.safe_dump({"top": "top", "part": "xc7a100tcsg324-1", "sources": [str(d / "rtl" / "*.sv")]}))
    (d / "spec.md").write_text(request + "\n")
    (d / "spec.yaml").write_text(yaml.safe_dump({"name": "d", "resolved_questions": answers or []}))
    r = SC.Check(d).run(("rtl",))
    return next(x for x in r["rules"] if x["id"] == "STD-SHELL-01")


def test_the_links_timeout_as_a_limit_of_the_design_fails(tmp_path: Path) -> None:
    r = design(tmp_path, BAD)
    assert r["status"] == "fail" and r["findings"][0]["line"] == 10 and r["findings"][0]["file"].endswith("top.sv")
    assert "TIMEOUT_CYCLES" in r["findings"][0]["message"] and "a parameter of its own" in r["findings"][0]["message"]


def test_the_same_design_without_it_passes(tmp_path: Path) -> None:
    assert design(tmp_path, GOOD)["status"] == "pass"


def test_a_request_that_asks_for_the_use_does_not_fail(tmp_path: Path) -> None:
    r = design(tmp_path / "a", BAD, "The bus gives up after `TIMEOUT_CYCLES` clocks.")
    assert r["status"] == "warn" and r["warnings"][0]["line"] == 10
    r = design(tmp_path / "b", BAD, answers=[{"question": "How long may the bus wait?", "answer": "Use TIMEOUT_CYCLES, as the link does.", "status": "answered"}])
    assert r["status"] == "warn"


@pytest.mark.parametrize("answer", ["TIMEOUT_CYCLES is 100000 cycles, not 100000000 as proposed.", "The proposed TIMEOUT_CYCLES (100000000) does not match.",
                                    "CLKS_PER_BIT = 868 and TIMEOUT_CYCLES = 100000."])
def test_an_answer_that_only_gives_the_value_asks_for_nothing(tmp_path: Path, answer: str) -> None:
    """Found on kept runs: two designs with the fault had such an answer."""
    assert design(tmp_path, BAD, answers=[{"question": "What are the defaults?", "answer": answer, "status": "answered"}])["status"] == "fail"
    r = design(tmp_path / "u", BAD, answers=[{"question": "How long?", "answer": "The bus gives up after TIMEOUT_CYCLES (100000) clocks.", "status": "answered"}])
    assert r["status"] == "warn"


def test_a_default_the_agent_proposed_is_not_the_customers_wish(tmp_path: Path) -> None:
    r = design(tmp_path, BAD, answers=[{"question": "How long may the bus wait?", "answer": "it gives up after TIMEOUT_CYCLES clocks", "status": "defaulted"}])
    assert r["status"] == "fail"


def test_the_other_shell_parameters_are_advice_only(tmp_path: Path) -> None:
    r = design(tmp_path, "assign id = BUILD_STAMP;")
    assert r["status"] == "warn" and not r["findings"]


def test_the_checker_runs_as_a_script_with_the_rule(tmp_path: Path) -> None:
    design(tmp_path, BAD)
    out = tmp_path / "o.json"
    subprocess.run([sys.executable, str(ROOT / "flow" / "standards_check.py"), str(tmp_path / "d"), "--json", str(out)], cwd=ROOT, capture_output=True, text=True)
    assert next(x for x in json.loads(out.read_text())["rules"] if x["id"] == "STD-SHELL-01")["status"] == "fail"


def test_no_public_design_or_reference_is_reported() -> None:
    dirs = [*(ROOT / "designs").glob("*/rtl"), *(ROOT / "benchmark").glob("*/tasks/*/ref/rtl"), *(ROOT / "benchmark" / "tasks").glob("*/ref/rtl")]
    assert len(dirs) > 60
    assert [u for d in dirs for u in SP.scan([*sorted(d.rglob("*.sv")), *sorted(d.rglob("*.v"))])] == []


def test_the_december_fault_put_into_a_reference_design_is_found(tmp_path: Path) -> None:
    """The scanner's reference design with its core given the link's timeout, as in the December design."""
    src = ROOT / "benchmark" / "tasks" / "t2_i2c_scanner" / "ref" / "rtl"
    shutil.copytree(src, tmp_path / "rtl")
    top = tmp_path / "rtl" / "t2_i2c_scanner_top.sv"
    text, n = re.subn(r"(\.QUARTER\s*\(\s*QUARTER\s*\))", r"\1, .TIMEOUT_CYCLES(TIMEOUT_CYCLES)", top.read_text(), count=1)
    assert n == 1
    top.write_text(text)
    assert [u.name for u in SP.scan(sorted((tmp_path / "rtl").glob("*.sv")))] == ["TIMEOUT_CYCLES"]


# --- where a role learns it -----------------------------------------------------------------------------------------------------------------------

def test_the_shells_protocol_says_what_each_parameter_is_for() -> None:
    t = (ROOT / "shell" / "PROTOCOL.md").read_text()
    sec = t[t.index("## Parameters"):]
    assert all(f"`{p}`" in sec for p in SP.SHELL_PARAMETERS) and "never" in sec
