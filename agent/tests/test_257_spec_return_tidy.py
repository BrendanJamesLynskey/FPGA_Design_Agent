"""Brief 257: four tidy-ups of the spec return found by brief 256's live pause (run X1). No model is called: the checker and the amender are scripted.

(ss) an answer that says the requirements stand as written is accepted (verdict ``answered_no_change``, a rejected claim, no rewind); replays X1's first answer.
(tt) the kept-file lock lapses once the stage the rewind went back to has passed its gate again, and a new rewind locks again.
(uu) ``summary()`` counts the pauses, from the saved state or (for a record that predates 257) from the events, and keeps ``paused`` as the end state; checked
     on X1's committed ``spec_returns.json``.
(vv) the neutral waivers file for unplanted runs."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
import yaml

from agent.core.security import PathJail, SecurityError
from agent.graph import specreturn as S
from agent.graph.roles import RoleJail
from agent.tests.test_229_spec_return import LLM, Oracle, gap_yaml, make_design, spec_of, stub_rt
from flow import readiness as R

REPO = Path(__file__).resolve().parents[2]
X1 = REPO / "results" / "256_kept_files_live_pause" / "records" / "X1"


def x1_gap() -> S.Gap:
    g = json.loads((X1 / "build" / "requirements" / "spec_returns.json").read_text())["events"][0]["gap"]
    g["situation"] = g["situation"].split(" (your answer conflicted")[0]          # the situation as the Designer wrote it, before the refusal text was added
    return S.Gap(**g)


@pytest.fixture()
def x1_design(tmp_path):
    """X1's design at the pause: its spec before the answer (REQ-34 was added by the second answer), the gap pending, REQUIREMENTS_NEEDED.md written."""
    d = tmp_path / "x1"
    d.mkdir()
    spec = yaml.safe_load((X1 / "spec.yaml").read_text())
    spec["requirements"] = [r for r in spec["requirements"] if r["id"] != "REQ-34"]
    (d / "spec.yaml").write_text(yaml.safe_dump(spec, sort_keys=False))
    S.set_pending(d, x1_gap(), "the checker confirmed a gap")
    return d


# ---- (ss) -------------------------------------------------------------------------------------------------------------------------------
def first_answer() -> dict:
    return yaml.safe_load((X1 / "requirements_answers_first_refused.yaml").read_text())


def test_x1_first_answer_is_accepted_as_no_change_and_recorded_as_a_rejected_claim(x1_design):
    d = x1_design
    llm = LLM(amend={"upsert": [], "delete": [], "reason": "the answer states a fact; no requirement needs to change"})
    o = S.handle(d, spec_of(d), 1, [], None, llm=llm, answers=first_answer(), raised_by="board-and-device-planning")
    assert o.action == "no_change" and o.rewind_to is None and "stand as written" in o.note
    st = S.read_state(d)
    ev = st["events"][-1]
    assert ev["verdict"] == "answered_no_change" and ev["gap"]["id"] == "G1" and ev["answered_by"] == "owner stand-in (executor of brief 256)"
    assert st["pending"] is None and st["returns"] == 0 and "impact" not in ev        # no rewind, not counted as a return
    assert not (d / "REQUIREMENTS_NEEDED.md").exists()
    assert not (d / "build" / "requirements" / S.LOCK_FILE).exists()                    # nothing locked: nothing was rewound
    sm = S.summary(d)
    assert sm["claims_rejected"] == 1 and sm["gaps_confirmed"] == 0 and sm["paused"] is False and sm["pauses"] == 1 and sm["redone"] == []


def test_a_no_change_answer_freezes_nothing_new(x1_design):
    d = x1_design
    S.handle(d, spec_of(d), 1, [], None, llm=LLM(amend={"upsert": [], "delete": []}), answers=first_answer(), raised_by="x")
    assert R.read_frozen(d)["version"] == 1                                              # the baseline only
    assert not any(r["id"] == "REQ-34" for r in spec_of(d)["requirements"])


@pytest.mark.parametrize("reply", ["not json at all", {"upsert": [{"id": "", "text": ""}], "delete": []}, {}])
def test_an_unreadable_or_refused_amendment_is_still_a_problem(x1_design, reply):
    d = x1_design
    llm = (lambda system, user: reply) if isinstance(reply, str) else LLM(amend=reply)      # a string: an amender that does not answer in JSON
    o = S.handle(d, spec_of(d), 1, [], None, llm=llm, answers=first_answer(), raised_by="x")
    assert o.action == "pause" and "conflicts" in o.stop
    assert S.read_state(d)["pending"] and S.read_state(d)["returns"] == 0


