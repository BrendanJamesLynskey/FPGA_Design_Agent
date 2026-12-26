"""Brief 400: an exception while a role is being started ends the run as a fault of our flow, with a summary. The CLI is a small script on PATH;
everything from the graph to the start of the process is the real code, so the planted fault is the kernel refusing a command line."""
from __future__ import annotations

import json
import os
import shutil
import sys
import uuid

import pytest

from agent import __main__ as M
from agent.claude_code_arm import arm
from agent.core.runner import RunResult
from agent.core.session import ROOT
from agent.graph import role_start
from agent.graph import run as gr

T1 = ROOT / "designs" / "t1_dimmer_counter"
STREAM = [{"type": "system", "subtype": "init", "mcp_servers": [{"name": "fda", "status": "connected"}]},
          {"type": "assistant", "message": {"id": "m1", "model": "claude-haiku-5-5", "usage": {"input_tokens": 10, "output_tokens": 3}, "content": []}},
          {"type": "result", "subtype": "success", "is_error": False, "num_turns": 1, "total_cost_usd": 0.0, "result": "DONE"}]


class Runner:
    def run(self, kind, argv, cwd, env=None, timeout=600):
        return RunResult(0, "ok", "", 0.0)


@pytest.fixture
def start(monkeypatch, tmp_path):
    cli = tmp_path / "claude"
    lines = "".join(json.dumps(e) + "\n" for e in STREAM)
    cli.write_text(f"#!{sys.executable}\nimport sys\nprint('{arm.ACCEPTED_CLI[0]} (Claude Code)' if '--version' in sys.argv else {lines!r}, end='')\n")
    cli.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "fake-token")
    runs = ROOT / "runs" / f"_pytest_{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(gr, "RUNS", runs)

    def go():
        cfg = gr.Config(spec_md=T1 / "spec.md", name="t1_dimmer_counter", harness="claude_code", cc_model="claude-haiku-5-5", interview="off",
                        review="off", stop_after=0)
        rt = gr.new_runtime(cfg, lambda *a, **k: None, runner=Runner())
        graph = gr.build_graph(gr.checkpointer_for(rt.run_dir))
        out = M._drive(graph, rt, {"configurable": {"thread_id": rt.run_id}}, {"run_id": rt.run_id, "stage": 0, "visits": {}, "history": []}, [])
        return rt, out
    yield go
    shutil.rmtree(runs, ignore_errors=True)


def _saved(rt) -> dict:
    return json.loads((rt.run_dir / "summary.json").read_text())


def test_a_command_line_the_kernel_refuses_ends_the_run_with_a_summary(start, monkeypatch):
    # the system prompt stays an argument of the command, and one argument of 131,072 bytes or more is refused
    monkeypatch.setattr(gr, "PROMPTS", {"clarify": "SECRET-WORDING " + "x" * 140_000})
    rt, out = start()
    s = _saved(rt)
    assert s["failure"]["kind"] == "our_flow" and s["failure"]["rule"] == "typed", s["failure"]
    assert s["stop"].startswith("harness fault: the clarify role of stage 0 could not be started (OSError: Argument list too long)")
    assert s["stop_detail"]["cause"] == "role_start" and s["harness_fault"] == s["stop_detail"] and not s["clean_stop"]
    assert "summary_incomplete" not in s and "SECRET-WORDING" not in json.dumps(s)
    assert M.exit_status(out) == M.EXIT_HARNESS_FAULT != 0


def test_a_fault_before_the_command_is_built_is_recorded_too(start, monkeypatch):
    def broken(*a, **k):
        raise KeyError("planted")
    monkeypatch.setattr(gr, "subagent_plan", broken)
    rt, _ = start()
    s = _saved(rt)
    assert s["failure"]["kind"] == "our_flow" and "(KeyError)" in s["stop"], s["stop"]


def test_the_record_is_written_when_the_full_summary_cannot_be_built(start, monkeypatch):
    monkeypatch.setattr(gr, "subagent_plan", lambda *a, **k: {}["gone"])
    monkeypatch.setattr(gr, "summary", lambda *a, **k: 1 / 0)
    rt, _ = start()
    s = _saved(rt)
    assert s["summary_incomplete"] == "ZeroDivisionError" and s["failure"]["kind"] == "our_flow"


def test_twin_a_normal_start(start):
    rt, out = start()
    s = _saved(rt)
    assert "role_start" not in json.dumps(s["stop_detail"]) and not (s["stop"] or "").startswith("harness fault:")
    assert (s["failure"]["kind"] or "") != "our_flow" and (rt.run_dir / "claude_code_calls.jsonl").is_file()


def test_twin_what_is_raised_after_the_launch_is_not_marked(start, monkeypatch):
    def broken(*a, **k):
        raise RuntimeError("planted after the call")
    monkeypatch.setattr(arm, "parse_stream", broken)
    with pytest.raises(RuntimeError) as e:
        start()
    assert not role_start.marked(e.value)
