"""Brief 413: the flow says "this design has no reset input" only of a design that has none. The clarify stage is the real one (``node_gate`` on stage 0); no
model is called. The two fixtures are the first spec.yaml of two kept runs of public tasks, whose requests both name CPU_RESETN."""
from __future__ import annotations

import copy
import shutil
import uuid
from pathlib import Path

import pytest
import yaml

from agent.core.runner import RunResult
from agent.graph import interview as I
from agent.graph import run as gr

ROOT = Path(__file__).resolve().parents[2]
FIX = Path(__file__).parent / "fixtures" / "413_specs"
TASKS = ("t1_gray_stepper", "t1_sync_fifo_regs")
FALSE = "This design has no reset input"


class Ok:
    def run(self, kind, argv, cwd, env=None, timeout=600):
        return RunResult(0, "", "", 0.0)


def clarify(monkeypatch, task: str, change=lambda spec: None, request: str | None = None) -> dict:
    """spec.yaml as the clarify stage leaves it, for the first spec of a kept run (``change`` edits it first)."""
    runs = ROOT / "runs" / f"_pytest_{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(gr, "RUNS", runs)
    try:
        rt = gr.new_runtime(gr.Config(spec_md=ROOT / "benchmark" / "tasks" / task / "spec.md", name=task, interview="off"), lambda *a, **k: None, runner=Ok())
        spec = yaml.safe_load((FIX / f"{task}.spec.yaml").read_text())
        change(spec)
        (rt.design / "spec.yaml").write_text(yaml.safe_dump(spec))
        if request is not None:
            (rt.design / "spec.md").write_text(request)
        monkeypatch.setattr(gr, "_rt", lambda state: rt)
        out = gr.node_gate({"run_id": rt.run_id, "stage": 0})
        assert "interview" in out, out.get("fails")                                       # it went through the interview, not out at the shape check
        return yaml.safe_load((rt.design / "spec.yaml").read_text())
    finally:
        shutil.rmtree(runs, ignore_errors=True)


def reset_questions(spec: dict) -> list[dict]:
    return [q for q in spec["resolved_questions"] if "reconfiguration of the FPGA" in q["question"]]


def no_reset(spec: dict) -> None:
    spec["reset"] = {"port": "none"}
    spec["ports"] = [p for p in spec["ports"] if p["name"] != "CPU_RESETN"]


@pytest.mark.parametrize("task", TASKS)
def test_a_design_with_a_reset_input_is_not_told_it_has_none(monkeypatch, task):
    spec = clarify(monkeypatch, task)
    assert spec["resolved_questions"] and reset_questions(spec) == [] and FALSE not in yaml.safe_dump(spec, width=10**6)


def test_a_design_with_no_reset_still_gets_the_question(monkeypatch):
    spec = clarify(monkeypatch, "t1_sync_fifo_regs", no_reset, "Count the clocks and show the count on LED[7:0]. There is no reset input.")
    (q,) = reset_questions(spec)
    assert q["question"] == I.RESET_MODEL_QUESTION and "reset: {model: reprogram}" in q["answer"]


def test_a_reset_only_the_request_names_is_asked_in_true_words(monkeypatch):
    spec = clarify(monkeypatch, "t1_sync_fifo_regs", no_reset)                             # the request says "CPU_RESETN empties the FIFO"
    (q,) = reset_questions(spec)
    assert FALSE not in q["question"] and q["question"].startswith("spec.yaml gives no reset input, and the request speaks of a reset") and "CPU_RESETN" in q["question"]
    assert "does not say that the design has no reset input" in q["answer"]


def test_a_reset_net_with_no_port_is_asked_in_true_words_and_once():
    spec = {"reset": {"name": "rst", "polarity": "active_high"}, "ports": [{"name": "clk", "direction": "input"}]}
    got, added = I.ensure_reset_model_question(spec)
    q = got["open_questions"][0]
    assert added and FALSE not in q["question"] and "names the reset `rst` and lists no input port for it" in q["question"]
    assert not I.ensure_reset_model_question(got)[1]


@pytest.mark.parametrize("task", TASKS)
def test_the_old_reading_makes_the_false_question(monkeypatch, task):
    """The mend taken out: a reader that knows only ``port`` (what stood here before) puts the question to both designs, and the test above fails."""
    from flow import spec_read
    monkeypatch.setattr(I.spec_read, "reset", lambda spec, request="": spec_read.Reset("input" if (spec.get("reset") or {}).get("port") else "none"))
    assert [q["question"] for q in reset_questions(clarify(monkeypatch, task))] == [I.RESET_MODEL_QUESTION]


def test_without_the_request_the_false_question_comes_back(monkeypatch):
    real = I.ensure_reset_model_question
    monkeypatch.setattr(gr, "ensure_reset_model_question", lambda spec, request="": real(spec))
    (q,) = reset_questions(clarify(monkeypatch, "t1_sync_fifo_regs", no_reset))
    assert q["question"] == I.RESET_MODEL_QUESTION


# ---- the other sentences the flow adds -------------------------------------------------------------------------------------------------------
ONE = {"clocks": [{"name": "clk"}], "open_questions": []}


def asked(got) -> str:
    return got[0]["open_questions"][0]["question"]


def test_a_question_does_not_state_what_a_word_in_the_request_may_mean():
    button = "Synchronise the button before the debouncer; one pulse per press."                     # one clock: no crossing between clocks
    assert asked(I.ensure_mtbf_question(button, dict(ONE))).startswith("If a signal of this design crosses")
    assert asked(I.ensure_pulse_spacing_question(button, dict(ONE))).startswith("If this design has one-off events")
    q = asked(I.ensure_async_reset_question("The button is an asynchronous reset, synchronise it.", dict(ONE)))
    assert q.startswith('The request or the spec speaks of an asynchronous reset ("asynchronous reset"). If that means the design\'s own registers')
    q = asked(I.ensure_target_question("It has to work with any system on the bench.", dict(ONE)))
    assert q.startswith('The request or the spec has words that can mean a system other than one vendor\'s FPGA ("any system").')


def test_registers_given_by_address_are_registers():
    spec = {"registers": {"map": [{"name": "CTRL", "address": "0x04", "access": "RW"}]}}
    assert I.proposed_register_default(spec) == "CTRL: offset 0x04, RW, reset 0"
    q = {"question": "What is the register map?", "status": "answered", "by": "human", "answer": "CTRL: offset 0x04, RW, reset 1: [0] enable"}
    spec["resolved_questions"] = [q]
    assert I.register_map_errors("A register block on a bus.", spec) == []
    assert [r["name"] for r in I.apply_register_answer(copy.deepcopy(spec))["registers"]["map"]] == ["CTRL"]
