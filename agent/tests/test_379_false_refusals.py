"""Brief 379: refusals by the flow's own checks that no design could satisfy. The clarify checks (register-map lines the flow did not read, a
leading "With ...," condition, one kind of fault per visit), the exception check (the flow's own slow-port false path on constant outputs) and
the XDC reader (port lists held in a Tcl variable). All examples are made for these tests."""

from __future__ import annotations

import shutil
import uuid
from pathlib import Path

import pytest
import yaml

from agent.core.runner import RunResult
from agent.graph.interview import answer_register_rows, apply_register_answer, register_map_errors
from agent.graph.spec_schema import requirement_quality_errors
from flow import exceptions_check as XC
from flow import known_constraints as KC

ROOT = Path(__file__).resolve().parents[2]
REQUEST = "A light dimmer with registers on the test shell.\n"

ANSWER = """CTRL: offset 0x00, RW, reset 0: [0] EN
COUNT: offset 0x01, RO + write clears, reset 0: [15:0] events; any write sets 0
STATE: offset 0x02, RO + W1C, reset 0: [0] BUSY, [1] DONE (write 1 to clear)
shell: shell/PROTOCOL.md (version 1.0)
unmapped: offsets 0x03-0x7F read 0; writes to them are ignored"""

TABLE = """LINE0: offset 0x00, RW, reset 0: [7:0] first line; [31:8] read 0. LINE1-LINE3 at 0x01-0x03 the same, in order
GAIN: offset 0x04, RW, reset 1: [3:0] gain"""


def spec(answer: str, offsets: list[int], by: str = "oracle") -> dict:
    return {"registers": {"map": [{"name": f"R{o}", "offset": o, "access": "RW"} for o in offsets]},
            "resolved_questions": [{"question": "What is the register map (name, offset, access of each register)?", "answer": answer,
                                    "status": "answered", "by": by}]}


# ---- rows A and B -----------------------------------------------------------------------------------------------------------------------
def test_an_access_of_more_than_one_word_is_read() -> None:
    rows = answer_register_rows(ANSWER)
    assert [(r["name"], r["offset"], r["access"]) for r in rows] == [("CTRL", 0, "RW"), ("COUNT", 1, "RO + write clears"), ("STATE", 2, "RO + W1C")]
    assert register_map_errors(REQUEST, spec(ANSWER, [0, 1, 2])) == []
    assert [e["offset"] for e in apply_register_answer(spec(ANSWER, [0, 1, 2]))["registers"]["map"]] == [0, 1, 2]


def test_registers_given_as_the_same_as_the_line_they_stand_in() -> None:
    rows = answer_register_rows(TABLE)
    assert [(r["name"], r["offset"]) for r in rows] == [("LINE0", 0), ("LINE1", 1), ("LINE2", 2), ("LINE3", 3), ("GAIN", 4)]
    assert {r["access"] for r in rows[:4]} == {"RW"} and {r["reset"] for r in rows[:4]} == {0}
    assert rows[2]["bits"].startswith("as LINE0: [7:0] first line")
    assert register_map_errors(REQUEST, spec(TABLE, [0, 1, 2, 3, 4])) == []


@pytest.mark.parametrize("line", ["MODE at offset 0x05 is read only", "MODE: 0x05, RW", "| 0x05 | MODE | RW |",
                                  "GAIN: offset 0x04, RW, reset 1: [3:0] gain. Copies at 0x05-0x07 hold the same"])
def test_a_line_that_was_not_read_means_no_register_is_called_invented(line: str) -> None:
    answer = ANSWER + "\n" + line
    s = spec(answer, [0, 1, 2, 5])
    errs = register_map_errors(REQUEST, s)
    assert not any("0x05" in e for e in errs), errs
    assert 5 in [e["offset"] for e in apply_register_answer(s)["registers"]["map"]], "and it is not removed"
    from agent.graph.interview import register_map_notes
    assert register_map_notes(s) and "not read" in register_map_notes(s)[0]


