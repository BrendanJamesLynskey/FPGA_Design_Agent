"""Brief 358 B: a board pin group of which the design drives some pins and leaves out others (FDA-CON-20). It fails a design only where the specification or the
customer names a pin that is left out; a specification narrower than the board port is the Clarifier's to correct, not the RTL writer's. Offline: no model."""
from __future__ import annotations

import shutil
import uuid
from pathlib import Path

import pytest
import yaml

from agent.core import tools as tl
from agent.core.runner import RunResult
from agent.core.session import ROOT, Session
from flow import pin_groups as pg

REQUEST = "Count the presses of KEY[1] and show the count, 0 to 9, on HEX0. HEX1 stays blank. No decimal point is lit.\n"
QUIET = "Count the presses of KEY[1] and show the count, 0 to 9, on HEX0. HEX1 stays blank.\n"


class Clean:
    def run(self, kind, argv, cwd, env=None, timeout=600):
        return RunResult(0, "", "", 0.0)


@pytest.fixture
def inside():
    d = ROOT / "runs" / f"_pytest_{uuid.uuid4().hex[:8]}" / "lap"
    (d / "rtl").mkdir(parents=True)
    yield d
    shutil.rmtree(d.parent, ignore_errors=True)


def spec_yaml(widths: dict[str, int], inputs: dict[str, int] | None = None, requirements: tuple[str, ...] = ()) -> str:
    ports = [{"name": n, "direction": "input", "width": w} for n, w in (inputs or {"MAX10_CLK1_50": 1, "KEY": 2}).items()]
    ports += [{"name": n, "direction": "output", "width": w} for n, w in widths.items()]
    return yaml.safe_dump({"ports": ports, "requirements": [{"id": f"REQ-{i}", "text": t} for i, t in enumerate(requirements, 1)]})


def design(d: Path, ports: str, body: str = "", request: str = REQUEST, widths: dict[str, int] | None = None, board: str = "de10_lite", xdc: str = "",
           language: str = "sv", text: str = "") -> Path:
    (d / "spec.md").write_text(request)
    (d / "spec.yaml").write_text(spec_yaml(widths if widths is not None else {"HEX0": 8, "HEX1": 8}))
    (d / "rtl" / f"lap_top.{language}").write_text(text or f"module lap_top (\n  input logic MAX10_CLK1_50,\n  input logic [1:0] KEY,\n  {ports}\n);\n{body}\nendmodule\n")
    con = d / ("design.sdc" if board == "de10_lite" else "design.xdc")
    con.write_text(xdc)
    part = "10M50DAF484C7G" if board == "de10_lite" else "xc7a100tcsg324-1"
    (d / "build.yaml").write_text(yaml.safe_dump({"top": "lap_top", "part": part, "board": board, "sources": [f"{d.relative_to(ROOT)}/rtl/*.{language}"],
                                                  "constraints": [str(con.relative_to(ROOT))]}))
    return d


SEVEN = "output logic [6:0] HEX0,\n  output logic [6:0] HEX1"
EIGHT = "output logic [7:0] HEX0,\n  output logic [7:0] HEX1"
NARROW = {"HEX0": 7, "HEX1": 7}


def rules(found: tuple[list, list]) -> tuple[list[str], list[str]]:
    fails, advice = found
    return [f["rule"] for f in fails], advice


# ---- the fault, and the same design with the pins driven ------------------------------------------------------------------------------------

def test_a_seven_bit_digit_port_is_caught_when_the_request_names_the_decimal_point(inside) -> None:
    fails, advice = pg.top_findings(design(inside, SEVEN), "de10_lite")
    assert [f["rule"] for f in fails] == ["FDA-CON-20"] * 2 and advice == []
    assert "HEX0[7] (the decimal point)" in fails[0]["message"] and "No decimal point is lit" in fails[0]["message"]


def test_the_same_design_with_the_pins_driven_is_clean(inside) -> None:
    assert pg.top_findings(design(inside, EIGHT, "assign HEX0 = 8'hff;\nassign HEX1 = 8'hff;"), "de10_lite") == ([], [])


def test_a_bit_tied_to_a_constant_counts_as_driven(inside) -> None:
    body = "assign HEX0[7] = 1'b1;\nassign HEX1[7] = 1'b1;"
    assert pg.top_findings(design(inside, EIGHT, body), "de10_lite") == ([], [])


def test_four_of_the_ten_leds_is_clean(inside) -> None:
    d = design(inside, "output logic [3:0] LEDR", request="Show a 4-bit count on the four right-hand LEDs.\n", widths={"LEDR": 4})
    assert pg.top_findings(d, "de10_lite") == ([], []) and pg.spec_narrower(d, "de10_lite")[0]["asked"] == []
    assert not pg.spec_narrower(d, "de10_lite")[0]["notable"]


def test_an_input_port_is_not_judged(inside) -> None:
    d = design(inside, "input logic [3:0] SW,\n  output logic [9:0] LEDR", request="LEDs follow the switches. SW[9] is not used.\n", widths={"LEDR": 10})
    assert [f["group"] for f in pg.analyse(d, "de10_lite")] == []


