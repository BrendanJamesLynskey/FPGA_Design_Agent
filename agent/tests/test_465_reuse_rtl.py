"""Brief 465: each reusable library block in a small board design of its own (``reuse_designs.py``), by the real graph with real checks: only the model's
replies are scripted. Also one planted fault per block, and a resume and a rewind with ``--reuse on``. The Vivado stages are run by hand (docs/reuse.md).

Icarus and cocotb are needed, so the file is named ``*_rtl.py`` (the CI python job ignores those; the reuse job runs this one by name)."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import uuid

import pytest

pytest.importorskip("langgraph")
pytest.importorskip("deepagents")
pytest.importorskip("cocotb")
if shutil.which("iverilog") is None:
    pytest.skip("needs Icarus", allow_module_level=True)

from langgraph.types import Command  # noqa: E402

from agent.core.runner import LocalRunner  # noqa: E402
from agent.core.security import SecurityError  # noqa: E402
from agent.core.session import ROOT  # noqa: E402
from agent.core.tools import LINT_OFF  # noqa: E402
from agent.graph import reuse as route  # noqa: E402
from agent.graph import run as gr  # noqa: E402
from agent.tests import reuse_designs as rd  # noqa: E402
from agent.tests import test_386_reuse_rtl as t386  # noqa: E402
from flow import reuse  # noqa: E402


def _runner():
    """The real tools; with a Verilator that does not know the flow's own lint options (Ubuntu's 5.020, as in CI) or none, 386's runner, which cans the lint only."""
    v = shutil.which("verilator")
    r = subprocess.run([v, "--lint-only", *LINT_OFF, os.devnull], capture_output=True, text=True) if v else None
    return LocalRunner() if r and "Unknown warning" not in r.stdout + r.stderr else t386.Runner()


@pytest.fixture()
def area(monkeypatch):
    d = ROOT / "runs" / f"_pytest_465_{uuid.uuid4().hex[:8]}"
    d.mkdir(parents=True)
    monkeypatch.setattr(gr, "RUNS", d)
    monkeypatch.setattr(route, "_p", lambda name: t386.STUBS[name])
    yield d
    shutil.rmtree(d, ignore_errors=True)


def _why(st):
    return [(h["n"], h["passed"], h.get("fails")) for h in st["history"]], st.get("stop"), str(st.get("detail"))[-3000:]


@pytest.mark.parametrize("entry", list(rd.DESIGNS))
def test_a_design_with_the_block_passes_stage_2(area, entry):
    rt, graph, lg, seen = rd.start(entry, 2, runner=_runner(), run_id="r")
    st = rd.drive(rt, graph, lg)
    assert [(h["n"], h["passed"]) for h in st["history"]] == [(0, True), (1, True), (2, True)], _why(st)
    res = json.loads((rt.design / route.GATE).read_text())
    assert res["ok"] and [(r["entry"], r["passed"]) for r in res["retests"]] == [(entry, True)], res


# ---- one planted fault a block: each is stopped, and the message names the fault ---------------------------------------------------------------------

def _to_the_gate(area, entry, change=None):
    """Up to the reuse checks, which come before any simulation: the canned runner is enough."""
    rt, graph, lg, seen = rd.start(entry, 2, runner=t386.Runner(), change=change, run_id="r")
    return rt, rd.drive(rt, graph, lg), seen


def test_pipe_reg_an_edited_copy(area):
    def change(role, visit, files):
        if role == "rtl" and visit == 1:                       # past the write tools, which refuse it: as a shell command or a person could
            f = area / "r" / "sumled" / "rtl" / "pipe_reg_slice.sv"
            text = f.read_text()
            f.chmod(0o644)
            f.write_text(text.replace("if (rst) m_valid <= 1'b0;", "if (1'b0) m_valid <= 1'b0;"))
            assert f.read_text() != text
        return files
    _, st, _ = _to_the_gate(area, "pipe_reg", change)
    assert "reuse-digest" in st["stop"] and "pipe_reg_slice.sv" in st["stop"], _why(st)


