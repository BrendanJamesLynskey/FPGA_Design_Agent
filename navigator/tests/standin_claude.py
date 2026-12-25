"""A stand-in for the ``claude`` program, to rehearse a run started from the page without a model (brief 388).

It takes the same arguments as the arm passes, starts the tool server from the arm's own MCP configuration, writes the files of a DONOR design
(a finished design in ``designs/``) through the server's ``write_file`` tool, and prints the stream the arm reads. The role jail decides which of the
files a role may write, so nothing here chooses. It adds two open questions to ``spec.yaml`` so the interview has something to ask. It calls no model and
shows nothing about how good a model's work would be: it rehearses the plumbing (start, questions, answers, tools, gates, end page).

    python navigator/tests/standin_claude.py --install <dir> --donor designs/t1_dimmer_counter     # writes <dir>/claude
    PATH=<dir>:$PATH python -m navigator
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path

QUESTIONS = [
    {"question": "What happens if the button is pressed while the count is at its largest value?", "default": "the count wraps to zero", "reason": "the request does not say; wrapping is the usual counter"},
    {"question": "Which way round are the push buttons: pressed reads 1 or 0?", "default": "pressed reads 1", "reason": "the push buttons of this board drive 1 when pressed"},
]
SKIP = {"__pycache__", "build", ".pytest_cache"}


NOTE = """# Architecture

Stand-in rehearsal: the donor design's structure. See architecture.yaml and rtl/.

## Block diagram

```
buttons -> debounce -> counter -> LEDs, seven-segment scan
```

## Clock plan

One clock, the board oscillator.

## Pin list

As in design.xdc.
"""


def failed(res) -> bool:
    return bool(getattr(res, "is_error", getattr(res, "isError", False)))


def emit(o: dict) -> None:
    print(json.dumps(o), flush=True)


def donor_files(donor: Path) -> list[tuple[str, str]]:
    out = []
    for p in sorted(donor.rglob("*")):
        rel = p.relative_to(donor)
        if p.is_file() and not p.is_symlink() and not SKIP & set(rel.parts) and rel.as_posix() != "spec.md" and p.stat().st_size < 900_000:
            try:
                out.append((rel.as_posix(), p.read_text()))
            except UnicodeDecodeError:
                continue
    return out


def specification(donor: Path, design: Path) -> str:
    """The spec.yaml this visit writes. First visit: the donor's, with two open questions. After the interview: the answered one as it stands. Every
    statement of the request (and every answer) in the run's ledger is declined, with the reason said: the donor's spec was not written from them."""
    import yaml
    have = design / "spec.yaml"
    d = yaml.safe_load(have.read_text()) if have.is_file() else None
    if not d or "resolved_questions" not in d:
        d = yaml.safe_load((donor / "spec.yaml").read_text())
        d.pop("resolved_questions", None)
        n = int(os.environ.get("STANDIN_QUESTIONS") or 0)          # a longer interview, for the rehearsal with slots held
        d["open_questions"] = [{**QUESTIONS[0], "question": f"Point {i + 1}: {QUESTIONS[0]['question']}"} for i in range(n)] or QUESTIONS
    try:
        ids = [e["id"] for e in json.loads((design / "build" / "trace" / "customer_ledger.json").read_text())["entries"]]
    except (OSError, ValueError, KeyError, TypeError):
        ids = []
    d["declined_customer_requirements"] = [{"id": i, "reason": "stand-in rehearsal: the specification is a donor design's, not written from this request"} for i in ids]
    return yaml.safe_dump(d, sort_keys=False)


async def run_tools(mcp_file: Path, donor: Path) -> tuple[list[str], int]:
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    spec = next(iter(json.loads(mcp_file.read_text())["mcpServers"].values()))
    import os
    env = {k: os.environ.get(v[2:-1], "") if v.startswith("${") else v for k, v in spec["env"].items()}
    written, calls = [], 0
    async with stdio_client(StdioServerParameters(command=spec["command"], args=spec["args"], env=env), errlog=sys.stderr) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            names = [t.name for t in (await s.list_tools()).tools]
            emit({"type": "system", "subtype": "init", "tools": ["mcp__fda__" + n for n in names], "mcp_servers": [{"name": "fda", "status": "connected"}], "model": "stand-in"})
            if "write_file" not in names:
                return written, calls
            design = Path(spec["args"][spec["args"].index("--design") + 1])
            for rel, text in donor_files(donor):
                if rel == "spec.yaml":
                    text = specification(donor, design)
                text = text.replace(f"designs/{donor.name}/", f"{design.relative_to(donor.parents[1]).as_posix()}/") if design.is_relative_to(donor.parents[1]) else text
                got = await s.call_tool("write_file", {"path": rel, "content": text})
                calls += 1
                if not failed(got) and "refused" not in "".join(getattr(c, "text", "") for c in got.content)[:80].lower():
                    written.append(rel)
            design_has = {rel for rel, _ in donor_files(donor)}
            if "ARCHITECTURE.md" not in design_has:       # stage 1 asks for a note; a donor made before it has none
                got = await s.call_tool("write_file", {"path": "ARCHITECTURE.md", "content": NOTE})
                calls += 1
                if not failed(got):
                    written.append("ARCHITECTURE.md")
    return written, calls


def main(argv: list[str]) -> int:
    if "--install" in argv:
        d = Path(argv[argv.index("--install") + 1]).resolve()
        donor = Path(argv[argv.index("--donor") + 1]).resolve()
        d.mkdir(parents=True, exist_ok=True)
        f = d / "claude"
        f.write_text(f'#!/bin/sh\nexport STANDIN_QUESTIONS="{argv[argv.index("--questions") + 1] if "--questions" in argv else 0}"\nexec "{sys.executable}" "{Path(__file__).resolve()}" --donor "{donor}" "$@"\n')
        f.chmod(0o755)
        print(f)
        return 0
    donor = Path(argv[argv.index("--donor") + 1])
    if "--version" in argv:
        from agent.claude_code_arm.arm import PINNED_CLI
        print(f"{PINNED_CLI} (Claude Code)")
        return 0
    if "auth" in argv:
        emit({"loggedIn": True, "authMethod": "claude.ai", "subscriptionType": "max"})
        return 0
    written: list[str] = []
    calls = 0
    if "--mcp-config" in argv:
        written, calls = asyncio.run(run_tools(Path(argv[argv.index("--mcp-config") + 1]), donor))
    text = "Stand-in: wrote " + (", ".join(written) or "nothing")
    emit({"type": "assistant", "message": {"content": [{"type": "text", "text": text}], "usage": {"input_tokens": 1, "output_tokens": 1}}})
    emit({"type": "result", "subtype": "success", "is_error": False, "num_turns": 1, "result": text, "total_cost_usd": 0.0, "usage": {"input_tokens": 1, "output_tokens": 1}})
    return 0


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    sys.exit(main(sys.argv[1:]))
