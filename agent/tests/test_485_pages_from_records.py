"""Brief 485: the customer's pages and the requirements report say what the records say. Page 1's figures and assumptions, how much of a line a fault broke, the report beside
page 2, and the origin of a requirement; and planted cases that must not turn into "shown"."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest
import yaml

from agent.graph import answers_kept, customer_pages as cp, fault_step
from agent.tests.pages_461 import PAGE, STUBS, Model, runtime
from flow import requirement_words as rw
from flow import requirements_report as rr

ROOT = Path(__file__).resolve().parents[2]


# ---- page 1 ----------------------------------------------------------------------------------------------------------------------------

@pytest.fixture()
def run(tmp_path, monkeypatch):
    """A run at the end of stage 0: two of the board pins named in the specification, and ``record`` as the interview's questions."""
    from agent.graph import run as gr
    monkeypatch.setattr(cp, "_p", lambda n: STUBS[n])
    events: list = []
    monkeypatch.setattr(gr, "log_routing_event", lambda rt, ev, **k: events.append((ev, k)))

    def make(lines: list[dict], record: list[dict] = (), **spec):
        rt = runtime(tmp_path, ROOT, Model(page={**copy.deepcopy(PAGE), "lines": copy.deepcopy(PAGE["lines"][:3]) + lines}))
        f = rt.design / "spec.yaml"
        s = yaml.safe_load(f.read_text())
        for p in s["ports"]:
            p.update({"out_valid": {"role": "JB[1]"}, "in_valid": {"role": "BTNC"}}.get(p["name"], {}))
        f.write_text(yaml.safe_dump({**s, **spec}))
        if record:
            answers_kept.keep(rt, list(record))
        rt.events, rt.last_role_message = events, {}
        monkeypatch.setitem(gr._RT, rt.run_id, rt)
        cp.node({"run_id": rt.run_id, "stage": 0, "fails": []})
        return rt, cp.page1(rt, cp.load_state(rt)), (cp.folder(rt) / "page1.md").read_text()
    return make


def default(question: str, answer: str, risk: str = "high") -> dict:
    return {"id": question[:12], "text": question, "question": question, "answer": answer, "status": "defaulted", "by": "default", "risk": risk}


def test_a_wrong_pin_is_printed_from_the_record_and_the_disagreement_is_logged(run):
    rt, page, md = run([{"kind": "assumed", "line": "Pins of the handshake", "value": "out_valid G17, in_valid N17", "quotes": []}])
    assert "G17" not in md and "out_valid D14" in md and "in_valid N17" in md
    assert any(d["written"] == "out_valid G17" and d["record"] == "out_valid D14" for d in page["disagreements"])
    assert [e for e, _ in rt.events].count("customer_page1_figures") == 1


def test_a_tolerance_comes_from_the_record_and_not_from_the_page_writer(run):
    q = default("How exact do the 20 ms and the 3 second times have to be?", "Never shorter than stated, and at most 1 ms plus 8 clock cycles longer.", "medium")
    _, page, md = run([{"kind": "assumed", "line": "How late the 20 ms and 3 second times may be", "value": "no more than 1 ms late", "quotes": []}], [q])
    assert "at most 1 ms plus 8 clock cycles longer" in md and "no more than 1 ms late" not in md and "Medium risk." in md
    assert any(d["written"] == "no more than 1 ms late" for d in page["disagreements"])


def test_every_high_risk_default_has_a_row_whatever_the_page_writer_left_out(run):
    asked = [default("How are the switches wired?", "They give 0 V and 3.3 V."), default("Is there a longest run time?", "No limit."), default("Is the reset asynchronous?", "Yes, at once."),
             default("Which file names?", "rtl/hpipe.sv", "low")]
    _, page, md = run([{"kind": "assumed", "line": "Colour of the case", "value": "grey", "quotes": []}], asked)
    top, left = md.split("**Not on this table")
    for q in asked[:3]:
        assert f"High risk. {q['question']} Value: {q['answer']}" in top
    assert "Which file names?" in left
    assert "Colour of the case. Value: grey (proposed by the writer of this page; not in the record of the questions)" in top
    assert [x["line"] for x in page["lines"] if x["kind"] == "settled"] == [x["line"] for x in PAGE["lines"][:3]]      # no line of the customer's moves


