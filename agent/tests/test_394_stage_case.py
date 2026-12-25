"""Brief 394: a run can be started again from a kept failing state, several times. Planted: a T1 run whose first simulation fails. Offline: the
model is the scripted stand-in and the tools are the fake runner."""
import json
import shutil
import uuid

import pytest

pytest.importorskip("langgraph")
pytest.importorskip("deepagents")

from agent.core.session import ROOT  # noqa: E402
from agent.graph import run as gr  # noqa: E402
from agent.graph import stage_case as SC  # noqa: E402
from agent.tests.test_episode import FakeRunner, T1, scripted_client  # noqa: E402


def plant(monkeypatch, fail):
    """The first ``fail`` exit checks of stage 1 report one planted failing line."""
    real = gr.exit_check.__wrapped__ if hasattr(gr.exit_check, "__wrapped__") else gr.exit_check
    left = [fail]

    def check(st, ev, *a, **k):
        if st.n == 1 and left[0]:
            left[0] -= 1
            return False, ["architecture: planted, the plan names no block"]
        return real(st, ev, *a, **k)

    check.__wrapped__ = real
    monkeypatch.setattr(gr, "exit_check", check)


@pytest.fixture
def kept(monkeypatch, tmp_path):
    """A finished run whose stage 1 failed once and passed on the repair, moved away as a kept folder."""
    runs = ROOT / "runs" / f"_pytest_{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(gr, "RUNS", runs)
    from flow import hw
    monkeypatch.setattr(hw, "load_board", lambda b: {"cable_serial": "TEST0000"})
    where = {}
    plant(monkeypatch, 1)
    cfg = gr.Config(spec_md=T1 / "spec.md", name="t1_dimmer_counter", interview="off", review="off", stop_after=1)
    rt = gr.new_runtime(cfg, scripted_client([], where), run_id="c394", runner=FakeRunner())
    (rt.design / "spec.md").write_text("A PWM dimmer counter for the board.\n")
    where["design"] = str(rt.design.relative_to(ROOT))
    graph = gr.build_graph(gr.checkpointer_for(rt.run_dir))
    graph.invoke({"run_id": "c394", "stage": 0, "visits": {}, "history": []}, {"configurable": {"thread_id": "c394"}})
    hist = graph.get_state({"configurable": {"thread_id": "c394"}}).values["history"]
    store = tmp_path / "kept"
    store.mkdir()
    shutil.move(str(rt.run_dir), str(store / "c394"))
    case = {"id": "planted-s1", "run_id": "c394", "stage": 1, "visit": 1}
    yield case, store, runs, where, hist
    shutil.rmtree(runs, ignore_errors=True)


def _tree(folder):
    return {str(p.relative_to(folder)): (p.stat().st_size, p.stat().st_mtime_ns) for p in folder.rglob("*") if p.is_file()}


def test_the_planted_run_failed_once_at_stage_1(kept):
    *_, hist = kept
    assert [(h["n"], h["passed"]) for h in hist] == [(0, True), (1, False), (1, True)]


def test_a_case_restores_the_failed_state_and_leaves_the_kept_run_alone(kept):
    case, store, runs, *_ = kept
    before = _tree(store)
    p = SC.prepare(case, [store], runs)
    assert p["files_exact"] and p["failing_lines"] and p["run_dir"] == str(runs / "c394")
    assert _tree(store) == before
    with pytest.raises(SC.CaseError, match="exists"):
        SC.prepare(case, [store], runs)


def test_a_file_changed_after_the_failed_visit_is_put_back(kept):
    case, store, runs, *_ = kept
    late = store / "c394" / "t1_dimmer_counter" / "model.py"
    late.parent.mkdir(exist_ok=True)
    late.write_text("# written after the failed visit\n")
    p = SC.prepare(case, [store], runs)
    restored = runs / "c394" / "t1_dimmer_counter" / "model.py"
    assert p["files_exact"] and (not restored.exists() or "written after" not in restored.read_text())


@pytest.mark.parametrize("fail, passed", [(0, True), (99, False)])
def test_each_repeat_starts_from_the_same_state_and_is_scored(kept, tmp_path, monkeypatch, fail, passed):
    case, store, runs, where, _ = kept
    got = []

    def once(k):
        where["design"] = str((runs / "c394" / "t1_dimmer_counter").relative_to(ROOT))
        plant(monkeypatch, fail)
        got.append(SC.run_once(case, [store], runs, client=scripted_client([], where), runner=FakeRunner()))
        shutil.move(str(runs / "c394"), str(tmp_path / f"r{k}"))

    for k in (1, 2):
        once(k)
    assert [g["passed"] for g in got] == [passed, passed]
    assert got[0]["visits"] == got[1]["visits"] and got[0]["visits"][0] == {"stage": 1, "visit": 2, "passed": passed}
    if passed:
        assert len(got[0]["visits"]) == 1 and got[0]["kind"] is None         # it stops after the case's stage
    else:
        assert got[0]["stop"]


