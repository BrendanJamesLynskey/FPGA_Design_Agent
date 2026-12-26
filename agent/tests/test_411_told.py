"""Brief 411: what fails is what the role is told. Every test reads the message a role was given through ``node_work``, not the check's return."""
import json
import shutil
import uuid
from pathlib import Path

import pytest

from agent.core import cut
from agent.core.runner import RunResult
from agent.graph import judge, repair, stages, told
from agent.graph import run as gr
from agent.graph.llm import BudgetExceeded

ROOT = Path(__file__).resolve().parents[2]
GOOD = {"spec": {"x": 1}, "signed_off": True, "arch_approval": {"ok": True}, "lint": {"ok": True}, "simulate": {"ok": True}, "contract": {"ok": True},
        "verif": {"reached": "V3"}, "standards": {"rules": []}, "standards_fails": [], "gates_base": {"stages": {"rtl": {"ran": True, "gates": {"rtl_ok": True}}}}}


class Clean:
    def run(self, kind, argv, cwd, env=None, timeout=600):
        return RunResult(0, "", "", 0.0)


@pytest.fixture
def rt(monkeypatch):
    runs = ROOT / "runs" / f"_pytest_{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(gr, "RUNS", runs)
    made = gr.new_runtime(gr.Config(spec_md=ROOT / "designs" / "t1_dimmer_counter" / "spec.md", name="told", interview="off", judge="on"),
                          lambda *a, **k: None, runner=Clean())
    (made.design / "rtl").mkdir(parents=True, exist_ok=True)
    (made.design / "rtl" / "told.sv").write_text("module told; endmodule\n")
    (made.design / "model.py").write_text("class Model: pass\n")
    (made.design / "tests").mkdir(exist_ok=True)
    (made.design / "tests" / "test_told_rtl.py").write_text("def test_a():\n    assert a <= 3\n\n\ndef test_b():\n    assert b <= 3\n    assert c <= 3\n")
    shutil.copy(ROOT / "designs" / "t1_dimmer_counter" / "spec.yaml", made.design / "spec.yaml")
    monkeypatch.setattr(gr, "_rt", lambda state: made)
    monkeypatch.setattr(gr.arch_mod, "approval_status", lambda design: (True, ""))
    monkeypatch.setattr(gr, "tell_clarifier_pin_widths", lambda *a, **k: None)
    monkeypatch.setattr(gr.skill_compiler, "prepare", lambda *a, **k: None)          # seconds a call, and no part of the message
    monkeypatch.setattr(gr, "selfcheck_tests_role", lambda *a, **k: [])
    yield made
    shutil.rmtree(runs, ignore_errors=True)


def visit(rt, monkeypatch, n: int, **state) -> dict[str, str]:
    """One ``node_work`` visit; the message of each role that ran."""
    seen: dict[str, str] = {}
    monkeypatch.setattr(gr, "run_subagent", lambda rt_, role, prompt, *a, **k: seen.__setitem__(role, prompt) or {})
    out = gr.node_work({"stage": n, "visits": {}, "fail_stage": n, **state})
    assert "stop" not in out, out
    return seen


def failed(ev: dict, n: int = 2) -> dict:
    """The state after a gate that failed on ``ev``, as ``_node_gate`` makes it."""
    ev = {**GOOD, **ev}
    ok, fails = stages.exit_check(stages.MACHINE[n], ev)
    assert not ok
    state = {"fails": fails, "evidence": ev, "detail": ""}
    if n == 2:
        ev["other_fails"] = told.stage2_rest(fails)
        state["owners"], state["sig"] = repair.stage2_owners(ev)
    return state


def events(rt, name: str) -> list[dict]:
    return [e for e in gr.routing_events(rt) if e["event"] == name]


def bench(rt, count: int, size: int) -> None:
    st = judge.load_state(rt)
    st["bench"] = [{"round": 1, "kind": "beyond_request", "file": "tests/test_told_rtl.py", "line": i, "statement_key": f"CUST-{i:02d}", "statement_id": f"CUST-{i:02d}",
                    "what": f"limit {i} " + "w" * size, "reason": f"nothing asks for CUST-{i:02d}.", "delivered": False} for i in range(1, count + 1)]
    judge.save_state(rt, st)


