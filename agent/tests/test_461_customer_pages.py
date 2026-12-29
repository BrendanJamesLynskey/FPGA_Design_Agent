"""Brief 461: page 1, the faults made on purpose and page 2, without a simulator or a model. Each connection that a "yes" rests on is cut in turn."""

from __future__ import annotations

import copy
import json
import shutil
from types import SimpleNamespace

import pytest

pytest.importorskip("yaml")

from agent.graph import customer_pages as cp
from agent.graph import fault_step as fs
from agent.tests.pages_461 import DOUBLED, LINES, MOVES, PAGE, STUBS, WITNESS, Model, as_json, runtime
from flow import planned_fault as pf
from flow import witness


@pytest.fixture()
def go(tmp_path, monkeypatch):
    monkeypatch.setattr(cp, "_p", lambda n: STUBS[n])
    monkeypatch.setattr(fs, "_p", lambda n: STUBS[n])
    from agent.graph import run as gr
    events: list = []
    monkeypatch.setattr(gr, "log_routing_event", lambda rt, ev, **k: events.append((ev, k)))

    def make(model: Model | None = None, runner=None, **cfg):
        rt = runtime(tmp_path, tmp_path, model or Model(), runner, **cfg)
        rt.events = events
        monkeypatch.setitem(gr._RT, rt.run_id, rt)
        return rt
    return make


def stage(rt, n, **state):
    return cp.node({"run_id": rt.run_id, "stage": n, "fails": [], **state})


# ---- page 1 ----------------------------------------------------------------------------------------------------------------------------

def test_page_1_is_printed_from_the_customers_words_and_says_who_signed_it(go):
    rt = go()
    assert stage(rt, 0) == {}
    md = (cp.folder(rt) / "page1.md").read_text()
    assert "| L02 | Each byte is doubled before it is added. | R | Send known bytes and compare the sums. | A byte is added as it is. |" in md
    assert "**Needs your decision**" in md and "**Assumed by the engineer: say no to any**" in md and "Not signed by a person." in md
    assert "**Not on this table (notes of the writer of this page, not checked)**" in md and "Reset of the sum" in md
    assert not (rt.design / "customer_pages").exists()                                  # no role can read it


def test_a_page_with_an_invented_quote_is_mended_and_a_line_that_stays_unfounded_is_listed_not_dropped(go):
    bad = copy.deepcopy(PAGE)
    bad["lines"][0]["quotes"] = ["Triple each byte"]
    m = Model({f"page1_v1_{n}": as_json(bad) for n in (1, 2, 3)})
    rt = go(m)
    stage(rt, 0)
    assert [t for _, _, t in m.seen] == ["page1_v1_1", "page1_v1_2", "page1_v1_3"]
    assert "Triple each byte" in m.seen[1][1].split("STUB-MEND")[1]
    page = cp.page1(rt, cp.load_state(rt))
    assert "Each byte is doubled before it is added." not in [x["line"] for x in page["lines"]]
    assert "Each byte is doubled before it is added (taken off by code" in (cp.folder(rt) / "page1.md").read_text()


def test_a_contradiction_quotes_both_passages(go):
    p = copy.deepcopy(PAGE)
    p["lines"].append({"kind": "decision", "conflict": True, "line": "How many bytes make a sum?", "choices": ["four", "eight"], "quotes": ["add each group of four", "sum eight bytes"]})
    rt = go(Model(page=p))
    (rt.run_dir / "answers_kept.json").write_text(json.dumps({"answers": [{"question": "Group size?", "answer": "Please sum eight bytes.", "status": "answered", "by": "human"}]}))
    stage(rt, 0)
    assert 'Your words contradict each other: R says "add each group of four"; but A1 says "sum eight bytes".' in (cp.folder(rt) / "page1.md").read_text()
    p["lines"][-1]["quotes"] = ["add each group of four"]
    assert any("both passages" in f for f in cp.faults(p, cp.words(rt)))


def test_no_page_1_is_said_on_page_2_and_stops_nothing(go):
    m = Model({f"page1_v1_{n}": RuntimeError("no login") for n in (1, 2, 3)})
    rt = go(m)
    assert stage(rt, 0) == {} and stage(rt, 2) == {}
    md = (cp.folder(rt) / "page2.md").read_text()
    assert "There is no page 1 on record" in md and "no login" in md and "yes" not in md
    assert cp.summary(rt)["page1_error"]