def test_a_no_change_answer_with_a_real_change_still_rewinds(tmp_path):
    d = make_design(tmp_path)
    gap_yaml(d)
    o = S.handle(d, spec_of(d), 2, [], None, llm=LLM(), answerer=Oracle(), raised_by="rtl")
    assert o.action == "rewind" and S.read_state(d)["events"][0]["verdict"] == "gap"


def test_the_graph_hook_goes_on_after_a_no_change_answer(tmp_path):
    from agent.graph import run as RUN
    rt, llm = stub_rt(tmp_path)
    llm.amend_r = {"upsert": [], "delete": []}
    gap_yaml(rt.design, ids=["REQ-02"])
    state = {"stage": 1, "visits": {"1": 1}, "fails": [], "history": []}
    upd = RUN.spec_return_step(rt, 1, state)
    assert upd["stop"]                                                                   # nobody to answer: paused
    (rt.design / "requirements_answers.yaml").write_text("G1: the requirements stand as written\n")
    assert RUN.spec_return_step(rt, 1, {**state, "stop": None}) is None                  # resumed: normal routing (the next stage), no rewind, no new visit
    assert RUN.SR.read_state(rt.design)["events"][-1]["verdict"] == "answered_no_change"


def test_the_graph_hook_with_a_failure_gives_the_role_a_note(tmp_path):
    from agent.graph import run as RUN
    rt, llm = stub_rt(tmp_path)
    llm.amend_r = {"upsert": [], "delete": []}
    gap_yaml(rt.design, ids=["REQ-02"])
    state = {"stage": 2, "visits": {"2": 1}, "fails": ["simulate not passing"], "history": []}
    RUN.spec_return_step(rt, 2, state)
    (rt.design / "requirements_answers.yaml").write_text("G1: the requirements stand as written\n")
    upd = RUN.spec_return_step(rt, 2, {**state, "stop": None})
    assert "stand as written" in upd["note"] and "stage" not in upd


# ---- (tt) -------------------------------------------------------------------------------------------------------------------------------
def locked_design(tmp_path, rewind_to=2):
    d = tmp_path / "d"
    for rel in ("rtl/top.sv", "model.py", "tests/p_bench.py"):
        (d / rel).parent.mkdir(parents=True, exist_ok=True)
        (d / rel).write_text(f"// {rel}\n")
    S.lock_files(d, ["rtl/top.sv", "model.py"], rewind_to=rewind_to, gap="G1")
    return d


def jail(d, role="rtl"):
    return RoleJail(PathJail(d), role)


def test_the_lock_holds_while_the_rewound_stage_has_not_passed(tmp_path):
    d = locked_design(tmp_path)
    assert S.lapse_lock(d, 2, passed=False) is False                                     # the rewound stage failed its gate: still locked
    assert S.lapse_lock(d, 1, passed=True) is False                                      # an earlier stage passing does not lapse it
    with pytest.raises(SecurityError, match="was kept by a spec return"):
        jail(d).resolve("rtl/top.sv", write=True)
    assert S.read_state(d)["lock"]["active"] is True


def test_the_lock_lapses_when_the_rewound_stage_passes_its_gate_again(tmp_path):
    d = locked_design(tmp_path)
    assert S.lapse_lock(d, 2, passed=True) is True
    assert jail(d).resolve("rtl/top.sv", write=True) == (d / "rtl/top.sv").resolve()    # a later latency repair may edit the file
    assert jail(d, "model").resolve("model.py", write=True)
    st = S.read_state(d)
    assert st["lock"]["active"] is False and st["lock"]["lapsed_at_stage"] == 2 and st["lock_lapses"][0]["rewind_to"] == 2
    assert (d / "build/requirements" / S.LAPSED_FILE).is_file() and not (d / "build/requirements" / S.LOCK_FILE).exists()
    assert S.lapse_lock(d, 3, passed=True) is False                                      # once only


def test_a_new_rewind_takes_the_lock_again(tmp_path):
    d = locked_design(tmp_path)
    S.lapse_lock(d, 2, passed=True)
    S.lock_files(d, ["rtl/top.sv"], rewind_to=3, gap="G2")
    with pytest.raises(SecurityError):
        jail(d).resolve("rtl/top.sv", write=True)
    assert jail(d, "model").resolve("model.py", write=True)                              # not in the new keep list
    assert S.read_state(d)["lock"] == {**S.read_state(d)["lock"], "gap": "G2", "rewind_to": 3, "active": True}


