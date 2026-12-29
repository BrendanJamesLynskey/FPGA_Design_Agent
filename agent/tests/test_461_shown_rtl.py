"""Brief 461 through the graph with real Icarus simulations and a scripted stand-in for every model: the four-block pipeline of brief 382 is built, each line
of its page 1 is broken on purpose, and page 2 says what the pipeline's own bench noticed. With the switch off nothing of it is there. No live model, no key.

The simulations need Icarus and cocotb, so the file is named ``*_rtl.py`` (the CI python job ignores those and another job runs this one by name)."""

from __future__ import annotations

import json
import shutil
import uuid

import pytest

pytest.importorskip("langgraph")
pytest.importorskip("deepagents")
pytest.importorskip("cocotb")
if shutil.which("iverilog") is None:
    pytest.skip("needs Icarus", allow_module_level=True)

from agent.core.session import ROOT  # noqa: E402
from agent.graph import customer_pages as cp  # noqa: E402
from agent.graph import fault_step as fs  # noqa: E402
from agent.graph import run as gr  # noqa: E402
from agent.tests.pages_461 import DOUBLED, MOVES, STUBS, WITNESS, Model  # noqa: E402
from agent.tests.test_382_hier_rtl import EX, HierRunner  # noqa: E402
from agent.tests.test_390_judge_rtl import _client, stage2, why  # noqa: E402


@pytest.fixture()
def run(monkeypatch):
    area = ROOT / "runs" / f"_pytest_461_{uuid.uuid4().hex[:8]}"
    area.mkdir(parents=True)

    def go(model: Model, rid: str = "p", **cfg):
        monkeypatch.setattr(gr, "RUNS", area)
        for m in (cp, fs):
            monkeypatch.setattr(m, "_p", lambda n: STUBS[n])
        real = gr.dispatch            # the pin and clock rules of a real board are not what this test is about
        monkeypatch.setattr(gr, "dispatch", lambda s, name, args: {"ok": True, "output": "ok"} if name == "check_constraints" else real(s, name, args))
        (area / "spec.md").write_text((EX / "spec.md").read_text() + "While a result waits to be taken the output word does not change.\n")
        c = gr.Config(spec_md=area / "spec.md", name="hpipe", review="off", stop_after=2, verif_level="V2", no_shell=True, **{"interview": "off", "customer_pages": "on", **cfg})
        client = _client([], fault=None)
        rt = gr.new_runtime(c, client, run_id=rid, runner=HierRunner())
        client.design, client.root = str(rt.design.relative_to(ROOT)), area
        rt.pages_llm = model
        graph = gr.build_graph(gr.checkpointer_for(rt.run_dir), pages=c.customer_pages == "on")
        thread = {"configurable": {"thread_id": rid}, "recursion_limit": 100}
        graph.invoke({"run_id": rid, "stage": 0, "visits": {}, "history": []}, thread)
        return rt, graph, thread
    yield go
    shutil.rmtree(area, ignore_errors=True)


def test_each_line_is_broken_and_the_page_says_what_the_bench_noticed(run):
    rt, graph, thread = run(Model())
    st = graph.get_state(thread).values
    assert stage2(st) == [True] and (st["stop"] == "done" or st["stop"].startswith("stop")), why(st)
    p = json.loads((cp.folder(rt) / "page2.json").read_text())
    assert p["step"]["status"] == "done", p["step"]
    r = {x["id"]: x for x in p["rows"]}
    assert r["L02"]["first"]["mark"] == "yes" and r["L02"]["result"] == "shown: stream"
    assert r["L03"]["first"]["mark"] == r["L03"]["small"]["mark"] == "not shown" and "every test still passed" in r["L03"]["first"]["text"]
    assert r["L04"]["first"]["mark"] == "yes"
    b = json.loads((cp.folder(rt) / "faults/L02/first/bench.json").read_text())             # the failing run behind the yes
    assert b["failed"] == ["stream"] and "results differ" in (cp.folder(rt) / "faults/L02/first/bench.log").read_text()
    assert (rt.design / "rtl" / "scale.sv").read_text() == (EX / "rtl" / "scale.sv").read_text() and not rt.design.joinpath(*fs.WORK).exists()
    assert p["used"]["calls"] == 6 and p["used"]["simulations"] == 1 + 3 * 3
    s = gr.summary(rt, st)["customer_pages"]
    assert s["counts"]["first"] == {"yes": 2, "not shown": 1} and s["signed"] == "not signed by a person"


def test_a_fault_that_shows_nowhere_or_does_not_build_is_not_counted(run):
    same = DOUBLED.replace("{1'b0, s_data}", "{s_data, 1'b0} | 9'd0")
    broken = DOUBLED.replace("{1'b0, s_data};", "{1'b0, s_data;")
    rt, _, _ = run(Model({"fault_L02_first1": same + WITNESS, "fault_L02_first2": broken + WITNESS, "fault_L03_first1": MOVES + "no witness", "fault_L03_first2": MOVES + WITNESS}))
    base = cp.folder(rt) / "faults"
    assert "no difference" in json.loads((base / "L02/first/try1/try.json").read_text())["why"]
    assert "did not build or run" in json.loads((base / "L02/first/try2/try.json").read_text())["why"]
    r = {x["id"]: x for x in json.loads((cp.folder(rt) / "page2.json").read_text())["rows"]}
    assert r["L02"]["first"]["mark"] == "no fault made" and not (base / "L02/first/bench.json").exists() and r["L03"]["first"]["mark"] == "not shown"


def test_a_run_with_a_person_waits_at_page_1_and_goes_on_when_it_is_signed(run):
    from langgraph.types import Command
    rt, graph, thread = run(Model(), interview="on")

    def waits():
        return [i.value for t in graph.get_state(thread).tasks for i in (t.interrupts or [])]
    while waits() and not waits()[0].get("customer_page"):                                # the interview's own questions
        graph.invoke(Command(resume={"answer": "default", "decision": "approve"}), thread)
    w = waits()[0]
    assert w["customer_page"] == 1 and not list((rt.design / "rtl").glob("*.sv"))           # nothing has been built
    graph.invoke(Command(resume={"decision": "edit", "note": "Show the count of bytes in 16 bits."}), thread)
    while waits() and not waits()[0].get("customer_page"):
        graph.invoke(Command(resume={"answer": "default", "decision": "approve"}), thread)
    assert waits(), why(graph.get_state(thread).values)
    assert waits()[0]["customer_page"] == 2 and "Show the count of bytes in 16 bits." in cp.words(rt)[-1]["text"]
    assert not list((rt.design / "rtl").glob("*.sv"))


def test_with_the_switch_off_there_is_no_page_no_call_and_no_new_key(run):
    m = Model()
    rt, graph, thread = run(m, customer_pages="off")
    st = graph.get_state(thread).values
    assert stage2(st) == [True] and m.seen == [] and not cp.folder(rt).exists()
    assert not [k for k in json.loads((rt.run_dir / "config.json").read_text()) if k.startswith("customer_pages")] and "customer_pages" not in gr.summary(rt, st)
