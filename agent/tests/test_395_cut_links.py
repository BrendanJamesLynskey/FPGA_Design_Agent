"""Brief 395: six connections a run depends on, each cut on purpose. A cut one must be loud; the same path uncut passes."""

from __future__ import annotations

import json
import shutil
import uuid

import pytest
import yaml

from agent.core import permissions as P
from agent.core import Session, dispatch
from agent.core.runner import RunResult
from agent.core.security import AuditLog, SecurityError
from agent.core.session import ROOT
from agent.graph import links
from agent.graph import run as gr
from agent.graph.stages import MACHINE

T1 = ROOT / "designs" / "t1_dimmer_counter"


class _Runner:
    def run(self, kind, argv, cwd, env=None, timeout=600):
        return RunResult(0, "", "", 0.0)


@pytest.fixture
def rt(monkeypatch):
    runs = ROOT / "runs" / f"_pytest_{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(gr, "RUNS", runs)
    cfg = gr.Config(spec_md=T1 / "spec.md", name="t1_dimmer_counter", interview="off", review="off", docs="off")
    yield gr.new_runtime(cfg, lambda *a, **k: None, runner=_Runner())
    shutil.rmtree(runs, ignore_errors=True)


# 1. trace to gate -------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("cut", [False, True])
def test_trace_to_gate(cut, rt, monkeypatch):
    from flow import customer_ledger as cl
    from flow import traceability as tr
    trace_file = rt.design / "build" / "trace" / "trace.json"
    trace_file.parent.mkdir(parents=True, exist_ok=True)
    trace_file.write_text('{"requirements": []}')                     # an older visit's record lies there
    (rt.design / "verif").mkdir(exist_ok=True)
    (rt.design / "verif" / "testplan.yaml").write_text("items: []\n")
    fake = {"pass": True, "gates": {"changed_requirements_reverified": {"pass": True}}, "change": {"text_changed": [], "evidence_changed": [], "stale": []}, "requirements": []}

    def build(*a, **k):
        if cut:
            raise RuntimeError("planted: the matrix is not built")
        return fake
    monkeypatch.setattr(tr, "build", build)
    monkeypatch.setattr(tr, "to_markdown", lambda t: "")
    monkeypatch.setattr(cl, "gate_for_design", lambda design, stage: {"ok": True, "applies": True, "problems": [], "hardware": [], "note": ""})
    gr.trace_record(rt.design, rt.session.root, 2)
    g = gr._customer_gate(rt, 2)
    assert g["ok"] is not cut
    assert any("trace to gate" in p for p in g["problems"]) is cut


# 2. gate to router ------------------------------------------------------------------------------------------------------------------

def _graph(rt, gate):
    from langgraph.graph import END, START, StateGraph
    g = StateGraph(gr.State)
    g.add_node("gate", gate)
    g.add_node("review", links.checked_review(gr.node_review))
    g.add_edge(START, "gate")
    g.add_edge("gate", "review")
    g.add_edge("review", END)
    return g.compile()


def _gate_that(cut: str):
    def gate(state):
        out = {"fails": ["planted: the gate failed"], "evidence": {}, "fail_gates": []}
        out["verdict"] = links.verdict(state, out)
        if cut == "fails lost":
            del out["fails"]
        if cut == "no verdict":
            del out["verdict"]
        return out
    return gate


@pytest.mark.parametrize("cut", ["nothing", "fails lost", "no verdict"])
def test_gate_to_router(cut, rt):
    v = _graph(rt, _gate_that(cut)).invoke({"run_id": rt.run_id, "stage": 3, "visits": {"3": 1}, "history": [], "fails": []})
    assert v["history"][-1]["passed"] is False or v["history"][-1].get("gated") is False      # never written up as a pass
    assert ("gate to router" in str(v.get("stop") or "")) is (cut != "nothing")


def test_the_production_graph_reviews_through_that_check(monkeypatch):
    from langgraph.checkpoint.memory import MemorySaver
    seen = []
    monkeypatch.setattr(links, "checked_review", lambda f: seen.append(f) or f)
    gr.build_graph(MemorySaver())
    assert seen == [gr.node_review]


