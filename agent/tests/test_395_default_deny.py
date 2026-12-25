"""Brief 395: no rule means no. Every registered tool has a stated effect; a tool without one, and an agent run without its permission
record, are refused. Each refusal is shown with the case beside it that passes."""

from __future__ import annotations

import os
import re
import subprocess
import sys
import uuid
import shutil
from pathlib import Path

import pytest

from agent.core import permissions as P
from agent.core import registry, tools as core_tools  # noqa: F401  (registers the tools)
from agent.core import dispatch
from agent.core.runner import RunResult
from agent.core.security import SecurityError
from agent.core.session import ROOT, Session
from agent.graph import run as gr

T1 = ROOT / "designs" / "t1_dimmer_counter"
STAGE = "rtl-design-creation"

#: every registered tool and what one plain call of it does. A new tool fails this test until its effect is written down here and in
#: agent.core.permissions; docs/effects.md carries the same table
EFFECTS = {
    "read": ("axi_program_check", "check_constraints", "debug_query", "design_analysis", "eye_scan", "gt_plan", "latency_budget",
             "latency_path", "list_files", "read_file", "report", "report_digest", "rw_status", "spec_items"),
    "record": ("bus", "check", "debug_plan", "doc_crossread", "gates", "stage_note"),
    "edit_design_files": ("write_file",),
    "run_simulation": ("axi_simulate", "compile_firmware", "eqy_check", "formal", "lint", "mutate", "oss_synth", "simulate"),
    "run_vivado": ("build", "rw_place_chain", "rw_referee", "rw_relocate_block", "rw_route"),
    "use_knowledge_bank": ("board_constraints", "ip_lookup", "load_skill", "search_docs", "skill_excerpt", "skill_index"),
    "program_board_sram": ("program",),
    "program_board_sram+write_board_register": ("axi_board_run", "bringup"),
    "program_board_sram+read_board": ("debug_capture",),
    "drive_instrument_output": ("drive_instrument",),
}


def test_every_registered_tool_has_its_effect_written_down():
    code = "from agent.core import tools, permissions as P\nfrom agent.core.registry import TOOLS\n" \
           f"for n in sorted(TOOLS): print(n, '+'.join(P.tool_class(n, {{}}, {STAGE!r}) or ('NO-RULE',)))"
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, check=True,
                         env={**os.environ, "FDA_RAPIDWRIGHT": "1"}).stdout       # the optional tools too
    got = dict(line.split() for line in out.splitlines())
    want = {t: effect for effect, names in EFFECTS.items() for t in names}
    assert got == want
    assert set(registry.TOOLS) <= set(want)


class _Runner:
    def __init__(self):
        self.kinds = []

    def run(self, kind, argv, cwd, env=None, timeout=600):
        self.kinds.append(kind)
        return RunResult(0, "", "", 0.0)


@pytest.fixture
def design(tmp_path):
    d = tmp_path / "designs" / T1.name
    shutil.copytree(T1, d, ignore=shutil.ignore_patterns("build"))
    for name in ("boards", "shell", "flow"):
        (tmp_path / name).symlink_to(ROOT / name)
    return d


def _session(design, tmp_path, **kw):
    kw.setdefault("runner", _Runner())
    return Session(design=design, root=tmp_path, board="nexys_a7_100t", stage=STAGE, **kw)


def test_a_tool_without_a_rule_is_refused_and_the_same_tool_with_one_runs(design, tmp_path, monkeypatch):
    fake = registry.Tool(**{**registry.TOOLS["list_files"].__dict__, "name": "planted_tool"})
    monkeypatch.setitem(registry.TOOLS, "planted_tool", fake)
    s = _session(design, tmp_path)
    r = dispatch(s, "planted_tool", {})
    assert r["refused"] and r["rule"] == "no-rule"
    monkeypatch.setitem(P._EXTRA_TOOL_ACTIONS, "planted_tool", ())              # the clean twin: a rule that says it only reads
    assert dispatch(s, "planted_tool", {})["refused"] is False


