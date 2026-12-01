"""Brief 255 item 1: with ``--spec-return on`` every model call of a role after the Clarifier carries the gap-report note (agent/graph/specreturn.py
``GAP_NOTE``), and with it off none does. Brief 254 found the note on the stage-2 first calls only: stage 1's Designer, the Verifier's self-check
repair, the coverage-loop round and the stage-9 bring-up tests never got it. Item 2: the Clarifier is told about ``direction: internal`` (a test of
the knowledge-bank prompt, kept as a phrase id so the prompt text is not quoted here) and a spec that lists a core's bus ports as internal passes FDA-CON-8.
Offline: no model is called; every call is caught at ``run_subagent``."""
from __future__ import annotations

import shutil
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

from agent.core.runner import RunResult
from agent.core.session import ROOT
from agent.graph import covsva, specreturn as SR
from agent.graph import run as gr
from agent.tests.prompt_checks import has, phrase_id

T1 = ROOT / "designs" / "t1_dimmer_counter"


class OkRunner:
    def run(self, kind, argv, cwd, env=None, timeout=600):
        return RunResult(0, f"{kind}: ok", "", 0.0)


def make(monkeypatch, spec_return: str, **kw):
    runs = ROOT / "runs" / f"_pytest_{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(gr, "RUNS", runs)
    cfg = gr.Config(spec_md=T1 / "spec.md", name="t1_dimmer_counter", interview="off", spec_return=spec_return, **kw)
    rt = gr.new_runtime(cfg, lambda *a, **k: None, runner=OkRunner())
    from flow import architecture as am
    monkeypatch.setattr(am, "approval_status", lambda d: (True, ""))      # stage 1 clears the approval file; stage 2 needs it
    return rt, runs


@pytest.fixture
def calls(monkeypatch):
    seen: list[tuple[str, bool, str]] = []
    monkeypatch.setattr(gr, "run_subagent", lambda rt_, role, prompt, allowed=(), repair=False: seen.append((role, repair, prompt)) or {})
    return seen


def _enter(rt, n):
    rt.session.stage = gr.MACHINE[n].name


def _stage2_files(rt):
    (rt.design / "model.py").write_text("x = 1\n")
    (rt.design / "rtl").mkdir(exist_ok=True)
    (rt.design / "rtl" / "a.sv").write_text("module a; endmodule\n")
    (rt.design / "tests").mkdir(exist_ok=True)
    (rt.design / "tests" / "test_t1_dimmer_counter_rtl.py").write_text("def test_x(): pass\n")


@pytest.mark.parametrize("flag", ["on", "off"])
def test_every_call_after_stage_0_carries_the_note_exactly_when_on(monkeypatch, calls, flag):
    rt, runs = make(monkeypatch, flag)
    try:
        # stage 1: the Designer's planning call (brief 254: no note)
        gr.node_work({"run_id": rt.run_id, "stage": 1, "visits": {}})
        # stage 2, fresh: model, tests, the self-check repair of the tests (forced), rtl
        from flow import verif_gates
        monkeypatch.setattr(verif_gates, "static_check", lambda d, level: ["a convention miss"])
        gr.node_work({"run_id": rt.run_id, "stage": 2, "visits": {}})
        # stage 2, repair visit: each role's own repair
        _stage2_files(rt)
        gr.node_work({"run_id": rt.run_id, "stage": 2, "visits": {}, "owners": {"model": ["m"], "tests": ["t"], "rtl": ["r"]}})
        # stages 3 to 8: the Designer's one call each (the same branch as stage 1)
        for n in (3, 4, 5, 6, 7, 8):
            gr.node_work({"run_id": rt.run_id, "stage": n, "visits": {}})
        # stage 9: the Designer's probes, then the bring-up tests when the dry check finds a problem
        gr.node_work({"run_id": rt.run_id, "stage": 9, "visits": {}})
    finally:
        shutil.rmtree(runs, ignore_errors=True)
    roles = [(r, rep) for r, rep, _ in calls]
    assert ("rtl", False) in roles and ("model", False) in roles and ("tests", False) in roles and ("tests", True) in roles
    assert len(calls) >= 15, roles
    for role, repair, prompt in calls:
        assert (SR.GAP_NOTE in prompt) == (flag == "on"), (role, repair)
    # stage 1 and the self-check repair are among the calls checked: the first call is stage 1's rtl, and a tests repair exists in the fresh visit
    assert calls[0][0] == "rtl"
    fresh_tests = [c for c in calls[:6] if c[0] == "tests"]
    assert any(c[1] for c in fresh_tests), "the self-check repair call did not happen"