def test_without_anyone_naming_it_a_missing_decimal_point_is_advice(inside) -> None:
    fails, advice = rules(pg.top_findings(design(inside, SEVEN, request=QUIET, widths={}), "de10_lite"))
    assert fails == [] and len(advice) == 2 and "FDA-CON-20 (advice)" in advice[0] and "HEX0[7]" in advice[0]


def test_a_request_that_says_the_pin_is_unused_does_not_fail(inside) -> None:
    d = design(inside, SEVEN, request=QUIET + "The decimal points are not used.\n", widths={})
    assert rules(pg.top_findings(d, "de10_lite"))[0] == []


def test_a_specification_that_declares_the_whole_port_names_its_pins(inside) -> None:
    """The specification says 8, the top declares 7: the eighth pin is one the specification asked for, whatever the request says."""
    assert rules(pg.top_findings(design(inside, SEVEN, request=QUIET), "de10_lite"))[0] == ["FDA-CON-20"] * 2


def test_a_narrow_specification_is_not_the_rtl_writers_to_correct(inside) -> None:
    fails, advice = rules(pg.top_findings(design(inside, SEVEN, widths=NARROW), "de10_lite"))
    assert fails == [] and all("Clarifier" in a and "do not change the port" in a for a in advice) and len(advice) == 2


def test_the_specification_check_finds_it_before_any_rtl(inside) -> None:
    found = pg.spec_narrower(design(inside, SEVEN, widths=NARROW), "de10_lite")
    assert [f["port"] for f in found] == ["HEX0", "HEX1"] and all(f["asked"] for f in found)
    assert "width 7" in pg.spec_message(found[0]) and "8 bits wide" in pg.spec_message(found[0])
    assert pg.spec_narrower(design(inside, EIGHT), "de10_lite") == []


def test_a_separate_decimal_point_port_is_not_a_board_pin(inside) -> None:
    """A specification may give HEX0 width 7 beside a port of its own named HEX0_DP. The board's eighth pin is HEX0[7], so it is still left out."""
    d = design(inside, SEVEN, widths={"HEX0": 7, "HEX1": 7, "HEX0_DP": 1, "HEX1_DP": 1})
    found = pg.spec_narrower(d, "de10_lite")
    assert [f["port"] for f in found] == ["HEX0", "HEX1"] and all(f["left_out"] and f["asked"] for f in found)


# ---- through the tools ----------------------------------------------------------------------------------------------------------------------

def test_lint_fails_on_the_fault_and_says_so(inside) -> None:
    r = tl.lint(Session(design=design(inside, SEVEN), root=ROOT, runner=Clean(), board="de10_lite"))
    assert not r["ok"] and "FDA-CON-20" in r["output"]


def test_lint_passes_and_advises_where_the_specification_is_narrow(inside) -> None:
    r = tl.lint(Session(design=design(inside, SEVEN, widths=NARROW), root=ROOT, runner=Clean(), board="de10_lite"))
    assert r["ok"] and "FDA-CON-20 (advice)" in r["output"]


def test_lint_says_nothing_about_four_leds(inside) -> None:
    d = design(inside, "output logic [3:0] LEDR", request="Show a 4-bit count on four LEDs.\n", widths={"LEDR": 4})
    assert "FDA-CON-20" not in tl.lint(Session(design=d, root=ROOT, runner=Clean(), board="de10_lite"))["output"]


# ---- a Vivado board: the pins are what design.xdc says ---------------------------------------------------------------------------------------

def nexys_xdc(cathodes: list[str]) -> str:
    from agent.core.constraints import generate_xdc
    m = [{"resource": "clk100", "port": "clk"}] + [{"resource": f"seg[{i}]", "port": f"cathode[{i}]"} for i in range(len(cathodes))]
    r = generate_xdc(ROOT / "boards" / "nexys_a7_100t", m)
    assert r["ok"], r
    return r["xdc"]


def nexys(d: Path, n: int, request: str, language: str = "sv", text: str = "") -> Path:
    return design(d, "", board="nexys_a7_100t", xdc=nexys_xdc(["x"] * n), request=request, widths={"cathode": n}, language=language,
                  text=text or f"module lap_top (input logic clk, output logic [{n - 1}:0] cathode);\nendmodule\n")


def test_on_a_vivado_board_the_decimal_point_cathode_left_out_is_caught(inside) -> None:
    """The spec gives the design's own port the narrow width too, but its name is not a board name, so only the finished top shows it."""
    d = nexys(inside, 7, "Show the digit. The decimal point stays dark.\n")
    fails, advice = rules(pg.top_findings(d, "nexys_a7_100t"))
    assert fails == [] and len(advice) == 1 and "DP" in advice[0] and "Clarifier" in advice[0]
    (d / "spec.yaml").write_text(spec_yaml({}))
    assert rules(pg.top_findings(d, "nexys_a7_100t"))[0] == ["FDA-CON-20"]


