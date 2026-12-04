"""Brief 280: a run stops at once when the Claude Code arm's tool server does not start; doctor checks the tool server's Python and `.venv`;
`resume --name`; `agent records`. No model, no Vivado, no network (the CLI is replaced by a canned stream or a small script)."""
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

from agent import __main__ as M
from agent import newcomer
from agent import records as REC
from agent.claude_code_arm import arm
from agent.core.runner import RunResult
from agent.core.session import ROOT
from agent.graph import run as gr
from agent.graph.stages import MACHINE
from agent.models import claude_cli

T1 = ROOT / "designs" / "t1_dimmer_counter"


def _init(status: str, error: str | None = None) -> dict:
    s = {"name": "fda", "status": status, **({"error": error} if error else {})}
    return {"type": "system", "subtype": "init", "tools": ["mcp__fda__read_file"], "mcp_servers": [s], "model": "claude-haiku-5-5",
            "slash_commands": [], "skills": [], "plugins": [], "agents": [], "claude_code_version": "2.1.316"}


def _stream(status: str) -> str:
    ev = [_init(status),
          {"type": "assistant", "message": {"id": "m1", "model": "claude-haiku-5-5", "usage": {"input_tokens": 10, "output_tokens": 3}, "content": []}},
          {"type": "result", "subtype": "success", "is_error": False, "num_turns": 2, "total_cost_usd": 0.5, "result": "DONE"}]
    return "\n".join(json.dumps(e) for e in ev)


class Runner:
    def run(self, kind, argv, cwd, env=None, timeout=600):
        return RunResult(0, "ok", "", 0.0)


@pytest.fixture
def rt(monkeypatch):
    runs = ROOT / "runs" / f"_pytest_{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(gr, "RUNS", runs)
    cfg = gr.Config(spec_md=T1 / "spec.md", name="t1_dimmer_counter", harness="claude_code", cc_model="claude-haiku-5-5")
    r = gr.new_runtime(cfg, lambda *a, **k: None, runner=Runner())
    (r.design / "spec.yaml").write_text("name: x\n")
    yield r
    import shutil
    shutil.rmtree(runs, ignore_errors=True)


def _fake_cli(monkeypatch, status: str, seen: list):
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "fake-token")
    monkeypatch.setattr(arm.shutil, "which", lambda n: "/bin/claude")
    monkeypatch.setattr(arm.subprocess, "run", lambda argv, **kw: subprocess.CompletedProcess(argv, 0, "2.1.316 (Claude Code)\n", ""))

    def fake_watched(argv, **kw):
        seen.append(kw.get("abort_check"))
        text = _stream(status)
        reason = kw["abort_check"](text) if kw.get("abort_check") else None
        if reason:                                          # what the real watcher does: the call is cut at the init event
            text = text.splitlines()[0]
        p = subprocess.CompletedProcess(argv, 0, text, "")
        p.aborted = reason
        return p
    monkeypatch.setattr(claude_cli, "_run_watched", fake_watched)


def _enter(rt, n):
    rt.meter.start_stage(MACHINE[n].limits)
    rt.session.stage = MACHINE[n].name


# --- the init record -----------------------------------------------------------------------------------------------------

def test_mcp_fault_connected_none_failed_named():
    assert arm.mcp_fault(_init("connected")) is None
    assert arm.mcp_fault(None) is None and arm.mcp_fault({"type": "system"}) is None
    f = arm.mcp_fault(_init("failed", "No module named 'mcp'"))
    assert f["server"] == "fda" and f["status"] == "failed" and "mcp" in f["error"]
    assert arm.mcp_fault(_init("pending"))["status"] == "pending"          # anything but connected
    msg = arm.mcp_fault_message(f, "/x/python")
    assert "'fda'" in msg and "'failed'" in msg and "/x/python" in msg and "import 'mcp'" in msg and "not of the design" in msg


def test_stream_fault_reads_the_init_event_only():
    assert arm._stream_fault(_stream("connected")) is None
    assert arm._stream_fault(_stream("failed")) == "fda:failed"
    assert arm._stream_fault('{"type": "system", "subtype": "init", "mcp_ser') is None        # a half line: wait for the rest
    assert arm._stream_fault("") is None


# --- a run: connected continues, failed stops with nothing charged -------------------------------------------------------------

def test_connected_server_continues_and_counts(rt, monkeypatch):
    seen: list = []
    _fake_cli(monkeypatch, "connected", seen)
    _enter(rt, 0)
    out = gr.node_work({"run_id": rt.run_id, "stage": 0})
    assert "stop" not in out and out["visits"] == {"0": 1}
    assert rt.meter.stage["turns"] == 2 and seen and seen[0] is arm._stream_fault


