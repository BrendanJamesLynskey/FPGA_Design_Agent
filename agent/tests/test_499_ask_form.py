"""Brief 499: ``--ask-form choices``: one of our own questions takes a place only if the request leaves its subject open and never replaces a question on another
subject; free places of the second round go to decisions that are still open, and nothing that got no answer is put again."""

from __future__ import annotations

import json

import pytest

pytest.importorskip("langgraph")

from agent.graph import ask_form as af
from agent.graph import interview as IV
from agent.tests.test_487_ask_form import ALARM, LOCK, POINTS, REQUEST, Writer, by_text, q, step, world  # noqa: F401 (world is the fixture)

MAP = "Software reads and writes the registers over the UART.\n"
SHEET = MAP + "0x00: VALVE_S, RW, [7:0] VALVE_S\n0x04: OPENINGS, RO, [15:0] OPENINGS\n"
HOLD = {"question": "Which value has each register, at the addresses you list, when the design starts?", "default": "All zero.", "reason": "not said"}
WHERE = {"question": "Which registers are there, and at which offsets?", "default": "VALVE_S: offset 0x00, RW, reset 0", "reason": "no addresses"}
BOTH = {"question": "What is the register map: the offset of each register, and its reset value?", "default": "VALVE_S: offset 0x00, RW, reset 30", "reason": "no addresses"}
TWO = {"clocks": [{"name": "clk_board", "freq_hz": 100_000_000}, {"name": "clk_meter", "freq_hz": 1_000_000}]}


def asks_of(p):
    return [x["ask"] for x in p["questions"]]


def seen_points(w):
    return w.calls[0][1].split("Points found open:")[1].split("Asked in any case:")


def with_registers(spec):
    return {**spec, "registers": {"map": [{"name": "VALVE_S", "offset": 0, "access": "RW"}]}}


# ---- registers -----------------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("sheet", [SHEET, SHEET.replace("0x00: VALVE_S,", "| 0x00 | VALVE_S |"), MAP + "VALVE_S (RW) at 0x00, OPENINGS (RO) at 0x04.\n", MAP + "The offsets are on the sheet.\n"])
def test_with_the_addresses_given_a_question_on_reset_values_stays_with_the_writer(world, sheet):
    values = q("What should the opening time be before anyone has set it?", "reads and writes the registers", [{"text": "30 seconds", "see": "As you wrote."}, {"text": "Zero", "see": "Closed."}], points=[1])
    w = Writer({"questions": [values]}, {"questions": []})
    rt, spec = world(w, points=[HOLD], request=REQUEST + sheet)
    p, _ = step(rt, with_registers(spec))
    assert asks_of(p) == [values["ask"]]
    listed, ours = seen_points(w)
    assert HOLD["question"] in listed and af.REGISTER_FORM["ask"] not in ours
    _, out = step(rt, with_registers(spec), {"answers": {"1": 1}})
    r = by_text(out)
    assert r[values["ask"]]["replaces"] == [HOLD["question"]] and HOLD["question"] not in r and not out["spec"]["open_questions"]


def test_with_registers_and_no_addresses_the_address_question_is_put(world):
    w = Writer({"questions": []}, {"questions": []})
    rt, spec = world(w, points=[WHERE], request=REQUEST + MAP)
    p, _ = step(rt, with_registers(spec))
    assert asks_of(p) == [af.REGISTER_FORM["ask"]] and WHERE["question"] not in seen_points(w)[0]
    _, out = step(rt, with_registers(spec), {"answers": {"1": 1}})
    assert by_text(out)[af.REGISTER_FORM["ask"]]["replaces"] == [WHERE["question"]] and not out["spec"]["open_questions"]


def test_a_question_on_addresses_and_reset_values_gives_the_address_question_and_keeps_the_rest_a_point(world):
    w = Writer({"questions": []}, {"questions": []})
    rt, spec = world(w, points=[BOTH, WHERE], request=REQUEST + MAP)
    p, _ = step(rt, with_registers(spec))
    assert asks_of(p) == [af.REGISTER_FORM["ask"]]                                 # once, though two open questions ask for addresses
    assert BOTH["question"] in seen_points(w)[0] and WHERE["question"] not in seen_points(w)[0]
    _, out = step(rt, with_registers(spec), {"answers": {"1": 1}})
    r = by_text(out)
    assert r[BOTH["question"]]["status"] == "defaulted" and WHERE["question"] not in r and not out["spec"]["open_questions"]