def test_a_default_that_only_the_specification_holds_has_its_row_too(run):
    _, _, md = run([], resolved_questions=[default("How are the switches wired?", "They give 0 V and 3.3 V.")],
                   record=[{**default("How are the switches wired?", "not specified"), "status": "answered"}])
    assert "High risk. How are the switches wired? Value: They give 0 V and 3.3 V." in md


def test_a_question_nobody_was_asked_is_a_decision(run):
    _, page, md = run([], open_questions=[{"question": "What colour is the lamp?"}, {"question": "How bright is it?", "default": "half"}])
    assert "What colour is the lamp? Choices: say it in your own words" in md.split("**Assumed")[0] and "How bright is it? Value: half" in md


def test_a_role_that_asks_the_customer_to_confirm_is_on_page_2(run):
    rt, _, _ = run([])
    from agent.graph.run import record_role_message
    record_role_message(rt, "rtl", "Done.\n" + "x" * 3000 + "\n\n**For the owner to confirm: the reset**\n- It also acts with the clock stopped.\n\nMore text " + "y" * 2000)
    cp.write2(rt, cp.load_state(rt))
    md = (cp.folder(rt) / "page2.md").read_text()
    assert "The designer: For the owner to confirm: the reset: It also acts with the clock stopped." in md
    record_role_message(rt, "rtl", "All is as you asked.")
    cp.write2(rt, cp.load_state(rt))
    assert "It also acts with the clock stopped" not in (cp.folder(rt) / "page2.md").read_text()


# ---- how much of a line was broken -----------------------------------------------------------------------------------------------------

OUT = ["pump", "alarm", "stops"]
QUIET = [["port", 0, "pump", "0"], ["port", 0, "alarm", "0"], ["port", 0, "stops", "0000"]]


def moved(*names: str, at: int = 5) -> list:
    return [*QUIET, *(["port", at, n, "0001" if n == "stops" else "1"] for n in names)]


@pytest.mark.parametrize("line, names, cover, words", [
    ("While reset is applied and just after it, the pump is off, alarm is low and stops is 0.", ["stops"], "part", "stops was broken, pump and alarm were not"),
    ("Both float switches high means broken wiring: the pump is kept off and no alarm is raised.", ["pump"], "part", "pump was broken, alarm was not"),
    ("Pressing clear lowers alarm after its 20 ms, even within 5 seconds of the stop; the pump still waits out the full 5 seconds.", ["pump"], "part", "pump was broken, alarm was not"),
    ("stops goes up by one at each no-flow stop, holds at 15, and is not changed by clear.", ["stops"], "part", "not broken: “holds at 15”"),
    ("The pump starts at once and runs until it is stopped.", ["pump"], "not known", "more than one thing"),
    ("The pump stops when the water reaches the high switch (high_sw high).", ["pump"], "whole", ""),
    ("The pump is off and the alarm is low.", ["pump", "alarm"], "whole", "")])
def test_the_part_that_was_broken_is_named(line, names, cover, words):
    from flow import line_claims
    got = line_claims.cover(line, [line_claims.recorded(QUIET, moved(*names))], OUT)
    assert got["cover"] == cover and words in got["say"]


def test_an_index_is_not_a_value():
    from flow import line_claims
    lamp = [["port", 0, "LED", "00"]]
    got = line_claims.cover("LED[15] is lit while the door is open; LED[14] is lit while the lift moves.", [line_claims.recorded(lamp, [*lamp, ["port", 3, "LED", "01"]])], ["LED"])
    assert got["cover"] == "not known" and "never reached" not in got["say"]


# ---- page 2 and the report, on the same records ----------------------------------------------------------------------------------------

BENCH = "import cocotb\n" + "".join(f"\n# req: {r}\n@cocotb.test()\nasync def {t}(dut):\n    assert await seen(dut)\n" for r, t in
                                    (("REQ-01, REQ-02, REQ-03", "test_all"), ("REQ-01", "test_pump"), ("REQ-02", "test_alarm")))