def test_crc32_step_a_stale_record(area, monkeypatch):
    real = reuse.library_record

    def stale(e):
        rec = json.loads(json.dumps(real(e)))
        if e == "crc32_step":
            rec["files"]["ip_lib/crc32_step/rtl/crc32_step.sv"] = "0" * 64
        return rec
    monkeypatch.setattr(reuse, "library_record", stale)
    rt, st, _ = _to_the_gate(area, "crc32_step")
    assert {h["n"] for h in st["history"]} == {0, 1} and not st["history"][-1]["passed"], _why(st)
    assert any("crc32_step" in f and "stale" in f for h in st["history"] for f in h.get("fails") or []), _why(st)
    assert not (rt.design / reuse.RECORD).exists()


def test_fir_a_parameter_outside_the_record(area):
    def change(role, visit, files):
        return {n: c.replace("parameters: {}", "parameters: {TAPS: 24}") if n == "architecture.yaml" else c for n, c in files.items()}
    rt, st, _ = _to_the_gate(area, "fir", change)
    assert {h["n"] for h in st["history"]} == {0, 1}, _why(st)
    assert any("was not tested at" in f and "TAPS" in f for h in st["history"] for f in h.get("fails") or []), _why(st)


@pytest.fixture()
def switchled(area):
    """The ce_sync design with its copies made, and a place for the build's reports."""
    d = area / "switchled"
    for n, c in rd.files("ce_sync", str(d.relative_to(ROOT))).items():
        (d / n).parent.mkdir(parents=True, exist_ok=True)
        (d / n).write_text(c)
    reuse.apply(d)
    (d / "build" / "base").mkdir(parents=True)
    return d


@pytest.mark.parametrize("have, says", [((0, 1, 2), None), ((1, 2), "false path"), ((0,), "multicycle"), ((), "multicycle"), (None, "wrote no")])
def test_ce_sync_a_missing_timing_exception(switchled, monkeypatch, have, says):
    from types import SimpleNamespace

    from flow.tests.test_465_reuse_exceptions import _of, _table
    monkeypatch.setattr(route, "stage2_gate", lambda rt: {"ok": True, "problems": [], "fatal": False})      # its own tests are 386's
    rt = SimpleNamespace(design=switchled, session=SimpleNamespace(root=ROOT))
    if have is not None:
        (switchled / "build" / "base" / "exceptions_synth.rpt").write_text(_table([_of(["u_sync"])[i] for i in have]))
    assert route.later_gate(rt, {})["ok"], "without a build there is nothing to read"
    res = route.later_gate(rt, {"stages": {"post_synth": {"ran": have is not None}}})
    if says is None:
        assert res["ok"], res
    else:
        assert res["fatal"] and says in route.lines(res)[0] and route.lines(res)[0].startswith("reuse-exceptions: ce_sync"), res


def test_ce_sync_a_failed_build_is_left_to_the_stage(switchled, monkeypatch):
    """No report because the synthesis failed: the stage's own failure, which a role can repair; the run is not stopped."""
    from types import SimpleNamespace
    monkeypatch.setattr(route, "stage2_gate", lambda rt: {"ok": True, "problems": [], "fatal": False})
    rt = SimpleNamespace(design=switchled, session=SimpleNamespace(root=ROOT))
    assert route.later_gate(rt, {"stages": {"post_synth": {"ran": False}}}, passed=False)["ok"]
    assert route.later_gate(rt, {"stages": {"post_synth": {"ran": False}}}, passed=True)["fatal"]


# ---- resume and rewind ------------------------------------------------------------------------------------------------------------------------------