def test_failed_server_stops_at_once_with_zero_visits_charged(rt, monkeypatch):
    seen: list = []
    _fake_cli(monkeypatch, "failed", seen)
    _enter(rt, 0)
    out = gr.node_work({"run_id": rt.run_id, "stage": 0})
    assert out["stop"].startswith("harness fault:") and "'fda'" in out["stop"] and "'failed'" in out["stop"]
    assert out["visits"] == {}                                             # the visit was not counted
    d = out["stop_detail"]
    assert d["kind"] == "harness_fault" and d["server"] == "fda" and d["server_status"] == "failed" and d["visits_charged"] == 0
    assert rt.meter.stage["turns"] == 0 and rt.meter.run["tokens"] == 0 and rt.meter.run["usd"] == 0.0     # nothing charged
    assert not (rt.design / "spec.yaml.new").exists()
    row = json.loads((rt.run_dir / "claude_code_calls.jsonl").read_text().splitlines()[0])
    assert row["harness_fault"]["status"] == "failed" and row["turns"] == 0
    assert len(list((rt.run_dir / "claude_code").glob("*.jsonl"))) == 1       # one call only: no second visit
    assert M.exit_status({"stop": out["stop"]}) == M.EXIT_HARNESS_FAULT != 0


def test_summary_records_the_harness_fault(tmp_path):
    from types import SimpleNamespace as NS
    (tmp_path / "claude_code_calls.jsonl").write_text("")
    rt = NS(run_id="r", run_dir=tmp_path, design=tmp_path, cfg=gr.Config(spec_md=T1 / "spec.md", name="d", cc_model="claude-haiku-5-5",
            harness="claude_code", review="off"), meter=NS(run={"tokens": 0, "usd": 0.0, "turns": 0, "seconds": 1.0}, unreported=0),
            resolver=NS(table=NS(hash="h")))
    detail = {"kind": "harness_fault", "server": "fda", "server_status": "failed"}
    s = gr.summary(rt, {"history": [], "stop": "harness fault: x", "stop_detail": detail})
    assert s["harness_fault"] == detail and s["clean_stop"] is False
    assert gr.summary(rt, {"history": [], "stop": "done"})["harness_fault"] is None


def test_harness_fault_is_an_arm_block_and_wins_the_lane_order():
    from agent.graph.lanes import first_error
    assert issubclass(gr.HarnessFault, gr.ArmBlocked)
    a, b = gr.ArmBlocked("x"), gr.HarnessFault("y")
    assert first_error({"1": {"error": a}, "2": {"error": b}}) is b


# --- the real watcher on a small script (no claude) ------------------------------------------------------------------------

def _script(tmp_path: Path, status: str, tail_s: float) -> list[str]:
    s = tmp_path / "fake_claude.py"
    s.write_text(textwrap.dedent(f"""
        import json, sys, time
        print(json.dumps({_init(status)!r}), flush=True)
        time.sleep({tail_s})
        print(json.dumps({{"type": "result", "subtype": "success"}}), flush=True)
    """))
    return [sys.executable, str(s)]


def test_watcher_kills_the_call_at_the_failed_init(tmp_path):
    t0 = time.monotonic()
    p = claude_cli.run(_script(tmp_path, "failed", 60), cwd=tmp_path, env=dict(os.environ), timeout=120,
                       stdout_file=tmp_path / "live.jsonl", abort_check=arm._stream_fault)
    assert time.monotonic() - t0 < 20 and p.aborted == "fda:failed"
    assert '"result"' not in p.stdout and arm.mcp_fault(json.loads(p.stdout.splitlines()[0]))


def test_watcher_lets_a_connected_call_finish(tmp_path):
    p = claude_cli.run(_script(tmp_path, "connected", 0.5), cwd=tmp_path, env=dict(os.environ), timeout=60,
                       stdout_file=tmp_path / "live.jsonl", abort_check=arm._stream_fault)
    assert p.aborted is None and p.returncode == 0 and '"result"' in p.stdout


def test_watcher_still_times_out(tmp_path):
    with pytest.raises(subprocess.TimeoutExpired):
        claude_cli.run(_script(tmp_path, "connected", 60), cwd=tmp_path, env=dict(os.environ), timeout=2,
                       stdout_file=tmp_path / "live.jsonl", abort_check=arm._stream_fault)


# --- doctor ----------------------------------------------------------------------------------------------------------------------