def test_a_person_signs_or_asks_for_changes(go, monkeypatch):
    import langgraph.types
    m = Model()
    rt = go(m, interview="on", checks_off=())
    asked: list = []

    def answer(reply):
        monkeypatch.setattr(langgraph.types, "interrupt", lambda q: asked.append(q) or reply)
    answer({"decision": "edit", "note": "The count of bytes must have 16 bits.", "by": "human"})
    out = stage(rt, 0, interview={"questions": []})
    assert out["fails"] == ["reviewer asked for changes"] and out["note_role"] == "clarify" and "16 bits" in out["note"]
    assert asked[0]["kind"] == "review" and asked[0]["customer_page"] == 1
    assert [w["ref"] for w in cp.words(rt)] == ["R", "A1"]                              # the change is one of the customer's words now
    from flow import customer_ledger
    assert any("16 bits" in e["text"] for e in customer_ledger.load_ledger(rt.design)["entries"])
    assert cp.load_state(rt)["signed"] is None
    # stage 0 again: a second version, the untouched lines with the ids they had, then the signature
    p = copy.deepcopy(PAGE)
    p["lines"][0]["was"] = "L02"
    p["lines"].insert(0, {**LINES[0], "line": "The count of bytes has 16 bits.", "quotes": ["The count of bytes must have 16 bits."]})
    m.page = p
    answer({"decision": "approve", "by": "human"})
    assert stage(rt, 0, interview=out["interview"]) == {}
    st = cp.load_state(rt)
    page = cp.page1(rt, st)
    ids = {x["line"]: x["id"] for x in page["lines"]}
    assert st["version"] == 2 and st["signed"]["version"] == 2 and ids["Each byte is doubled before it is added."] == "L02" and ids["The count of bytes has 16 bits."] == "L06"
    assert "Signed on version 2 by human (name as given, not verified)" in (cp.folder(rt) / "page1.md").read_text()
    n = len(m.seen)
    stage(rt, 0)                                                                       # the same words: nothing is asked or written again
    assert len(m.seen) == n and len(asked) == 2


# ---- faults ----------------------------------------------------------------------------------------------------------------------------

@pytest.fixture()
def design(tmp_path):
    return runtime(tmp_path, tmp_path, Model()).design


def test_edits_written_and_edits_applied_are_compared(design):
    edits, said, n = pf.read_edits(MOVES, design)
    assert n == 3 and list(edits) == ["fmt.sv"] and "word_q <= {seq, s_sum}" in edits["fmt.sv"] and said.startswith("the word shown")
    for bad, why in ((MOVES.replace(">>>>>>> NEW\n<<<<<<< OLD\n      m_word", "\n<<<<<<< OLD\n      m_word"), "could not be read: 3 written, 2 understood"),
                     (DOUBLED.replace("m_data <= {s_data, 1'b0}", "m_data <= {s_data, 1'b1}", 1), "occurs 0 times"),
                     (DOUBLED.replace("      if (s_valid) m_data <= {s_data, 1'b0};", "s_valid"), "times in the file, not once"),
                     (DOUBLED.replace("scale.sv", "other.sv"), "not one of the design's files"),
                     (DOUBLED.replace("{1'b0, s_data}", "{s_data, 1'b0}"), "changes nothing")):
        with pytest.raises(ValueError, match=why):
            pf.read_edits(bad, design)


def test_a_copy_that_does_not_hold_the_edits_is_a_harness_fault(design, tmp_path):
    rt = runtime(tmp_path, tmp_path, Model())
    s = fs.Step(rt, tmp_path / "f", [], {})
    edits, _, _ = pf.read_edits(DOUBLED, design)
    before = fs.rtl_sha(design)
    c = s.copy(edits)
    assert (c / "rtl" / "scale.sv").read_text() == edits["scale.sv"] and fs.rtl_sha(design) == before != fs.rtl_sha(c)
    with pytest.raises(fs.HarnessFault):
        s.copy({"scale.sv": (design / "rtl" / "scale.sv").read_text()})


