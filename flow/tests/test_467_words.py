"""Brief 467: what the requirements report calls a passed test. A lamp that blinks; each connection that "shown" rests on is cut in turn."""

from __future__ import annotations

import json

import pytest

pytest.importorskip("yaml")
import yaml

from agent.graph import fault_step
from flow import requirement_words as rw
from flow import requirements_report as rr

BENCH = '''import cocotb

# req: REQ-01, REQ-03
@cocotb.test()
async def test_blink(dut):
    assert await blinks(dut, 12)

# req: REQ-02
# note: REQ-02 (fault lamp) cannot be forced from the ports.
@cocotb.test()
async def test_fault_lamp(dut):
    assert dut.fault.value == 0
'''
REQS = [{"id": "REQ-01", "text": "The lamp blinks every 100 ms.", "from": "C1"}, {"id": "REQ-02", "text": "The fault lamp lights after a fault.", "from": "C2"},
        {"id": "REQ-03", "text": "The lamp is off after reset.", "from": "C3"}]
LINES = [{"id": "L01", "kind": "settled", "line": "The lamp blinks every 100 ms.", "check": "", "quotes": ["blink it every 100 ms"]}]
YES = {"mark": "yes", "text": "yes: test_blink failed", "tests": ["test_blink"]}


@pytest.fixture()
def lamp(tmp_path):
    d = tmp_path / "lamp"
    for n in ("tests", "rtl", "build/trace", "build/requirements"):
        (d / n).mkdir(parents=True)
    (d / "tests" / "lamp_bench.py").write_text(BENCH)
    (d / "rtl" / "lamp.sv").write_text("module lamp; endmodule\n")
    (d / "spec.yaml").write_text(yaml.safe_dump({"requirements": REQS}))
    (d / "build/trace/customer_ledger.json").write_text(json.dumps({"entries": [{"id": "C1", "text": "Blink it every 100 ms."}, {"id": "C2", "text": "Light the other on a fault."},
                                                                               {"id": "C3", "text": "Start dark."}]}))
    return d


def page2(d, row=None, lines=LINES, **step):
    f = d.parent / "customer_pages"
    f.mkdir(exist_ok=True)
    (f / "page1_v1.json").write_text(json.dumps({"lines": lines}))
    (f / "page2.json").write_text(json.dumps({"page1_version": 1, "step": {"rtl_sha": fault_step.rtl_sha(d), "bench_sha": fault_step.bench_sha(d), **step},
                                              "rows": [{"id": "L01", "judge": "simulation", "first": row or YES, "small": None}]}))


def word(d, rid="REQ-01", tests=("lamp_bench.test_blink",)):
    return rw.of_simulation(rid, list(tests), rw.records(d, {"requirements": REQS}))


def test_with_the_step_off_nothing_reads_shown(lamp):
    assert word(lamp) == (rw.UNSHOWN, rw.STEP_OFF)


def test_shown_needs_the_yes_of_that_requirement_on_this_design_and_bench(lamp):
    page2(lamp)
    assert word(lamp)[0] == rw.SHOWN
    assert word(lamp, "REQ-03")[0] == rw.UNSHOWN                                        # it shares the test, not the line
    page2(lamp, {"mark": "not shown", "text": "not shown: the fault was not noticed", "tests": []})
    assert word(lamp) == (rw.UNSHOWN, "line L01: not shown: the fault was not noticed")
    page2(lamp, {**YES, "tests": ["test_other"]})
    assert word(lamp)[0] == rw.UNSHOWN
    page2(lamp, bench_sha="of another bench")
    assert word(lamp)[0] == rw.UNSHOWN and "changed since" in word(lamp)[1]


def test_a_line_over_several_requirements_shows_only_the_one_whose_words_stand_in_it(lamp):
    led = lamp / "build/trace/customer_ledger.json"
    led.write_text(json.dumps({"entries": [{"id": i, "text": "Blink it every 100 ms, dark at the start."} for i in ("C1", "C3")]}))
    page2(lamp, lines=[{**LINES[0], "quotes": ["Blink it every 100 ms, dark at the start"]}])
    assert word(lamp)[0] == rw.SHOWN and word(lamp, "REQ-03")[0] == rw.UNSHOWN
    page2(lamp, lines=[{**LINES[0], "line": "The lamp blinks every 100 ms and is off after reset.", "quotes": ["Blink it every 100 ms, dark at the start"]}])
    assert word(lamp)[0] == word(lamp, "REQ-03")[0] == rw.UNSHOWN                       # one fault, two requirements: it does not say which
    page2(lamp, lines=[{**LINES[0], "line": "The lamp blinks every 200 ms.", "quotes": ["Blink it every 100 ms, dark at the start"]}])
    assert word(lamp)[0] == rw.UNSHOWN and "covers other requirements too" in word(lamp)[1]


