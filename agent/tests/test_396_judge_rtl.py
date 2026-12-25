"""Brief 396 through the graph, with a scripted stand-in for every model and real Icarus simulations (the scaffolding is brief 390's):
a judge test never loses a run, and a limit the bench invented does not reach the Designer first.

The simulations need Icarus and cocotb, so the file is named ``*_rtl.py``."""

from __future__ import annotations

from agent.graph import judge, switches
from agent.graph import run as gr
from agent.tests.test_390_judge_rtl import EX, FAULT, INVENTED, Reader, area, held_test, run, stage2, why  # noqa: F401 (fixtures)
from flow import failure_kind

FINDING = [("CUST-05", "rtl/fmt.sv", 21)]


def wrong_test(cid: str) -> str:
    """A test that fails on a right design: it asks for the word to change while it waits."""
    return held_test(cid).replace("assert taken == waiting", "assert taken != waiting")


def switch_off(monkeypatch, name: str) -> None:
    monkeypatch.setattr(switches, "on", lambda cfg, n: n != name)


def rtl_turns(seen) -> int:
    return sum(x["role"] == "rtl" for x in seen)


def test_a_wrong_judge_test_on_a_right_design_leaves_an_open_finding_and_the_run_goes_on(run):
    rt, st, seen = run(Reader(design=[FINDING]), test_turn=lambda cid, t, n, a: {t: wrong_test(cid)})
    assert stage2(st) == [False, True] and st["stop"] == "done", why(st)        # one repair was tried, then the run went on
    assert rtl_turns(seen) == 3                                                   # plan, write, the one repair
    state = judge.load_state(rt)
    f = state["findings"][0]
    assert f["status"] == judge.OPEN_FAILS and "test_judge" in f["moved_to"] and f["statement"] and f["failure"]
    assert not list((rt.design / "tests").glob("test_judge_*")) and (judge.folder(rt) / f["moved_to"]).read_text() == wrong_test("CUST-05")
    summary = gr.summary(rt, st)
    assert summary["outcome_note"] == "own gates passed, 1 finding open" and summary["judge"]["findings_open"] == 1
    for page in (rt.design / "build" / "review" / "review_index.html",):
        assert "own gates passed, 1 finding open" in page.read_text()
    assert f["failure"][:20] in (judge.folder(rt) / "findings.html").read_text().replace("&#x27;", "'")


def test_without_set_aside_the_same_wrong_test_loses_the_run(run, monkeypatch):
    switch_off(monkeypatch, "set_aside")
    rt, st, _ = run(Reader(design=[FINDING]), test_turn=lambda cid, t, n, a: {t: wrong_test(cid)})
    assert not any(stage2(st)) and st["stop"] != "done", why(st)
    assert judge.load_state(rt)["findings"][0]["status"] == judge.FAILS


def test_a_right_judge_test_on_a_wrong_design_is_repaired_by_the_designer_and_nothing_is_set_aside(run):
    rt, st, seen = run(Reader(design=[FINDING, []]), fault=FAULT, test_turn=lambda cid, t, n, a: {t: held_test(cid)})
    assert stage2(st) == [False, True] and st["stop"] == "done", why(st)
    assert judge.load_state(rt)["findings"][0]["status"] == judge.REPAIRED
    assert not (judge.folder(rt) / "open").exists() and "outcome_note" not in gr.summary(rt, st)


def bench_line(extra: str) -> int:
    """The line of ``extra`` in the bench the stand-in Verifier writes."""
    body = (EX / "tests" / "test_hpipe_rtl.py").read_text().replace('    assert want, "no result was due"', extra + '\n    assert want, "no result was due"')
    return body.split("\n").index(extra) + 1


TIGHT = '    assert sent < 3, "a limit the request does not state"'


def invented() -> dict:
    return {**INVENTED, "line": bench_line(TIGHT)}


def test_a_failing_invented_check_goes_to_the_verifier_alone(run):
    rt, st, seen = run(Reader(bench=[[invented()], []]), bench_extra=TIGHT, fix_bench=True)
    assert stage2(st) == [False, True], why(st)
    assert rtl_turns(seen) == 2                                                   # the plan and the first write: no repair turn at all
    assert judge.load_state(rt)["bench"][0]["verifier_only"] == 1
    failed = next(h for h in st["history"] if h["n"] == 2)                       # brief 394: the visit's record says why, in type
    assert [r["kind"] for r in failed.get("reasons") or []] == ["agent_bench"], failed
    assert failure_kind.of_visit(failed["fails"], failed["reasons"])["kind"] == "agent_bench"


def test_without_bench_first_the_designer_is_given_the_invented_checks_failure(run, monkeypatch):
    switch_off(monkeypatch, "bench_first")
    rt, st, seen = run(Reader(bench=[[invented()], []]), bench_extra=TIGHT, fix_bench=True)
    assert rtl_turns(seen) == 3, why(st)


def test_a_failing_check_the_request_states_takes_the_ordinary_route(run):
    """The twin: the read marked nothing about the check that fails (its mark is on a line of another function), so the Designer gets it."""
    elsewhere = {**INVENTED, "line": 1}
    rt, st, seen = run(Reader(bench=[[elsewhere], []], design=[[]]), bench_extra=TIGHT, fix_bench=True)
    assert rtl_turns(seen) == 3, why(st)
    assert "verifier_only" not in judge.load_state(rt)["bench"][0]
