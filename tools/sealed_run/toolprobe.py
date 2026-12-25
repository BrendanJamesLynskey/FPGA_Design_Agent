"""Brief 374's probe of the tools' routes (``flow/tests/soc_leak_probe.py verilog`` and ``vhdl``) inside the seal, with the tool server as its own
process. ``runner preflight --tool-probe`` copies this file into the run tree and runs it through the shim. It simulates; it makes no model call.

The probe drops the access key from the server's environment and leaves the server to read ``.env``, and a run tree has none. So the server is
started here as the Claude Code CLI starts it in a run: the CLI's environment, then the MCP config's, with ``${NAME}`` filled in from the former.
The access gate is not touched: it checks the key it is given."""
from __future__ import annotations

import contextlib
import importlib.util
import os
import sys
import tempfile
from pathlib import Path


def main() -> int:
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    spec = importlib.util.spec_from_file_location("soc_leak_probe", Path.cwd() / "flow" / "tests" / "soc_leak_probe.py")
    probe = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = probe
    spec.loader.exec_module(probe)

    @contextlib.asynccontextmanager
    async def tool_server(config: dict):
        cli = {k: os.environ[k] for k in ("PATH", "TMPDIR", "CLAUDE_CODE_TMPDIR", "XDG_CACHE_HOME", "XDG_RUNTIME_DIR", "LANG") if k in os.environ}
        env = {**cli, "HOME": tempfile.mkdtemp(), **{k: os.path.expandvars(v) for k, v in config["env"].items()}}
        params = StdioServerParameters(command=config["command"], args=config["args"], env=env, cwd=tempfile.mkdtemp())
        async with stdio_client(params) as (r, w):
            async with ClientSession(r, w) as s:
                await s.initialize()
                yield s

    probe.tool_server = tool_server
    worst = 0
    for mode in ("verilog", "vhdl"):
        sys.argv = ["soc_leak_probe", mode]
        worst = max(worst, probe.main())
    return worst


if __name__ == "__main__":
    raise SystemExit(main())