def test_what_the_bench_says_it_cannot_test_is_not_checked_and_a_plain_remark_accuses_nobody(lamp):
    assert word(lamp, "REQ-02", ["lamp_bench.test_fault_lamp"])[0] == rw.UNCHECKED
    assert word(lamp, "REQ-02", ["lamp_bench.test_fault_lamp", "lamp_bench.test_blink"])[0] == rw.UNSHOWN      # another test carries it
    (lamp / "tests" / "lamp_bench.py").write_text(BENCH.replace("cannot be forced from the ports", "is seen on the pin; the bus cannot stall here"))
    assert word(lamp, "REQ-02", ["lamp_bench.test_fault_lamp"])[0] == rw.UNSHOWN


def test_partly_checked_outranks_shown_and_an_unread_change_never_reads_as_strong(lamp):
    page2(lamp)
    f = lamp.parent / "bench_changes"
    f.mkdir()
    (f / "state.json").write_text(json.dumps({"requirements": {"REQ-01": {"verdict": "narrower", "why": "12 blinks, now 2"}, "REQ-03": {"verdict": rw.NOT_COMPARED, "why": "no prompt"}}}))
    assert word(lamp) == (rw.PARTLY, "12 blinks, now 2")
    assert word(lamp, "REQ-03")[0] == rw.UNSHOWN and "not checked for narrowing (no prompt)" in word(lamp, "REQ-03")[1]


def test_the_report_the_handover_and_a_later_yes_say_the_same_words(lamp, monkeypatch):
    monkeypatch.setattr(rr.tr, "to_markdown", lambda t: "")
    ev = lambda t: [{"kind": "test", "name": f"lamp_bench.{t}", "result": "pass", "link": "tests/lamp_bench.py#L5"}]          # noqa: E731
    monkeypatch.setattr(rr, "_evidence", lambda d, t, m: m["evidence"])
    t = {"requirements": [{"id": r["id"], "text": r["text"], "methods": [{"method": "simulation", "status": "pass", "evidence": ev(n)}], "status": "pass"}
                          for r, n in zip(REQS, ("test_blink", "test_fault_lamp", "test_blink"))]}
    rep = rr.write(lamp, t)
    page = (lamp / rr.REPORT).read_text()
    assert [r["result"] for r in rep["requirements"]] == ["pass"] * 3 and rep["passed"] == 3                     # what the gates read has not moved
    assert rep["headline"].startswith("0 of 3 requirements shown") and "| pass" not in page and "simulation: pass" not in page
    assert [a for a, _ in rw.gaps(rep)] == ["requirements_not_checked", "requirements_not_shown_to_fail"]
    page2(lamp)
    rr.reword(lamp)
    rep = json.loads(lamp.joinpath(*rr.JSON_REL).read_text())
    assert rep["headline"].startswith("1 of 3 requirements shown") and rep["requirements"][0]["word"] == rw.SHOWN and rep["headline"] in (lamp / rr.REPORT).read_text()


def test_proofs_and_boards_keep_their_own_words(lamp):
    rows = [{"id": "REQ-09", "result": "pass", "reason": "", "methods": [{"method": "formal", "status": "pass", "evidence": []}]},
            {"id": "REQ-01", "result": "pass", "reason": "", "methods": [{"method": "simulation", "status": "pass", "evidence": []}, {"method": "formal", "status": "pass", "evidence": []}]}]
    counts = rw.mark(lamp, rows, {"requirements": REQS})
    assert rows[0]["word"] == "pass" and rows[1]["word"] == rw.UNSHOWN and rows[1]["word_why"].endswith("; formal: pass")
    assert "1 passed by a proof, an analysis or the board" in rw.headline(2, counts)


@pytest.mark.parametrize("remark", ["REQ-02: check that valid is not asserted during reset", "REQ-02: tx cannot be driven while busy; hold start and watch",
                                    "REQ-02: the queue cannot overflow, drive 20 writes and check", "REQ-02: the counter cannot be observed, so the period is measured at the output"])
def test_an_ordinary_remark_about_the_design_is_not_a_confession(lamp, remark):
    f = lamp / "tests" / "lamp_bench.py"
    f.write_text(BENCH.replace("note: REQ-02 (fault lamp) cannot be forced from the ports.", remark))
    assert rw.own_words(f) == {}


def test_a_fault_in_another_half_of_the_same_statement_shows_nothing(lamp):
    page2(lamp, lines=[{**LINES[0], "line": "The lamp is dark while the button is held."}])
    assert word(lamp)[0] == rw.UNSHOWN


def test_a_test_name_that_two_files_have_shows_nothing(lamp):
    (lamp / "tests" / "other_bench.py").write_text(BENCH)
    page2(lamp)
    assert word(lamp)[0] == rw.UNSHOWN


def test_a_plain_report_needs_nothing_of_the_agent_and_an_unread_record_is_said(lamp, monkeypatch):
    import sys
    monkeypatch.setitem(sys.modules, "agent.graph.fault_step", None)                    # as where one of its packages is not installed
    monkeypatch.delattr("agent.graph.fault_step", raising=False)
    assert rw.empty_names(lamp) == ([], "")
    (lamp.parent / rw.NAMES).write_text(json.dumps({"rtl_sha": "x", "names": [{"name": "a", "counts": False}]}))
    rows, why = rw.empty_names(lamp)
    assert rows == [] and "Error" in why