def test_faults_made_by_code(tmp_path):
    (tmp_path / "rtl").mkdir()
    (tmp_path / "rtl" / "a.sv").write_text("module a;\n  // limit 40 here\n  assign late = wait_count > 8'd40;\n  assign hot = temp >= limit;\nendmodule\n")
    edits, said = pf.by_code({"line": "It gives up after a wait count of 40 clocks."}, tmp_path)
    assert "wait_count > 8'd41;" in edits["a.sv"] and "// limit 40 here" in edits["a.sv"] and "8'd40 became 8'd41" in said
    edits, said = pf.by_code({"line": "The lamp is on when the reading is at least LIMIT."}, tmp_path)
    assert "temp > limit" in edits["a.sv"] and ">= became >" in said
    assert pf.by_code({"line": "The lamp shows the state."}, tmp_path) is None


def test_which_lines_get_a_smallest_fault():
    assert fs.tries({**LINES[1], "id": "L03"}) == ["first", "small"] and fs.tries(LINES[0]) == ["first"] and fs.tries(LINES[2]) == [] == fs.tries(LINES[3])
    assert pf.wants_small({"line": "The master waits while the device stretches the clock."}) and pf.wants_small({"line": "The lamp is on for 5 ms."})
    assert not pf.wants_small({"line": "The register reads back what was written."})


def test_a_figure_in_the_files_is_compared_and_the_comparison_is_shown_to_fail(design):
    x = LINES[2]
    assert pf.file_facts(x, design, "hpipe")["status"] == "pass"
    b = pf.file_fault(x, design, "hpipe")
    assert b["made"] and b["caught"] and "became" in b["edit"]
    (design / "design.xdc").unlink()
    assert pf.file_facts(x, design, "hpipe")["status"] == "not run"


def test_the_witness_interface_reads_both_ways_of_naming_a_direction(design):
    i = witness.interface(design)
    assert (i["top"], i["clock"], i["reset"], i["reset_low"]) == ("hpipe", "clk", "rst", False) and ("out_data", "output", 16) in i["ports"]
    text = (design / "spec.yaml").read_text()
    (design / "spec.yaml").write_text(text.replace("top: hpipe", "nothing: 1"))
    with pytest.raises(witness.NoInterface):
        witness.interface(design)


def test_the_difference_of_two_recordings():
    a = [["port", 1, "q", "0"], ["port", 9, "q", "1"], ["note", 9, "read", "1"], ["end", 0, "finished", ""]]
    b = [["port", 1, "q", "0"], ["port", 10, "q", "1"], ["end", 0, "finished", ""]]
    assert witness.difference(a, a) == "" and "clock 9: 1" in witness.difference(a, b) and "clock 10: 1" in witness.difference(a, b)


# ---- the step's limits and failures, with a runner that only pretends ---------------------------------------------------------------------

class Pretend:
    """A runner without a simulator: the witness of a changed copy differs, the bench passes, or fails when ``catches`` says so."""

    def __init__(self, catches=lambda text: True, before=lambda copy: None, results: bool = True):
        self.catches, self.before, self.results, self.kinds = catches, before, results, []

    def run(self, kind, argv, cwd, env=None, timeout=600):
        from pathlib import Path
        name = "witness" if any(str(a).endswith("witness.py") for a in argv) else "bench"
        self.kinds.append(name)
        if name == "witness":
            d = Path(argv[-1]).parent
            wrong = "/fault/" in str(d)
            (d / witness.RECORD).write_text(json.dumps([["port", 1, "out_data", "1" if wrong else "0"], ["end", 0, "finished", ""]]))
            return SimpleNamespace(returncode=0, stdout="", stderr="")
        out = Path(env["FDA_SIM_RESULTS_DIR"])
        copy_ = out.parents[1]
        self.before(copy_)
        fails = "/fault/" in str(out) and self.catches("".join(p.read_text() for p in sorted((copy_ / "rtl").glob("*.sv"))))
        if self.results:
            (out / "seed1").mkdir(parents=True)
            (out / "seed1" / "results.xml").write_text('<testsuites><testsuite><testcase name="stream" classname="t">' + ("<failure/>" if fails else "") + "</testcase></testsuite></testsuites>")
        return SimpleNamespace(returncode=int(fails), stdout="", stderr="")


def moved_is_missed(text: str) -> bool:
    return "word_q" not in text


@pytest.fixture()
def finished(go):
    """A run whose two pages are written: line L02's fault noticed, L03's two faults not."""
    rt = go(Model(), Pretend(moved_is_missed))
    (rt.run_dir / "flow").mkdir()
    (rt.run_dir / "flow" / "tbkit.py").write_text("# helpers\n")
    stage(rt, 0)
    stage(rt, 2)
    return rt


