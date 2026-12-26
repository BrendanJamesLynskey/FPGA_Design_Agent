"""Brief 416: the turn reserve is held for a role still to run, and a role cut short is not one that chose to write nothing. No model, no simulator."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

pytest.importorskip("langgraph")
pytest.importorskip("deepagents")

from agent.graph import run as gr  # noqa: E402
from agent.graph.llm import Meter  # noqa: E402
from agent.graph.stages import MACHINE  # noqa: E402


@pytest.mark.parametrize("role, to_run, held", [("tests", {"tests", "rtl"}, 25), ("tests", {"tests"}, 0), ("tests", set(), 0),
                                                ("model", {"model", "tests", "rtl"}, 35), ("model", {"model", "rtl"}, 25),
                                                ("model", {"model", "tests"}, 10), ("tests", None, 25)])
def test_turns_are_held_only_for_a_role_that_still_has_to_run(role, to_run, held) -> None:
    assert gr.turn_reserve(SimpleNamespace(to_run=to_run), 2, role) == held


def rt_of(tmp_path):
    return SimpleNamespace(run_dir=tmp_path, budget_notes=[], meter=Meter({"turns": 300}))


def test_why_a_call_was_cut_short(tmp_path) -> None:
    rt = rt_of(tmp_path)
    mark = gr.turn_mark(rt)
    assert gr.cut_short(rt, "tests", mark) == ""
    rt.budget_notes.append("tests: stage turns limit 55 reached (55)")
    assert gr.cut_short(rt, "tests", mark).startswith("was given no turn")
    rt.meter.add_turns(3, 0)
    assert gr.cut_short(rt, "tests", mark) == "ran out of turns before it finished"
    assert gr.cut_short(rt, "rtl", mark) == ""
    for row, said in (({"subtype": "error_max_turns"}, "ran out of turns before it finished"), ({"timed_out": True}, "ran out of time before it finished"),
                      ({"subtype": "success"}, "")):
        mark = gr.turn_mark(rt)
        with (tmp_path / "claude_code_calls.jsonl").open("a") as f:
            f.write(json.dumps({"role": "tests", **row}) + "\n")
        assert gr.cut_short(rt, "tests", mark) == said, row


def test_the_pin_width_question_is_not_recorded_as_sent_when_the_clarifier_had_no_turn(tmp_path, monkeypatch) -> None:
    from flow import pin_groups
    rt = SimpleNamespace(design=tmp_path, run_dir=tmp_path, budget_notes=[], meter=Meter({"turns": 300}), cfg=SimpleNamespace(board="b"))
    events: list = []
    monkeypatch.setattr(gr, "pin_width_records", lambda rt: [{"port": "LED"}])
    monkeypatch.setattr(pin_groups, "clarify_text", lambda records, board: "PINS")
    monkeypatch.setattr(gr.told, "part", lambda *a, **k: None)
    monkeypatch.setattr(gr, "role_allowed", lambda *a: ())
    monkeypatch.setattr(gr, "log_routing_event", lambda rt, event, **kw: events.append(event))
    monkeypatch.setattr(gr, "run_role", lambda rt, role, *a: rt.budget_notes.append(f"{role}: no turns left") or {})
    gr.tell_clarifier_pin_widths(rt, "P")
    assert events == [] and not (tmp_path / "build" / "pin_widths_told.json").exists()
    monkeypatch.setattr(gr, "run_role", lambda rt, role, *a: {})
    gr.tell_clarifier_pin_widths(rt, "P")
    assert events == ["pin_widths_sent_to_clarifier"] and (tmp_path / "build" / "pin_widths_told.json").is_file()


def test_a_repair_visit_without_the_designer_gives_the_verifier_the_whole_stage(tmp_path, monkeypatch) -> None:
    """The real ``node_work``: the reserve follows the visit's plan."""
    import shutil

    from agent.tests.test_265_concurrency import _graph_rt
    rt, runs = _graph_rt(monkeypatch, "off")
    given: dict = {}
    monkeypatch.setattr(gr, "_run_subagent", lambda rt_, role, *a: given.setdefault(role, rt_.meter.turns_left()) and {})
    from flow import verif_gates
    monkeypatch.setattr(verif_gates, "static_check", lambda d, level: [])
    try:
        d = rt.design
        (d / "model.py").write_text("x = 1\n")
        for sub, name in (("tests", "test_t1_dimmer_counter_rtl.py"), ("rtl", "a.sv")):
            (d / sub).mkdir(exist_ok=True)
            (d / sub / name).write_text("\n")
        gr.node_work({"run_id": rt.run_id, "stage": 2, "visits": {"2": 1}, "owners": {"tests": ["x"]}})
        assert given == {"tests": MACHINE[2].limits["turns"]} and rt.to_run == set()
        given.clear()
        gr.node_work({"run_id": rt.run_id, "stage": 2, "visits": {"2": 1}, "owners": {"tests": ["x"], "rtl": ["y"]}})
        assert given["tests"] == MACHINE[2].limits["turns"] - 25
    finally:
        shutil.rmtree(runs, ignore_errors=True)


def test_a_gate_that_starts_in_a_new_process_holds_nothing_back(monkeypatch) -> None:
    rt = SimpleNamespace(to_run=None)
    monkeypatch.setitem(gr._RT, "r416", rt)
    monkeypatch.setattr(gr, "_node_gate", lambda state: {"fails": []})
    monkeypatch.setattr(gr.visit_cost, "gate_again", lambda gate, state, out: out)
    gr.node_gate({"run_id": "r416", "stop": "x", "stage": 2})
    assert rt.to_run == set() and gr.turn_reserve(rt, 2, "tests") == 0


def test_a_coverage_round_the_verifier_did_not_finish_says_so(tmp_path, monkeypatch) -> None:
    from agent.graph import covsva
    from flow import coverage_loop as CL
    rt = rt_of(tmp_path)
    rt.design, rt.cfg = tmp_path, SimpleNamespace(coverage_loop="on", verif_level="V3", board="b")
    got: dict = {}

    def run_role(rt_, *a, **k):
        with (tmp_path / "claude_code_calls.jsonl").open("a") as f:
            f.write(json.dumps({"role": "tests", "subtype": "error_max_turns"}) + "\n")
        return {}
    monkeypatch.setattr(CL, "stimulus_only", lambda v: True)
    monkeypatch.setattr(CL, "run_loop", lambda design, *, read_holes, ask_tests, **k: got.update(ask_tests("brief", 1)) or
                        {"schema": 1, "rounds": 0, "stop": got["error"], "holes_start": 0, "holes_end": 0, "closed_of_start": 0, "opened_total": 0})
    for name, value in (("run_role", run_role), ("role_prompt", lambda *a: ""), ("repair_note", lambda *a: ""), ("tests_checklist", lambda *a: ""),
                        ("tests_conventions_text", lambda f: ""), ("transport_of", lambda rt: "uart"), ("log_routing_event", lambda *a, **k: None),
                        ("role_allowed", lambda *a: ())):
        monkeypatch.setattr(gr, name, value)
    monkeypatch.setattr(covsva, "_fmt", lambda rt: {"design_rel": "d"})
    monkeypatch.setattr(covsva, "_verif", lambda rt: {})
    covsva.coverage_gate(rt, {"lint": {"ok": True}, "simulate": {"ok": True}}, None, [])
    assert got == {"ok": False, "error": "budget: the tests role ran out of turns before it finished"}