def bench_state(rt) -> list[bool]:
    return [b["delivered"] for b in judge.load_state(rt)["bench"]]


# ---- the four planted cases --------------------------------------------------------------------------------------------------------------

def test_six_findings_of_2577_characters_all_arrive_and_only_then_count_as_sent(rt, monkeypatch) -> None:
    bench(rt, 6, 370)
    owners = judge.deliver_bench(rt, {"rtl": ["[lint] x"]})
    assert len("\n".join(owners["tests"])) > 2500 and bench_state(rt) == [False] * 6          # not sent yet: it is in no message
    seen = visit(rt, monkeypatch, 2, fails=["lint not passing"], owners=owners)
    for i in range(1, 7):
        assert f"nothing asks for CUST-{i:02d}." in seen["tests"] and f"CUST-{i:02d}" not in seen["rtl"]
    assert bench_state(rt) == [True] * 6 and not events(rt, "told_cut")
    assert judge.deliver_bench(rt, {"rtl": ["x"]}) == {"rtl": ["x"]}


def test_of_forty_findings_the_rest_are_named_and_come_first_at_the_next_visit(rt, monkeypatch) -> None:
    bench(rt, 40, 900)
    first = visit(rt, monkeypatch, 2, fails=["lint not passing"], owners=judge.deliver_bench(rt, {"rtl": ["[lint] x"]}))["tests"]
    sent = bench_state(rt)
    n = sum(sent)
    assert 10 < n < 40 and sent == [True] * n + [False] * (40 - n)
    whole = [i for i in range(1, 41) if f"nothing asks for CUST-{i:02d}." in first]
    assert whole == list(range(1, n + 1)) and f"[{40 - n} more not shown: " in first and "line 40" in first
    assert events(rt, "told_cut")[0]["findings_left"] == 40 - n
    second = visit(rt, monkeypatch, 2, fails=["lint not passing"], owners=judge.deliver_bench(rt, {"tests": ["[verification] V2 bins: short"], "rtl": ["[lint] x"]}))["tests"]
    assert all(bench_state(rt)) and "more not shown" not in second
    assert second.index("nothing asks for CUST-40.") > 0 and "nothing asks for CUST-01." not in second


def test_a_list_that_does_not_fit_starts_with_the_rest_at_the_next_visit(rt, monkeypatch) -> None:
    std = [f"standards STD-A-{i:02d}: rtl/told.sv:{i}: " + "m" * 900 for i in range(1, 41)]
    state = {"fails": std, "owners": {"rtl": [f"[design standards] {x}" for x in std]}}
    first = visit(rt, monkeypatch, 2, **state)["rtl"]
    second = visit(rt, monkeypatch, 2, **state)["rtl"]
    assert std[0] in first and std[39] not in first and "STD-A-40" in first
    assert std[39] in second and std[0] not in second
    assert events(rt, "not_told")[0]["count"] == events(rt, "told_cut")[0]["findings_left"]


def test_a_line_that_nobody_sends_is_an_event_and_is_counted(rt, monkeypatch) -> None:
    line = "customer requirement REQ-7 has no test, proof or analysis for simulation"
    visit(rt, monkeypatch, 2, fails=["lint not passing", line], owners={"rtl": ["[lint] a"]})
    assert [e["lines"] for e in events(rt, "not_told")] == [[line]]
    assert told.summary(gr.routing_events(rt)) == {"not_told": 1, "messages_cut": 0, "told_errors": 0}
    assert gr.summary(rt, {"history": []})["told"]["not_told"] == 1


def test_a_log_that_is_nearly_all_failing_lines_is_not_said_to_be_cut() -> None:
    text = "".join(f"a.sv:{k}: error: x\n" for k in range(40)) + "ok line\n" * 370
    assert len(text) > cut.LOG_CHARS and cut.log(text) == text