def marks(rt) -> dict:
    p = json.loads((cp.folder(rt) / "page2.json").read_text())
    return {r["id"]: (r["first"]["mark"], (r["small"] or {}).get("mark")) for r in p["rows"]}


def test_page_2_says_yes_only_where_the_bench_noticed(finished):
    rt = finished
    assert marks(rt) == {"L02": ("yes", None), "L03": ("not shown", "not shown"), "L04": ("yes", None)}
    md = (cp.folder(rt) / "page2.md").read_text()
    assert "| shown: stream | yes: a byte is passed on as it is | - (no time, count, limit or wait in the line) |" in md and "NOT SHOWN, every test still passed: the word shown while it waits" in md and "tests passed, not shown to fail: a fault made on purpose went unnoticed" in md
    assert "Not run: formal proof of these lines, the hardware." in md and "Not signed by a person." in md
    assert "**L01** What does the result number do after the largest one? The design: It starts again at 0." in md and "Not read from the design: L05." in md   # a fragment that is not in the RTL
    assert fs.rtl_sha(rt.design) == json.loads((cp.folder(rt) / "faults/delivered/bench.json").read_text())["rtl_sha"]
    assert not rt.design.joinpath(*fs.WORK).exists()
    assert rt.meter.run["turns"] == 0


def test_the_fault_writer_never_sees_the_bench_and_the_judge_sees_no_design(finished):
    m = finished.pages_llm
    writer = [u for s, u, t in m.seen if t.startswith("fault_")]
    judge = [u for s, u, t in m.seen if t.startswith("judge_")]
    assert len(writer) == len(judge) == 3
    for u in writer:
        assert "endmodule" in u and "async def stream" not in u and "no result was due" not in u and "from model import" not in u
    for u in judge:
        assert "endmodule" not in u and "RECORDED ON THE CHANGED DESIGN" in u and "passed on as it is" not in u


CUTS = {
    "no witness on the changed design": lambda f: (f / "L02/first/try1/changed.json").unlink(),
    "an empty witness": lambda f: (f / "L02/first/try1/delivered.json").write_text("[]"),
    "no verdict of the judge": lambda f: (f / "L02/first/try1/judge.json").unlink(),
    "no bench result": lambda f: (f / "L02/first/bench.json").unlink(),
    "an empty bench result": lambda f: (f / "L02/first/bench.json").write_text("{}"),
    "a bench result without a failing test": lambda f: _edit(f / "L02/first/bench.json", failed=[]),
    "a bench result of other RTL": lambda f: _edit(f / "L02/first/bench.json", rtl_sha="0" * 64),
    "a bench result of another bench": lambda f: _edit(f / "L02/first/bench.json", bench_sha="0" * 64),
    "no bench result on the delivered design": lambda f: (f / "delivered/bench.json").unlink(),
    "a failing bench on the delivered design": lambda f: _edit(f / "delivered/bench.json", status="fail"),
    "no fault record": lambda f: (f / "L02/first/fault.json").unlink(),
}


def _edit(p, **kw):
    p.write_text(json.dumps({**json.loads(p.read_text()), **kw}))


@pytest.mark.parametrize("cut", CUTS)
def test_a_cut_connection_is_never_a_yes(finished, cut):
    rt = finished
    CUTS[cut](cp.folder(rt) / "faults")
    stage(rt, 3)
    r = next(r for r in json.loads((cp.folder(rt) / "page2.json").read_text())["rows"] if r["id"] == "L02")
    assert r["first"]["mark"] in ("not shown", "not tried") and ("harness fault" in r["first"]["text"] or "no verdict on the fault" in r["first"]["text"]), r


@pytest.mark.parametrize("what", ["line", "design", "bench"])
def test_a_later_change_voids_the_row_until_it_is_done_again(finished, what):
    rt = finished
    if what == "line":
        f = cp.folder(rt) / "page1_v1.json"
        f.write_text(f.read_text().replace("Send known bytes and compare the sums.", "Send known bytes and compare one sum."))
    else:
        p = rt.design / ("rtl/scale.sv" if what == "design" else "tests/test_hpipe_rtl.py")
        p.write_text(p.read_text() + ("\n// later\n" if what == "design" else "\n# later\n"))
    stage(rt, 4)
    r = {r["id"]: r for r in json.loads((cp.folder(rt) / "page2.json").read_text())["rows"]}
    assert r["L02"]["first"]["text"].startswith(f"void: th{'is' if what == 'line' else 'e'} {what} changed") and (r["L03"]["first"]["mark"] == "void") == (what != "line")
    if what != "line":
        assert r["L02"]["result"] == "not run on the design as it is now"
    stage(rt, 2)
    assert marks(rt)["L02"] == ("yes", None)
    assert (cp.folder(rt) / "faults/L02/first.old1/fault.json").is_file()