def test_on_a_vivado_board_all_eight_cathodes_are_clean_and_seven_unnamed_are_advice(inside) -> None:
    assert pg.top_findings(nexys(inside, 8, "Show the digit. The decimal point stays dark.\n"), "nexys_a7_100t") == ([], [])
    fails, advice = rules(pg.top_findings(nexys(inside, 7, "Show the digit.\n"), "nexys_a7_100t"))
    assert fails == [] and len(advice) == 1


def test_a_vhdl_top_is_judged_through_its_constraints(inside) -> None:
    vhd = ("entity lap_top is port (clk : in bit; cathode : out bit_vector(6 downto 0)); end entity;\n"
           "architecture a of lap_top is begin end architecture;\n")
    d = nexys(inside, 7, "Show the digit. The decimal point stays dark.\n", language="vhd", text=vhd)
    (d / "spec.yaml").write_text(spec_yaml({}))
    assert rules(pg.top_findings(d, "nexys_a7_100t"))[0] == ["FDA-CON-20"]


# ---- the Clarifier is the one told about a narrow specification ----------------------------------------------------------------------------------

@pytest.fixture
def clarify_run(monkeypatch):
    from agent.graph import run as gr
    runs = ROOT / "runs" / f"_pytest_{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(gr, "RUNS", runs)

    def make(request: str, widths: dict[str, int]):
        rt = gr.new_runtime(gr.Config(spec_md=ROOT / "designs" / "t1_dimmer_counter" / "spec.md", name="lap", interview="off", board="de10_lite"),
                            lambda *a, **k: None, runner=Clean())
        (rt.design / "spec.md").write_text(request)
        calls: list[tuple[str, str]] = []

        def fake(rt_, role, prompt, allowed=(), repair=False):
            calls.append((role, prompt))
            (rt.design / "spec.yaml").write_text(spec_yaml(widths))
            return {}
        monkeypatch.setattr(gr, "run_subagent", fake)
        monkeypatch.setattr(gr, "_rt", lambda state: rt)
        gr.node_work({"stage": 0, "visits": {}, "design": str(rt.design)})
        return gr, rt, calls
    yield make
    shutil.rmtree(runs, ignore_errors=True)


def test_the_clarifier_is_told_and_no_other_role(clarify_run) -> None:
    gr, rt, calls = clarify_run(REQUEST, NARROW)
    assert [r for r, _ in calls] == ["clarify", "clarify"]
    assert "FDA-CON-20" in calls[1][1] and "HEX0[7]" in calls[1][1] and "FDA-CON-20" not in calls[0][1]
    assert any("HEX0" in e for e in gr.pin_width_errors(rt))             # and the clarify exit fails while it stays so


def test_a_narrow_digit_nobody_named_is_advice_once_and_fails_nothing(clarify_run) -> None:
    gr, rt, calls = clarify_run(QUIET, NARROW)
    assert [r for r, _ in calls] == ["clarify", "clarify"] and "nothing asks for them" in calls[1][1].lower()
    assert gr.pin_width_errors(rt) == []
    gr.node_work({"stage": 0, "visits": {"0": 1}, "design": str(rt.design)})
    assert len(calls) == 3                                               # the advice is not sent a second time


def test_four_leds_costs_no_extra_call(clarify_run) -> None:
    gr, rt, calls = clarify_run("Show a 4-bit count on four LEDs.\n", {"LEDR": 4})
    assert [r for r, _ in calls] == ["clarify"] and gr.pin_width_errors(rt) == []


def test_the_clarify_exit_gate_fails_on_it(clarify_run) -> None:
    gr, rt, _ = clarify_run(REQUEST, NARROW)
    full = yaml.safe_load((ROOT / "designs" / "t1_dimmer_counter" / "spec.yaml").read_text())     # a whole valid specification, with the narrow ports
    full["ports"] = yaml.safe_load(spec_yaml(NARROW))["ports"]
    full.pop("open_questions", None)
    (rt.design / "spec.yaml").write_text(yaml.safe_dump(full))
    out = gr._node_gate({"stage": 0, "visits": {"0": 1}, "design": str(rt.design)})
    assert any("FDA-CON-20" in f for f in out.get("fails") or []), str(out)[:6000]


# ---- a bit inside a declared width that nothing assigns is lint's to find ---------------------------------------------------------------------------

@pytest.mark.skipif(shutil.which("verilator") is None, reason="Verilator is not installed")
def test_an_unassigned_bit_of_a_declared_port_is_an_undriven_warning(tmp_path) -> None:
    """FDA-CON-20 reads declarations and constraints; this is the check that covers the rest (``verilator -Wall``, as the lint tool runs it)."""
    import subprocess
    f = tmp_path / "t.sv"
    f.write_text("module t (output logic [7:0] HEX0);\n  assign HEX0[6:0] = 7'h7f;\nendmodule\n")
    r = subprocess.run(["verilator", "--lint-only", "-Wall", str(f)], capture_output=True, text=True, timeout=120)
    assert r.returncode != 0 and "UNDRIVEN" in r.stderr, r.stderr
