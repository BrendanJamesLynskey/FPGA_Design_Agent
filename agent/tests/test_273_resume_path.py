"""Brief 273: `agent resume` on a design a stage-2 run left behind (the run's own code-only handover), the skill-routing option of
`resume`, and the design-name check at the start of `run` and `resume`. No model, no Vivado."""
from __future__ import annotations

import json
import shutil
import uuid
from pathlib import Path

import pytest
import yaml

from agent import __main__ as M
from agent.graph import document as D
from agent.graph import pickup as P
from flow import handover as H

ROOT = H.ROOT
REC = ROOT / "results" / "68_agent_docs"
C14 = "20261107-005621-8deb"
APPROVAL = {"decision": "approve", "by": "auto", "note": "approved automatically (test)"}


@pytest.fixture
def stage2_run():
    """A recorded run copied under runs/ with every rendering removed: what a run with docs off leaves behind."""
    dst = ROOT / "runs" / f"_pytest_{uuid.uuid4().hex[:8]}"
    shutil.copytree(REC / C14, dst)
    d = dst / "c14_int8_dot_requant"
    for n in ("handover.yaml", "README.md", "AGENT.md"):
        (d / n).unlink(missing_ok=True)
    shutil.rmtree(d / "docs", ignore_errors=True)
    yield dst
    shutil.rmtree(dst, ignore_errors=True)


def _partial(run: Path) -> Path:
    s = json.loads((run / "summary.json").read_text())
    d = run / s["design"]
    D.partial_handover(d, run, run_id=s["run_id"], board="nexys_a7_100t", gates_last=s["gates_last"], stop=s["stop"])
    return d


def test_code_only_handover_is_written_valid_and_marked_partial(stage2_run) -> None:
    d = _partial(stage2_run)
    assert (d / "handover.yaml").is_file() and (d / "AGENT.md").is_file() and (d / "README.md").is_file()
    h = H.load(d)
    assert H._validate(h) == []
    assert h["produced_by"] == "agent" and h["agent_run"]["run_id"] == C14
    assert h["partial"]["missing"] and "documentation off" in h["partial"]["reason"]
    assert "prose" in {g["about"] for g in h["gaps"]}
    assert "Partial handover" in (d / "README.md").read_text()
    assert "WRITE" not in json.dumps(h)
    errs, _ = H.problems(d, h)
    assert errs == [], errs
    # the code-owned facts are the draft's: the gates and the evidence come from the records, nothing typed
    for s, r in h["state"]["gates"].items():
        assert r == "pass" or s in {g["about"] for g in h["gaps"]}


def test_resume_dry_run_accepts_the_code_only_handover(stage2_run, capsys) -> None:
    d = _partial(stage2_run)
    rc = M.main(["resume", str(d), "Rename the internal accumulator signal", "--dry-run"])
    out = json.loads(capsys.readouterr().out)
    assert rc == 0, out
    assert out["errors"] == [] and out["resume"] == "dry run" and out["entry"]["stage"] == 2
    assert out["partial_handover"]["missing"] and "not written" in out["partial_handover"]["note"]


