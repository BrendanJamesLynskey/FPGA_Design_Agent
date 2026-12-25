"""Brief 376: the tool server starts for EVERY role. Two live runs were stopped by the harness, the second because the server's ``--role`` choices were a
hand-written list without ``firmware``. Each role in ``agent.graph.roles`` is started as the Claude Code arm starts it (a separate process, the arm's own
MCP configuration), its tools are listed, one call it may make succeeds and one it may not make is refused by the role's jail.

``test_the_server_accepts_every_role`` needs no access key (it builds the server in this process, under the suite's bypass); the child-process tests need
the key and skip without it, as ``test_mcp.py`` does."""
from __future__ import annotations

import os
import sys
from pathlib import Path
from types import SimpleNamespace

import anyio
import pytest
import yaml
from mcp import Client
from mcp.client.stdio import StdioServerParameters, get_default_environment

from agent import access
from agent.claude_code_arm import arm
from agent.core import permissions
from agent.core.session import ROOT
from agent.graph import run as gr
from agent.graph.roles import EXTRA_ROLES, ROLES, tools_of
from agent.mcp_server import server

ALL_ROLES = (*ROLES, *EXTRA_ROLES)

#: role -> (stage, flow tools the graph hands it there, an allowed write, a refused write)
CASES = {
    "clarify": (0, ("search_docs", "load_skill"), "spec.yaml", "model.py"),
    "model": (2, (), "model.py", "rtl/x.sv"),
    "tests": (2, ("search_docs", "load_skill", "spec_items", "formal"), "tests/x.py", "rtl/x.sv"),
    "rtl": (2, gr.MACHINE[2].tools, "rtl/x.sv", "tests/x.py"),
    "firmware": (2, ("compile_firmware",), "fw/main.c", "rtl/x.sv"),
    "blocktests": (2, (), "blocktests/doubler_bench.py", "rtl/x.sv"),     # brief 382 added the role (--hier on)
}


def test_every_role_has_a_case():
    assert set(CASES) == set(ALL_ROLES)


@pytest.mark.parametrize("role", ALL_ROLES)
def test_the_server_accepts_every_role(role, wd, monkeypatch):
    seen = []
    monkeypatch.setattr(server, "anyio", SimpleNamespace(run=lambda fn, *a: seen.append(a), to_thread=anyio.to_thread))
    monkeypatch.setenv("FDA_ALLOW_HOST_SANDBOX", "1")
    assert server.main(["--design", str(wd), "--role", role]) == 0
    assert seen[0][0].jail.role == role


def _plan(role: str, stage: int, flow_tools: tuple[str, ...]) -> dict:
    files = tuple(n for n in gr.FILE_TOOLS if tools_of(role) is None or n in tools_of(role))
    core = tuple(n for n in gr.role_tools(role, stage, "V2", flow_tools) if n in gr.FLOW_TOOLS)
    return {"role": role, "stage": gr.MACHINE[stage].name, "file_tools": files, "core_tools": core}


def _design(tmp_path: Path) -> Path:
    d = tmp_path / "design"
    (d / "build" / "soc").mkdir(parents=True)
    (d / "spec.yaml").write_text(yaml.safe_dump({"title": "zz376 spec"}))
    (d / "build" / "soc" / "interface.md").write_text("zz376 interface sheet\n")
    (d / "build" / "hier").mkdir()
    (d / "build" / "hier" / "current_block").write_text("doubler")           # the only bench the blocktests role may write
    return d


@pytest.mark.parametrize("role", ALL_ROLES)
def test_the_arms_own_server_process_serves_the_role(role, tmp_path):
    key = os.environ.get("FDA_ACCESS_KEY") or access.read_dotenv(access.ENV_FILE)
    if access.load_entries(None) is not None and not key:
        pytest.skip("access gate armed and no FDA_ACCESS_KEY here (a fork PR, or no .env): the server would refuse")
    stage, flow_tools, allowed, refused = CASES[role]
    plan, d = _plan(role, stage, flow_tools), _design(tmp_path)
    run_dir = tmp_path / "run"
    permissions.Policy(permissions.DEFAULT_MODE, run_dir=run_dir).save()     # brief 395: a server with no run record behind it refuses every call
    rt = SimpleNamespace(design=d, run_dir=run_dir, cfg=SimpleNamespace(board="nexys_a7_100t", skill_routing="off"))
    c = arm.mcp_config(rt, plan)["mcpServers"][arm.MCP_NAME]
    env = {**get_default_environment(), **c["env"], **({"FDA_ALLOW_HOST_SANDBOX": "1"} if os.environ.get("FDA_ALLOW_HOST_SANDBOX") == "1" else {})}
    env.pop("FDA_ACCESS_KEY", None)                  # the config holds a ${...} reference, which the claude program expands
    if key:
        env["FDA_ACCESS_KEY"] = key

    async def go():
        async with Client(StdioServerParameters(command=c["command"], args=c["args"], cwd=str(tmp_path), env=env)) as s:
            names = {t.name for t in (await s.list_tools()).tools}
            read = None
            if role == "firmware":
                read = await s.call_tool("read_file", {"path": "build/soc/interface.md"})
            ok = await s.call_tool("write_file", {"path": allowed, "content": "x = 1\n" if allowed != "spec.yaml" else "title: zz376\n"})
            no = await s.call_tool("write_file", {"path": refused, "content": "x = 1\n"})
            return names, read, ok, no

    names, read, ok, no = anyio.run(go)
    assert names == {*plan["file_tools"], *plan["core_tools"]}
    if read is not None:
        assert not read.is_error and "zz376 interface sheet" in read.content[0].text
    assert not ok.is_error, ok.content[0].text
    assert (d / allowed).is_file()
    assert no.is_error and no.structured_content["rule"] == "role", no.content[0].text
    assert not (d / refused).exists()
