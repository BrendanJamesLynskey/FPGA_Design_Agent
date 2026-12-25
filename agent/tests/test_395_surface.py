"""Brief 395: what each role is really offered, on both harnesses, without a model.

The role call is made as the graph makes it (``run_role``). On Deep Agents a stand-in model records the tools it is bound to; on the Claude
Code arm the tool server that arm would configure is started as its own process and asked for its list. A tool that stops being registered,
loses its schema or is dropped on the way makes the list wrong here, before a paid run finds it."""

from __future__ import annotations

import shutil
import sys
import uuid

import pytest

from agent.core.runner import RunResult
from agent.core.session import ROOT
from agent.graph import run as gr
from agent.graph.stages import MACHINE

T1 = ROOT / "designs" / "t1_dimmer_counter"

#: what the Deep Agents library adds to every role: its own file tools over the role's file backend, and ``task``
BUILTINS = {"delete", "edit_file", "glob", "grep", "ls", "read_file", "task", "write_file"}
#: (stage, role) -> the tools of ours the role is offered (the Claude Code arm's server lists exactly these)
OFFERED: dict[tuple[int, str], set[str]] = {
    (0, 'clarify'): {"list_files", "load_skill", "read_file", "search_docs", "write_file"},
    (1, 'rtl'): {"board_constraints", "check", "check_constraints", "gates", "gt_plan", "ip_lookup", "list_files", "load_skill", "read_file", "search_docs", "write_file"},
    (2, 'model'): {"read_file", "write_file"},
    (2, 'tests'): {"formal", "list_files", "load_skill", "read_file", "search_docs", "spec_items", "write_file"},
    (2, 'rtl'): {"check", "formal", "gates", "gt_plan", "lint", "list_files", "load_skill", "read_file", "search_docs", "simulate", "write_file"},
    (3, 'rtl'): {"board_constraints", "build", "check", "check_constraints", "gates", "gt_plan", "list_files", "load_skill", "read_file", "report", "search_docs", "write_file"},
    (4, 'rtl'): {"build", "check", "gates", "list_files", "load_skill", "read_file", "report", "search_docs", "write_file"},
    (5, 'rtl'): {"build", "check", "gates", "list_files", "load_skill", "read_file", "report", "search_docs", "write_file"},
    (6, 'rtl'): {"build", "check", "gates", "list_files", "load_skill", "read_file", "report", "search_docs", "write_file"},
    (7, 'rtl'): {"build", "check", "gates", "list_files", "load_skill", "read_file", "report", "search_docs", "write_file"},
    (8, 'rtl'): {"build", "check", "gates", "list_files", "load_skill", "read_file", "report", "search_docs", "write_file"},
    (9, 'rtl'): {"build", "check", "gates", "list_files", "load_skill", "read_file", "report", "search_docs", "write_file"},
    (9, 'tests'): {"gates", "list_files", "load_skill", "read_file", "search_docs", "write_file"},
}
#: (stage, role) -> the tools of ours a Deep Agents role is given, each as ``fda_<name>`` beside the library's own
DEEP: dict[tuple[int, str], set[str]] = {
    (0, 'clarify'): {"load_skill", "search_docs"},
    (1, 'rtl'): {"board_constraints", "check", "check_constraints", "gates", "gt_plan", "ip_lookup", "list_files", "load_skill", "read_file", "search_docs"},
    (2, 'model'): set(),
    (2, 'tests'): {"formal", "load_skill", "search_docs", "spec_items"},
    (2, 'rtl'): {"check", "formal", "gates", "gt_plan", "lint", "list_files", "load_skill", "read_file", "search_docs", "simulate"},
    (3, 'rtl'): {"board_constraints", "build", "check", "check_constraints", "gates", "gt_plan", "list_files", "load_skill", "read_file", "report", "search_docs"},
    (4, 'rtl'): {"build", "check", "gates", "list_files", "load_skill", "read_file", "report", "search_docs"},
    (5, 'rtl'): {"build", "check", "gates", "list_files", "load_skill", "read_file", "report", "search_docs"},
    (6, 'rtl'): {"build", "check", "gates", "list_files", "load_skill", "read_file", "report", "search_docs"},
    (7, 'rtl'): {"build", "check", "gates", "list_files", "load_skill", "read_file", "report", "search_docs"},
    (8, 'rtl'): {"build", "check", "gates", "list_files", "load_skill", "read_file", "report", "search_docs"},
    (9, 'rtl'): {"build", "check", "gates", "list_files", "load_skill", "read_file", "report", "search_docs"},
    (9, 'tests'): {"gates", "load_skill", "search_docs"},
}
CASES = [(0, "clarify"), (1, "rtl"), (2, "model"), (2, "tests"), (2, "rtl"), (3, "rtl"), (4, "rtl"), (5, "rtl"), (6, "rtl"), (7, "rtl"),
         (8, "rtl"), (9, "rtl"), (9, "tests")]


class _Runner:
    def run(self, kind, argv, cwd, env=None, timeout=600):
        return RunResult(0, "", "", 0.0)


@pytest.fixture
def runs(monkeypatch):
    d = ROOT / "runs" / f"_pytest_{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(gr, "RUNS", d)
    yield d
    shutil.rmtree(d, ignore_errors=True)


def _runtime(harness: str):
    cfg = gr.Config(spec_md=T1 / "spec.md", name="t1_dimmer_counter", interview="off", review="off", docs="off", harness=harness)
    return gr.new_runtime(cfg, lambda *a, **k: None, runner=_Runner())