SAID = {"C1": "Stop the pump after 7 s and raise the alarm.", "C2": "The alarm goes off when clear is pressed."}
REQS = [{"id": "REQ-01", "text": "The design shall drive pump to 0 after 7 s.", "from": ["C1"]}, {"id": "REQ-02", "text": "The design shall drive alarm to 1 after 7 s.", "from": ["C1"]},
        {"id": "REQ-03", "text": "The design shall drive alarm to 0 when clear is pressed.", "from": ["C2"]}]
LINES = [{"id": "L01", "kind": "settled", "judge": "simulation", "line": "The pump stops after 7 s and the alarm rises.", "check": "c", "must_fail_if": "m", "quotes": ["Stop the pump after 7 s and raise the alarm."], "facts": []},
         {"id": "L02", "kind": "settled", "judge": "simulation", "line": "Pressing clear lowers the alarm.", "check": "c", "must_fail_if": "m", "quotes": ["The alarm goes off when clear is pressed."], "facts": []}]


@pytest.fixture()
def guard(tmp_path, monkeypatch):
    """A finished design with two lines, each broken once on purpose: at the pump, and at the alarm."""
    from agent.graph import run as gr
    monkeypatch.setattr(gr, "log_routing_event", lambda *a, **k: None)
    rt = runtime(tmp_path, ROOT, Model())
    d, f = rt.design, tmp_path / "customer_pages"
    for p in (d / "tests").glob("*.py"):
        p.unlink()
    (d / "tests" / "guard_bench.py").write_text(BENCH)
    (d / "spec.yaml").write_text(yaml.safe_dump({"ports": [{"name": n, "dir": "out", "width": 4 if n == "stops" else 1} for n in OUT], "requirements": REQS}))
    (d / "build/trace").mkdir(parents=True)
    (d / "build/trace/customer_ledger.json").write_text(json.dumps({"entries": [{"id": i, "text": t, "source": "request", "kind": "requirement"} for i, t in SAID.items()]}))
    f.mkdir()
    (f / "page1_v1.json").write_text(json.dumps({"version": 1, "title": "Guard", "lines": LINES, "left_out": []}))
    st = cp.load_state(rt)
    now = {"rtl_sha": fault_step.rtl_sha(d), "bench_sha": fault_step.bench_sha(d)}
    st.update(version=1, step={"status": "done", "why": "", "not_tried": {}, **now})
    cp.save_state(rt, st)
    (f / "faults/delivered").mkdir(parents=True)
    (f / "faults/delivered/bench.json").write_text(json.dumps({"status": "pass", "failed": [], **now}))
    for x, port in zip(LINES, ("pump", "alarm")):
        t = f / "faults" / x["id"] / "first"
        (t / "try1").mkdir(parents=True)
        (t / "try1/delivered.json").write_text(json.dumps(QUIET))
        (t / "try1/changed.json").write_text(json.dumps(moved(port)))
        (t / "try1/judge.json").write_text(json.dumps({"breaks_line": "yes"}))
        (t / "fault.json").write_text(json.dumps({"try": 1, "status": "counted", "fault": "x", "line_sha": fault_step.line_sha(x), "changed_rtl_sha": "of the copy", **now}))
        (t / "bench.json").write_text(json.dumps({"status": "fail", "failed": ["test_all"], "rtl_sha": "of the copy", "bench_sha": now["bench_sha"]}))
    return rt


def report(rt) -> dict[str, dict]:
    """Page 2 worked out from the stored records, then the report beside it."""
    cp.write2(rt, cp.load_state(rt))
    ev = {"REQ-01": ["test_all", "test_pump"], "REQ-02": ["test_all", "test_alarm"], "REQ-03": ["test_all"]}
    spec = yaml.safe_load((rt.design / "spec.yaml").read_text())
    trace = {"requirements": [{"id": r["id"], "text": r["text"], "status": "pass", "methods": [{"method": "simulation", "status": "pass", "evidence": [
        {"kind": "test", "name": f"guard_bench.{t}", "result": "pass", "link": "tests/guard_bench.py#L1"} for t in ev[r["id"]]]}]} for r in spec["requirements"]]}
    old, rr._evidence = rr._evidence, lambda d, t, m: m["evidence"]
    try:
        rep = rr.build_report(rt.design, trace, spec, "")
    finally:
        rr._evidence = old
    rw.mark(rt.design, rep["requirements"], spec)
    return {r["id"]: r for r in rep["requirements"]}