# ---- clocks --------------------------------------------------------------------------------------------------------------------------------

def clocks(request):
    spec, added = IV.ensure_clock_relation_question(TWO)
    assert added
    return af.route(spec["open_questions"][0], spec, request)[0]


@pytest.mark.parametrize("request_, way", [
    ("The meter brings its own clock, unrelated to the board's.", "leave"),
    ("The two clocks do not come from the same source.", "leave"),
    ("The meter has a clock pin.", "leave"),                                       # not said: the safe default, crossings protected
    ("Data from the meter is synchronous to its clock pin.", "leave"),
    ("Both clocks may come from the same crystal.", "put"),
    ("I am not sure whether they share a source.", "put"),
    ("The meter clock is derived from the board clock.", "put"),
    ("An MMCM makes both.", "put"),
    ("The design switches between the two clocks.", "put")])
def test_the_clock_question_is_put_only_if_the_request_suggests_related_clocks(request_, way):
    assert clocks(request_) == way


def test_unrelated_clocks_take_no_place_and_stand_as_asynchronous(world):
    spec_q = IV.ensure_clock_relation_question(TWO)[0]["open_questions"]
    w = Writer({"questions": [ALARM]}, {"questions": []})
    rt, spec = world(w, points=spec_q, request=REQUEST + "A water meter brings its own clock.\n")
    p, _ = step(rt, {**spec, **TWO})
    assert asks_of(p) == [ALARM["ask"]] and "same source" not in w.calls[0][1]
    _, out = step(rt, {**spec, **TWO}, {"answers": {"1": 1}})
    r = by_text(out)[spec_q[0]["question"]]
    assert r["status"] == "defaulted" and r["answer"].startswith("Every pair is asynchronous") and not out["spec"]["open_questions"]


# ---- every other question of ours ------------------------------------------------------------------------------------------------------------------

def way_of(request, add, spec=None):
    """{first words of the question: where it goes} for the questions ``add`` puts into an empty specification."""
    spec = add(spec or {"summary": ""})
    return {o["question"]: af.route(o, spec, request) for o in spec["open_questions"]}


def test_a_protocol_or_dma_subject_that_the_request_speaks_of_goes_to_the_writer():
    text = {x.topic: x.text for x in (*IV.PROTOCOL_QUESTIONS, *IV.DMA_QUESTIONS)}
    r = "It decodes a market-data feed. Each message starts with a length prefix; the largest message is 64 bytes, lowest byte first."
    got = way_of(r, lambda s: IV.ensure_protocol_questions(r, s)[0])
    assert {t for t in af.PROTOCOL_FORMS if got[text[t]][0] == "point"} == {"delimiting", "encodings", "largest"}
    assert all(got[text[t]][0] == "put" for t in ("session", "sequencing", "gaps"))
    r = "A DMA writes the samples into DDR and raises an interrupt."
    got = way_of(r, lambda s: IV.ensure_dma_questions(r, s)[0])
    assert {t for t in af.DMA_FORMS if got[text[t]][0] == "point"} == {"direction", "port", "completion"}


@pytest.mark.parametrize("request_, add, spec, way", [
    ("It counts presses.", lambda r, s: IV.ensure_reset_model_question(s, r)[0], {}, "put"),
    ("It counts presses. There is no reset button.", lambda r, s: IV.ensure_reset_model_question(s, r)[0], {}, "leave"),
    ("Use an asynchronous reset.", lambda r, s: IV.ensure_async_reset_question(r, s)[0], {}, "put"),
    ("It counts presses.", lambda r, s: IV.ensure_async_reset_question(r, s)[0], {"summary": "async reset taken in at the top"}, "leave"),       # our own words, not his
    ("A block for an ASIC.", lambda r, s: IV.ensure_target_question(r, s)[0], {}, "put"),
    ("Write portable RTL.", lambda r, s: IV.ensure_target_question(r, s)[0], {}, "leave")])
def test_a_reset_or_target_question_that_the_request_settles_is_left(request_, add, spec, way):
    assert next(iter(way_of(request_, lambda s: add(request_, s), {"summary": "", **spec}).values()))[0] == way


def test_a_failure_rate_the_request_states_stands_and_is_not_asked():
    r = "A strobe crosses between clocks. The MTBF must be 500 years for the whole design."
    (way, form), = way_of(r, lambda s: IV.ensure_mtbf_question(r, s)[0]).values()
    assert way == "leave" and IV.parse_mtbf_answer(form["default"]) == {"years": 500.0, "scope": "system"}