def _role_call(rt, stage: int, role: str):
    rt.session.stage = MACHINE[stage].name
    gr.run_role(rt, role, "x", gr.role_allowed(role, stage))


def deep_agents_offers(rt, stage: int, role: str, monkeypatch) -> set[str]:
    from langchain_core.language_models.chat_models import BaseChatModel
    from langchain_core.messages import AIMessage
    from langchain_core.outputs import ChatGeneration, ChatResult
    bound: list[str] = []

    class Recorder(BaseChatModel):
        @property
        def _llm_type(self):
            return "recorder"

        def bind_tools(self, tools, **kw):
            bound.extend(t["name"] if isinstance(t, dict) else t.name for t in tools)
            return self

        def _generate(self, messages, stop=None, run_manager=None, **kw):
            return ChatResult(generations=[ChatGeneration(message=AIMessage(content="DONE"))])

    monkeypatch.setattr(gr, "chat_model", lambda *a, **k: Recorder())
    _role_call(rt, stage, role)
    return set(bound)


def claude_code_offers(rt, stage: int, role: str, monkeypatch) -> tuple[set[str], set[str]]:
    """(what the started server lists, what the command line allows)."""
    import anyio
    from mcp import Client
    from mcp.client.stdio import StdioServerParameters, get_default_environment

    from agent.claude_code_arm import arm
    plans = []
    monkeypatch.setattr(arm, "run_subagent_cc", lambda r, plan: plans.append(plan) or {})
    _role_call(rt, stage, role)
    server = arm.mcp_config(rt, plans[0])["mcpServers"][arm.MCP_NAME]
    assert server["args"][:2] == ["-m", "agent.mcp_server"]
    # the same server with the same arguments; only the access key check is stood in for, as in every test without a key
    start = "import sys, agent.access as a; a.require_or_exit = lambda *x, **k: None; from agent.mcp_server.server import main; main(sys.argv[1:])"
    env = {**get_default_environment(), **{k: v for k, v in server["env"].items() if k != "FDA_ACCESS_KEY"}}

    async def go():
        params = StdioServerParameters(command=sys.executable, args=["-c", start, *server["args"][2:]], cwd=str(ROOT), env=env)
        async with Client(params) as c:
            return {t.name for t in (await c.list_tools()).tools}
    return anyio.run(go), {i.removeprefix(f"mcp__{arm.MCP_NAME}__") for i in arm.tool_ids(plans[0])}


def test_every_stage_and_role_is_covered():
    assert set(OFFERED) == set(DEEP) == set(CASES) and all(OFFERED.values())


@pytest.mark.parametrize("stage,role", CASES)
def test_deep_agents_offers_exactly_these_tools(stage, role, runs, monkeypatch):
    got = deep_agents_offers(_runtime("deepagents"), stage, role, monkeypatch)
    assert got == {f"fda_{t}" for t in DEEP[(stage, role)]} | BUILTINS


@pytest.mark.parametrize("stage,role", CASES)
def test_the_claude_code_server_lists_exactly_these_tools(stage, role, runs, monkeypatch):
    listed, allowed = claude_code_offers(_runtime("claude_code"), stage, role, monkeypatch)
    assert listed == OFFERED[(stage, role)] == allowed


def test_a_tool_that_drops_out_of_the_registry_is_caught(runs, monkeypatch):
    from agent.core.registry import TOOLS
    monkeypatch.delitem(TOOLS, "spec_items")                     # the planted fault: the role is promised a tool that is not there
    got = deep_agents_offers(_runtime("deepagents"), 2, "tests", monkeypatch)
    assert got != {f"fda_{t}" for t in DEEP[(2, "tests")]} | BUILTINS and "fda_spec_items" not in got


def test_the_judge_is_offered_no_tool_at_all(runs, monkeypatch):
    """Brief 390's judge reads and answers. Its call, made as the run makes it, starts the model with the built-in tools off, no tool server and no
    allow-list, so it holds no write, build or board action. (Its "Verifier writes a test" step is the tests role, listed above.)"""
    from agent.claude_code_arm import arm
    from agent.graph import judge
    from agent.models import claude_cli
    rt = _runtime("claude_code")
    rt.session.stage = MACHINE[2].name
    seen = []

    def run(argv, *a, **k):
        seen.append(list(argv))
        raise RuntimeError("planted: no model in a test")
    monkeypatch.setattr(claude_cli, "run", run)
    monkeypatch.setattr(claude_cli, "available", lambda *a, **k: True)
    monkeypatch.setattr(claude_cli, "login_source", lambda *a, **k: {})         # no CLI and no token are needed: nothing is called
    monkeypatch.setattr(arm, "oauth_token", lambda: "stand-in")
    with pytest.raises(judge.NotJudged):
        judge._call(rt, "surface", "system", "user", {})
    assert len(seen) == 1
    argv = seen[0]
    assert argv[argv.index("--tools") + 1] == ""
    assert "--allowedTools" not in argv and "--mcp-config" not in argv


def test_no_role_and_no_tool_is_added_for_the_judge():
    from agent.core.registry import TOOLS
    from agent.graph.roles import EXTRA_ROLE_TOOLS, ROLE_TOOLS
    assert not [n for n in [*TOOLS, *ROLE_TOOLS, *EXTRA_ROLE_TOOLS] if "judge" in n]