def result(rt, lid: str) -> str:
    return next(r["result"] for r in json.loads((cp.folder(rt) / "page2.json").read_text())["rows"] if r["id"] == lid)


def edit(p: Path, **kw) -> None:
    p.write_text(json.dumps({**json.loads(p.read_text()), **kw}))


def test_page_2_names_the_part_and_the_report_takes_it_through_the_link(guard):
    got = report(guard)
    assert result(guard, "L01") == "shown in part (pump was broken, alarm was not): test_all" and result(guard, "L02") == "shown: test_all"
    assert [got[i]["word"] for i in ("REQ-01", "REQ-02", "REQ-03")] == [rw.SHOWN, rw.UNSHOWN, rw.SHOWN]
    assert "it showed at pump, not at alarm, which this requirement speaks of" in got["REQ-02"]["word_why"]


def test_a_line_compared_in_the_files_is_said_so(guard):
    f = cp.folder(guard) / "page1_v1.json"
    p = json.loads(f.read_text())
    p["lines"][1].update(judge="files", facts=[{"what": "parameter_default", "name": "T", "value": "7"}])
    f.write_text(json.dumps(p))
    assert "line L02 was compared with the design's files only" in report(guard)["REQ-03"]["word_why"]


def two_claims(rt):
    s = yaml.safe_load((rt.design / "spec.yaml").read_text())
    s["requirements"][0]["text"] = "The design shall drive pump to 0 after 7 s and shall drive alarm to 1."
    (rt.design / "spec.yaml").write_text(yaml.safe_dump(s))


def other_link(rt):
    s = yaml.safe_load((rt.design / "spec.yaml").read_text())
    s["requirements"][0]["from"] = ["C2"]
    (rt.design / "spec.yaml").write_text(yaml.safe_dump(s))


def of_line(rt, lid: str, name: str) -> Path:
    return cp.folder(rt) / "faults" / lid / "first" / name


PLANTED = {
    "a link to another line's fault": (other_link, "REQ-01"),
    "a line with two claims and the other one broken": (lambda rt: None, "REQ-02"),
    "a requirement with two claims": (two_claims, "REQ-01"),
    "a copy that equals the original": (lambda rt: edit(of_line(rt, "L02", "bench.json"), rtl_sha=json.loads(of_line(rt, "L02", "fault.json").read_text())["rtl_sha"]), "REQ-03"),
    "recordings that do not differ": (lambda rt: of_line(rt, "L02", "try1/changed.json").write_text(json.dumps(QUIET)), "REQ-03"),
    "a failing run that is a build error": (lambda rt: edit(of_line(rt, "L02", "bench.json"), status="error", failed=[]), "REQ-03"),
    "a failing run without a failing test": (lambda rt: edit(of_line(rt, "L02", "bench.json"), failed=[]), "REQ-03"),
    "a failing test that does not name the requirement": (lambda rt: edit(of_line(rt, "L02", "bench.json"), failed=["test_pump"]), "REQ-03"),
}


@pytest.mark.parametrize("what", PLANTED)
def test_a_planted_case_never_turns_into_shown(guard, what):
    plant, rid = PLANTED[what]
    plant(guard)
    r = report(guard)[rid]
    assert r["word"] == rw.UNSHOWN and r["word_why"], r


def test_a_linked_requirement_is_never_a_default_nobody_answered(guard):
    s = yaml.safe_load((guard.design / "spec.yaml").read_text())
    s["resolved_questions"] = [{"question": "Shall the design drive pump to 0 after 7 s?", "answer": "drive pump to 0 after 7 s", "status": "defaulted", "by": "default", "risk": "high"}]
    (guard.design / "spec.yaml").write_text(yaml.safe_dump(s))
    o = report(guard)["REQ-01"]["origin"]
    assert o["kind"] == "spec" and "Stop the pump after 7 s" in o["detail"] and "nobody" not in o["detail"] and not o["unconfirmed"]
    (guard.design / "build/trace/customer_ledger.json").write_text(json.dumps({"entries": [{"id": "C1", "text": "How long the pump runs is not specified.", "source": "answer q1", "kind": "requirement"}]}))
    o = report(guard)["REQ-01"]["origin"]
    assert o["kind"] == "default" and o["unconfirmed"]                                          # an answer that settles nothing is no origin