# 3. approval to programming ---------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("cut", [False, True])
def test_approval_to_programming(cut, rt):
    (rt.design / "build" / "base").mkdir(parents=True, exist_ok=True)
    (rt.design / "build" / "base" / "top.bit").write_bytes(b"bitstream-A")
    pol = P.Policy("ask", {}, "test", run_dir=rt.run_dir)
    pol.save()
    if not cut:
        P.approve_hardware(pol, rt.run_dir, rt.design, rt.run_id, "owner")
    rt.session.stage = MACHINE[9].name
    if cut:
        with pytest.raises(SecurityError) as e:
            P.tool_gate(rt.session, "program", {})
        assert e.value.rule == "permission-not-granted"
    else:
        P.tool_gate(rt.session, "program", {})


# 4. interview answer to the specification -------------------------------------------------------------------------------------------

@pytest.mark.parametrize("cut", [False, True])
def test_interview_answer_to_spec(cut, rt, monkeypatch):
    from agent.graph.interview import Interview
    rt.cfg.interview = "oracle"

    class Who:
        name = "oracle"

        def answer(self, q):
            return "planted answer", None
    monkeypatch.setattr(gr, "_spec_oracle", lambda r: Who())
    if cut:
        real = Interview.resolve_into
        monkeypatch.setattr(Interview, "resolve_into", lambda self, spec: {**real(self, spec), "resolved_questions": []})
    spec = yaml.safe_load((T1 / "spec.yaml").read_text())
    spec["open_questions"] = [{"question": "What colour is the LED?", "default": "green", "reason": "the board's own"}]
    _, summ = gr._interview(rt, spec, {})
    assert ("interview to spec" in str(summ.get("requirements_stop") or "")) is cut


# 5. skill load to the audit ----------------------------------------------------------------------------------------------------------

class _Skill:
    path, section, text = "skills/planted/SKILL.md", "fsm", "planted skill text"      # a section the bank has: the tool refuses others


class _Bank:
    def skills(self, board, family, sections, primary_only=True, procedures=False):
        return [{"path": _Skill.path, "section": _Skill.section, "text": _Skill.text}]


def test_skill_load_to_audit(wd):
    log = wd / "audit.jsonl"
    s = Session(design=wd, root=wd.parent.parent, board="nexys_a7_100t", stage="rtl", bank=_Bank(), audit=AuditLog(log))
    r = dispatch(s, "load_skill", {"sections": ["fsm"]})
    assert r["ok"] and json.loads(log.read_text().splitlines()[-1])["skills"] == r["skills"] != []
    log.unlink()
    log.mkdir()                                            # the cut: the record cannot be written
    with pytest.raises(OSError):                           # loud: no skill text reaches the model without its record
        dispatch(s, "load_skill", {"sections": ["fsm"]})


# 6. grader to record -----------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("cut", [False, True])
def test_grader_to_record(cut, rt):
    rt.cfg.harness_arms = "R3"
    grade = {} if cut else {"regrade": {"status": "pass", "blocking": False}}
    state = {"run_id": rt.run_id, "stage": 2, "evidence": grade,
             "history": [{"n": 2, "stage": MACHINE[2].name, "passed": True, "approval": {"decision": "approve", "by": "auto"}}]}
    got = gr._regrade_record(rt, state)
    assert got["status"] == ("not_recorded" if cut else "pass")


@pytest.mark.parametrize("earlier", [True, False])
def test_an_earlier_visit_with_the_same_number_does_not_vouch_for_this_one(earlier):
    """Visit numbers start again after a route back, so two visits can both be "stage 3, visit 1". The verdict is tied to the place in the
    history: the earlier visit's stamp is refused, this visit's own (the twin) is taken."""
    fails, seen = ["planted: the gate failed"], []
    first = {"n": 3, "stage": "x", "visit": 1, "passed": False}
    state = {"stage": 3, "visits": {"3": 1}, "fails": fails, "history": [first, {**first, "n": 2}]}
    stale = links.verdict({**state, "history": []}, {"fails": fails})
    state["verdict"] = stale if earlier else links.verdict(state, {"fails": fails})
    out = links.checked_review(lambda s: seen.append(s.get("stop")) or {})(state)
    assert ("gate to router" in str(out.get("stop") or "")) is earlier
    assert bool(seen[0]) is earlier
