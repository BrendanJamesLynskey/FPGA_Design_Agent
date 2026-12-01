"""Brief 229: return to the specification from any stage when a requirement gap is found. No model is called: the checker and the amender are scripted.

Covered: the gap report schema; a covered claim rejected and treated as a normal repair (and a checker that cannot be read, or that names a requirement
that does not exist, rejects too); a confirmed gap producing exactly one question with the proposed reading as the default; amend and re-freeze with a
version and the gap as the reason; an answer that contradicts an earlier answer is refused, not applied; impact analysis on a fixture design rewinding to
the right stage and keeping the rest (locked by hash, an edit flagged); the headless pause and the resume; the cap; the call budget; ``--requirements
loose`` taking the proposed reading as a derived default; the stage-visit counter untouched by a spec return (the run.py hook)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from agent.graph import specreturn as S
from flow import readiness as R

SPEC = {"name": "fm", "requirements": [
    {"id": "REQ-01", "text": "The design shall hold busy low after reset is released.", "proof": ["simulation"]},
    {"id": "REQ-02", "text": "The design shall count the edges of clk_in in a window of 8 clk_ref cycles.", "proof": ["simulation"]},
    {"id": "REQ-03", "text": "The design shall set valid when a window ends.", "proof": ["simulation"]}]}


def make_design(tmp_path: Path, spec: dict | None = None) -> Path:
    d = tmp_path / "fm"
    for rel, text in {
            "ARCHITECTURE.md": "blocks: counter (REQ-02), window (REQ-02, REQ-03), ctl (REQ-01)\n",
            "rtl/counter.sv": "// req: REQ-02\nmodule counter(input clk); endmodule\n",
            "rtl/window.sv": "// req: REQ-03\nmodule window(input clk); counter c(); endmodule\n",
            "rtl/ctl.sv": "// req: REQ-01\nmodule ctl(input clk); endmodule\n",
            "model.py": "# REQ-01 REQ-02 REQ-03\n",
            "tests/test_counter_rtl.py": "# REQ-02\ndef test_counter(): pass\n",
            "tests/test_ctl_rtl.py": "# REQ-01\ndef test_ctl(): pass\n",
            "tests/test_window_rtl.py": "# REQ-03 uses window\ndef test_window(): pass\n",
            "design.xdc": "# REQ-02 clock\ncreate_clock -period 10 [get_ports clk]\n"}.items():
        p = d / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    spec = json.loads(json.dumps(spec or SPEC))
    (d / "spec.yaml").write_text(yaml.safe_dump(spec, sort_keys=False))
    return d


def gap_yaml(d: Path, **kw):
    g = {"kind": "not_covered", "ids": ["REQ-02"], "situation": "a start pulse arrives while a window is running", "why_blocks": "the counter restarts or ignores it",
         "proposed": "ignore a start while busy", "evidence": "rtl/counter.sv:2, no requirement"}
    g.update(kw)
    (d / S.GAP_FILE).write_text(yaml.safe_dump([g]))


class LLM:
    """Scripted: the checker's reply, the amender's reply; every call recorded."""

    def __init__(self, verdict=None, amend=None):
        self.verdict = verdict if verdict is not None else [{"verdict": "gap", "why": "no requirement says"}]
        self.amend_r = amend if amend is not None else {"upsert": [{"id": "REQ-02", "text": "The design shall count the edges of clk_in in a window of 8 clk_ref cycles and shall ignore a start pulse while a window is running."}], "delete": []}
        self.calls: list[str] = []

    def __call__(self, system: str, user: str) -> str:
        if system.startswith("You are the checker"):
            self.calls.append("check")
            v = self.verdict.pop(0) if len(self.verdict) > 1 else self.verdict[0]
            return v if isinstance(v, str) else json.dumps(v)
        self.calls.append("amend")
        return json.dumps(self.amend_r)


class Oracle:
    name = "oracle"

    def __init__(self, answer="ignore a start while busy"):
        self.asked, self.a = [], answer

    def answer(self, q):
        self.asked.append(q)
        return self.a, "quote"


def spec_of(d: Path) -> dict:
    return yaml.safe_load((d / "spec.yaml").read_text())


# ---- the gap report -------------------------------------------------------------------------------------------------------------------
def test_gap_schema_accepts_a_complete_report_and_names_each_missing_part(tmp_path):
    ok = {"kind": "conflict", "ids": [], "situation": "s", "why_blocks": "w", "proposed": "p", "evidence": "e"}
    assert S.gap_problems(ok) == []
    bad = S.gap_problems({"kind": "oops", "ids": "REQ-1", "situation": " ", "proposed": "p"})
    assert len(bad) == 5 and any("kind" in b for b in bad) and any("ids" in b for b in bad) and any("why_blocks" in b for b in bad) and any("evidence" in b for b in bad)
    d = make_design(tmp_path)
    gap_yaml(d)
    gaps, probs = S.load_gap_file(d, stage=2, raised_by="rtl")
    assert probs == [] and gaps[0].id == "G1" and gaps[0].stage == 2 and gaps[0].ids == ["REQ-02"]
    (d / S.GAP_FILE).write_text("- kind: nope\n")
    assert S.load_gap_file(d)[0] == [] and S.load_gap_file(d)[1]


def test_tool_derived_cause_builds_a_gap_without_a_model():
    g = S.gap_from_failure(2, ["constants CONST-ID-01 rtl/top.sv:3: wrong id [the wrong value is also held by spec.yaml, which the clarify stage owns]"])
    assert g.origin == "tool" and g.kind == "conflict" and g.raised_by == "tools"
    assert S.gap_from_failure(2, []) is None


# ---- the checker ----------------------------------------------------------------------------------------------------------------------
def test_covered_claim_is_rejected_recorded_and_the_stage_goes_on(tmp_path):
    d = make_design(tmp_path)
    gap_yaml(d)
    llm = LLM(verdict=[{"verdict": "covered", "by": "REQ-02", "why": "REQ-02 fixes the window"}])
    o = S.handle(d, spec_of(d), 2, ["simulate not passing"], None, llm=llm, answerer=Oracle(), raised_by="rtl")
    assert o.action == "rejected" and "REQ-02" in o.note and "normal repair" in o.note
    st = S.read_state(d)
    assert st["returns"] == 0 and st["events"][0]["verdict"] == "covered" and st["events"][0]["by"] == "REQ-02"
    assert not (d / S.GAP_FILE).exists()                            # archived, not read twice
    assert not (d / "REQUIREMENTS_NEEDED.md").exists()
    assert R.read_frozen(d) is None                                  # nothing was amended


@pytest.mark.parametrize("reply", ["not json", {"verdict": "covered", "by": "REQ-99"}, {"verdict": "maybe"}])
def test_unreadable_checker_or_a_cover_by_a_missing_id_rejects_the_claim(tmp_path, reply):
    d = make_design(tmp_path)
    gap_yaml(d)
    llm = LLM(verdict=[reply])
    o = S.handle(d, spec_of(d), 2, [], None, llm=llm, answerer=Oracle(), raised_by="rtl")
    assert o.action == "rejected" and S.read_state(d)["events"][0]["verdict"] == "unreadable"
    assert llm.calls == ["check", "check"]                           # one retry, then the claim stands rejected


def test_a_tool_cause_skips_the_checker(tmp_path):
    d = make_design(tmp_path)
    llm = LLM()
    o = S.handle(d, spec_of(d), 2, ["constants CONST-ID-01 x [the wrong value is also held by spec.yaml]"], "spec", llm=llm, answerer=Oracle())
    assert "check" not in llm.calls and o.action == "rewind"


# ---- the question, the answer, the version ---------------------------------------------------------------------------------------------
def test_a_confirmed_gap_asks_one_question_with_the_proposed_reading_as_default(tmp_path):
    d = make_design(tmp_path)
    gap_yaml(d)
    who = Oracle()
    o = S.handle(d, spec_of(d), 2, [], None, llm=LLM(), answerer=who, raised_by="rtl")
    assert o.action == "rewind" and len(who.asked) == 1
    q = who.asked[0]
    assert q.default == "ignore a start while busy" and "start pulse arrives" in q.text and "REQ-02" in q.text and q.reason


def test_the_answer_amends_validates_and_refreezes_with_a_version_and_the_reason(tmp_path):
    d = make_design(tmp_path)
    gap_yaml(d)
    S.handle(d, spec_of(d), 2, [], None, llm=LLM(), answerer=Oracle(), raised_by="rtl")
    fr = R.read_frozen(d)
    assert fr["version"] == 2 and "spec return G1" in fr["why"] and "stage 2" in fr["why"]       # v1 is the baseline taken before the change
    assert "ignore a start pulse" in " ".join(r["text"] for r in spec_of(d)["requirements"])
    ev = S.read_state(d)["events"][0]
    assert ev["changed_ids"] == ["REQ-02"] and ev["answer"] == "ignore a start while busy" and ev["version"] == 2 and S.read_state(d)["returns"] == 1


def test_an_answer_whose_change_is_refused_is_not_frozen(tmp_path):      # brief 257: an amender that reads the answer and changes nothing is a no-change answer (test_257)
    d = make_design(tmp_path)
    gap_yaml(d)
    o = S.handle(d, spec_of(d), 2, [], None, llm=LLM(amend={"upsert": [{"id": "", "text": ""}], "delete": []}), answerer=Oracle(), raised_by="rtl")
    assert o.action == "pause" and "conflicts" in o.stop
    assert S.read_state(d)["returns"] == 0 and R.read_frozen(d)["version"] == 1


def test_an_answer_that_silently_contradicts_an_earlier_answer_is_refused(tmp_path):
    d = make_design(tmp_path)
    gap_yaml(d)
    S.handle(d, spec_of(d), 2, [], None, llm=LLM(), answerer=Oracle(), raised_by="rtl")           # G1 sets REQ-02
    gap_yaml(d, situation="a start pulse on the last window cycle", ids=["REQ-02"])
    again = {"upsert": [{"id": "REQ-02", "text": "The design shall count the edges of clk_in in a window of 8 clk_ref cycles and shall restart the window on a start pulse."}], "delete": []}
    o = S.handle(d, spec_of(d), 2, [], None, llm=LLM(amend=again), answerer=Oracle("restart"), raised_by="rtl")
    assert o.action == "pause" and any("G1" in p for p in o.record["problems"])
    assert "restart the window" not in " ".join(r["text"] for r in spec_of(d)["requirements"])        # nothing applied
    assert R.read_frozen(d)["version"] == 2 and S.read_state(d)["returns"] == 1
    assert (d / "REQUIREMENTS_NEEDED.md").is_file()


def test_two_requirements_given_two_values_is_refused_by_the_consistency_check(tmp_path):
    d = make_design(tmp_path)
    gap_yaml(d, kind="missing_value", ids=["REQ-03"], situation="the window length when valid is read")
    bad = {"upsert": [{"id": "REQ-03", "text": "The window length is exactly 16 clk_ref cycles."},
                      {"id": "REQ-02", "text": "The window length is exactly 8 clk_ref cycles."}], "delete": []}
    spec = spec_of(d)
    spec["requirements"][1]["text"] = "The window length is exactly 8 clk_ref cycles."
    o = S.handle(d, spec, 2, [], None, llm=LLM(amend=bad), answerer=Oracle("16"), raised_by="rtl")
    assert o.action == "pause" and any("window length" in p for p in o.record["problems"])


# ---- impact: rewind only as far as needed ----------------------------------------------------------------------------------------------
def test_impact_rewinds_to_the_earliest_stage_that_owns_an_artefact_and_keeps_the_rest(tmp_path):
    d = make_design(tmp_path)
    imp = S.impact(d, ["REQ-02"])
    assert imp["rewind_to"] == 1                                     # ARCHITECTURE.md cites REQ-02
    assert "ARCHITECTURE.md" in imp["redo"] and "rtl/counter.sv" in imp["redo"] and "design.xdc" in imp["redo"]
    assert "rtl/ctl.sv" in imp["keep"] and "tests/test_ctl_rtl.py" in imp["keep"] and "rtl/counter.sv" not in imp["keep"]
    (d / "ARCHITECTURE.md").write_text("blocks: counter, window, ctl\n")
    imp = S.impact(d, ["REQ-02"])
    assert imp["rewind_to"] == 2 and "ARCHITECTURE.md" in imp["keep"]
    (d / "model.py").write_text("")
    (d / "rtl/counter.sv").write_text("module counter(input clk); endmodule\n")
    (d / "tests/test_counter_rtl.py").write_text("def test_counter(): pass\n")
    imp = S.impact(d, ["REQ-02"])
    assert imp["redo"] == ["design.xdc"] and imp["rewind_to"] == 3


def test_impact_reruns_only_the_tests_that_cite_the_change_or_exercise_a_changed_module(tmp_path):
    d = make_design(tmp_path)
    imp = S.impact(d, ["REQ-02"])
    assert "tests/test_counter_rtl.py" in imp["tests_rerun"]
    assert "tests/test_window_rtl.py" in imp["tests_rerun"]          # window instantiates counter: in its cone
    assert imp["tests_kept"] == ["tests/test_ctl_rtl.py"]
    assert "full regression" in imp["final_gate"]


def test_a_new_requirement_no_artefact_cites_rewinds_to_the_architecture(tmp_path):
    d = make_design(tmp_path)
    imp = S.impact(d, ["REQ-09"], new_ids=["REQ-09"], found_at=2)
    assert imp["rewind_to"] == 1 and "new or untraced" in imp["reason"] and imp["redo"] == []


def test_locked_files_flag_an_edit_and_the_diff_task_names_what_may_change(tmp_path):
    d = make_design(tmp_path)
    gap_yaml(d)
    (d / "ARCHITECTURE.md").write_text("blocks: counter, window, ctl\n")                             # so the rewind is to stage 2
    (d / "design.xdc").write_text("create_clock -period 10 [get_ports clk]\n")
    o = S.handle(d, spec_of(d), 2, [], None, llm=LLM(), answerer=Oracle(), raised_by="rtl")
    assert o.action == "rewind" and o.rewind_to == 2 and S.locked_edits(d) == []
    assert "rtl/counter.sv" in o.owners["rtl"][0] and "REQ-02" in o.owners["rtl"][0] and "was" in o.owners["rtl"][0] and "Locked" in o.owners["rtl"][0]
    assert "tests" in o.owners and "model" in o.owners
    (d / "rtl/ctl.sv").write_text("module ctl(input clk); // changed\nendmodule\n")                    # locked: not part of the change
    (d / "rtl/counter.sv").write_text("// req: REQ-02\nmodule counter(input clk); // changed\nendmodule\n")   # part of the change: allowed
    assert S.locked_edits(d) == ["rtl/ctl.sv"]


# ---- pause, resume, loose, cap ----------------------------------------------------------------------------------------------------------
def test_with_nobody_to_answer_the_run_pauses_and_resumes_from_saved_state(tmp_path):
    d = make_design(tmp_path)
    gap_yaml(d)
    llm = LLM()
    o = S.handle(d, spec_of(d), 2, [], None, llm=llm, raised_by="rtl")
    assert o.action == "pause" and o.stop.startswith("requirements:") and "G1" in o.stop
    needed = (d / "REQUIREMENTS_NEEDED.md").read_text()
    assert "paused, not failed" in needed and "G1" in needed and "ignore a start while busy" in needed
    assert S.read_state(d)["returns"] == 0 and S.read_state(d)["pending"]["gap"]["id"] == "G1"
    n_checks = llm.calls.count("check")
    o2 = S.handle(d, spec_of(d), 2, [], None, llm=llm, answers={"G1": "ignore it"}, raised_by="rtl")      # resumed: the file is gone, the state holds the gap
    assert o2.action == "rewind" and llm.calls.count("check") == n_checks                                    # not checked again
    st = S.read_state(d)
    assert st["pending"] is None and st["returns"] == 1 and st["events"][0]["answered_by"] == "user"


def test_requirements_loose_takes_the_proposed_reading_as_a_recorded_derived_default(tmp_path):
    d = make_design(tmp_path)
    gap_yaml(d)
    o = S.handle(d, spec_of(d), 2, [], None, llm=LLM(), loose=True, raised_by="rtl")
    assert o.action == "rewind"
    ev = S.read_state(d)["events"][0]
    assert ev["derived"] is True and ev["answered_by"] == "default"
    row = [r for r in spec_of(d)["requirements"] if r["id"] == "REQ-02"][0]
    assert row["derived"] is True and "nobody answered" in row["source"] and not row.get("validated_by_user")


def test_the_cap_stops_with_its_own_reason_and_not_as_a_stage_failure(tmp_path):
    d = make_design(tmp_path)
    S.configure(d, cap=1)
    gap_yaml(d)
    assert S.handle(d, spec_of(d), 2, [], None, llm=LLM(), answerer=Oracle(), raised_by="rtl").action == "rewind"
    gap_yaml(d, situation="another case")
    o = S.handle(d, spec_of(d), 2, [], None, llm=LLM(), answerer=Oracle(), raised_by="rtl")
    assert o.action == "cap" and o.stop == "requirements: still changing after 1 spec returns"
    assert o.stop.startswith("requirements:")                         # exit status 3, never a stage failure


def test_the_model_call_budget_of_spec_returns_is_its_own(tmp_path):
    d = make_design(tmp_path)
    S.configure(d, calls=1)
    gap_yaml(d)
    o = S.handle(d, spec_of(d), 2, [], None, llm=LLM(), answerer=Oracle(), raised_by="rtl")      # the check uses the one call
    assert o.action == "cap" and "model calls" in o.stop


def test_no_report_and_no_spec_cause_is_no_return(tmp_path):
    d = make_design(tmp_path)
    assert S.handle(d, spec_of(d), 2, ["simulate not passing"], "rtl", llm=LLM()).action == "none"


# ---- measurement ------------------------------------------------------------------------------------------------------------------------
def test_the_summary_counts_confirmed_against_rejected_and_what_was_redone(tmp_path):
    d = make_design(tmp_path)
    gap_yaml(d)
    S.handle(d, spec_of(d), 2, [], None, llm=LLM(verdict=[{"verdict": "covered", "by": "REQ-01"}]), answerer=Oracle(), raised_by="rtl")
    gap_yaml(d)
    S.handle(d, spec_of(d), 3, [], None, llm=LLM(), answerer=Oracle(), raised_by="rtl")
    s = S.summary(d)
    assert s["returns"] == 1 and s["gaps_confirmed"] == 1 and s["claims_rejected"] == 1 and s["found_at_stage"] == [3] and s["model_calls"] == 3
    assert s["redone"][0]["rewound_to"] == 1 and s["redone"][0]["kept_files"] > 0 and s["redone"][0]["tests_kept"] == 1
    cand = S.checklist_candidates(d)
    assert cand and cand[0]["proposed"] is True and cand[0]["found_at_stage"] == 3


# ---- the graph hook ---------------------------------------------------------------------------------------------------------------------
def test_a_spec_return_does_not_use_the_stage_visit(tmp_path):
    from agent.graph import run as RUN
    visits = {"0": 1, "1": 1, "2": 3}
    new = RUN.visits_after_spec_return(visits, 2, 1)
    assert new["2"] == 2 and "1" not in new and new["0"] == 1         # stage 2 visit is given back; the target starts from zero (brief 253)
    assert RUN.visits_after_spec_return({"2": 0}, 2, 2) == {"2": 0}


# ---- the graph's advance node (a stub runtime; no model) ---------------------------------------------------------------------------------
FIX = Path(__file__).resolve().parents[2] / "flow" / "tests" / "fixtures" / "readiness" / "freqmeter"


def stub_rt(tmp_path: Path, **cfg):
    import shutil
    from types import SimpleNamespace
    d = tmp_path / "freqmeter"
    shutil.copytree(FIX, d)
    for rel, text in {"ARCHITECTURE.md": "counter block\n", "rtl/counter.sv": "// req: REQ-02\nmodule counter(input clk); endmodule\n",
                      "tests/test_counter_rtl.py": "# REQ-02\ndef test_counter(): pass\n", "tests/test_other_rtl.py": "# REQ-01\ndef test_o(): pass\n"}.items():
        (d / rel).parent.mkdir(parents=True, exist_ok=True)
        (d / rel).write_text(text)
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    llm = LLM(amend={"upsert": [{"id": "REQ-02", "text": "The design shall ignore a start pulse while a window is running."}], "delete": []})
    resolver = SimpleNamespace(text=lambda *a, **k: llm, oracle=lambda: None)
    c = SimpleNamespace(spec_return="on", spec_return_cap=3, spec_return_calls=12, interview="off", hidden_spec=None, requirements="standard", verif_sets={},
                        verif_profile=None, **cfg)
    return SimpleNamespace(cfg=c, design=d, run_dir=run_dir, resolver=resolver, oracle_llm=None, session=SimpleNamespace(stage="rtl-design-creation"), visit=1, attempt=0), llm


def test_advance_hook_rewinds_gives_back_the_visit_and_sets_a_diff_task(tmp_path):
    from agent.graph import run as RUN
    rt, _llm = stub_rt(tmp_path)
    gap_yaml(rt.design, ids=["REQ-02"])
    state = {"stage": 2, "visits": {"1": 1, "2": 3}, "fails": ["simulate not passing"], "history": []}
    rt.cfg.requirements = "loose"                                 # nobody to answer: the proposed reading is a recorded derived default
    upd = RUN.spec_return_step(rt, 2, state)
    assert upd["stage"] == 2 and upd["visits"]["2"] == 2 and upd["fails"] == [] and "rtl" in upd["owners"] and upd["spec_return"]["action"] == "rewind"
    assert "REQ-02" in upd["owners"]["rtl"][0] and (rt.design / "build" / "requirements" / "locked_files.json").is_file()
    assert RUN.SR.summary(rt.design)["returns"] == 1


def test_advance_hook_pauses_with_exit_status_3_text_and_resumes(tmp_path):
    from agent.graph import requirements as RQ
    from agent.graph import run as RUN
    rt, _llm = stub_rt(tmp_path)
    gap_yaml(rt.design, ids=["REQ-02"])
    state = {"stage": 2, "visits": {"2": 1}, "fails": [], "history": []}
    upd = RUN.spec_return_step(rt, 2, state)
    assert "stage" not in upd and RQ.is_requirements_stop(upd["stop"])        # the existing exit-3 rule recognises it
    (rt.design / "requirements_answers.yaml").write_text("G1: ignore a start while busy\n")
    upd = RUN.spec_return_step(rt, 2, {**state, "stop": None})
    assert upd["stage"] == 2 and RUN.SR.read_state(rt.design)["pending"] is None


def test_advance_hook_off_does_nothing_and_a_rejected_claim_leaves_the_failure_to_the_normal_route(tmp_path):
    from agent.graph import run as RUN
    rt, llm = stub_rt(tmp_path)
    llm.verdict = [{"verdict": "covered", "by": "REQ-01", "why": "REQ-01 says so"}]
    gap_yaml(rt.design)
    state = {"stage": 2, "visits": {"2": 1}, "fails": ["simulate not passing"], "history": []}
    upd = RUN.spec_return_step(rt, 2, state)
    assert upd["spec_return"]["action"] == "rejected" and "REQ-01" in upd["note"] and "stage" not in upd and "visits" not in upd
    assert RUN.spec_return_step(rt, 2, state) is None                         # nothing left to read: the normal routing runs