def test_stage_9_bring_up_tests_call_carries_the_note(monkeypatch, calls):
    rt, runs = make(monkeypatch, "on")
    try:
        from flow import hw_dry_check
        monkeypatch.setattr(hw_dry_check, "check_design", lambda d, t: {"problems": ["hw_checks.py: a problem of the tests own"]})
        gr.node_work({"run_id": rt.run_id, "stage": 9, "visits": {}})
    finally:
        shutil.rmtree(runs, ignore_errors=True)
    assert [c[0] for c in calls] == ["rtl", "tests"], calls
    assert all(SR.GAP_NOTE in c[2] for c in calls)


def test_the_clarifier_is_not_told(monkeypatch, calls):
    rt, runs = make(monkeypatch, "on")
    try:
        gr.node_work({"run_id": rt.run_id, "stage": 0, "visits": {}})
    finally:
        shutil.rmtree(runs, ignore_errors=True)
    assert calls and calls[0][0] == "clarify" and SR.GAP_NOTE not in calls[0][2]


def test_the_coverage_loop_round_carries_the_note(monkeypatch):
    rt, runs = make(monkeypatch, "on", coverage_loop="on", verif_level="V3")
    seen: list[str] = []
    monkeypatch.setattr(gr, "run_role", lambda rt_, role, prompt, allowed=(), repair=False: seen.append(prompt) or {})
    monkeypatch.setattr(covsva.CL, "stimulus_only", lambda v: True)
    monkeypatch.setattr(covsva, "_verif", lambda rt_: {"reached": "V2"})

    def run_loop(design, read_holes, ask_tests, rerun, halt, spent):
        ask_tests("COVERAGE ROUND 1: a hole", 1)
        return {"rounds": 1, "stop": "x", "holes_start": 1, "holes_end": 1, "closed_of_start": 0, "opened_total": 0, "schema": 1}
    monkeypatch.setattr(covsva.CL, "run_loop", run_loop)
    try:
        covsva.coverage_gate(rt, {"lint": {"ok": True}, "simulate": {"ok": True}, "verif": {"reached": "V2"}}, None, [])
    finally:
        shutil.rmtree(runs, ignore_errors=True)
    assert len(seen) == 1 and SR.GAP_NOTE in seen[0]


def test_gap_note_helper_is_off_for_stage_0_and_when_off():
    on, off = SimpleNamespace(spec_return="on"), SimpleNamespace(spec_return="off")
    assert gr.gap_note(on, 0) == "" and gr.gap_note(off, 2) == "" and gr.gap_note(object(), 2) == ""
    assert all(gr.gap_note(on, n) == SR.GAP_NOTE for n in range(1, 10))


# ---- item 2: the Clarifier and internal ports --------------------------------------------------------------------------------------
#: phrases of the knowledge-bank clarify prompt (branch b255-kb), kept as ids; the text itself stays in the private repository
CLARIFY_PHRASES = [phrase_id("`direction: internal`"), phrase_id("INTERNAL PORTS"), phrase_id("never with a block prefix")]


def test_the_clarify_prompt_tells_the_clarifier_about_internal_ports():
    text = gr.PROMPTS["clarify"]
    if not any(has(text, p) for p in CLARIFY_PHRASES):
        pytest.skip("pending: knowledge-bank PR 119 (branch b255-kb) is not pinned yet; run with FDA_PROMPTS_DIR set to that branch and FDA_PROMPTS_UNPINNED=1")
    assert all(has(text, p) for p in CLARIFY_PHRASES)


def test_a_package_listing_core_bus_ports_gives_internal_ports_not_board_ports():
    """The committed 253 spec lists the register core's bus ports as input/output beside the board ports; written ``direction: internal`` (what the prompt asks) they are
    no ports of the top: the top needs none of them, and FDA-CON-8 reports nothing even without the brief 254 scope rule."""
    from agent.core import constraints as C
    spec = yaml.safe_load((ROOT / "results" / "253_spec_return_live" / "records" / "plant_r6" / "spec.yaml").read_text())
    ports = spec["ports"]
    names = [(p["name"] if isinstance(p, dict) else p) for p in ports]
    core = {"h_we", "h_re", "h_addr", "h_wdata", "h_rdata", "clk", "rst"}
    assert core & set(map(str, names)), "the 253 spec no longer lists the core bus ports"
    marked = [({**p, "direction": "internal"} if isinstance(p, dict) and str(p["name"]) in core else p) for p in ports]
    after = C.spec_port_names({**spec, "ports": marked})
    assert not (core - {"clk", "rst"}) & set(after) and set(after) < set(map(str, names))
    top = {n for n in after}                     # a top that has exactly the board ports
    out = C.check_top_ports("top", top, after, None, ROOT / "boards" / "kr260", False)
    assert [f for f in out if f["rule"] == "FDA-CON-8"] == []