def test_a_missing_page_1_is_said(finished):
    (cp.folder(finished) / "page1_v1.json").unlink()
    stage(finished, 3)
    assert "There is no page 1 on record" in (cp.folder(finished) / "page2.md").read_text()


@pytest.mark.parametrize("limit,left", [("calls=2", ["L03"]), ("simulations=4", ["L03"]), ("minutes=0", ["L02", "L03"])])
def test_at_a_limit_the_lines_left_are_named(go, limit, left):
    rt = go(Model(), Pretend(), customer_pages_limits=(limit,))
    (rt.run_dir / "flow").mkdir()
    (rt.run_dir / "flow" / "tbkit.py").write_text("# helpers\n")
    stage(rt, 0)
    stage(rt, 2)
    m, md = marks(rt), (cp.folder(rt) / "page2.md").read_text()
    assert [k for k, v in m.items() if v[0] == "not tried"] == left and f"The fault step: stopped at a limit: the limit of {limit.split('=')[1]} " in md
    for k in left:
        assert next(x for x in md.splitlines() if x.startswith(f"| {k} |")).count("not tried: the limit of") >= 1


def test_nothing_is_tried_when_the_bench_gives_no_pass_on_the_delivered_design(go):
    rt = go(Model(), Pretend(results=False))
    (rt.run_dir / "flow").mkdir()
    (rt.run_dir / "flow" / "tbkit.py").write_text("# helpers\n")
    stage(rt, 0)
    stage(rt, 2)
    assert "does not pass on a copy of the delivered design (did not run)" in (cp.folder(rt) / "page2.md").read_text()
    assert marks(rt)["L02"][0] == marks(rt)["L03"][0] == "not tried" and [t for _, _, t in rt.pages_llm.seen if t.startswith("fault")] == []


def test_a_bench_run_on_the_wrong_copy_is_a_harness_fault(go, monkeypatch):
    rt = go(Model(), Pretend())
    (rt.run_dir / "flow").mkdir()
    (rt.run_dir / "flow" / "tbkit.py").write_text("# helpers\n")
    stage(rt, 0)
    real = fs.Step.bench
    monkeypatch.setattr(fs.Step, "bench", lambda self, c, out, s: real(self, self.copy(None) if "L02" in str(out) else c, out, s))
    stage(rt, 2)
    md = (cp.folder(rt) / "page2.md").read_text()
    assert "The fault step: harness fault: L02: the bench did not run on the faulty copy" in md and marks(rt)["L02"][0] != "yes" and marks(rt)["L03"][0] == "not tried"


def test_a_fragment_that_reaches_outside_is_refused_before_it_runs(go):
    bad = DOUBLED + WITNESS.replace("PARAMS = {}", "import subprocess\nPARAMS = {}")
    rt = go(Model({"fault_L02_first1": bad, "fault_L02_first2": bad}), run := Pretend())
    (rt.run_dir / "flow").mkdir()
    (rt.run_dir / "flow" / "tbkit.py").write_text("# helpers\n")
    stage(rt, 0)
    stage(rt, 2)
    assert marks(rt)["L02"] == ("no fault made", None) and "refused" in json.loads((cp.folder(rt) / "faults/L02/first/fault.json").read_text())["why"]
    assert run.kinds.count("witness") == 4                                              # L03's two faults, each on two designs


def ready(go, model, runner, **kw):
    rt = go(model, runner, **kw)
    (rt.run_dir / "flow").mkdir()
    (rt.run_dir / "flow" / "tbkit.py").write_text("# helpers\n")
    stage(rt, 0)
    return rt


def test_a_harness_fault_leaves_no_earlier_yes_standing(go, monkeypatch):
    rt = ready(go, Model(), Pretend())
    real = fs.Step.bench
    monkeypatch.setattr(fs.Step, "bench", lambda self, c, out, s: real(self, self.copy(None) if "L03" in str(out) else c, out, s))
    stage(rt, 2)
    assert json.loads((cp.folder(rt) / "faults/L02/first/bench.json").read_text())["status"] == "fail" and marks(rt)["L02"][0] == "not tried"