def test_questions_of_ours_with_a_safe_default_take_only_free_places(world):
    r = REQUEST + "A strobe from the meter crosses between clocks.\n"
    spec_q = IV.ensure_pulse_spacing_question(r, IV.ensure_mtbf_question(r, {})[0])[0]["open_questions"]
    asks = [q(f"Question number {n} for the customer of this design?", risk="low") for n in range(1, 8)]
    rt, spec = world(Writer({"questions": asks}), points=spec_q, request=r)
    p, _ = step(rt, spec)
    assert asks_of(p) == [*(x["ask"] for x in asks), af.MTBF_FORM["ask"]]


# ---- the second round -------------------------------------------------------------------------------------------------------------------------

LAMP = q("Which lamp should show that the alarm is on?", "leak alarm switches everything off", [{"text": "A red one", "see": "Red."}, {"text": "None", "see": "Dark."}], points=[2])
LONG = q("How long should one press of btnC water?", "must open `valve` once more", [{"text": "30 seconds", "see": "As usual."}, {"text": "Ten seconds", "see": "Short."}])
FOLLOW = q("Should the lamp also blink until the reset?", "Only when I reset it", [{"text": "Yes", "see": "It blinks."}, {"text": "No", "see": "It is steady."}], opened_by=1)


def test_a_second_round_with_nothing_opened_asks_what_is_still_open(world):
    w = Writer({"questions": [q()]}, {"questions": [LAMP], "settle": [{"point": 2, "value": "x"}, {"point": 3, "value": "Binary."}]})
    rt, spec = world(w)
    step(rt, spec)
    p, _ = step(rt, spec, {"answers": {"1": 2}})
    assert p["round"] == 2 and asks_of(p) == [LAMP["ask"]]
    _, out = step(rt, spec, {"answers": {"1": 1}})
    r = by_text(out)
    assert r[LAMP["ask"]]["replaces"] == [POINTS[1]["question"]] and POINTS[1]["question"] not in r            # the point it took up is closed, whatever was to be settled
    assert r[POINTS[2]["question"]]["answer"] == "Binary." and r[POINTS[0]["question"]]["status"] == "defaulted" and not out["spec"]["open_questions"]


def test_what_an_answer_opened_comes_first_and_three_is_the_limit(world):
    more = [LONG, LAMP, q("Should holiday also stop the lamp?", "Switch sw3 is holiday")]
    rt, spec = world(Writer({"questions": [q()]}, {"questions": [*more, FOLLOW]}))
    step(rt, spec)
    p, _ = step(rt, spec, {"answers": {"1": 2}})
    assert asks_of(p) == [FOLLOW["ask"], LONG["ask"], LAMP["ask"]]
    assert json.loads((rt.run_dir / af.RECORD).read_text())["second"]["log"]["cut"] == 1


@pytest.mark.parametrize("said", ["don't care", "accept default"])
def test_a_point_that_got_no_answer_is_not_put_again(world, said):
    """The first question is answered, the second (it took up point 1) is not."""
    again = q("Should button btnC still open the valve on holiday?", "must open `valve` once more", LOCK["choices"])
    other_words = q("What does a press do while the family is away?", "Switch sw3 is holiday", LOCK["choices"], points=[1])
    answered = q("How should the watering start after the alarm?", "leak alarm switches everything off")
    hung_on = q("On holiday, may button btnC open the valve?", "must open `valve` once more", LOCK["choices"], opened_by=1)
    wrong = q("Should the pump rest at night?", "every 6 hours", opened_by=2)
    rt, spec = world(Writer({"questions": [q(), LOCK]}, {"questions": [again, other_words, answered, hung_on, wrong, LONG]}))
    step(rt, spec)
    p, _ = step(rt, spec, {"answers": {"1": 2, "2": said}})
    assert asks_of(p) == [LONG["ask"]]
    log = json.loads((rt.run_dir / af.RECORD).read_text())["second"]["log"]
    assert log["asked_before"] == [x["ask"] for x in (again, other_words, answered, hung_on)] and log["not_opened"] == [wrong["ask"]]


def test_the_same_words_make_the_same_question_and_other_words_do_not():
    assert af.same_question("Should the lamp blink?", "should the lamp blink?") and not af.same_question(LONG["ask"], "How long should the alarm sound?")
