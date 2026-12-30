"""Brief 492: a customer's sentence cut into linked statements, the agent's own choices against the customer's words, and the small faults of brief 489. The sentences are those of
the public pump guard and elevator, or new. No model."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace as NS

import pytest
import yaml

from agent.graph import answers_kept, claims, customer_pages as cp, fault_step as fs, own_choices as oc
from agent.tests.pages_461 import STUBS, Model, runtime
from flow import customer_ledger as CL
from flow import line_claims, planned_fault
from flow import requirement_words as rw

ROOT = Path(__file__).resolve().parents[2]
WHEN = "If the pump runs and no pulse comes from the flow meter for 3 seconds"
STOP = f"{WHEN}, stop it and raise `alarm`."
RESET = "The reset clears FLOOR to 0, DIR to up, PENDING to 0, STATE to IDLE and MOVES to 0."
REQUEST = f"- {STOP}\n- {RESET}\n- Pressing `clear` lowers `alarm`.\n"


@pytest.fixture(autouse=True)
def quiet(monkeypatch):
    from agent.graph import run as gr
    events: list = []
    monkeypatch.setattr(gr, "log_routing_event", lambda rt, ev, **k: events.append((ev, k)))
    for m in (claims, oc):
        monkeypatch.setattr(m, "_p", lambda n: "<" + n + ">" if "interview_4" not in n else "How is {} proven?")
    for m in (cp, fs):
        monkeypatch.setattr(m, "_p", lambda n: STUBS.get(n, "<" + n + ">"))
    return events


# ---- the cut ---------------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("text, pieces", [
    (STOP, [[WHEN, "stop it"], [WHEN, "raise `alarm`"]]),
    (RESET, [["The reset clears", x] for x in ("FLOOR to 0", "DIR to up", "PENDING to 0", "STATE to IDLE", "MOVES to 0")]),
    ("The mixer spins for 40 seconds every quarter hour, at low speed.", [["The mixer spins", "for 40 seconds"], ["The mixer spins", "every quarter hour"], ["The mixer spins", "at low speed"]]),
    ("It samples the knob once a second and lights the bar.", [["It samples the knob once a second"], ["It", "lights the bar"]]),
])
def test_a_right_cut_holds(text, pieces):
    assert CL.check_cut(text, pieces) == []


@pytest.mark.parametrize("text, pieces, why", [
    (STOP, [[WHEN, "stop it"], ["raise `alarm`"]], "has lost its condition"),
    (STOP, [["If the pump runs", "stop it"], [WHEN, "raise `alarm`"]], "condition"),
    (STOP, [[WHEN, "stop the pump"], [WHEN, "raise `alarm`"]], "not in the sentence word for word"),
    (RESET, [["The reset clears", "FLOOR to 0"], ["The reset clears", "DIR to up", "PENDING to 0", "STATE to IDLE"]], "in no piece: MOVES to 0"),
    ("Stop it when full and start it when dry for 5 s.", [["Stop it when full"], ["start it"]], "when dry for 5 s"),
    ("The lamp is red or green, and it blinks.", [["The lamp is red"], ["or green, and it blinks"]], "two sides"),
    ("The lamp stays lit until you press the button, then it goes out.", [["The lamp stays lit"], ["until you press the button, then it goes out"]], "cut from what it governs"),
    ("Keep the temperature between 2 and 8 degrees.", [["Keep the temperature between 2"], ["Keep the temperature", "8 degrees"]], "range"),
    ("In case of a fault, stop the motor and open the valve.", [["In case of a fault", "stop the motor"], ["open the valve"]], "has lost its condition"),
    ("With the lid open, stop the motor and open the valve.", [["With the lid open", "stop the motor"], ["open the valve"]], "has lost its condition"),
    ("Never open the valve and start the pump.", [["Never open the valve"], ["start the pump"]], "Never"),
    ("The pump must not run and the burner stay lit together.", [["The pump must not run"], ["the burner stay lit together"]], "they are one"),
    ("Stop the motor and sound the horn when the door opens.", [["Stop the motor"], ["sound the horn when the door opens"]], "too"),
    ("The pump stops, and the lamp is lit.", [["The pump stops"], ["The pump stops, and the lamp is lit"]], "says nothing that another piece"),
])
def test_a_wrong_cut_is_refused(text, pieces, why):
    assert why in "; ".join(CL.check_cut(text, pieces))


def cut_ledger() -> dict:
    return CL.with_cuts(CL.build_ledger(REQUEST), {"CUST-01": [[WHEN, "stop it"], [WHEN, "raise `alarm`"]], "CUST-02": [["The reset clears", "FLOOR to 0"], ["the rest"]]})


def test_a_refused_cut_leaves_the_sentence_whole_and_says_so_and_the_entries_do_not_move():
    led = cut_ledger()
    assert led["entries"] == CL.build_ledger(REQUEST)["entries"]
    assert [p["id"] for p in led["cuts"][0]["pieces"]] == ["CUST-01a", "CUST-01b"]
    assert led["cuts"][1]["pieces"] == [] and "word for word" in led["cuts"][1]["whole"]
    assert list(CL.statements(led)) == ["CUST-02", "CUST-03", "CUST-01a", "CUST-01b"]
    assert CL.resolve(led, ["CUST-01", "CUST-03"]) == ["CUST-01a", "CUST-01b", "CUST-03"]


def test_a_sentence_broken_over_two_lines_is_read_as_one():
    e = [{"id": "CUST-01", "text": "The door opens at the floor", "source": "request", "kind": "requirement"},
         {"id": "CUST-02", "text": "that was called and stays open.", "source": "request", "kind": "requirement"},
         {"id": "CUST-03", "text": "Calls are kept.", "source": "request", "kind": "requirement"}]
    assert [(s["of"], s["text"]) for s in CL.sentences(e)] == [(["CUST-01", "CUST-02"], "The door opens at the floor that was called and stays open."), (["CUST-03"], "Calls are kept.")]
    led = CL.with_cuts({"entries": e}, {"CUST-01": [["The door opens at the floor that was called"], ["The door", "stays open."]]})
    assert [p["of"] for p in led["cuts"][0]["pieces"]] == [["CUST-01", "CUST-02"], ["CUST-01", "CUST-02"]]


def test_a_resumed_run_keeps_the_cuts_and_a_run_without_them_writes_the_same_bytes(tmp_path):
    (tmp_path / "spec.md").write_text(REQUEST)
    p = CL.write_ledger(tmp_path, REQUEST)
    plain = p.read_bytes()
    assert CL.extend_ledger(tmp_path, []).read_bytes() == plain and b"cuts" not in plain
    p.write_text(json.dumps(cut_ledger()))
    CL.extend_ledger(tmp_path, [{"id": "q", "status": "answered", "by": "human", "answer": "The door time is 2 s."}])
    led = CL.load_ledger(tmp_path)
    assert led["cuts"] == cut_ledger()["cuts"] and led["entries"][-1]["id"] == "CUST-04"


def test_a_link_to_a_piece_accounts_for_its_sentence():
    led, spec = cut_ledger(), {"requirements": [{"id": "R1", "text": "x", "from": ["CUST-01a"]}, {"id": "R2", "text": "x", "from": ["CUST-02", "CUST-03"]}]}
    assert CL.link_problems(led, spec) == []
    spec["requirements"][0]["from"] = ["CUST-01x"]
    assert CL.link_problems(led, spec)


def test_a_link_to_one_half_of_a_wrapped_sentence_owes_nothing_for_the_other_half():
    e = [{"id": "CUST-01", "text": "The door opens at the floor and", "source": "request", "kind": "requirement"}, {"id": "CUST-02", "text": "the lamp lights at once.", "source": "request", "kind": "requirement"}]
    led = CL.with_cuts({"entries": e}, {"CUST-01": [["The door opens at the floor"], ["the lamp lights at once"]]})
    assert [p["of"] for p in led["cuts"][0]["pieces"]] == [["CUST-01"], ["CUST-02"]]
    assert CL.link_problems(led, {"requirements": [{"id": "R1", "text": "x", "from": ["CUST-01a"]}]}) == []


# ---- the links -------------------------------------------------------------------------------------------------------------------------

def test_links_go_to_the_pieces_named_and_never_to_another_sentence_or_without_their_figure():
    led = CL.with_cuts(CL.build_ledger(REQUEST), {"CUST-01": [[WHEN, "stop it"], [WHEN, "raise `alarm`"]], "CUST-02": [["The reset clears", x] for x in ("FLOOR to 0", "DIR to up, PENDING to 0, STATE to IDLE and MOVES to 0")]})
    spec = {"requirements": [{"id": "R1", "text": "raise alarm after 3 seconds", "from": ["CUST-01", "CUST-03"]}, {"id": "R2", "text": "stop", "from": "CUST-01"}, {"id": "R3", "text": "y", "from": ["CUST-02"]}]}
    said = [{"requirement": "R1", "statements": ["CUST-01b"]}, {"requirement": "R2", "statements": []}, {"requirement": "R3", "statements": ["CUST-01a", "CUST-02a"]}]
    asked: dict = {}
    new = claims.link(led, spec, lambda *a: json.dumps({"links": said}), asked)
    assert [r["from"] for r in new["requirements"]] == [["CUST-03", "CUST-01b"], "CUST-01", ["CUST-02a"]]
    assert claims.link(led, spec, lambda *a: pytest.fail("asked twice"), asked) == new


# ---- what a fault broke ----------------------------------------------------------------------------------------------------------------

LINE = {"id": "L01", "kind": "settled", "judge": "simulation", "line": "After 3 seconds without flow the pump stops and alarm rises.", "quotes": [STOP], "check": "c", "must_fail_if": "m"}
TEXTS = {"CUST-01a": "stop it", "CUST-01b": "raise alarm"}


def reading(rest="", **broken) -> dict:
    return {"first": {"rest": rest, "items": {k.replace("_", "-"): {"broken": v, "part": "", "why": ""} for k, v in broken.items()}}}


def test_a_line_is_shown_whole_only_when_every_statement_behind_it_was_broken():
    ids = list(TEXTS)
    say = lambda rec: claims.cover(LINE, rec, ["first"], ids, TEXTS)     # noqa: E731
    assert say(reading(CUST_01a="yes", CUST_01b="yes"))["cover"] == "whole"
    part = say(reading(CUST_01a="yes", CUST_01b="no"))
    assert part["cover"] == "part" and part["statements"] == ["CUST-01a"] and "not broken: “raise alarm”" in part["say"]
    assert say(reading(CUST_01a="yes", CUST_01b="cannot tell"))["cover"] == "part"
    assert say(reading(rest="after 3 seconds", CUST_01a="yes", CUST_01b="yes"))["cover"] == "part"
    assert say(reading(CUST_01a="no", CUST_01b="cannot tell"))["cover"] == "not known"
    assert claims.cover(LINE, reading(CUST_01a="yes"), ["first"], ["CUST-01a"], TEXTS)["cover"] == "not known"      # the line says more than it quotes
    two = {**reading(rest="alarm", CUST_01a="yes", CUST_01b="yes"), "small": reading(CUST_01a="no", CUST_01b="no")["first"]}
    assert claims.cover(LINE, two, ["first", "small"], ids, TEXTS)["cover"] == "part"                             # a fault that broke nothing lifts nothing
    assert claims.weaker("whole", "not known") and claims.weaker("part", "whole") and not claims.weaker("whole", "part")


def words_for(items: dict, text="Without flow for 3 seconds the design shall stop the pump.", drives="pump", first=("pump",)) -> str:
    led = cut_ledger()
    rec = {"page": {"L01": LINE}, "entries": CL.statements(led), "outputs": ["pump", "alarm"], "reqs": {"R1": {"id": "R1", "text": text, "from": ["CUST-01a"], "creates": [{"port": drives}]}}}
    got = {"cover": {"broken": list(first)}}
    return rw._by_claims("R1", "L01", got, {"items": {k: {"part": "", "why": "", **v} for k, v in items.items()}}, rec)


def test_a_requirement_is_shown_only_by_the_fault_that_broke_its_own_statement_and_itself():
    ok = {"CUST-01a": {"broken": "yes"}, "CUST-01b": {"broken": "no"}, "R1": {"broken": "yes"}}
    assert words_for(ok) == ""
    assert "the words it rests on" in words_for({**ok, "CUST-01a": {"broken": "no"}})
    assert "do not show this requirement broken" in words_for({**ok, "R1": {"broken": "cannot tell"}})
    assert "only a part" in words_for({**ok, "R1": {"broken": "yes", "part": "stop"}})
    assert "it showed at" in words_for(ok, drives="alarm", text="Raise alarm.", first=("pump",))


def test_a_requirement_of_two_outputs_is_not_shown_while_one_of_them_never_moved():
    led = cut_ledger()
    rec = {"page": {"L01": LINE}, "entries": CL.statements(led), "outputs": ["pump", "alarm"], "reqs": {"R1": {"id": "R1", "text": "The design shall stop the pump and raise alarm.", "from": ["CUST-01a", "CUST-01b"]}}}
    said = {"items": {k: {"broken": "yes", "part": "", "why": ""} for k in ("CUST-01a", "CUST-01b", "R1")}}
    got = lambda *later: {"cover": {"broken": ["pump"]}, "seen": {"first": ["pump"], "later": list(later), "values": {}}}     # noqa: E731
    assert "alarm, which this requirement speaks of too, did not change" in rw._by_claims("R1", "L01", got(), said, rec)
    assert rw._by_claims("R1", "L01", got("alarm"), said, rec) == ""


def test_a_doubt_about_a_sentence_reaches_the_requirement_that_is_linked_to_its_piece(tmp_path, monkeypatch):
    from flow import requirements_report as rr
    (tmp_path / CL.LEDGER).parent.mkdir(parents=True)
    (tmp_path / CL.LEDGER).write_text(json.dumps(cut_ledger()))
    monkeypatch.setattr(rr, "doubts", lambda d: [{"id": "CUST-01"}])
    rep = {"requirements": [{"id": "R1"}, {"id": "R2"}]}
    rr._mark_doubts(tmp_path, rep, {"requirements": [{"id": "R1", "from": ["CUST-01a"]}, {"id": "R2", "from": ["CUST-03"]}]})
    assert rep["requirements"] == [{"id": "R1", "doubted": ["CUST-01"]}, {"id": "R2"}]


def test_a_quote_belongs_to_the_piece_whose_own_words_it_holds():
    st = CL.statements(cut_ledger())
    on = lambda q: rw.held({"quotes": [q]}, st)     # noqa: E731
    assert on(STOP) == {"CUST-01a", "CUST-01b"} and on("stop it") == {"CUST-01a"} and on("raise `alarm`") == {"CUST-01b"} and on(WHEN) == set()


# ---- the agent's own choices -----------------------------------------------------------------------------------------------------------

ANSWER = "Pressing the button runs the fan for 8 seconds, always."
CHOICE = "A run that was cut short is finished by the next press."


@pytest.fixture()
def design(tmp_path):
    rt = runtime(tmp_path, ROOT, Model(), claims="on")
    (rt.design / "spec.md").write_text("A fan with a button and a stop switch.\n")
    f = rt.design / "spec.yaml"
    (tmp_path / answers_kept.RECORD).write_text(json.dumps({"answers": [
        {"question": "How long does the fan run?", "answer": ANSWER, "status": "answered", "by": "oracle"},
        {"question": "What does the next press do after a stop?", "answer": CHOICE, "status": "defaulted", "by": "oracle", "default_reason": "r"}]}))      # the reply was "not specified"
    f.write_text(yaml.safe_dump({**yaml.safe_load(f.read_text()), "assumptions": ["The button is debounced for 10 ms."]}))
    return rt


def finding(**k) -> str:
    return json.dumps({"findings": [{"choice": 1, "quote": "runs the fan for 8 seconds", "situation": "Stopped after 5 seconds, then pressed: 3 seconds, not 8.", "value": "Every press runs the full 8 seconds.", **k}]})


def script(find: str, both="no", fits="yes"):
    calls = []

    def ask(name, user, tag):
        calls.append(tag)
        return json.dumps({"checks": [{"claim": 1, "both": both, "fits": fits}]}) if tag.endswith("_confirm") else find
    ask.calls = calls
    return ask


def gate(rt, ask, room=True):
    return oc.at_gate(rt, yaml.safe_load((rt.design / "spec.yaml").read_text()), room, ask)


def test_a_choice_after_a_not_specified_reply_that_undercuts_an_answer_gives_way(design):
    ask = script(finding())
    _, lines = gate(design, ask)
    kept = answers_kept.load(design.run_dir)
    assert kept[1]["answer"] == "Every press runs the full 8 seconds." and kept[1]["changed"]["was"] == CHOICE
    assert kept[0]["answer"] == ANSWER and len(lines) == 1 and "runs the fan for 8 seconds" in lines[0] and "Stopped after 5 seconds" in lines[0]
    ask2 = script(finding())
    assert gate(design, ask2)[1] == [] and len(answers_kept.load(design.run_dir)) == 2       # the gate fails for it once in a run


def test_an_old_value_that_comes_back_is_the_customers_decision(design):
    gate(design, script(finding()))
    kept = answers_kept.load(design.run_dir)
    (design.run_dir / answers_kept.RECORD).write_text(json.dumps({"answers": [kept[0], {**kept[1], "answer": CHOICE}]}))
    assert gate(design, script('{"findings": []}'))[1] == []
    assert [r["done"] for r in claims.record_of(design)["choices"]["rows"]] == ["decision"]


@pytest.mark.parametrize("kw, room", [({"fits": "no"}, True), ({}, False)])
def test_with_no_value_that_fits_or_no_visit_left_it_is_the_customers_decision_and_nothing_fails(design, kw, room):
    _, lines = gate(design, script(finding(), **kw), room)
    assert lines == [] and answers_kept.load(design.run_dir)[1]["answer"] == CHOICE
    rows = oc.on_page(design, [{"kind": "assumed", "line": "What does the next press do after a stop?", "value": CHOICE, "source": "record", "quotes": []}], cp.words(design), script("{}"), "t")
    assert [r["kind"] for r in rows] == ["decision"] and "runs the fan for 8 seconds" in rows[0]["line"] and "Stopped after 5 seconds" in rows[0]["line"] and CHOICE.rstrip(".") in rows[0]["line"]


@pytest.mark.parametrize("ask", [script(finding(quote="runs the fan for 9 seconds")), script(finding(), both="yes"), script(finding(choice=7)), script(finding(situation=""))])
def test_a_finding_without_the_customers_words_or_a_second_reader_is_dropped(design, ask):
    assert gate(design, ask)[1] == [] and answers_kept.load(design.run_dir)[1]["answer"] == CHOICE
    assert claims.record_of(design)["choices"]["rows"] == []


def test_the_same_choices_are_asked_about_once_and_a_failed_call_stops_nothing(design, quiet):
    ask = script('{"findings": []}')
    gate(design, ask)
    gate(design, ask)
    assert len(ask.calls) == 1

    def broken(*a):
        raise fs.NoAnswer("no login")
    (design.run_dir / "customer_pages" / claims.RECORD).unlink()
    assert gate(design, broken)[1] == [] and any(e == "own_choices_error" for e, _ in quiet)


def test_an_assumption_of_the_page_writer_can_only_become_a_decision(design):
    rows = [{"kind": "assumed", "line": "After a stop", "value": CHOICE, "source": "writer", "quotes": []}, {"kind": "settled", "line": "x", "quotes": []}]
    out = oc.on_page(design, rows, cp.words(design), script(finding()), "t")
    assert [x["kind"] for x in out] == ["decision", "settled"] and answers_kept.load(design.run_dir)[1]["answer"] == CHOICE


# ---- off by default --------------------------------------------------------------------------------------------------------------------

def test_off_nothing_is_asked_told_or_written(design):
    from agent.graph import run as gr
    design.cfg.claims = "off"
    spec = {"a": 1}
    assert gr._claims_at_gate(design, {}, spec, True) == (spec, []) and claims.note(design, "clarify") == "" and gr.Config.__dataclass_fields__["claims"].default == "off"
    assert not (design.run_dir / "customer_pages").exists()


def test_the_switch_needs_the_pages():
    assert claims.refusals(NS(claims="off")) == [] and "needs --customer-pages on" in claims.refusals(NS(claims="split", customer_pages="off"))[0]
    assert claims.refusals(NS(claims="on", customer_pages="on")) == []


# ---- the small faults of brief 489 -----------------------------------------------------------------------------------------------------

def test_the_article_an_is_not_the_port_an():
    outs = ["an", "seg"]
    assert line_claims.named("At 75 degrees an alarm shuts the burner down", outs) == [] and line_claims.named("an alarm", outs, loose=True) == []
    for t in ("the `an` lines", "the an lines", "an[3:0] select the digit", "output an is low", "an = 0"):
        assert line_claims.named(t, outs) == ["an"], t


def test_a_null_byte_in_a_recording_reaches_the_model_as_text():
    seen = []
    fs.call(NS(), "s", "a\0b", "t", {}, lambda s, u, t: seen.append(u) or "x")
    assert seen == ["a\\0b"]


def test_a_call_that_could_not_be_sent_does_not_blame_the_model():
    def unsent(*a):
        raise ValueError("embedded null byte")
    with pytest.raises(fs.NotSent) as e:
        fs.call(NS(), "s", "u", "t", {}, unsent)
    assert "our fault" in fs._silence(e.value) and "model gave no" not in fs._silence(e.value)
    assert fs._silence(fs.NoAnswer("timeout")).startswith(fs.NO_ANSWER)


@pytest.mark.parametrize("text", ["The kiln shuts down above 75 °C.", "It starts again at 71.5 degC.", "The horn sounds over 80 degrees."])
def test_a_temperature_limit_gets_the_smallest_fault(text):
    assert planned_fault.wants_small({"line": text})
    assert not planned_fault.wants_small({"line": "The kiln is shut while go is low."})


def test_shown_is_not_said_alone_beside_a_smallest_fault_that_went_unnoticed():
    row = {"first": {"mark": "yes", "text": "yes"}, "small": {"mark": "not shown", "text": "NOT SHOWN, every test still passed"}}
    assert cp._small_missed(row) and not cp._small_missed({**row, "small": {"mark": "yes", "text": "yes"}}) and not cp._small_missed({**row, "small": None})
    assert cp._result({"cover": "whole", "say": ""}, ["test_a"], 2, True) == "shown, but not for the smallest fault: test_a"


# ---- together --------------------------------------------------------------------------------------------------------------------------

def test_the_gate_cuts_links_and_the_reading_of_a_fault_is_kept_until_something_changes(design):
    from agent.graph import run as gr
    design.cfg.claims, design.session.stage, design.cfg.run_limits = "split", None, {"visits_per_stage": 3}
    (design.design / "spec.md").write_text(REQUEST)
    CL.write_ledger(design.design, REQUEST)
    spec = yaml.safe_load((design.design / "spec.yaml").read_text())
    spec["requirements"] = [{"id": "R1", "text": "stop after 3 seconds", "from": ["CUST-01"]}]
    items = [{"id": "CUST-01a", "broken": "yes"}, {"id": "CUST-01b", "broken": "no"}, {"id": "R1", "broken": "yes"}]
    over = {"claims_cut": json.dumps({"cuts": [{"sentence": "CUST-01", "pieces": [["stop it"], [WHEN, "raise `alarm`"]]}]}),
            "claims_cut_mend": json.dumps({"cuts": [{"sentence": "CUST-01", "pieces": [[WHEN, "stop it"], [WHEN, "raise `alarm`"]]}]}),
            "claims_link": json.dumps({"links": [{"requirement": "R1", "statements": ["CUST-01a"]}]}),
            "claims_broken_L01": json.dumps({"faults": [{"kind": "first", "rest": "", "items": items}]})}
    design.pages_llm = model = Model(over)
    spec, fails = gr._claims_at_gate(design, {"visits": {"0": 1}}, spec, True)
    assert fails == [] and spec["requirements"][0]["from"] == ["CUST-01a"] and yaml.safe_load((design.design / "spec.yaml").read_text())["requirements"] == spec["requirements"]
    assert [t for _, _, t in model.seen] == ["claims_cut", "claims_cut_mend", "claims_link"] and claims.note(design, "clarify") and not claims.note(design, "rtl")
    gr._claims_at_gate(design, {"visits": {"0": 2}}, spec, True)
    assert len(model.seen) == 3                                   # nothing new: nothing asked
    base = cp.folder(design) / "faults" / "L01"
    fs._write(base / "first" / "fault.json", {"status": "counted", "try": 1})
    t = base / "first" / "try1"
    for n, v in (("delivered.json", [["note", 1, "pump", 0]]), ("changed.json", [["note", 1, "pump", 1]]), ("witness.py", "x\n"), ("difference.txt", "pump\n")):
        fs._write(t / n, v)
    ask = cp._asker(design, cp.load_state(design))
    claims.ask_all(design, {"lines": [LINE]}, spec, cp.folder(design) / "faults", ask)
    got = claims.broken_of(base, LINE, design.design, spec)
    assert got["first"]["items"]["R1"]["broken"] == "yes" and "FAULT" not in model.seen[-1][1]
    fs._write(t / "changed.json", [["note", 1, "pump", 2]])
    assert claims.broken_of(base, LINE, design.design, spec) is None          # another recording: the reading is void