def test_the_failing_line_at_the_start_of_a_long_log_survives_and_the_cut_is_said(rt, monkeypatch) -> None:
    log = "%Error: rtl/told.sv:7:3: syntax error, unexpected endmodule\n" + "note: a line of no interest\n" * 4000
    seen = visit(rt, monkeypatch, 2, **failed({"lint": {"ok": False, "text": log[-1500:], "log": cut.log(log)}}))
    assert "rtl/told.sv:7:3: syntax error" in seen["rtl"] and "characters cut" in seen["rtl"]
    assert len(seen["rtl"]) < 60_000 and events(rt, "told_cut")[0]["role"] == "rtl" and not events(rt, "not_told")


def test_the_simulation_gate_keeps_the_failing_line_and_the_text_the_routing_reads(rt, monkeypatch) -> None:
    out = "%Error: rtl/told.sv:7: Assertion failed in told.p\n" + "note\n" * 3000 + "end\n"
    monkeypatch.setattr(gr, "dispatch", lambda *a, **k: {"ok": False, "sim": "icarus", "output": out, "log_tail": out[-4000:]})
    got = gr.simulate_gate(rt.session)
    assert got["text"] == out[-3000:] and "told.sv:7: Assertion" in got["log"] and "characters cut" in got["log"]


# ---- every gate has a route --------------------------------------------------------------------------------------------------------------

F = {"code": "X", "where": "w", "blocking": True, "line": 1}
FAILING = {
    "spec_signed": {"spec": {"x": 1}, "signed_off": False},
    "arch_note": {"arch": False}, "arch_yaml": {"arch_check": {"errors": ["no top"]}}, "inventory": {"inventory": {}},
    "arch_approved": {"arch_approval": {"ok": False, "why": "none"}},
    "lint": {"lint": {"ok": False, "text": "%Error: a"}}, "model_contract": {"contract": {"ok": False, "error": "TypeError: x"}},
    "simulate": {"simulate": {"ok": False, "text": "AssertionError: 1 != 2"}},
    "standards_rtl": {"standards": {"rules": [{"id": "STD-A-01", "stage": "rtl", "status": "fail", "findings": [{"file": "a.sv", "line": 3, "message": "m"}]}]},
                      "standards_fails": ["standards STD-A-01: a.sv:3: m"]},
    "constants": {"constants": {"findings": [{**F, "message": "wrong period"}]}},
    "verif_v3": {"verif": {"reached": "V1", "first_failed": "V2", "stages": {"V2": {"checks": {"bins": {"pass": False, "value": 3, "threshold": 9}}}}}},
    "stage_rtl": {"gates_base": {"stages": {}}, "rtl_record": {"why": "the RTL elaboration failed"}},
    "customer_reqs": {"customer_reqs": {"ok": False, "problems": ["customer requirement REQ-7 has no test, proof or analysis for simulation",
                                                                  "customer requirement CUST-02 (REQ-2): simulation did not pass (fail)"]}},
    "report_gates": {"report_gates": {"findings": [{**F, "code": "RPT-CS-02", "message": "control sets"}]}},
    "standards_post_synth": {"standards": {"rules": [{"id": "STD-B-01", "stage": "post_synth", "status": "not_run", "why_not_run": "no netlist"}]}},
    "bringup_ready": {"bringup_ready": {"problems": ["BRINGUP.md missing"]}}, "bringup": {"bringup": {"failed_step": "uart", "why": "no reply"}},
    "signoff": {"signoff": {}},
}
NO_BUILD = {"gates_base": {"stages": {}}, "gates_ila": {}}          # every gate that reads a build
GATES = [(s.n, g) for s in stages.MACHINE for g in s.gates]


def test_every_gate_name_has_a_route() -> None:
    names = {g for _, g in GATES}
    assert names <= set(told.ROUTES), f"a gate with no route to a role: {names - set(told.ROUTES)}"
    assert set(told.ROUTES) - names == {"portable"}