def test_an_agent_run_without_its_permission_record_is_refused(design, tmp_path):
    for kw in ({"agent_run": True}, {"permissions_run_dir": tmp_path / "no_record"}):
        r = dispatch(_session(design, tmp_path, **kw), "read_file", {"path": "spec.md"})
        assert r["refused"] and r["rule"] == "no-run-policy", kw
    P.Policy(P.DEFAULT_MODE, run_dir=tmp_path / "rd").save()
    (tmp_path / "rd").mkdir(exist_ok=True)
    assert dispatch(_session(design, tmp_path, agent_run=True, permissions_run_dir=tmp_path / "rd"), "read_file", {"path": "spec.md"})["ok"]
    assert dispatch(_session(design, tmp_path), "read_file", {"path": "spec.md"})["ok"]     # a person's own command line, and unit tests


def test_the_switch_restores_the_old_behaviour(design, tmp_path, monkeypatch):
    monkeypatch.setenv(P.DENY_SWITCH, "0")
    assert dispatch(_session(design, tmp_path, agent_run=True), "read_file", {"path": "spec.md"})["ok"]


def test_the_check_tool_launches_nothing_the_run_does_not_permit(design, tmp_path):
    for allowed in (False, True):
        rd = tmp_path / f"rd{allowed}"
        P.Policy("auto", {} if allowed else {"run_simulation": P.DENY}, "test", run_dir=rd).save()
        runner = _Runner()
        s = _session(design, tmp_path, runner=runner, agent_run=True, permissions_run_dir=rd)
        r = dispatch(s, "check", {"names": ["lint"], "scope": "rtl"})
        assert bool(runner.kinds) is allowed, (r, r.get("output"))


def test_the_harnesss_own_file_tools_meet_the_same_permissions(monkeypatch):
    runs = ROOT / "runs" / f"_pytest_{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(gr, "RUNS", runs)
    try:
        rt = gr.new_runtime(gr.Config(spec_md=T1 / "spec.md", name="t1_dimmer_counter", interview="off", review="off", docs="off"),
                            lambda *a, **k: None, runner=_Runner())
        rt.session.stage = STAGE
        backend = gr._jail_backend(rt, "rtl")
        target = rt.design / "rtl" / "planted.sv"
        target.parent.mkdir(parents=True, exist_ok=True)

        def policy(value):
            P.Policy("auto", value, "test", run_dir=rt.run_dir).save()

        policy({"edit_design_files": P.DENY})
        res = backend.write("/rtl/planted.sv", "module planted; endmodule\n")
        assert "edit_design_files" in (res.error or "") and not target.exists()
        target.write_text("old\n")
        assert (backend.edit("/rtl/planted.sv", "old", "new").error or "") and target.read_text() == "old\n"
        if hasattr(backend, "delete"):
            assert backend.delete("/rtl/planted.sv").error and target.exists()
        policy({})
        assert not backend.edit("/rtl/planted.sv", "old", "new").error and target.read_text() == "new\n"
    finally:
        shutil.rmtree(runs, ignore_errors=True)


#: every place a Session is made: "run" = a model drives its tools (it must say so), else why a person or plain code does
SESSIONS = {"agent/graph/run.py": "run", "agent/graph/latency_loop.py": "run", "agent/mcp_server/server.py": "run",
            "agent/core/replay.py": "replays recorded calls, no model", "agent/core/smoke.py": "a person's smoke test, no model",
            "agent/mcp_server/checks.py": "the check server a person connects to their own client", "tools/repair_memory/replay.py": "replay tool"}


def test_every_session_made_in_the_code_is_classed():
    found = {}
    for base in ("agent", "flow", "tools", "debug_core", "project", "hwsw"):
        for f in (ROOT / base).rglob("*.py"):
            rel = str(f.relative_to(ROOT))
            if "/tests/" in rel or rel.startswith("agent/tests"):
                continue
            calls = re.findall(r"(?<![\w.])Session\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*design", f.read_text(errors="replace"))
            if calls:
                found[rel] = f.read_text(errors="replace")
    assert set(found) == set(SESSIONS), "a new place makes a Session: class it here"
    for rel, why in SESSIONS.items():
        if why == "run":
            assert "agent_run=" in found[rel], rel