def test_document_node_with_docs_off_writes_the_handover_from_stage_2(monkeypatch) -> None:
    from agent.graph import run as gr
    from agent.tests.request_golden import T1, _Ok
    runs = ROOT / "runs" / f"_pytest_{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(gr, "RUNS", runs)
    try:
        cfg = gr.Config(spec_md=T1 / "spec.md", name="t1_dimmer_counter", docs="off")
        rt = gr.new_runtime(cfg, lambda *a, **k: None, runner=_Ok())
        shutil.copytree(ROOT / "designs" / "t1_dimmer_counter", rt.design, dirs_exist_ok=True)
        for n in ("handover.yaml", "README.md", "AGENT.md"):
            (rt.design / n).unlink(missing_ok=True)
        early = {"run_id": rt.run_id, "stop": "done", "history": [{"n": 1, "stage": "board-and-device-planning", "passed": True, "approval": APPROVAL}]}
        assert gr.node_document(early) == {} and not (rt.design / "handover.yaml").exists()    # before stage 2: none
        late = {"run_id": rt.run_id, "stop": "done", "stage": 2, "history": [{"n": 2, "stage": "rtl-design-creation", "passed": True, "approval": APPROVAL}]}
        assert gr.node_document(late) == {}
        rec = json.loads((rt.run_dir / "handover_partial.json").read_text())
        assert (rt.design / "handover.yaml").is_file(), rec
        assert rec["partial"] is True and H.load(rt.design)["partial"]["missing"]
        before = (rt.design / "handover.yaml").read_text()
        gr.node_document(late)                                                                   # never replaces an existing handover
        assert (rt.design / "handover.yaml").read_text() == before
    finally:
        shutil.rmtree(runs, ignore_errors=True)


def test_partial_marker_is_optional_in_the_schema() -> None:
    h = H.load(ROOT / "designs" / "t1_dimmer_counter")
    assert "partial" not in h and H._validate(h) == []
    h["partial"] = {"reason": "none really", "missing": []}
    assert H._validate(h)                                   # an empty `missing` is refused: the marker must say what is missing


# --- the routing option ---------------------------------------------------------------------------------------------

@pytest.mark.parametrize("flag, want", [([], "off"), (["--skill-routing", "off"], "off"), (["--skill-routing", "router"], "router")])
def test_resume_skill_routing_reaches_the_run_record(flag, want, stage2_run, monkeypatch, capsys) -> None:
    from agent.graph import run as gr
    d = _partial(stage2_run)
    runs = ROOT / "runs" / f"_pytest_{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(gr, "RUNS", runs)
    monkeypatch.setattr("agent.access.require_or_exit", lambda *a, **k: None)
    seen = {}

    def fake_drive(graph, rt, config, state, replies):
        seen["cfg"] = rt.cfg.skill_routing
        return {"status": "stopped"}
    monkeypatch.setattr(M, "_drive", fake_drive)
    monkeypatch.setattr(M, "drive_exit", lambda s: 0)
    try:
        rc = M.main(["resume", str(d), "Rename the internal accumulator signal", *flag])
        assert rc == 0, capsys.readouterr().err[-800:]
        rd = next(p for p in runs.iterdir() if p.is_dir())
        assert seen["cfg"] == want
        assert json.loads((rd / "config.json").read_text())["skill_routing"] == want
        assert json.loads((rd / "resume.json").read_text())["settings"]["skill_routing"] == want
    finally:
        shutil.rmtree(runs, ignore_errors=True)


# --- the name check -------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("name, ok, suggestion", [("ln_a3", True, None), ("a3_9", True, None), ("LN_A3", False, "ln_a3"),
                                                  ("My Design-2", False, "my_design_2"), ("", False, "design")])
def test_design_name_problem(name, ok, suggestion) -> None:
    msg = M.design_name_problem(name)
    assert (msg is None) == ok
    if not ok:
        assert f"'{suggestion}'" in msg and "[a-z0-9_]+" in msg


def test_resume_rejects_a_bad_name_at_the_start(tmp_path, capsys) -> None:
    d = tmp_path / "LN_Block"
    d.mkdir()
    (d / "spec.md").write_text("# x\n")
    assert M.main(["resume", str(d), "change it", "--dry-run"]) == 2
    err = capsys.readouterr().err
    assert "'ln_block'" in err and "not allowed" in err


def test_run_rejects_a_bad_name_at_the_start(tmp_path, capsys, monkeypatch) -> None:
    monkeypatch.setattr("agent.access.require_or_exit", lambda *a, **k: None)
    spec = tmp_path / "spec.md"
    spec.write_text("# x\n")
    with pytest.raises(SystemExit) as e:
        M.main(["run", str(spec), "--name", "BadName"])
    assert e.value.code == 2
    assert "'badname'" in capsys.readouterr().err