@pytest.mark.parametrize("n, gate", GATES)
def test_a_failing_line_of_every_gate_is_in_a_role_s_message(rt, monkeypatch, n, gate) -> None:
    ev = {**GOOD, **(FAILING.get(gate) or NO_BUILD)}
    if n > 2:
        ev = {**ev, "constants": FAILING["constants"]["constants"]} if gate == "constants" else ev
    ok, fails = stages.exit_check(stages.dataclasses.replace(stages.MACHINE[n], gates=(gate,)), ev)
    assert not ok and fails, "the planted evidence does not fail this gate"
    state = {"fails": fails, "evidence": ev, "detail": ""}
    to = n
    if gate == "arch_approved":
        to = 1                                               # classify: "arch"
    elif n == 2:
        ev["other_fails"] = told.stage2_rest(fails)
        state["owners"], _ = repair.stage2_owners(ev)
    monkeypatch.setattr(gr.arch_mod, "APPROVAL", "no_such_file")
    seen = visit(rt, monkeypatch, to, **{**state, "fail_stage": n})
    said = "\n".join(seen.values())
    assert all(told.holds(said, f) for f in fails), (fails, list(seen))
    assert not events(rt, "not_told")
    role = told.ROUTES[gate][0]
    assert role not in ("rtl", "tests", "model", "clarify") or role in seen


def test_the_portable_lines_reach_the_designer(rt, monkeypatch) -> None:
    ev = {"portable": {"findings": [{**F, "code": "PORT-PRIM", "message": "vendor primitive BUFG"}]}}
    assert "vendor primitive BUFG" in visit(rt, monkeypatch, 2, **failed(ev))["rtl"]


def test_a_customer_line_that_follows_from_a_failing_simulation_does_not_wake_the_verifier(rt, monkeypatch) -> None:
    line = "customer requirement CUST-02 (REQ-2): simulation did not pass (fail)"
    state = failed({"customer_reqs": {"ok": False, "problems": [line]}, "simulate": FAILING["simulate"]["simulate"]})
    assert list(visit(rt, monkeypatch, 2, **state)) == ["rtl"] and not events(rt, "not_told")


def test_the_clarifier_is_told_a_line_that_neither_the_owed_note_nor_the_gate_output_holds(rt, monkeypatch) -> None:
    line = "spec requirement REQ-1 names CUST-99 in 'from', which is not in the customer ledger"
    seen = visit(rt, monkeypatch, 0, fails=[line, "customer requirement CUST-99 has no spec requirement and is not declined: \"x\""], detail="[spec.yaml] other")
    assert line in seen["clarify"] and "CUST-99 has no spec requirement" in seen["clarify"]


def test_a_later_stage_gives_its_one_writer_every_line_and_says_what_is_cut_from_the_output(rt, monkeypatch) -> None:
    fails = [f"post_synth:gate_{i} (" + "d" * 400 + ")" for i in range(12)]
    seen = visit(rt, monkeypatch, 4, fails=fails, detail="[build] ERROR: [Synth 8-1] first cause\n" + "info\n" * 4000)
    assert all(f in seen["rtl"] for f in fails) and "[Synth 8-1] first cause" in seen["rtl"] and "characters cut" in seen["rtl"]


# ---- the record --------------------------------------------------------------------------------------------------------------------------

def test_the_record_holds_the_run_s_part_of_each_message_and_no_private_prompt(rt, monkeypatch) -> None:
    bench(rt, 2, 10)
    seen = visit(rt, monkeypatch, 2, fails=["lint not passing"], owners=judge.deliver_bench(rt, {"tests": ["[verification] V1 plan: short"], "rtl": ["[lint] told.sv:3"]}))
    rows = [json.loads(x) for x in (rt.run_dir / told.RECORD).read_text().splitlines()]
    assert [r["role"] for r in rows] == ["tests", "rtl"] and rows[0]["stage"] == "rtl-design-creation"
    kept = rows[0]["parts"][0]["text"]
    assert "[verification] V1 plan: short" in kept and "nothing asks for CUST-02." in kept
    private = gr._p("graph/run/repair_note_1").format("tests").strip()[:60], gr._p("graph/judge/bench_note").split("{")[0].strip()[-80:]
    assert all(p in seen["tests"] and p not in kept for p in private)