def test_venv_problem_cases(tmp_path):
    assert newcomer.venv_problem(tmp_path) is None                                   # absent
    (tmp_path / ".venv").symlink_to(tmp_path / "nowhere")
    assert "does not exist" in newcomer.venv_problem(tmp_path)
    (tmp_path / ".venv").unlink()
    (tmp_path / ".venv").symlink_to(".venv")                                          # a link to itself
    assert "itself or loops" in newcomer.venv_problem(tmp_path)
    (tmp_path / ".venv").unlink()
    (tmp_path / "other").mkdir()
    (tmp_path / ".venv").symlink_to(tmp_path / "other")                               # exists, but no Python
    assert "no bin/python" in newcomer.venv_problem(tmp_path)
    (tmp_path / "other" / "bin").mkdir()
    (tmp_path / "other" / "bin" / "python").write_text("")
    assert newcomer.venv_problem(tmp_path) is None


def test_doctor_checks_the_tool_server_python(tmp_path):
    ok = newcomer.tool_server_checks(runner=lambda *a, **k: subprocess.CompletedProcess(a, 0, "", ""), root=tmp_path)
    assert [c.id for c in ok] == ["tool_server_python", "venv_link"] and all(c.ok for c in ok)
    bad = newcomer.tool_server_checks(runner=lambda *a, **k: subprocess.CompletedProcess(
        a, 1, "", "Traceback\nModuleNotFoundError: No module named 'mcp'"), root=tmp_path)
    assert bad[0].ok is False and bad[0].level == "required" and "No module named 'mcp'" in bad[0].detail and "harness fault" in bad[0].fix
    (tmp_path / ".venv").symlink_to(".venv")
    assert newcomer.tool_server_checks(runner=lambda *a, **k: subprocess.CompletedProcess(a, 0, "", ""), root=tmp_path)[1].ok is False


def test_doctor_main_reports_and_fails_on_a_broken_tool_server(capsys, monkeypatch):
    monkeypatch.setattr(newcomer, "tool_server_checks", lambda **k: [newcomer.Check("tool_server_python", "required", False, "x cannot import mcp", "fix")])
    assert newcomer.doctor_main(["--no-probe"]) == 1
    assert "tool_server_python" in capsys.readouterr().out


def test_the_real_interpreter_passes_the_tool_server_check():
    c = newcomer.tool_server_checks(probe=True)[0]
    assert c.ok, c.detail


# --- resume --name ---------------------------------------------------------------------------------------------------------------

def test_resume_name_is_validated_with_design_name_problem(tmp_path, capsys):
    d = tmp_path / "good_name"
    d.mkdir()
    (d / "spec.md").write_text("# x\n")
    assert M.main(["resume", str(d), "change it", "--dry-run", "--name", "Bad Name"]) == 2
    err = capsys.readouterr().err
    assert "'bad_name'" in err and "not allowed" in err


def test_resume_name_stands_in_for_a_bad_directory_name(tmp_path, capsys, monkeypatch):
    """With a valid --name the directory's own (bad) name is no longer refused and the name reaches the run's Config."""
    from agent.graph import pickup
    d = tmp_path / "Bad-Dir"
    d.mkdir()
    (d / "spec.md").write_text("# x\n")
    (d / "handover.yaml").write_text("x: 1\n")
    assert M.main(["resume", str(d), "fix a bug in the rtl", "--dry-run"]) == 2
    assert "not allowed" in capsys.readouterr().err
    seen = {}

    def stop(ddir):
        seen["loaded"] = ddir
        raise pickup.PickupError("stop here (the name check is behind us)")
    monkeypatch.setattr(pickup, "load", stop)
    assert M.main(["resume", str(d), "fix a bug in the rtl", "--dry-run", "--name", "c14_renamed"]) == 2
    err = capsys.readouterr().err
    assert "stop here" in err and "not allowed" not in err and seen["loaded"] == d.resolve()


def test_resume_name_with_a_run_id_is_refused(capsys):
    assert M.main(["resume", "20990101-000000-abcd", "--name", "x"]) == 2
    assert "applies to `resume <design-dir>`" in capsys.readouterr().err


def test_resume_help_lists_name(capsys):
    with pytest.raises(SystemExit):
        M.main(["resume", "--help"])
    assert "--name" in capsys.readouterr().out


# --- records ---------------------------------------------------------------------------------------------------------------------