def test_edits_made_while_the_lock_held_stay_on_record_after_it_lapses(tmp_path):
    d = locked_design(tmp_path)
    (d / "model.py").write_text("changed\n")                                             # by a path the jail does not cover (the harness, a hand edit)
    S.lapse_lock(d, 2, passed=True)
    assert S.locked_edits(d) == [] and S.read_state(d)["locked_edits_flagged"] == ["model.py"]
    sm = S.summary(d)
    assert sm["lock_lapses"] == 1


def test_the_graph_hook_lapses_the_lock_when_the_rewound_stage_passes(tmp_path):
    from agent.graph import run as RUN
    rt, _llm = stub_rt(tmp_path)
    gap_yaml(rt.design, ids=["REQ-02"])
    rt.cfg.requirements = "loose"
    upd = RUN.spec_return_step(rt, 2, {"stage": 2, "visits": {"2": 3}, "fails": ["simulate not passing"], "history": []})
    assert upd["spec_return"]["action"] == "rewind"
    lock = rt.design / "build" / "requirements" / S.LOCK_FILE
    assert lock.is_file()
    assert RUN.spec_return_step(rt, 2, {"stage": 2, "visits": {"2": 1}, "fails": ["latency report"], "history": []}) is None and lock.is_file()   # failed again: held
    assert RUN.spec_return_step(rt, 2, {"stage": 2, "visits": {"2": 2}, "fails": [], "history": []}) is None
    assert not lock.is_file() and RUN.SR.read_state(rt.design)["lock"]["active"] is False


# ---- (uu) -------------------------------------------------------------------------------------------------------------------------------
def test_x1s_committed_record_shows_two_pauses_and_not_paused_at_the_end(tmp_path):
    d = tmp_path / "x1rec"
    shutil.copytree(X1 / "build", d / "build")
    sm = S.summary(d)
    assert sm["paused"] is False and sm["pauses"] == 2                                   # the oracle had no answer; then the first answer was refused
    assert sm["returns"] == 1 and sm["gaps_confirmed"] == 1


def test_a_run_that_paused_and_resumed_counts_the_pause(tmp_path):
    d = make_design(tmp_path)
    gap_yaml(d)
    S.handle(d, spec_of(d), 2, [], None, llm=LLM(), raised_by="rtl")
    assert S.summary(d)["paused"] is True and S.summary(d)["pauses"] == 1
    S.handle(d, spec_of(d), 2, [], None, llm=LLM(), answers={"G1": "ignore it"}, raised_by="rtl")
    sm = S.summary(d)
    assert sm["paused"] is False and sm["pauses"] == 1


def test_a_run_that_never_paused_counts_none(tmp_path):
    d = make_design(tmp_path)
    gap_yaml(d)
    S.handle(d, spec_of(d), 2, [], None, llm=LLM(), answerer=Oracle(), raised_by="rtl")
    assert S.summary(d)["pauses"] == 0


def test_a_refused_answer_is_a_second_pause(tmp_path):
    d = make_design(tmp_path)
    gap_yaml(d)
    S.handle(d, spec_of(d), 2, [], None, llm=LLM(), raised_by="rtl")
    S.handle(d, spec_of(d), 2, [], None, llm=LLM(amend={"upsert": [{"id": "REQ-02", "text": ""}], "delete": []}), answers={"G1": "x"}, raised_by="rtl")
    assert S.summary(d)["pauses"] == 2 and S.summary(d)["paused"] is True


# ---- (vv) -------------------------------------------------------------------------------------------------------------------------------
def test_the_neutral_waivers_file_does_not_say_the_run_is_planted():
    old = (REPO / "results" / "253_spec_return_live" / "evidence" / "package_requirements_waivers.yaml").read_text()
    new = (REPO / "results" / "257_spec_return_tidy" / "package_requirements_waivers_unplanted.yaml").read_text()
    assert "planted" in old and "planted" not in new.lower() and "unplanted" not in new.lower()
    a, b = yaml.safe_load(old), yaml.safe_load(new)
    assert a.keys() == b.keys() and json.dumps(a, default=str).count("id") == json.dumps(b, default=str).count("id")
