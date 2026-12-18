"""Brief 330 items 1 to 3: the release stamp on every actuals line, the remaining heavy callers wired through flow/call_hints.py, and the slot prefix
set by the callers that take a heavy slot. No model, no Vivado: fake logs, short real subprocesses, static checks of the scripts."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from flow import call_hints as ch

ROOT = Path(__file__).resolve().parents[2]


# ---- 1: release on every actuals line ----------------------------------------------------------------------------------------------
def test_release_has_exactly_tool_agent_sha_agent_dirty(monkeypatch):
    ch._RELEASE_CACHE.clear()
    monkeypatch.setattr(ch, "_tool_version_text", lambda tool, log=None: "Icarus Verilog version 12.0 (stable) ()" if tool == "icarus" else None)
    r = ch.release_info("icarus")
    assert set(r) == {"tool", "agent_sha", "agent_dirty"}
    assert r["tool"] == "iverilog 12.0"
    assert re.fullmatch(r"[0-9a-f]{40}", r["agent_sha"] or "") and isinstance(r["agent_dirty"], bool)


@pytest.mark.parametrize("tool,text,want", [
    ("vivado", "****** Vivado v2026.1 (64-bit)\n  **** SW Build 123 on Mon", "vivado 2026.1"),
    ("vivado", "# Vivado v2025.2 (64-bit)", "vivado 2025.2"),
    ("xsim", "Vivado Simulator v2025.2\nCopyright 1986-2025", "xsim 2025.2"),
    ("verilator", "Verilator 5.036 2025-04-27 rev v5.036", "verilator 5.036"),
    ("icarus", "Icarus Verilog version 12.0 (stable) ()", "iverilog 12.0"),
    ("iverilog", "Icarus Verilog version 13.0 (devel) (s20250103-1)", "iverilog 13.0"),
    ("vivado", "no version here", None),
    ("vivado", None, None),
])
def test_tool_version_parsing(tool, text, want):
    assert ch.parse_tool_version(tool, text) == want


def test_unknown_parts_are_null_never_a_guess(monkeypatch):
    monkeypatch.setattr(ch, "_tool_version_text", lambda tool, log=None: None)
    monkeypatch.setattr(ch, "_git_text", lambda *a: None)
    ch._RELEASE_CACHE.clear()
    assert ch.release_info("nonesuch") == {"tool": None, "agent_sha": None, "agent_dirty": None}


def test_dirty_follows_git_status(monkeypatch):
    monkeypatch.setattr(ch, "_tool_version_text", lambda tool, log=None: None)
    ch._RELEASE_CACHE.clear()
    monkeypatch.setattr(ch, "_git_text", lambda *a: "a" * 40 if a[0] == "rev-parse" else " M flow/x.py\n")
    assert ch.release_info("icarus")["agent_dirty"] is True
    ch._RELEASE_CACHE.clear()
    monkeypatch.setattr(ch, "_git_text", lambda *a: "a" * 40 if a[0] == "rev-parse" else "")
    assert ch.release_info("icarus")["agent_dirty"] is False


def test_release_is_cached_per_process(monkeypatch):
    calls = []
    monkeypatch.setattr(ch, "_tool_version_text", lambda tool, log=None: calls.append(tool) or "Verilator 5.036 2025")
    monkeypatch.setattr(ch, "_git_text", lambda *a: calls.append("git") or "b" * 40)
    ch._RELEASE_CACHE.clear()
    ch.release_info("verilator")
    n = len(calls)
    ch.release_info("verilator")
    assert len(calls) == n


def test_every_actuals_line_carries_release_and_keeps_exit_code_and_ok(tmp_path, monkeypatch):
    monkeypatch.setattr(ch, "_tool_version_text", lambda tool, log=None: "Verilator 5.036 2025")
    ch._RELEASE_CACHE.clear()
    f = tmp_path / "h.jsonl"
    c = ch.begin_call("verilator", "verilator:designs/x:simulate", path=f)
    ch.finish_call(c, exit_code=3, wall_s=2.0, peak_mem_mb=10.0, path=f)
    last = json.loads(f.read_text().splitlines()[-1])
    assert last["event"] == "actuals" and last["exit_code"] == 3 and last["ok"] is False
    assert last["release"]["tool"] == "verilator 5.036" and set(last["release"]) == {"tool", "agent_sha", "agent_dirty"}
    assert "release" not in json.loads(f.read_text().splitlines()[0])             # the hint line is as before


def test_vivado_release_reads_the_log_header_given_to_finish(tmp_path):
    f, state, log = tmp_path / "h.jsonl", tmp_path / "state.json", tmp_path / "vivado.log"
    log.write_text("#-----\n# Vivado v2025.2 (64-bit)\n# SW Build 1\n")
    env = {**os.environ, "FDA_CALL_HINTS": str(f)}
    sh = lambda *a: subprocess.run([sys.executable, "-m", "flow.call_hints", *a], cwd=ROOT, env=env, capture_output=True, text=True)
    assert sh("begin", "--tool", "vivado", "--key", "vivado:designs/x:base:bitstream", "--state", str(state)).returncode == 0
    assert sh("finish", "--state", str(state), "--exit-code", "0", "--wall-s", "5", "--log", str(log)).returncode == 0
    assert json.loads(f.read_text().splitlines()[-1])["release"]["tool"] == "vivado 2025.2"


def test_run_vivado_passes_its_log_to_finish():
    s = (ROOT / "flow" / "run_vivado.sh").read_text()
    assert re.search(r"call_hints finish[^\n]*\\?\n?[^\n]*--log", s)


def test_release_is_documented():
    d = (ROOT / "docs" / "call_hints.md").read_text()
    assert "`release`" in d and "agent_sha" in d and "agent_dirty" in d


# ---- 2: hinted_run, and the callers wired -------------------------------------------------------------------------------------------
def test_hinted_run_writes_hint_and_actuals_and_returns_the_completed_process(tmp_path, monkeypatch):
    f = tmp_path / "h.jsonl"
    monkeypatch.setenv("FDA_CALL_HINTS", str(f))
    p = ch.hinted_run("xsim", "xsim:hil/x:bus", [sys.executable, "-c", "print('hi'); raise SystemExit(4)"], capture_output=True, text=True)
    assert p.returncode == 4 and p.stdout.strip() == "hi"
    ev = [json.loads(l) for l in f.read_text().splitlines()]
    assert [e["event"] for e in ev] == ["hint", "actuals"] and ev[1]["exit_code"] == 4 and ev[1]["key"] == "xsim:hil/x:bus"
    assert ev[1]["actuals"]["wall_s"] is not None and "release" in ev[1]


def test_hinted_run_survives_a_journal_that_cannot_be_written(tmp_path, monkeypatch):
    blocker = tmp_path / "file"
    blocker.write_text("x")
    monkeypatch.setenv("FDA_CALL_HINTS", str(blocker / "sub" / "h.jsonl"))
    assert ch.hinted_run("xsim", "k", [sys.executable, "-c", "pass"]).returncode == 0


def test_hinted_run_with_recording_off_writes_nothing_and_still_runs(monkeypatch):
    monkeypatch.setenv("FDA_CALL_HINTS", os.devnull)
    assert ch.hinted_run("xsim", "k", [sys.executable, "-c", "raise SystemExit(2)"]).returncode == 2


WIRED_SH = ["designs/b56a_gth_serdes/sim/run_xsim.sh", "designs/b96_kr260_10g/rm_gp_itch/sim/xsim_core.sh",
            "designs/b96_kr260_10g/rm_gp_itch/verif/uvm/scripts/run_regress.sh"]
WIRED_PY = ["hil/rp_bus_sim/run_xsim.py", "flow/assurance.py", "flow/power_saif.py"]


@pytest.mark.parametrize("rel", WIRED_SH)
def test_shell_callers_go_through_call_hints_and_are_valid_bash(rel):
    p = ROOT / rel
    assert "flow.call_hints run" in p.read_text(), rel
    assert subprocess.run(["bash", "-n", str(p)], capture_output=True).returncode == 0


@pytest.mark.parametrize("rel", WIRED_PY)
def test_python_callers_go_through_hinted_run(rel):
    t = (ROOT / rel).read_text()
    assert "hinted_run" in t or "flow.call_hints run" in t, rel          # flow/power_saif.py runs nothing itself: its recipe's steps go through the wrapper


def test_a_wired_shell_wrapper_still_runs_the_command_when_call_hints_is_missing():
    s = (ROOT / "designs/b96_kr260_10g/rm_gp_itch/sim/xsim_core.sh").read_text()
    assert re.search(r'\[ -f "[^"]*call_hints\.py" \] \|\| HINT=""', s)


def test_cocotb_runs_from_pytest_are_wrapped_only_when_a_real_journal_is_set(tmp_path, monkeypatch):
    monkeypatch.setenv("FDA_CALL_HINTS", os.devnull)
    assert ch.recording_on() is False
    monkeypatch.setenv("FDA_CALL_HINTS", str(tmp_path / "j.jsonl"))
    assert ch.recording_on() is True
    seen = []
    wrapped = ch.hinted_function("icarus", lambda name, *a, **k: f"icarus:cocotb/{name}:pytest", lambda name, *a, **k: seen.append(name))
    wrapped("b110_x", "top")
    ev = [json.loads(l) for l in (tmp_path / "j.jsonl").read_text().splitlines()]
    assert seen == ["b110_x"] and [e["event"] for e in ev] == ["hint", "actuals"] and ev[1]["key"] == "icarus:cocotb/b110_x:pytest" and ev[1]["ok"] is True


def test_a_failing_cocotb_run_is_recorded_as_failed_and_still_raises(tmp_path, monkeypatch):
    monkeypatch.setenv("FDA_CALL_HINTS", str(tmp_path / "j.jsonl"))
    def boom(name, *a, **k):
        raise AssertionError("bench failed")
    wrapped = ch.hinted_function("icarus", lambda name, *a, **k: f"k:{name}", boom)
    with pytest.raises(AssertionError):
        wrapped("n")
    assert json.loads((tmp_path / "j.jsonl").read_text().splitlines()[-1])["ok"] is False


def test_the_root_conftest_hooks_the_cocotb_funnel():
    s = (ROOT / "conftest.py").read_text()
    assert "recording_on" in s and "cocotb_run" in s and "hinted_function" in s


# ---- 3: FDA_SLOT_PREFIX set by the callers that take a slot ---------------------------------------------------------------------------
def test_slot_prefix_is_the_text_before_the_first_colon():
    assert ch.slot_prefix("330: Vivado impl, 12:00, expected end 13:00") == "330"
    assert ch.slot_prefix("195") == "195"
    assert ch.slot_prefix(None) is None


def test_the_repro_runner_and_the_example_tools_pass_the_prefix_to_the_build():
    r = (ROOT / "agent" / "repro" / "runner.py").read_text()
    t = (ROOT / "agent" / "repro" / "tools.py").read_text()
    assert "FDA_SLOT_PREFIX" in r.split("def run_example")[1] if "def run_example" in r else "FDA_SLOT_PREFIX\": " in r
    assert '"FDA_SLOT_PREFIX": "195"' in t


def test_a_clean_checkout_is_dirty_false_not_null(tmp_path, monkeypatch):
    """CI found this: `git status` of a clean tree prints nothing, which must read as 'not dirty', not as 'unknown'."""
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"}
    sh = lambda *a: subprocess.run(["git", "-C", str(tmp_path), *a], check=True, capture_output=True, env=env)
    sh("init", "-q")
    (tmp_path / "f.txt").write_text("x")
    sh("add", "f.txt")
    sh("commit", "-q", "-m", "c")
    monkeypatch.setattr(ch, "ROOT", tmp_path)
    monkeypatch.setattr(ch, "_tool_version_text", lambda tool, log=None: None)
    ch._RELEASE_CACHE.clear()
    r = ch.release_info("icarus")
    assert re.fullmatch(r"[0-9a-f]{40}", r["agent_sha"]) and r["agent_dirty"] is False
    (tmp_path / "f.txt").write_text("changed")
    ch._RELEASE_CACHE.clear()
    assert ch.release_info("icarus")["agent_dirty"] is True
    ch._RELEASE_CACHE.clear()
