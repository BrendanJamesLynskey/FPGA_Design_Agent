"""Brief 259: ``--soak on`` makes stage 9 write the soak pieces, with no model call; off writes nothing. Offline: every model call is caught at
``run_subagent``. The generator and the signature are in flow/tests/test_259_soak.py."""
from __future__ import annotations

import json
import shutil
import uuid
from pathlib import Path

import pytest

import agent.__main__ as cli
from agent.core.runner import RunResult
from agent.core.session import ROOT
from agent.graph import run as gr

P3 = ROOT / "pilots" / "209" / "p3_crc_engine"


class OkRunner:
    def run(self, kind, argv, cwd, env=None, timeout=600):
        return RunResult(0, f"{kind}: ok", "", 0.0)


def make(monkeypatch, soak: str, board: str = "kr260"):
    runs = ROOT / "runs" / f"_pytest_{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(gr, "RUNS", runs)
    cfg = gr.Config(spec_md=P3 / "spec.md", name="p3_crc_engine", board=board, interview="off", soak=soak)
    rt = gr.new_runtime(cfg, lambda *a, **k: None, runner=OkRunner())
    shutil.copytree(P3 / "run3" / "design", rt.design, dirs_exist_ok=True, ignore=shutil.ignore_patterns("build", "__pycache__", "soak"))
    return rt, runs


def _norm(p, rt, runs):
    return p.replace(runs.name, "RUN").replace(rt.run_id, "ID")


@pytest.fixture
def calls(monkeypatch):
    seen = []
    monkeypatch.setattr(gr, "run_subagent", lambda rt_, role, prompt, allowed=(), repair=False: seen.append((role, repair, prompt)) or {})
    return seen


def test_soak_on_writes_the_pieces_with_no_model_call(monkeypatch, calls):
    rt, runs = make(monkeypatch, "on")
    try:
        gr.node_work({"run_id": rt.run_id, "stage": 9, "visits": {}})
        sk = rt.design / "soak"
        status = json.loads((sk / "status.json").read_text())
        assert status["written"] is True and status["top"] == "crc32_top_soak"
        for f in ("soak_wrap.sv", "crc32_top.sv", "ops.json", "host_soak.py", "SOAK.md"):
            assert (sk / f).is_file(), f
        assert "## SOAK" in (rt.design / "BRINGUP.md").read_text()
        assert (rt.design / "rtl" / "crc32_top.sv").read_text() == (P3 / "run3" / "design" / "rtl" / "crc32_top.sv").read_text()
        ev = [json.loads(l) for l in (rt.run_dir / "trace.jsonl").read_text().splitlines() if '"soak"' in l]
        assert ev and ev[0]["written"] is True
    finally:
        shutil.rmtree(runs, ignore_errors=True)


def test_soak_off_writes_nothing_and_the_requests_are_the_same(monkeypatch, calls):
    rt, runs = make(monkeypatch, "off")
    try:
        gr.node_work({"run_id": rt.run_id, "stage": 9, "visits": {}})
        off_prompts = [_norm(p, rt, runs) for _, _, p in calls]
        assert not (rt.design / "soak").exists()
        assert "## SOAK" not in (rt.design / "BRINGUP.md").read_text()
    finally:
        shutil.rmtree(runs, ignore_errors=True)
    calls.clear()
    rt, runs = make(monkeypatch, "on")
    try:
        gr.node_work({"run_id": rt.run_id, "stage": 9, "visits": {}})
        assert [_norm(p, rt, runs) for _, _, p in calls] == off_prompts               # the model's requests are byte-identical with soak on: no golden changes
    finally:
        shutil.rmtree(runs, ignore_errors=True)


def test_soak_on_a_top_the_generator_does_not_understand_says_why_and_the_run_goes_on(monkeypatch, calls):
    rt, runs = make(monkeypatch, "on")
    try:
        (rt.design / "rtl" / "crc32_top.sv").write_text("module crc32_top(input clk); endmodule\n")
        gr.node_work({"run_id": rt.run_id, "stage": 9, "visits": {}})
        status = json.loads((rt.design / "soak" / "status.json").read_text())
        assert status["written"] is False and "SoakError" in status["why"]
    finally:
        shutil.rmtree(runs, ignore_errors=True)


def test_soak_flag_default_off_and_round_trips():
    ap = cli.build_parser()
    a = ap.parse_args(["run", "x.md"])
    assert a.soak == "off"
    assert ap.parse_args(["run", "x.md", "--soak", "on"]).soak == "on"
    c = {"spec_md": "x.md", "name": "n", "board": "kr260", "interview": "off", "review": "off", "model": "m", "soak": "on"}
    assert cli.config_from_json(c).soak == "on"
    del c["soak"]
    assert cli.config_from_json(c).soak == "off"