@pytest.mark.parametrize("how", ["fails", "stop", "summary"])
def test_a_run_that_ends_on_a_changed_design_shows_no_old_yes(finished, how):
    rt = finished
    p = rt.design / "rtl/scale.sv"
    p.write_text(p.read_text() + "\n// a later stage\n")
    if how == "summary":
        assert cp.summary(rt)["counts"]["first"].get("void") == 2
    else:
        cp_state = {"fails": ["a gate"]} if how == "fails" else {"stop": "budget"}
        stage(rt, 5, **cp_state)
    assert marks(rt)["L02"][0] == marks(rt)["L03"][0] == "void"


class Silent(Model):
    """No answer to the calls whose tag starts with one of ``silent``."""
    silent: tuple = ()

    def __call__(self, system, user, tag):
        if tag.startswith(self.silent):
            raise TimeoutError("no reply")
        return super().__call__(system, user, tag)


@pytest.mark.parametrize("silent", ["judge_L02", "fault_L02"])
def test_no_answer_for_one_line_leaves_that_line_not_tried_and_it_is_tried_again_later(go, silent):
    m = Silent()
    m.silent = (silent,)
    rt = ready(go, m, Pretend(moved_is_missed))
    stage(rt, 2)
    assert marks(rt) == {"L02": ("not tried", None), "L03": ("not shown", "not shown"), "L04": ("yes", None)}
    assert "not tried: the model gave no usable answer" in (cp.folder(rt) / "page2.md").read_text()
    m.silent = ("nothing",)
    stage(rt, 2)
    assert marks(rt)["L02"] == ("yes", None)


@pytest.mark.parametrize("what,said", [("usd", "cost"), ("tokens", "token")])
def test_no_call_starts_past_the_runs_own_limit(what, said):
    rt = SimpleNamespace(pages_llm=None, meter=SimpleNamespace(run_limits={what: 5}, run={"usd": 0, "tokens": 0, what: 5}))
    with pytest.raises(fs.Limit, match=f"the run's {said} limit"):
        fs.call(rt, "s", "u", "tag", {"tokens": 0})


def test_two_silent_lines_in_a_row_end_the_step_and_nothing_is_called_void(go):
    m = Silent()
    m.silent = ("fault_",)
    rt = ready(go, m, Pretend())
    for _ in range(2):
        stage(rt, 2)
        assert marks(rt)["L02"][0] == marks(rt)["L03"][0] == "not tried" and "two lines in a row" in (cp.folder(rt) / "page2.md").read_text()


def test_only_a_plain_approve_signs(go, monkeypatch):
    import langgraph.types
    rt = go(Model(), interview="on", checks_off=())
    asked, replies = [], iter([{}, {"note": "add a reset"}, {"decision": "edit"}, {"decision": "reject"}, {"decision": "approve"}])
    monkeypatch.setattr(langgraph.types, "interrupt", lambda q: asked.append(q) or next(replies))
    stage(rt, 0)
    assert len(asked) == 5 and all("neither signs" in q["again"] for q in asked[1:]) and cp.load_state(rt)["signed"]


def test_a_page_code_could_not_get_mended_is_still_printed(go):
    p = copy.deepcopy(PAGE)
    for x in p["lines"]:
        if x["kind"] == "decision":
            x.pop("choices")
        if x["kind"] == "assumed":
            x.pop("value")
    p["lines"].append({**LINES[0], "kind": "remark", "line": "An odd one."})
    rt = go(Model(page=p))
    stage(rt, 0)
    md = (cp.folder(rt) / "page1.md").read_text()
    assert "say it in your own words" in md and "Value: not stated" in md and "An odd one (taken off by code: of no known kind)" in md


def test_a_page_2_that_cannot_be_written_says_so(finished, monkeypatch):
    real = cp.rows
    monkeypatch.setattr(cp, "rows", lambda *a: 1 / 0)
    stage(finished, 3)
    md = (cp.folder(finished) / "page2.md").read_text()
    assert "Page 2 could not be written" in md and "ZeroDivisionError" in md and "yes" not in md
    monkeypatch.setattr(cp, "rows", real)
    stage(finished, 4)
    assert "Failures while these pages were made: stage 3: ZeroDivisionError" in (cp.folder(finished) / "page2.md").read_text()


