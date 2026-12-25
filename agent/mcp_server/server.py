"""The core's tools as an MCP server (stdio): the same functions the Deep Agents agent (05b) calls in-process.

    python -m agent.mcp_server --design designs/<name> --by-hand [--board nexys_a7_100t] [--hw-budget 6]

``--by-hand`` is for a person pointing their own client at a design. Without it every client call is treated as an agent run, which is refused
unless ``FDA_RUN_DIR`` names a run directory with a permission record (brief 395); the tool list is served either way.

Claude Code (05c) and anyone else's MCP client get exactly the core's tool list, schemas and refusals: a
refusal is a normal tool result with ``isError: true`` and the rule in ``structuredContent``.

Protocol: the Python MCP SDK ``mcp==2.3.0`` (pinned in pyproject.toml), whose ``LATEST_PROTOCOL_VERSION`` is
``2026-07-28``; the server speaks both that era and the legacy handshake (the SDK's dual-era loop).
Tool schemas carry ``_meta["fda/schemaVersion"]`` (``agent.core.registry.SCHEMA_VERSION``).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import anyio
import mcp_types as types
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server

from agent.core import SCHEMA_VERSION, Session, dispatch, tool_list
from agent.core.registry import TOOLS

SERVER_NAME = "fpga-design-agent-core"


def build_server(session: Session, only: set[str] | None = None) -> Server:
    """``only``: expose just these tools (05c: the stage machine's per-stage tool list); others are not listed and
    a call to one is refused like an unknown tool."""
    from flow.vendor import vendor_for_board
    vendor = vendor_for_board(getattr(session, "board", None))         # brief 352: the descriptions follow the board's vendor

    async def list_tools(ctx, params):
        return types.ListToolsResult(tools=[
            types.Tool(name=t["name"], description=t["description"], input_schema=t["inputSchema"],
                       meta={"fda/schemaVersion": t["version"]}) for t in tool_list(vendor=vendor)
            if only is None or t["name"] in only])

    async def call_tool(ctx, params):
        if only is not None and params.name not in only:
            return types.CallToolResult(content=[types.TextContent(type="text", text=f"no tool named {params.name!r}")],
                                        structured_content={"ok": False, "refused": True, "rule": "unknown-tool"},
                                        is_error=True)
        res = await anyio.to_thread.run_sync(dispatch, session, params.name, dict(params.arguments or {}))
        # Claude Code shows the model structuredContent INSTEAD of the text when there is some (a real stream shows
        # {"ok":true,...,"bytes":10424}), so the output text goes in the structured result too: without it, a
        # successful read_file, report or search_docs returned only its size (f2-stage3-io).
        structured = dict(res)
        return types.CallToolResult(content=[types.TextContent(type="text", text=res["output"])],
                                    structured_content=structured, is_error=not res["ok"])

    return Server(SERVER_NAME, version=SCHEMA_VERSION, on_list_tools=list_tools, on_call_tool=call_tool)


def sandbox_session(session: Session) -> str:
    """Brief 374: in every run the tool server's tools on model-written files (simulations, lint, formal, standards) run in the sandbox,
    as the harness's own do; without the image the server does not start, unless the run chose the host. Returns what was chosen."""
    from agent.core.runner import SandboxMissing, sandbox_runner
    from flow.softcpu import agent as soc_agent
    from flow.vhdl import design_language
    try:
        session.runner, chosen = sandbox_runner(session.design, session.root, design_language(session.design),
                                                host_reason=not soc_agent.is_guarded(session.design))
    except SandboxMissing as e:
        raise SystemExit(f"fda mcp server: {e}") from None
    session.audit.log({"event": "isolation", "runner": chosen})
    return chosen


async def serve(session: Session, only: set[str] | None = None) -> None:
    server = build_server(session, only)
    async with stdio_server() as (read, write):
        await server.run(read, write, server.create_initialization_options())


def main(argv: list[str] | None = None) -> int:
    from agent.access import require_or_exit
    require_or_exit('agent.mcp_server')
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--design", required=True, type=Path)
    ap.add_argument("--board", default="nexys_a7_100t")
    ap.add_argument("--hw-budget", type=int, default=6)
    ap.add_argument("--knowledge", type=Path, help="knowledge bank folder (default: FDA_KNOWLEDGE or the sibling checkout)")
    from agent.graph.roles import EXTRA_ROLES, ROLES
    ap.add_argument("--role", choices=[*ROLES, *EXTRA_ROLES],     # brief 376: the role tables, never a second list
                    help="05c: narrow the jail to a sub-agent role (agent.graph.roles), as the Deep Agents arm does")
    ap.add_argument("--stage", help="the stage name the session is in (policy and audit)")
    ap.add_argument("--tools", help="comma-separated tool names to expose (default: all)")
    ap.add_argument("--by-hand", action="store_true", help="you started this server yourself for your own client: there is no run and no permission "
                    "record, so tool calls meet the never-rules only (your client's own prompts decide the rest). The agent never passes this")
    a = ap.parse_args(argv)
    bank = None
    from agent.core.bank import SkillStop
    try:
        from agent.core.bank import DEFAULT_BANK, LocalBank
        bank = LocalBank(a.knowledge or DEFAULT_BANK, checked=os.environ.get("FDA_SKILL_COMPILER") != "off")
    except SkillStop:                            # brief 393: the server does not start
        raise
    except Exception as e:                       # no bank: the docs tools say so
        print(f"fda mcp server: no knowledge bank ({type(e).__name__})", file=sys.stderr)
    rd = os.environ.get("FDA_RUN_DIR")                            # brief 182: the arm names the run, so this process's tool runs leave console/<step>.log too
    # brief 395: a client of this server is a model, so it is an agent run unless a person says otherwise; a run named but not there is refused
    session = Session(design=a.design, board=a.board, bank=bank, hw_budget=a.hw_budget, agent_run=bool(rd) or not a.by_hand)
    from flow import seal
    seal.announce(session.audit)
    sandbox_session(session)
    if a.stage:
        session.stage = a.stage
    if os.environ.get("FDA_SKILL_ROUTING") in ("router",):       # brief 36, set by the arm only when the flag is on
        session.skill_routing = os.environ["FDA_SKILL_ROUTING"]
    if a.role:
        from agent.graph.roles import role_session
        session = role_session(session, a.role)
    if bank is not None and os.environ.get("FDA_SKILL_COMPILER") != "off":       # brief 393: the same admission and digests in this process
        from agent.core.skill_admission import Guard
        bank.guard = Guard.load(bank.root)                                        # SkillStop: the server does not start
        if bank.guard is not None and a.tools:
            bank.guard.role_tools[a.role or ""] = frozenset(a.tools.split(","))
    if rd and Path(rd).is_dir():
        session.permissions_run_dir = Path(rd)                    # brief 222: this process's tool calls obey the run's permission policy
        from agent.core import console
        console.install(session.runner, Path(rd), lambda: session.stage)
    anyio.run(serve, session, set(a.tools.split(",")) if a.tools else None)
    return 0


if __name__ == "__main__":
    sys.exit(main())