def test_planted_an_invented_register_is_still_refused() -> None:
    s = spec(ANSWER, [0, 1, 2, 9])
    errs = register_map_errors(REQUEST, s)
    assert len(errs) == 1 and "0x09" in errs[0]
    assert [e["offset"] for e in apply_register_answer(s)["registers"]["map"]] == [0, 1, 2]
    errs = register_map_errors(REQUEST, spec(TABLE, [0, 1, 2, 3, 4, 9]))
    assert len(errs) == 1 and "0x09" in errs[0]


# ---- row C ------------------------------------------------------------------------------------------------------------------------------
def _quality(text: str) -> list[str]:
    return [e for e in requirement_quality_errors({"requirements": [{"id": "REQ-1", "text": text}]}) if "compound" in e]


def test_a_leading_with_clause_is_a_condition() -> None:
    assert _quality("With UP = 1 and the count at the top when the timer wraps, UP becomes 0.") == []


def test_planted_a_compound_requirement_is_still_refused() -> None:
    assert _quality("With A and B, X becomes 1 and Y falls.")
    assert _quality("With A high, the lamp is lit and the buzzer is silent.")
    assert _quality("The lamp is lit and the buzzer is silent.")


# ---- row D ------------------------------------------------------------------------------------------------------------------------------
class Clean:
    def run(self, kind, argv, cwd, env=None, timeout=600):
        return RunResult(0, "", "", 0.0)


def test_one_visit_reports_the_register_map_and_the_compound_requirement(monkeypatch) -> None:
    from agent.graph import run as gr
    runs = ROOT / "runs" / f"_pytest_{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(gr, "RUNS", runs)
    try:
        rt = gr.new_runtime(gr.Config(spec_md=ROOT / "designs" / "t1_dimmer_counter" / "spec.md", name="lap", interview="off"),
                            lambda *a, **k: None, runner=Clean())
        monkeypatch.setattr(gr, "_rt", lambda state: rt)
        (rt.design / "spec.md").write_text(REQUEST)
        full = yaml.safe_load((ROOT / "designs" / "t1_dimmer_counter" / "spec.yaml").read_text())
        full.pop("open_questions", None)
        full.update(spec(ANSWER, [0, 1, 2, 9]))
        full["requirements"] = [{"id": "REQ-77", "text": "The lamp is lit and the buzzer is silent.", "proof": ["simulation"]}]
        (rt.design / "spec.yaml").write_text(yaml.safe_dump(full))
        errs = gr._node_gate({"stage": 0, "visits": {"0": 1}, "design": str(rt.design)})["evidence"]["spec_errors"]
        assert any("0x09" in e for e in errs), errs
        assert any("REQ-77 is compound" in e for e in errs), errs
    finally:
        shutil.rmtree(runs, ignore_errors=True)


# ---- row E ------------------------------------------------------------------------------------------------------------------------------
def _table(rows: list[tuple], coverage: bool = False) -> str:
    cols = ["Position", "Type", "Setup", "Hold", "From", "Through", "To", "Endpoints"] if coverage else \
        ["Position", "From", "Through", "To", "Setup", "Hold", "Status"]
    widths = [max(len(c), *(len(str(r[i])) for r in rows)) if rows else len(c) for i, c in enumerate(cols)]
    fmt = lambda vals: "  ".join(str(v).ljust(w) for v, w in zip(vals, widths))        # noqa: E731
    return "\n".join(["Exceptions Report", "", fmt(cols), fmt("-" * w for w in widths), *(fmt(r) for r in rows), ""])


def _build(tmp_path: Path, design_xdc: str, known_post: str, ignored: list[tuple]) -> dict:
    (tmp_path / "design.xdc").write_text(design_xdc)
    (tmp_path / "known_post.xdc").write_text(known_post)
    (tmp_path / "exceptions_synth.rpt").write_text(_table([]))
    (tmp_path / "exceptions_ignored_synth.rpt").write_text(_table(ignored))
    (tmp_path / "exceptions_coverage_synth.rpt").write_text(_table([(r[0], "False Path", "false", "false", "", "", "2 ports", 0) for r in ignored], coverage=True))
    return XC.evaluate(tmp_path, "synth", [tmp_path / "design.xdc"])