def test_no_repair_step_is_a_refusal_not_a_run(kept):
    case, store, runs, *_ = kept
    with pytest.raises(SC.CaseError, match="no repair step"):
        SC.prepare({**case, "visit": 2}, [store], runs)                     # visit 2 passed
    assert not (runs / "c394").exists()


def test_a_repeat_that_cannot_run_is_a_fault_and_is_not_scored(kept, tmp_path, monkeypatch):
    case, store, runs, *_ = kept

    def boom(*a, **k):
        raise RuntimeError("planted: the sandbox did not start")

    monkeypatch.setattr(gr, "build_graph", boom)
    out = SC.repeat(case, [store], tmp_path / "out", 2, runs_dir=runs, runner=FakeRunner(), client=scripted_client([], {"design": "x"}))
    assert (out["runs"], out["faults"], out["scored"], out["passed"]) == (2, 2, 0, 0)
    assert (tmp_path / "out" / "planted-s1" / "r2").is_dir() and not (runs / "c394").exists()


@pytest.mark.parametrize("cid, first", [("r2-t2_i2c_scanner_r1-s2", (2, 2)), ("r1-p6_glitchfree_mux_r2-s3", (3, 2))])
def test_a_kept_run_of_the_success_rate_rounds_continues_from_its_case(monkeypatch, cid, first):
    """On the build machine only: ``FDA_KEPT_RUNS`` names the folders of kept run folders (``:``-separated). The stand-in model writes
    nothing, so this shows the checkpoint resumes at the case's stage and visit, and nothing about the repair."""
    import os
    from pathlib import Path

    from agent.tests.test_episode import Reply
    roots = [Path(x) for x in os.environ.get("FDA_KEPT_RUNS", "").split(":") if x]
    if not roots:
        pytest.skip("FDA_KEPT_RUNS is not set: the kept run folders stay on the build machine")
    runs = ROOT / "runs" / f"_pytest_{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(gr, "RUNS", runs)
    try:
        got = SC.run_once(SC.catalogue()[cid], roots, runs, client=lambda m, tools=None: Reply("DONE", [], prompt_tokens=10, completion_tokens=1, cost=0.0),
                          runner=FakeRunner(), harness="deepagents")
    finally:
        shutil.rmtree(runs, ignore_errors=True)
    assert got["row"] == SC.catalogue()[cid]["row"] and got["files_exact"] and (got["visits"][0]["stage"], got["visits"][0]["visit"]) == first and got["calls"] >= 1


def test_list_reads_the_committed_catalogue(capsys):
    assert SC.main(["list"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert [x.split()[0] for x in lines] == list(SC.catalogue()) and len(lines) >= 20
    assert all(c["group"] in x and c["kept_outcome"] in x and c["kind"] in x for x, c in zip(lines, SC.catalogue().values()))


def test_a_repeated_visit_number_is_told_apart_by_its_row():
    """Visit numbers start again after a route back: the same (stage, visit) can be two different failures."""
    def saved(*rows):
        return {"history": [{"n": n, "visit": v, "passed": p, "fails": [f]} for n, v, p, f in rows], "branch:to:work": None}
    first = saved((3, 1, False, "first"))
    again = saved((3, 1, False, "first"), (3, 2, True, ""), (3, 1, False, "after the route back"))
    both = [("c2", again), ("c1", first)]                                     # newest first, as the database lists them
    assert SC.pick(both, 3, 1, row=0) == ("c1", first["history"][-1])
    assert SC.pick(both, 3, 1, row=2)[1]["fails"] == ["after the route back"]
    with pytest.raises(SC.CaseError, match="must name its row"):
        SC.pick(both, 3, 1)
    with pytest.raises(SC.CaseError, match="no repair step"):
        SC.pick(both, 3, 1, row=1)


def test_the_catalogue_and_the_probe_agree_on_every_case():
    probes = {p["case"]: p for p in json.loads(SC.CATALOGUE.with_name("probe.json").read_text())}
    cases = SC.catalogue()
    assert {c: (x["kind"], True) for c, x in cases.items()} == {c: (p["kind"], p["files_exact"]) for c, p in probes.items()}
    assert all(isinstance(x["row"], int) for x in cases.values())
