"""Brief 467: a bench that is changed after it has run. A lamp's bench, a stub for the reader; no simulator and no model."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

pytest.importorskip("yaml")

from agent.core.prompts import PromptUnavailable
from agent.graph import bench_change as bc
from agent.graph import fault_step

OLD = '''import cocotb
LIMIT = 12

async def blinks(dut, n, tol=2):
    for i in range(n):
        assert abs(await edge(dut) - 100) <= tol

# req: REQ-01
@cocotb.test()
async def test_blink(dut):
    """Twelve blinks."""
    await blinks(dut, LIMIT)

# req: REQ-02
@cocotb.test()
async def test_dark(dut):
    assert dut.lamp.value == 0
'''
NEW = OLD.replace("LIMIT = 12", "LIMIT = 2").replace("Twelve", "Two")
SPEC = {"requirements": [{"id": "REQ-01", "text": "Twelve blinks take 1.2 s."}, {"id": "REQ-02", "text": "Dark after reset."}]}


def answer(v="narrower", before="LIMIT = 12", now="LIMIT = 2", rid="REQ-01"):
    return "```json\n" + json.dumps({"answers": [{"id": rid, "answer": v, "before": before, "now": now, "why": "a drift gets through"}]}) + "\n```"


@pytest.fixture()
def rt(tmp_path, monkeypatch):
    d = tmp_path / "lamp"
    (d / "tests").mkdir(parents=True)
    r = SimpleNamespace(design=d, run_dir=tmp_path, asked=[], events=[], reply=answer())
    monkeypatch.setattr(bc, "_p", lambda n: "STUB " + n)
    monkeypatch.setattr(bc, "_log", lambda rt, ev, **k: r.events.append((ev, k)))
    monkeypatch.setattr(fault_step, "call", lambda rt, system, user, tag, used, llm=None: r.asked.append(user) or r.reply)
    r.put = lambda src: (d / "tests" / "lamp_bench.py").write_text(src)
    r.state = lambda: {k: v["verdict"] for k, v in bc.load(r)["requirements"].items()}
    r.put(OLD)
    bc.ran(r)
    return r


def test_only_the_requirements_whose_checks_changed_are_read_and_the_writer_is_told_once(rt):
    rt.put(NEW)
    told = []
    bc.compare(rt, SPEC, told.append)
    assert rt.state() == {"REQ-01": "narrower"} and len(rt.asked) == 1 and len(told) == 1 and "LIMIT = 2" in told[0][1]
    assert "REQ-01: Twelve blinks" in rt.asked[0] and "REQ-02: Dark" not in rt.asked[0] and "LIMIT: 12 -> 2" in rt.asked[0]
    bc.compare(rt, SPEC, told.append)                                                   # the same bench: no second call, no second message
    assert len(rt.asked) == 1 and len(told) == 1


def test_a_check_that_is_put_back_clears_it_and_a_comment_is_not_a_change(rt):
    rt.put(NEW)
    bc.compare(rt, SPEC, lambda lines: rt.put(OLD.replace("Twelve", "All twelve")))
    assert rt.state() == {} and len(rt.asked) == 1


def test_two_steps_down_are_held_against_the_bench_before_the_first(rt):
    rt.put(NEW)
    bc.compare(rt, SPEC)
    bc.ran(rt)
    rt.put(NEW.replace("tol=2", "tol=3"))
    bc.compare(rt, SPEC)
    assert "LIMIT: 12 -> 2" in rt.asked[1] and "tol by default: 2 -> 3" in rt.asked[1]
    rt.reply = answer("as strong", "", "")
    rt.put(NEW.replace("tol=2", "tol=1"))
    bc.compare(rt, SPEC)
    assert rt.state() == {}
    rt.put(NEW.replace("tol=2", "tol=5"))
    bc.compare(rt, SPEC)
    assert "LIMIT: 12 -> 2" not in rt.asked[-1] and "tol by default: 1 -> 5" in rt.asked[-1]


@pytest.mark.parametrize("reply", [answer(before="LIMIT = 40"), answer(now=""), answer("weaker"), answer(rid="REQ-07"), "no json"])
def test_an_answer_without_its_quotes_does_not_count_and_is_never_as_strong(rt, reply):
    rt.reply = reply
    rt.put(NEW)
    bc.compare(rt, SPEC)
    assert rt.state() == {"REQ-01": bc.UNREAD}


def test_without_the_prompt_nothing_is_read_and_it_is_recorded_as_not_compared(rt, monkeypatch):
    def none(n):
        raise PromptUnavailable(n)
    monkeypatch.setattr(bc, "_p", none)
    rt.put(NEW)
    bc.compare(rt, SPEC, lambda lines: pytest.fail("nobody is told"))
    assert rt.state() == {"REQ-01": bc.UNREAD} and rt.asked == [] and "prompt" in bc.load(rt)["requirements"]["REQ-01"]["why"]


def test_a_tag_that_is_gone_needs_no_reader(rt):
    rt.put(OLD.replace("# req: REQ-02\n", ""))
    bc.compare(rt, SPEC)
    assert rt.state() == {"REQ-02": "narrower"} and rt.asked == []


def test_a_bench_that_cannot_be_read_stops_nothing(rt, monkeypatch):
    monkeypatch.setattr(bc, "Bench", lambda files: 1 / 0)
    rt.put(NEW)
    bc.compare(rt, SPEC)
    assert set(rt.state().values()) == {bc.UNREAD} and rt.events[-1][0] == "bench_change_error"


def test_a_failure_on_the_way_says_nothing_of_a_requirement_whose_checks_are_the_same(rt, monkeypatch):
    monkeypatch.setattr(bc, "_read", lambda *a: 1 / 0)
    rt.put(NEW)
    bc.compare(rt, SPEC)
    assert rt.state() == {"REQ-01": bc.UNREAD}


@pytest.mark.parametrize("before, after", [("TABLE = []\nfor i in range(100):\n    TABLE.append(i)\n", "TABLE = []\nfor i in range(1):\n    TABLE.append(i)\n")])
def test_a_table_filled_outside_any_function_is_part_of_the_check(rt, before, after):
    a, b = (bc.Bench({"lamp_bench.py": x + OLD}) for x in (before, after))
    assert a.checks("REQ-01") != b.checks("REQ-01")


def test_star_imports_and_vector_files_are_part_of_the_check():
    star = "from helpers import *\n" + OLD.replace("async def blinks", "async def unused")
    a, b, c = (bc.Bench({"lamp_bench.py": star, "helpers.py": f"async def blinks(dut, n):\n    assert n > {k}\n", "v.hex": v}) for k, v in ((1, "00"), (0, "00"), (1, "01")))
    assert len({x.checks("REQ-01") for x in (a, b, c)}) == 3


def test_a_change_made_by_hand_is_read_after_it_has_run_too(rt):
    rt.put(NEW)
    bc.ran(rt)
    bc.compare(rt, SPEC)
    assert rt.state() == {"REQ-01": "narrower"}
    rt.put(OLD)
    bc.ran(rt)
    bc.compare(rt, SPEC)
    assert rt.state() == {}


def test_a_requirement_with_new_words_is_not_held_against_the_old_bench(rt):
    (rt.design / "spec.yaml").write_text(json.dumps(SPEC))
    (rt.run_dir / "bench_changes" / "state.json").unlink()
    bc.ran(rt)
    rt.put(NEW)
    bc.compare(rt, {"requirements": [{"id": "REQ-01", "text": "Two blinks take 0.2 s."}, SPEC["requirements"][1]]})
    assert rt.state() == {} and rt.asked == []
