"""Brief 282: a tool server reported `pending` in the init record, and what an aborted call cost. Canned stream files (agent/tests/fixtures/cc_282_*.jsonl, shaped like
Claude Code 2.1.321's stream-json); no model, no Vivado, no network."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import textwrap
import time
import uuid
from pathlib import Path

import pytest

from agent.claude_code_arm import arm
from agent.core.runner import RunResult
from agent.core.session import ROOT
from agent.graph import run as gr
from agent.graph.stages import MACHINE
from agent.models import claude_cli

T1 = ROOT / "designs" / "t1_dimmer_counter"
FIX = Path(__file__).parent / "fixtures"


def _fixture(name: str) -> str:
    return (FIX / f"cc_282_{name}.jsonl").read_text()


class Runner:
    def run(self, kind, argv, cwd, env=None, timeout=600):
        return RunResult(0, "ok", "", 0.0)


def _rt(monkeypatch, **cfg_kw):
    runs = ROOT / "runs" / f"_pytest_{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(gr, "RUNS", runs)
    cfg = gr.Config(spec_md=T1 / "spec.md", name="t1_dimmer_counter", harness="claude_code", cc_model="claude-haiku-5-5", **cfg_kw)
    r = gr.new_runtime(cfg, lambda *a, **k: None, runner=Runner())
    (r.design / "spec.yaml").write_text("name: x\n")
    return r, runs


@pytest.fixture
def rt(monkeypatch):
    import shutil
    r, runs = _rt(monkeypatch)
    yield r
    shutil.rmtree(runs, ignore_errors=True)


@pytest.fixture
def rt_allow(monkeypatch):
    import shutil
    r, runs = _rt(monkeypatch, allow_mcp_pending=True)
    yield r
    shutil.rmtree(runs, ignore_errors=True)


def _fake_cli(monkeypatch, name: str, seen: list, cut: bool = True):
    """The watcher replaced by a canned stream. ``cut``: the call is ended at the init line when the abort check fires (as the real watcher does, a poll
    after it); ``cut=False`` keeps what the stream held by then (the case where usage came before the abort)."""
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "fake-token")
    monkeypatch.setattr(arm.shutil, "which", lambda n: "/bin/claude")
    monkeypatch.setattr(arm.subprocess, "run", lambda argv, **kw: subprocess.CompletedProcess(argv, 0, "2.1.321 (Claude Code)\n", ""))

    def fake_watched(argv, **kw):
        seen.append(kw.get("abort_check"))
        text = _fixture(name)
        reason = kw["abort_check"](text) if kw.get("abort_check") else None
        if reason and cut:
            text = text.splitlines()[0] + "\n"
        p = subprocess.CompletedProcess(argv, 0, text, "")
        p.aborted = reason
        return p
    monkeypatch.setattr(claude_cli, "_run_watched", fake_watched)


def _enter(rt, n):
    rt.meter.start_stage(MACHINE[n].limits)
    rt.session.stage = MACHINE[n].name


def _row(rt) -> dict:
    return json.loads((rt.run_dir / "claude_code_calls.jsonl").read_text().splitlines()[0])


# --- what the CLI does with `pending` (the decision, recorded where it is tested) -----------------------------------------------------

def test_the_cli_sends_no_status_event_after_init():
    """Claude Code 2.1.321 maps a server still connecting to `pending` in the init record and writes no later status event for a server: its stream has
    `system` subtypes init, thinking_tokens, status (a compaction / permission-mode status, never a server) and notification. The recorded real
    streams in the repo show the same: one init event, nothing about a server afterwards. So a `pending` that is not allowed stays a fault."""
    for f in (FIX / "cc_real_stream_haiku_clarify.jsonl", *sorted((ROOT / "results" / "b100" / "agent").glob("*/stream.jsonl"))):
        evs = [json.loads(x) for x in f.read_text().splitlines() if x.strip().startswith("{")]
        assert [e["subtype"] for e in evs if e.get("type") == "system" and e.get("subtype") != "thinking_tokens"] == ["init"], f.name
        assert not any("mcp" in str(e.get("subtype", "")) for e in evs if e.get("type") == "system")


# --- the init record -----------------------------------------------------------------------------------------------------------

def test_mcp_fault_pending_default_and_allowed():
    pend = json.loads(_fixture("pending_init").splitlines()[0])
    assert arm.mcp_fault(pend)["status"] == "pending"
    assert arm.mcp_fault(pend, allow_pending=True) is None
    failed = json.loads(_fixture("failed_init_only").splitlines()[0])
    assert arm.mcp_fault(failed, allow_pending=True)["status"] == "failed"          # the setting lets `pending` through, nothing else
    auth = json.loads(_fixture("needs_auth_init").splitlines()[0])
    assert arm.mcp_fault(auth, allow_pending=True)["status"] == "needs-auth"


def test_stream_fault_with_and_without_the_setting():
    text = _fixture("pending_init")
    assert arm._stream_fault(text) == "fda:pending"
    assert arm._stream_fault_allow_pending(text) is None
    assert arm._stream_fault_allow_pending(_fixture("failed_init_only")) == "fda:failed"


def test_pending_message_names_the_cli_version_and_the_hint():
    f = arm.mcp_fault(json.loads(_fixture("pending_init").splitlines()[0]))
    msg = arm.mcp_fault_message(f, "/x/python", "2.1.321 (Claude Code)")
    assert "2.1.321" in msg and "no later status event" in msg and "--allow-mcp-pending" in msg and "doctor" in msg and "not of the design" in msg
    assert "unknown" in arm.mcp_fault_message(f, "/x/python")                       # no version given: says so
    other = arm.mcp_fault_message(arm.mcp_fault(json.loads(_fixture("failed_init_only").splitlines()[0])), "/x/python", "2.1.321")
    assert "--allow-mcp-pending" not in other and "import 'mcp'" in other


# --- a run -----------------------------------------------------------------------------------------------------------------------

def test_pending_stops_by_default_with_nothing_charged(rt, monkeypatch):
    seen: list = []
    _fake_cli(monkeypatch, "pending_init", seen)
    _enter(rt, 0)
    out = gr.node_work({"run_id": rt.run_id, "stage": 0})
    assert out["stop"].startswith("harness fault:") and "'pending'" in out["stop"] and "2.1.321" in out["stop"] and "--allow-mcp-pending" in out["stop"]
    assert out["visits"] == {} and out["stop_detail"]["server_status"] == "pending" and out["stop_detail"]["visits_charged"] == 0
    assert rt.meter.stage["turns"] == 0 and rt.meter.run["tokens"] == 0 and rt.meter.run["usd"] == 0.0
    assert seen[0] is arm._stream_fault


def test_pending_continues_when_allowed_and_is_counted(rt_allow, monkeypatch):
    seen: list = []
    _fake_cli(monkeypatch, "pending_init", seen)
    _enter(rt_allow, 0)
    out = gr.node_work({"run_id": rt_allow.run_id, "stage": 0})
    assert "stop" not in out and out["visits"] == {"0": 1}
    assert rt_allow.meter.stage["turns"] == 2 and seen[0] is arm._stream_fault_allow_pending
    assert "harness_fault" not in _row(rt_allow) and _row(rt_allow)["init"]["mcp_servers"][0]["status"] == "pending"


@pytest.mark.parametrize("name", ["failed_init_then_usage", "needs_auth_init"])
def test_allowed_setting_does_not_hide_failed_or_needs_auth(rt_allow, monkeypatch, name):
    _fake_cli(monkeypatch, name, [])
    _enter(rt_allow, 0)
    out = gr.node_work({"run_id": rt_allow.run_id, "stage": 0})
    assert out["stop"].startswith("harness fault:") and out["visits"] == {}


def test_setting_round_trips_through_config_json():
    from agent import __main__ as M
    cfg = gr.Config(spec_md=T1 / "spec.md", name="d", allow_mcp_pending=True)
    c = {k: str(v) for k, v in __import__("dataclasses").asdict(cfg).items()}
    c["spec_md"], c["name"], c["board"], c["interview"], c["review"], c["model"] = str(T1 / "spec.md"), "d", cfg.board, cfg.interview, cfg.review, cfg.model
    assert M.config_from_json(c).allow_mcp_pending is True
    c["allow_mcp_pending"] = "False"
    assert M.config_from_json(c).allow_mcp_pending is False
    del c["allow_mcp_pending"]                                                       # a config.json from before brief 282
    assert M.config_from_json(c).allow_mcp_pending is False


def test_run_command_has_the_flag():
    from agent import __main__ as M
    ap = M.build_parser() if hasattr(M, "build_parser") else None
    if ap is None:
        pytest.skip("no build_parser")
    assert ap.parse_args(["run", str(T1 / "spec.md"), "--allow-mcp-pending"]).allow_mcp_pending is True
    assert ap.parse_args(["run", str(T1 / "spec.md")]).allow_mcp_pending is False


# --- the real watcher: pending and nothing further -------------------------------------------------------------------------------

def _script(tmp_path: Path, status: str, tail_s: float) -> list[str]:
    init = _fixture("pending_init").splitlines()[0].replace('"pending"', json.dumps(status))
    s = tmp_path / "fake_claude.py"
    s.write_text(textwrap.dedent(f"""
        import json, sys, time
        print({init!r}, flush=True)
        time.sleep({tail_s})
        print(json.dumps({{"type": "result", "subtype": "success"}}), flush=True)
    """))
    return [sys.executable, str(s)]


def test_watcher_stops_at_pending_and_no_further_event(tmp_path):
    t0 = time.monotonic()
    p = claude_cli.run(_script(tmp_path, "pending", 60), cwd=tmp_path, env=dict(os.environ), timeout=120,
                       stdout_file=tmp_path / "live.jsonl", abort_check=arm._stream_fault)
    assert time.monotonic() - t0 < 20 and p.aborted == "fda:pending" and '"result"' not in p.stdout


def test_watcher_lets_a_pending_call_finish_when_allowed(tmp_path):
    p = claude_cli.run(_script(tmp_path, "pending", 0.5), cwd=tmp_path, env=dict(os.environ), timeout=60,
                       stdout_file=tmp_path / "live.jsonl", abort_check=arm._stream_fault_allow_pending)
    assert p.aborted is None and p.returncode == 0 and '"result"' in p.stdout


# --- what an aborted call cost -----------------------------------------------------------------------------------------------------

def test_aborted_usage_from_a_result_event():
    info = arm.parse_stream(_fixture("failed_init_then_usage").splitlines(), None, "clarify")
    u = arm.aborted_usage(info)
    assert u["source"] == "result" and u["tokens"] == {"input": 170, "output": 25} and u["plan_cost_estimate_usd"] == 0.42 and u["why_null"] is None


def test_aborted_usage_from_assistant_events_only():
    u = arm.aborted_usage(arm.parse_stream(_fixture("failed_init_then_assistant").splitlines(), None, "clarify"))
    assert u["source"] == "assistant" and u["tokens"] == {"input": 150, "output": 17} and u["plan_cost_estimate_usd"] is None
    assert "no result event" in u["why_null"]


def test_aborted_usage_is_null_not_zero_without_a_usage_event():
    u = arm.aborted_usage(arm.parse_stream(_fixture("failed_init_only").splitlines(), None, "clarify"))
    assert u["source"] is None and u["tokens"] is None and u["plan_cost_estimate_usd"] is None
    assert "no usage event" in u["why_null"] and "no result event" in u["why_null"]


def test_init_only_abort_records_null_tokens_and_stays_uncharged(rt, monkeypatch):
    _fake_cli(monkeypatch, "failed_init_only", [])
    _enter(rt, 0)
    out = gr.node_work({"run_id": rt.run_id, "stage": 0})
    row = _row(rt)
    assert row["aborted"] is True and row["tokens"] is None and row["plan_cost_estimate_usd"] is None and row["turns"] == 0
    assert row["aborted_usage"]["why_null"] and row["aborted_usage"]["tokens"] is None
    d = out["stop_detail"]
    assert d["aborted"] is True and d["aborted_usage"]["tokens"] is None and d["visits_charged"] == 0
    assert out["visits"] == {} and rt.meter.run["tokens"] == 0 and rt.meter.run["usd"] == 0.0 and rt.meter.stage["turns"] == 0


def test_abort_with_usage_records_tokens_and_cost_but_charges_nothing(rt, monkeypatch):
    _fake_cli(monkeypatch, "failed_init_then_usage", [], cut=False)
    _enter(rt, 0)
    out = gr.node_work({"run_id": rt.run_id, "stage": 0})
    row = _row(rt)
    assert row["aborted"] is True and row["tokens"] == {"input": 170, "output": 25} and row["plan_cost_estimate_usd"] == 0.42 and row["cost_usd"] == "unreported"
    assert row["aborted_usage"]["source"] == "result"
    d = out["stop_detail"]
    assert d["aborted_usage"]["tokens"] == {"input": 170, "output": 25} and d["aborted_usage"]["plan_cost_estimate_usd"] == 0.42
    assert out["visits"] == {} and d["visits_charged"] == 0
    assert rt.meter.run["tokens"] == 0 and rt.meter.run["usd"] == 0.0 and rt.meter.stage["turns"] == 0       # the visit stays uncharged


def test_summary_carries_the_aborted_usage():
    from types import SimpleNamespace as NS
    import tempfile
    d = Path(tempfile.mkdtemp())
    (d / "claude_code_calls.jsonl").write_text("")
    rt = NS(run_id="r", run_dir=d, design=d, cfg=gr.Config(spec_md=T1 / "spec.md", name="d", cc_model="claude-haiku-5-5", harness="claude_code", review="off"),
            meter=NS(run={"tokens": 0, "usd": 0.0, "turns": 0, "seconds": 1.0}, unreported=0), resolver=NS(table=NS(hash="h")))
    detail = {"kind": "harness_fault", "server": "fda", "server_status": "failed", "aborted": True,
              "aborted_usage": {"source": None, "tokens": None, "plan_cost_estimate_usd": None, "why_null": "x"}}
    s = gr.summary(rt, {"history": [], "stop": "harness fault: x", "stop_detail": detail})
    assert s["harness_fault"]["aborted_usage"]["tokens"] is None and s["harness_fault"]["aborted"] is True