@pytest.mark.parametrize("mark", ["<<<<<<<OLD", "  <<<<<<< OLD", "<<<< OLD"])
def test_a_badly_marked_second_edit_is_not_skipped(design, mark):
    two = DOUBLED + "\n" + DOUBLED[DOUBLED.index("FILE:"):].replace("<<<<<<< OLD", mark)
    assert two.count("OLD") > DOUBLED.count("OLD")
    with pytest.raises(ValueError, match="could not be read"):
        pf.read_edits(two, design)


@pytest.mark.parametrize("params", ['{"W": None}', '{"W": [1]}', '{"W": 0.5}', """{"W": '8")) bad'}""", '{"W) x": 1}'])
def test_odd_parameters_are_refused_as_an_unusable_fragment(params):
    with pytest.raises(ValueError, match="not usable"):
        witness.fragment_of(WITNESS.replace("PARAMS = {}", f"PARAMS = {params}"))


def test_a_pin_is_not_read_from_a_port_with_a_longer_name():
    x = "set_property PACKAGE_PIN H5 [get_ports {led_err}]\nset_property PACKAGE_PIN J5 [get_ports {led}]\n"
    assert pf._find({"what": "pin", "name": "led"}, x, "").group(1) == "J5"


# ---- the switch ------------------------------------------------------------------------------------------------------------------------

def test_the_switch_is_off_by_default_and_leaves_the_graph_and_the_records_alone(tmp_path):
    pytest.importorskip("langgraph")
    from agent.graph import run as gr
    cfg = gr.Config(spec_md=tmp_path / "s.md", name="x")
    assert cfg.customer_pages == "off" and cp.refusals(cfg) == []
    off, on = gr.build_graph(None), gr.build_graph(None, pages=True)
    assert "pages" not in off.get_graph().nodes and "pages" in on.get_graph().nodes
    from agent.__main__ import config_from_json
    c = {k: str(v) for k, v in {**cfg.__dict__, "customer_pages": "on", "customer_pages_limits": ("calls=5",)}.items()}
    back = config_from_json(c)
    assert back.customer_pages == "on" and cp.limits_of(back)["calls"] == 5
    assert config_from_json({k: v for k, v in c.items() if not k.startswith("customer_pages")}).customer_pages == "off"


def test_a_fault_nobody_noticed_keeps_twice_the_words():
    c = {"text": "x", "fault": " ".join(f"w{i}" for i in range(30))}
    assert cp.cell({**c, "mark": "yes"}, 9).endswith("w8 ...") and cp.cell({**c, "mark": "not shown"}, 9).endswith("w17 ...")


def test_the_module_loads_without_cocotb():
    import subprocess
    import sys
    code = "import sys; sys.modules['cocotb'] = sys.modules['cocotb_tools'] = None; import agent.graph.customer_pages"
    r = subprocess.run([sys.executable, "-c", code], cwd=fs.Path(__file__).resolve().parents[2], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-600:]


def test_what_the_switch_refuses(monkeypatch):
    monkeypatch.setattr(cp, "_p", lambda n: "x")
    base = dict(customer_pages="on", customer_pages_limits=(), services=("req", "design", "verif"), hdl="sv", concurrency="off", hier="off", soc="off")
    assert cp.refusals(SimpleNamespace(**base)) == []
    for k, v, why in (("services", ("design",), "three services"), ("hdl", "vhdl", "SystemVerilog"), ("hier", "on", "--hier on"), ("soc", "on", "--soc on"),
                      ("concurrency", "on", "--concurrency on"), ("customer_pages_limits", ("hours=2",), "NAME=N")):
        assert any(why in w for w in cp.refusals(SimpleNamespace(**{**base, k: v}))), k

    def missing(n):
        raise RuntimeError("not in the manifest")
    monkeypatch.setattr(cp, "_p", missing)
    assert any("private prompts" in w for w in cp.refusals(SimpleNamespace(**base)))


def test_a_full_page_gets_the_smaller_type_and_says_a4(go):
    p = copy.deepcopy(PAGE)
    p["lines"] = [{**LINES[0], "line": " ".join(["word"] * 30), "check": " ".join(["check"] * 22), "must_fail_if": " ".join(["fail"] * 12)} for _ in range(20)]
    rt = go(Model(page=p))
    stage(rt, 0)
    text = (cp.folder(rt) / "page1.html").read_text()
    assert "@page { size: A4" in text and "font: 9" not in text and "<script" not in text