def _start(area, monkeypatch, **cfg):
    """386's small stream design (pipe_reg twice), with its canned lint: what is tested is the graph, not the design."""
    real = gr.dispatch
    monkeypatch.setattr(gr, "dispatch", lambda s, name, args: {"ok": True, "output": "ok"} if name == "check_constraints" else real(s, name, args))
    spec = area / "spec.md"
    spec.write_text((t386.EX / "spec.md").read_text())
    seen, where = [], {}
    make = lambda **kw: gr.new_runtime(gr.Config(**{**dict(spec_md=spec, name="rstream", interview="off", reuse="on", verif_level="V2", no_shell=True), **cfg, **kw}),      # noqa: E731
                                       t386._client(seen, where), run_id="r", runner=t386.Runner())
    rt = make()
    where["design"] = str(rt.design.relative_to(ROOT))
    lg = {"configurable": {"thread_id": "r"}, "recursion_limit": 100}
    return make, rt, gr.build_graph(gr.checkpointer_for(rt.run_dir)), lg, seen


def _frozen(rt) -> bool:
    try:
        rt.session.jail.resolve("rtl/pipe_reg.sv", write=True)
    except SecurityError as e:
        return "frozen" in str(e)
    return False


def _genuine(rt) -> bool:
    return all((rt.design / "rtl" / f).is_file() and (rt.design / "rtl" / f).read_bytes() == (reuse.IP / "pipe_reg" / "rtl" / f).read_bytes()
               for f in ("pipe_reg.sv", "pipe_reg_slice.sv"))


FIRST = {"run_id": "r", "stage": 0, "visits": {}, "history": []}


def test_a_run_paused_at_the_approval_resumes_in_a_new_process(area, monkeypatch):
    """The pause is before the copy is made; the resumed process approves, copies and freezes; a second resume finds the copies frozen already."""
    make, rt, graph, lg, _ = _start(area, monkeypatch, review="on", stop_after=2)
    graph.invoke(FIRST, lg)
    graph.invoke(Command(resume={"decision": "approve"}), lg)                   # stage 0
    assert graph.get_state(lg).values["stage"] == 1 and not (rt.design / reuse.RECORD).exists()
    make()                                                                      # as `agent resume` does: a new runtime on the same folder
    graph = gr.build_graph(gr.checkpointer_for(rt.run_dir))
    graph.invoke(Command(resume={"decision": "approve"}), lg)                   # the architecture: copied in; stage 2 runs and pauses
    st = graph.get_state(lg)
    assert st.values["stage"] == 2 and not st.values.get("fails"), st.values.get("fails")
    rt = make()
    assert _genuine(rt) and _frozen(rt), "the copies are not frozen in the resumed process"
    graph = gr.build_graph(gr.checkpointer_for(rt.run_dir))
    graph.invoke(Command(resume={"decision": "approve"}), lg)
    st = graph.get_state(lg).values
    assert [(h["n"], h["passed"]) for h in st["history"]] == [(0, True), (1, True), (2, True)], _why(st)


@pytest.mark.parametrize("to", [0, 1])
def test_a_rewind_across_the_approval_copies_and_freezes_again(area, monkeypatch, to):
    make, rt, graph, lg, seen = _start(area, monkeypatch, review="on", stop_after=2)
    graph.invoke(FIRST, lg)
    for _ in range(2):
        graph.invoke(Command(resume={"decision": "approve"}), lg)
    assert graph.get_state(lg).values["stage"] == 2 and _genuine(rt)
    graph.invoke(Command(resume={"decision": "rewind", "to": to}), lg)          # from stage 2's review, back across the approval
    st = graph.get_state(lg).values
    assert st["history"][-1]["rewind"] == {**st["history"][-1]["rewind"], "to": to, "verified": True}
    assert st["stage"] == to, _why(st)
    if to == 0:
        assert not (rt.design / reuse.RECORD).exists() and not (rt.design / "rtl" / "pipe_reg.sv").exists(), "a copy outlived the rewind"
        assert rt.session.jail.policy is None, "files that are gone are still frozen"
    for _ in range(3 - to):
        graph.invoke(Command(resume={"decision": "approve"}), lg)
    st = graph.get_state(lg).values
    assert st["history"][-1]["n"] == 2 and st["history"][-1]["passed"], _why(st)
    assert _genuine(rt) and _frozen(rt)
    assert json.loads((rt.design / route.GATE).read_text())["ok"]