CLOCK = "create_clock -name clk -period 10.000 [get_ports clk]\n"
FLOW_LINE = "set_false_path -to [get_ports {led[*] alarm}]"
ROW = (2, "*", "*", "[get_ports {{led[*]} alarm}]", "false", "false", "Non-existent path")


def test_the_flows_own_line_over_constant_outputs_is_information(tmp_path: Path) -> None:
    r = _build(tmp_path, CLOCK, FLOW_LINE + "\n", [ROW])
    assert r["pass"] and r["failures"] == []
    info = [i for i in r["info"] if i["rule"] == "EXC-IGNORED-FLOW-SLOW-PORT"]
    assert info[0]["ports"] == ["led[*]", "alarm"] and "optimised away" in info[0]["note"]
    from flow import gates
    w = gates._slow_port_warnings(r, "post_synth")
    assert w[0]["ports"] == ["led[*]", "alarm"]


def test_planted_the_same_false_path_in_the_design_still_fails(tmp_path: Path) -> None:
    r = _build(tmp_path, CLOCK + FLOW_LINE + "\n", "# nothing\n", [ROW])
    assert not r["pass"] and {f["rule"] for f in r["failures"]} == {"EXC-IGNORED"}


@pytest.mark.parametrize("line, row", [
    (FLOW_LINE, (*ROW[:6], "Totally overridden path by FP 3")),
    ("set_clock_groups -asynchronous -group [get_clocks clk] -group [get_clocks tck]", (2, "[get_clocks clk]", "*", "[get_clocks tck]", "clock_group", "clock_group", "Non-existent path")),
    (FLOW_LINE, (2, "*", "*", "[get_ports {other}]", "false", "false", "Non-existent path")),
])
def test_any_other_ignored_row_of_the_flows_file_still_fails(tmp_path: Path, line: str, row: tuple) -> None:
    r = _build(tmp_path, CLOCK, line + "\n", [row])
    assert not r["pass"] and "EXC-IGNORED" in {f["rule"] for f in r["failures"]}


# ---- row F ------------------------------------------------------------------------------------------------------------------------------
def _slow(tmp_path: Path, xdc: str) -> str:
    d = tmp_path / "d"
    (d / "rtl").mkdir(parents=True)
    (d / "rtl" / "t.sv").write_text("module t (input logic clk, input logic btn, output logic [1:0] led, output logic alarm);\nendmodule\n")
    cfg = {"top": "t", "board": "nexys_a7_100t", "sources": ["d/rtl/t.sv"]}
    ctx = KC.Ctx(d, tmp_path, board="nexys_a7_100t", cfg=cfg)
    ctx.slow_rx = [__import__("re").compile(p) for p in (r"led\[.*\]|led", "alarm", "btn")]
    return KC.known_post_xdc(ctx, [("design.xdc", xdc)])


DELAYS = "create_clock -name clk -period 10.000 [get_ports {clk}]\n"


def test_a_port_list_held_in_a_variable_is_seen(tmp_path: Path) -> None:
    xdc = DELAYS + ("set quiet [get_ports {led[*] alarm}]\nset_output_delay -clock clk 0.000 $quiet\nset_false_path -to $quiet\n"
                    "set_input_delay -clock clk 0.000 [get_ports btn]\nset_false_path -from [get_ports btn]\n")
    assert _slow(tmp_path, xdc) == ""


def test_a_variable_the_flow_cannot_follow_writes_nothing_and_says_so(tmp_path: Path) -> None:
    out = _slow(tmp_path, DELAYS + "set quiet [concat [get_ports alarm] [get_ports {led[*]}]]\nset_false_path -to $quiet\n")
    assert "set_false_path -to" not in out
    assert "NOT decided for alarm: no false path written" in out
    assert "set_false_path -from [get_ports {btn}]" in out, "the input side is not touched by a -to the flow cannot read"


def test_planted_the_flow_still_writes_for_ports_the_design_leaves_alone(tmp_path: Path) -> None:
    out = _slow(tmp_path, DELAYS + "set sys [get_clocks clk]\nset_output_delay -clock $sys 0.000 [get_ports alarm]\n")
    assert "set_false_path -to [get_ports {led[*] alarm}]" in out and "NOT decided" not in out
