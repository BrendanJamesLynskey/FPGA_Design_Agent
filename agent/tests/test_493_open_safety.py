"""Brief 493: "Don't care" on a point that can damage the board does not settle it. The design goes on, nobody is asked again, and the point stays open in spec.yaml, first among
the hand-over's open questions and first in the bring-up guide, in one plain sentence. No model call."""

import pytest
import yaml

from agent.graph import ask_form as af
from agent.graph import document
from agent.graph import run as gr
from agent.tests.test_487_ask_form import ALARM, LOCK, Writer, by_text, q, step, world  # noqa: F401
from flow import handover as H
from flow import safety_points as SP

ASK = "What voltage do the sensor's signals use?"
WHY = "The JA pins work at 3.3 V, and a 5 V signal can damage the board."
VOLTS = q(ASK, "leak alarm switches everything off", [{"text": "3.3 V", "see": "It is wired straight to the board."}, {"text": "5 V", "see": "A level shifter goes between them."}], why=WHY)
POINT = f'Before anything is connected to the board, find the answer to "{ASK}": it was left open, and the JA pins work at 3.3 V, and a 5 V signal can damage the board.'


def dont_care(question=ASK, reason=WHY, **kw):
    return {"question": question, "answer": af.DONT_CARE_ANSWER, "status": "answered", "by": "human", "dont_care": True, "default_reason": reason, "risk": "high", **kw}


@pytest.fixture()
def left_open(world):  # noqa: F811
    """A run whose customer answered "don't care" to the voltage and to the colour of a lamp."""
    lamp = q("Should the lamp blink during an alarm?", "leak alarm switches everything off")
    w = Writer({"questions": [VOLTS, lamp]}, {"questions": [], "settle": [], "free": [{"requirement": "REQ-91", "question": 1}, {"requirement": "REQ-92", "question": 2}]})
    rt, spec = world(w)
    spec["requirements"] = [{"id": "REQ-01", "text": "The LED blinks.", "proof": ["simulation"]}, {"id": "REQ-91", "text": "Every signal on JA is 3.3 V.", "proof": ["inspection"]},
                            {"id": "REQ-92", "text": "The lamp blinks during an alarm.", "proof": ["simulation"]}]
    step(rt, spec)
    _, out = step(rt, spec, {"answers": {"1": "don't care", "2": "don't care"}})
    return rt, out, lamp


def test_the_point_stays_open_in_the_specification_and_the_design_goes_on(left_open):
    rt, out, lamp = left_open
    kept = yaml.safe_load((rt.design / "spec.yaml").read_text())
    assert kept[SP.KEY] == out["spec"][SP.KEY] == [{"question": ASK, "point": POINT, "status": "open"}]          # the lamp is free, and not a safety point
    assert not kept.get("open_questions") and by_text(out)[ASK]["dont_care"] is True                                # no extra question, nothing blocks the sign-off
    gr.validate(out["spec"])
    have = {r["id"] for r in out["spec"]["requirements"]}
    assert "REQ-91" in have and "REQ-92" not in have                                                               # no requirement is set free by it
    note = af.note(rt, "rtl")
    assert lamp["ask"] in note and ASK not in note                                                                 # and no role is told that anything will do


def test_the_guide_opens_with_it_once_and_again_after_a_rewrite(left_open):
    rt, out, _ = left_open
    guide = rt.design / "BRINGUP.md"
    assert SP.put_in_bringup(rt.design, out["spec"]) is False                                                       # no guide yet
    for text in ("# Bring-up\n\n## Setup\n\n1. Plug the sensor in.\n", "## Setup\n\n1. Plug the sensor in.\n"):
        guide.write_text(text)
        assert SP.put_in_bringup(rt.design, out["spec"]) is True and SP.put_in_bringup(rt.design, out["spec"]) is False
        now = guide.read_text()
        assert now.count(POINT) == 1 and now.index(f"1. {POINT}") < now.index("## Setup") and now.endswith("1. Plug the sensor in.\n")
    assert SP.put_in_bringup(rt.design, {"resolved_questions": []}) is True and guide.read_text() == text             # answered since: the section goes


def test_the_hand_over_puts_it_first(left_open, monkeypatch):
    rt, _, _ = left_open
    monkeypatch.setattr(document, "segment_order", lambda d: ("a gap", "Which way round is the display?"))
    h, _ = document.draft(rt.design, rt.run_dir, run_id=rt.run_id, board=rt.cfg.board, gates_last=None, stop=None)
    assert h["open_questions"] == [POINT, "Which way round is the display?"]
    assert {"3.3", "5"} <= {a["token"] for a in h["numbers_allow"]}
    page = H.render_readme(h, rt.design, {}, H.render_svgs(h, rt.design))
    assert f"Open questions:\n\n- {POINT}\n" in page


def test_an_answer_and_a_harmless_dont_care_change_nothing():
    for one in (dont_care(answer="3.3 V", dont_care=False), dont_care("Should the lamp blink?", "The request does not say."), {**dont_care(), "dont_care": None}):
        spec = {"resolved_questions": [one]}
        assert SP.points(spec) == [] and SP.in_spec(spec) is spec
    assert SP.points({"resolved_questions": [{"dont_care": True, "default_reason": WHY}, "text"]}) == SP.points({"resolved_questions": 5}) == []
    assert SP.points(None) == SP.points({}) == SP.points({"resolved_questions": None}) == []


@pytest.mark.parametrize("ask, why, hazard", [
    (ASK, "", True),
    ("Are the outputs of the module 5 V or 3.3 V?", "The request does not say.", True),
    ("Which logic level does the serial cable use?", "", True),
    ("Which way round does the plug go in JB?", "The wrong way round can destroy the board.", True),
    ("Does the motor need its own supply?", "Driving it from a pin can burn out the FPGA.", True),
    ("What voltage should the display show at full scale on the input?", "", False),
    ("At what input voltage does the alarm come on?", "The request gives no number.", False),
    ("How long should the alarm sound?", "Too long a sound can damage hearing.", False),
    ("Should the counter stop at 9?", "", False),
    ("Is the sensor 3.3V or 5V?", "", True),
    ("What logic level does your microcontroller drive?", "", True),
    ("May the cable be plugged in with the power on?", "The board can be damaged by it.", True),
    ("How should a damaged input frame be handled?", "", False),
    ("Should the LED blink if the input line is broken?", "A broken frame must not kill the output.", False),
    ("What happens when the link breaks?", "The board can wait or start again.", False),
])
def test_which_points_can_damage_the_board(ask, why, hazard):
    assert SP.is_hazard(ask, why) is hazard


def test_the_point_is_one_sentence_whatever_the_reason():
    for why in ("", WHY, "The request does not say.", "It is not said. A 5 V signal can damage the pins; the board has no protection."):
        s = SP.points({"resolved_questions": [dont_care(reason=why)]})[0]["point"]
        assert s.startswith("Before anything is connected") and s.endswith(".") and ". " not in s and "damage" in s, s
