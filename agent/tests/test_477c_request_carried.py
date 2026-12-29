"""Brief 477 C: a run that came from a change request keeps telling its entry stage what was asked until that stage passes. Before, the request was in the first
visit's message only: when the gate failed, the next visit heard the gate's findings and no longer the request. Every test reads the message a role was given."""
import shutil
import uuid
from types import SimpleNamespace

import pytest

from agent.graph import pickup
from agent.graph import run as gr
from agent.tests.test_411_told import ROOT, rt, visit   # noqa: F401  (rt is a fixture)

ASK = "Tighten the timing constraints: add 0.3 ns of clock uncertainty for setup. Do not change the RTL."
KIND = {0: "spec", 2: "rtl", 3: "constraints"}
ROLE = {0: "clarify", 2: "rtl", 3: "rtl"}
FAIL = "constants CONST-CLK-01 design.xdc: create_clock -period 8"


@pytest.fixture
def resumed():
    """The state a resume starts from, as the command builds it."""
    run = ROOT / "runs" / f"_pytest_{uuid.uuid4().hex[:8]}"

    def make(stage: int) -> dict:
        r = SimpleNamespace(design=run / str(stage) / "d", run_dir=run / str(stage), run_id="x")
        s = pickup.prepare(ROOT / "designs" / "t1_dimmer_counter", r, {"stage": stage, "kind": KIND[stage]}, ASK)
        return {k: v for k, v in s.items() if k not in ("run_id", "stage", "visits", "carried", "resumed_from")}
    yield make
    shutil.rmtree(run, ignore_errors=True)


def row(n: int, passed: bool, **kw) -> dict:
    return {"n": n, "stage": gr.MACHINE[n].name, "passed": passed, **kw}


def later(state: dict, n: int, history: list, **kw) -> dict:
    """The state of a later visit: the first visit took the note out, as ``node_work`` does."""
    owners = {ROLE[n]: [f"[gate] {FAIL}"]} if n == 2 else {}
    return {**state, "note": "", "owners": owners, "fails": [FAIL], "history": history, **kw}


@pytest.mark.parametrize("n", [0, 2, 3])
def test_the_request_is_there_again_after_a_failed_gate_beside_the_findings(rt, monkeypatch, resumed, n) -> None:   # noqa: F811
    s = resumed(n)
    assert ASK in visit(rt, monkeypatch, n, **s)[ROLE[n]]
    for failed in (1, 2):                                                           # until it passes, not only once
        msg = visit(rt, monkeypatch, n, **later(s, n, [row(n, False)] * failed))[ROLE[n]]
        assert msg.count(ASK) == 1 and FAIL in msg


@pytest.mark.parametrize("n", [2, 3])
def test_the_request_is_gone_once_the_stage_has_passed(rt, monkeypatch, resumed, n) -> None:   # noqa: F811
    s = resumed(n)
    for hist in ([row(n, True)], [row(n, False), row(n, True), row(n + 1, False)]):
        assert ASK not in visit(rt, monkeypatch, n, **later(s, n, hist))[ROLE[n]]
    assert ASK in visit(rt, monkeypatch, n, **later(s, n, [row(n, True, gated=False)]))[ROLE[n]]       # a visit no gate judged is no pass


def test_other_stages_do_not_get_it(rt, monkeypatch, resumed) -> None:   # noqa: F811
    s = resumed(3)
    for n in (1, 4, 5):
        assert ASK not in "".join(visit(rt, monkeypatch, n, **later(s, n, [row(3, False)])).values())
    assert not any(ASK in m for m in visit(rt, monkeypatch, 2, **{**later(s, 2, [row(3, False)])}).values())
    assert ASK in visit(rt, monkeypatch, 3, **later(s, 3, [row(3, False), row(2, True)]))["rtl"]       # back at the entry stage, which has not passed yet


@pytest.mark.parametrize("n", [2, 3])
def test_a_later_note_is_kept_and_leads(rt, monkeypatch, resumed, n) -> None:   # noqa: F811
    edit = "Use 0.2 ns, not 0.3 ns"
    msg = visit(rt, monkeypatch, n, **later(resumed(n), n, [row(n, False)], note=edit, note_role=""))["rtl"]
    assert edit in msg and ASK in msg and msg.index(edit) < msg.index(ASK) and "follow the note above" in msg


def test_a_note_for_another_role_stays_with_that_role(rt, monkeypatch, resumed) -> None:   # noqa: F811
    s = later(resumed(2), 2, [row(2, False)], note="Test the wrap", note_role="tests")
    s["owners"] = {"rtl": ["[lint] x"], "tests": ["[verification] y"]}
    seen = visit(rt, monkeypatch, 2, **s)
    assert "Test the wrap" in seen["tests"] and ASK not in seen["tests"] and ASK in seen["rtl"]


def test_a_run_that_was_not_resumed_says_what_it_said(rt, monkeypatch) -> None:   # noqa: F811
    for n in (2, 3):
        for note in ("", "Use two buttons"):
            msg = visit(rt, monkeypatch, n, fails=[FAIL], owners={"rtl": ["[lint] x"]} if n == 2 else {}, history=[row(n, False)], note=note)["rtl"]
            assert pickup.CARRIED_REQUEST.split("{")[0] not in msg and (not note or note in msg)


def test_the_graph_keeps_the_request() -> None:
    """A key that the state does not declare is dropped by the graph between two nodes."""
    assert "change_request" in gr.State.__annotations__