def test_a_role_that_was_given_nothing_has_been_told_nothing(rt, monkeypatch) -> None:
    bench(rt, 2, 10)

    def refuse(*a, **k):
        raise BudgetExceeded("stage turns")
    monkeypatch.setattr(gr, "run_subagent", refuse)
    gr.node_work({"stage": 2, "visits": {}, "fail_stage": 2, "fails": ["lint not passing"], "owners": judge.deliver_bench(rt, {"rtl": ["[lint] x"]})})
    assert bench_state(rt) == [False, False] and not (rt.run_dir / told.RECORD).exists()


# ---- a finding raised again ----------------------------------------------------------------------------------------------------------------

def _found(line: int, what: str = "a limit") -> dict:
    return {"kind": "beyond_request", "where": f"tests/test_told_rtl.py:{line}", "file": "tests/test_told_rtl.py", "line": line, "what": what, "statement_id": "CUST-04",
            "reason": "not asked"}


def test_another_check_on_the_same_statement_is_a_new_finding_and_a_repeat_is_sent_once_more(rt, monkeypatch) -> None:
    def read(line: int) -> str:
        st = judge.load_state(rt)
        st["bench_reads"] = st.get("bench_reads", 0) + 1
        judge._bench_findings(st, [_found(line)], rt.design)
        judge.save_state(rt, st)
        return visit(rt, monkeypatch, 2, fails=["lint not passing"], owners=judge.deliver_bench(rt, {"rtl": ["[lint] x"]})).get("tests", "")
    assert "line 2: a limit" in read(2)
    assert "line 6: a limit" in read(6) and len(bench_state(rt)) == 2           # another test
    assert "line 7: a limit" in read(7) and len(bench_state(rt)) == 3           # another line of code
    again = read(2)
    assert "line 2: a limit" in again and "a repeat" in again and len(bench_state(rt)) == 3
    assert read(2) == "" and "sent to the Verifier twice: open" in judge._full_html(judge.load_state(rt))


def test_a_finding_whose_test_passes_is_listed_for_the_person(rt) -> None:
    st = judge.load_state(rt)
    base = {"statement": "s", "file": "rtl/told.sv", "line": 1, "reason": "", "round": 1}
    st["findings"] = [{**base, "id": "CUST-02", "status": judge.CLOSED}, {**base, "id": "CUST-03", "status": judge.REPAIRED},
                      {**base, "id": "CUST-05", "status": judge.CLOSED_BEFORE_411}]
    st["reads"] = [{"kind": "design", "round": 1, "status": "read", "why": ""}]
    judge.save_state(rt, st)
    assert judge.CLOSED == "its test passes; the case named was not shown to be covered"
    assert judge.summary(rt)["findings_not_shown_covered"] == {"count": 2, "ids": ["CUST-02", "CUST-05"]}
    page = judge.section_html(rt)
    assert "For you to check, 2" in page and "CUST-02" in page and "CUST-03" not in page


def test_the_ways_of_cutting() -> None:
    assert cut.listed(["a", "b"]) == "a\nb" and cut.cuts("nothing") == []
    text = cut.listed(["CUST-01 " + "x" * 50, "CUST-02 " + "y" * 50], 60)
    assert text.endswith("[1 more not shown: CUST-02]") and cut.cuts(text) == ["[1 more not shown: CUST-02]"]
    many = cut.log("ERROR: first\n" + "ERROR: again and again\n" * 5000)
    assert many.startswith("ERROR: first") and "failing lines among them" in many and len(many) < 2 * cut.LOG_CHARS + 300
    assert len(cut.clip("z" * 100_000)) < 2 * cut.ITEM_CHARS and "characters cut" in cut.clip("z" * 100_000)