def _fake_run(tmp_path: Path) -> Path:
    run = tmp_path / "20261204-000000-aaaa"
    d = run / "dsg"
    (d / "build").mkdir(parents=True)
    (run / "summary.json").write_text(json.dumps({"design": "dsg", "stop": "done"}))
    (run / "resume.json").write_text("{}")
    (run / "role_usage.jsonl").write_text('{"role": "clarify"}\n')
    rows = [{"t": 1.0, "event": "access", "entry": "x"},
            {"t": 1794233420.258, "tool": "read_file", "arguments": {"path": "docs/change_inputs/note.md"}, "stage": "clarify", "role": "clarify", "ok": True, "refused": False, "result_summary": "SECRET TEXT"},
            {"t": 1794233421.0, "tool": "read_file", "arguments": {"path": "/docs/change_inputs/note.md"}, "stage": "rtl-design-creation", "role": "rtl", "ok": True},
            {"t": 1794233422.0, "tool": "read_file", "arguments": {"path": "rtl/top.sv"}, "stage": "rtl-design-creation", "role": "rtl", "ok": True},
            {"t": 1794233423.0, "tool": "write_file", "arguments": {"path": "note.md", "content": "PRIVATE"}, "stage": "rtl-design-creation", "role": "rtl", "ok": False, "refused": True, "rule": "path-jail"},
            {"t": 1794233424.0, "tool": "lint", "arguments": {}, "stage": "rtl-design-creation", "role": "rtl", "ok": True}]
    (d / "build" / "audit.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    return run


def test_records_extract_filters_to_named_files_and_keeps_no_content(tmp_path):
    run = _fake_run(tmp_path)
    out = tmp_path / "out"
    m = REC.extract(run, out, ["docs/change_inputs/note.md", "note.md"])
    assert (out / "summary.json").is_file() and (out / "resume.json").is_file() and (out / "role_usage.jsonl").is_file()
    rows = [json.loads(x) for x in (out / "tool_audit.jsonl").read_text().splitlines()]
    assert [(r["role"], r["tool"], r["outcome"]) for r in rows] == [
        ("clarify", "read_file", "ok"), ("rtl", "read_file", "ok"), ("rtl", "write_file", "refused")]
    assert rows[0]["time_utc"].endswith("Z") and rows[2]["rule"] == "path-jail"
    text = (out / "tool_audit.jsonl").read_text()
    assert "SECRET" not in text and "PRIVATE" not in text and "content" not in text
    assert m["audit_tool_calls"] == 5 and m["rows_kept"] == 3 and m["audit_found"]
    counts = json.loads((out / "audit_counts.json").read_text())
    assert counts["rtl"]["docs/change_inputs/note.md"] == {"read_file:ok": 1} and counts["clarify"]["docs/change_inputs/note.md"] == {"read_file:ok": 1}
    assert len(m["sources_sha256"]) == 4


def test_records_without_a_filter_keeps_every_tool_call_and_bare_names_match(tmp_path):
    run = _fake_run(tmp_path)
    assert REC.extract(run, tmp_path / "a")["rows_kept"] == 5
    assert REC.extract(run, tmp_path / "b", ["note.md"])["rows_kept"] == 3                 # a bare name matches the last path element
    assert REC.path_matches("./a/b.sv", ["a/b.sv"]) and not REC.path_matches("a/b.sv", ["c.sv"])


def test_records_command_and_missing_run(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr("agent.access.require_or_exit", lambda *a, **k: None)
    run = _fake_run(tmp_path)
    ff = tmp_path / "files.txt"
    ff.write_text("# the brief's files\nrtl/top.sv\n")
    assert M.main(["records", str(run), "--out", str(tmp_path / "o"), "--files-from", str(ff)]) == 0
    assert json.loads(capsys.readouterr().out)["rows_kept"] == 1
    assert M.main(["records", str(tmp_path / "nope"), "--out", str(tmp_path / "o2")]) == 2


def test_records_on_a_recorded_run(tmp_path):
    """A recorded audit log (results/b100/agent/a, a real agent run) under a recorded summary: every tool call is kept, and the per-role
    counts add up to the number of calls."""
    src = ROOT / "results" / "b100" / "agent" / "a" / "audit.jsonl"
    run = tmp_path / "run"
    (run / "dsg" / "build").mkdir(parents=True)
    (run / "dsg" / "build" / "audit.jsonl").write_text(src.read_text())
    (run / "summary.json").write_text(json.dumps({"design": "dsg"}))
    m = REC.extract(run, tmp_path / "o")
    n = sum(1 for x in src.read_text().splitlines() if "tool" in json.loads(x))
    assert m["audit_tool_calls"] == n > 0 and m["rows_kept"] == n
    counts = json.loads((tmp_path / "o" / "audit_counts.json").read_text())
    assert sum(v for role in counts.values() for f in role.values() for v in f.values()) == n
    assert '"arguments":' not in (tmp_path / "o" / "tool_audit.jsonl").read_text()
