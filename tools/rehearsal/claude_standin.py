"""Brief 376: a stand-in for the ``claude`` program, to rehearse a whole run of the Claude Code arm with no model call.

It takes the arguments the arm and the text calls give (``agent/models/claude_cli.py``), starts the tool server from the ``--mcp-config`` file exactly as
written there (a separate process), makes scripted tool calls over it for the role and stage the server is started with, and prints the same stream. The
stage machine, the gates, the server processes, the sandbox, the interview and the builds are the ones of a live run; only the model is missing. It shows
that the harness serves each call. It says nothing about what a model would write.

It is not run by hand: ``rehearse.py`` puts a ``claude`` wrapper for it first on PATH. The wrapper gives ``--standin-config FILE``, a JSON file:
``{"log": ..., "files": ..., "ref": ..., "questions": ..., "replies": ..., "stage9": ...}``. Every call is written to the log; an entry with ``"fault"``
is something the harness did wrong (a server that did not start, an allowed tool it does not serve, a refusal of a call the role may make).

Needs ``mcp`` and ``pyyaml``; it imports nothing of the agent, so the same stand-in rehearses any commit.
"""
from __future__ import annotations

import asyncio
import itertools
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any

VERSION = "2.1.321 (Claude Code)"
PREFIX = "mcp__fda__"
USAGE = {"input_tokens": 100, "output_tokens": 20, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0}


def opt(argv: list[str], name: str, default: str | None = None) -> str | None:
    return argv[argv.index(name) + 1] if name in argv else default


def allowed_tools(argv: list[str]) -> list[str]:
    if "--allowedTools" not in argv:
        return []
    rest = argv[argv.index("--allowedTools") + 1:]
    return [a.removeprefix(PREFIX) for a in itertools.takewhile(lambda x: not x.startswith("--"), rest)]


def emit(event: dict) -> None:
    print(json.dumps(event), flush=True)


class Log:
    def __init__(self, path: str, **base: Any):
        self.path, self.base = Path(path), base

    def __call__(self, **row: Any) -> None:
        with self.path.open("a") as f:
            f.write(json.dumps({"t": time.strftime("%T"), **self.base, **row}) + "\n")


# --- text calls (the simulated customer, the documentation step) ----------------------------------------------------------------

def text_reply(cfg: dict, system: str, user: str, log: Log) -> str:
    if "--- specification ---" in system:                               # the simulated customer
        try:
            question = json.loads(user)["question"]
        except (ValueError, KeyError, TypeError):
            question = user
        replies = {}
        for line in Path(cfg["replies"]).read_text().splitlines():
            row = json.loads(line)
            try:
                replies[json.loads(row["question"])["question"]] = row["reply"]
            except (ValueError, KeyError, TypeError):
                pass
        hit = replies.get(question)
        log(kind="text", role="oracle", question=question[:160], recorded=hit is not None,
            answer=str((hit or {}).get("answer"))[:80])
        return json.dumps(hit or {"answer": "not specified", "quote": None})
    log(kind="text", role="other", system=" ".join(system.split())[:120])
    return "DONE"


# --- scripted tool calls --------------------------------------------------------------------------------------------------------

class Turn:
    """One sub-agent turn over a live session with the tool server."""

    def __init__(self, session: Any, served: set[str], allowed: list[str], max_turns: int, log: Log):
        self.s, self.served, self.allowed, self.max_turns, self.log = session, served, allowed, max_turns, log
        self.n = 0

    async def call(self, tool: str, expect: str = "ok", **args: Any) -> str:
        """``expect``: ``ok``; ``any`` (a gate or a check may fail, the harness may not refuse it); ``refused``. Returns the output text."""
        if tool not in self.allowed:
            self.log(kind="skip", tool=tool, why="not in --allowedTools for this call")
            return ""
        if self.n >= self.max_turns - 1:
            self.log(kind="skip", tool=tool, why="max turns")
            return ""
        self.n += 1
        use = f"toolu_{os.getpid()}_{self.n}"
        emit({"type": "assistant", "message": {"id": f"msg_{os.getpid()}_{self.n}", "model": self.model, "usage": USAGE,
                                               "content": [{"type": "tool_use", "id": use, "name": PREFIX + tool, "input": args}]}})
        t0 = time.monotonic()
        try:
            res = await self.s.call_tool(tool, args)
            structured = res.structured_content or {}
            text = "\n".join(getattr(c, "text", "") for c in res.content)
            body = json.dumps(structured) if structured else text       # the real program shows the structured result when there is one
            is_error, refused = bool(res.is_error), bool(structured.get("refused"))
            rule = structured.get("rule")
        except Exception as e:                                          # noqa: BLE001 - a call the server could not answer
            body = text = f"{type(e).__name__}: {e}"
            is_error, refused, rule = True, False, "exception"
        emit({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": use, "content": body, "is_error": is_error}]}})
        fault = None
        if rule == "exception" or (refused and expect != "refused"):
            fault = f"{tool} refused or unanswered ({rule}): {' '.join(text.split())[:300]}"
        elif expect == "refused" and not refused:
            fault = f"{tool} {args.get('path')} was not refused"
        self.log(kind="call", tool=tool, arg=str(args.get("path") or args.get("kind") or args.get("until") or args.get("query") or "")[:80],
                 ok=not is_error, rule=rule, s=round(time.monotonic() - t0, 1), out=" ".join(text.split())[:400], **({"fault": fault} if fault else {}))
        return text

    async def read(self, path: str) -> str:
        return await self.call("read_file", "any", path=path, max_bytes=100000)

    async def write(self, path: str, content: str) -> None:
        await self.call("write_file", path=path, content=content)


# --- planted faults (brief 463) --------------------------------------------------------------------------------------------------

#: in order: the role that must be asked to mend it, and words its message must hold (a role that is not told cannot mend)
FAULTS = (("bench_mismatch", "tests", r"parameters the top module does not have: BAUD_DIV_CYCLES"),
          ("bench_cut", "tests", r"cut at its \d+ s wall-clock limit.*planted_failure"),
          ("program", "firmware", r"known-good program on this RTL passes.*console_tb\.|console_tb\..*known-good program on this RTL passes"))
SLOW = '''

# planted by the rehearsal: a check that fails, then a test that goes on (and says so) until the simulation is cut
# req: REQ-07
@cocotb.test()
async def planted_failure(dut):
    got, m, _ = await start(dut)
    assert False, "planted: a limit that the request does not state"


# req: REQ-07
@cocotb.test()
async def planted_long_test(dut):
    got, m, _ = await start(dut)
    for _ in range(1_000_000):
        await ClockCycles(dut.CLK100MHZ, 20_000)
        dut._log.info("still running")


# req: REQ-07,'''


class Planted:
    """The faults of a ``--faults`` rehearsal, across the calls of one run: which are mended, and whether the right role was asked and told."""

    def __init__(self, cfg: dict, argv: list[str], log: Log):
        self.on, self.log, self.file = bool(cfg.get("faults")), log, Path(cfg["log"]).with_name("faults.json")
        self.told = f"{opt(argv, '--system-prompt', '')}\n{opt(argv, '-p', '')}"
        self.state = json.loads(self.file.read_text()) if self.file.is_file() else {"mended": [], "wrote": []}

    def asked(self, role: str) -> None:
        """A stage 2 call to ``role``: its first writes the files with their faults; a later one mends the open fault, if it is the role's and it is told."""
        if not self.on:
            return
        if role not in self.state["wrote"]:
            self.state["wrote"].append(role)
        elif len(self.state["mended"]) < len(FAULTS):
            name, owner, words = FAULTS[len(self.state["mended"])]
            if role != owner:
                self.log(kind="planted", planted=name, fault=f"{name}: sent to {role}, which cannot mend it ({owner} can)")
            elif not re.search(words, self.told, re.S):
                self.log(kind="planted", planted=name, fault=f"{name}: {role} was asked and not told what is wrong")
            else:
                self.log(kind="planted", planted=name, mended_by=role)
                self.state["mended"].append(name)
        else:
            self.log(kind="planted", fault=f"{role} was asked again after every planted fault was mended")
        self.file.write_text(json.dumps(self.state))

    def file_text(self, name: str, text: str) -> str:
        """The scripted file, with the fault that is still open in it."""
        if not self.on:
            return text
        out, open_ = text, [n for n, _, _ in FAULTS if n not in self.state["mended"]]
        if name == "test_mbv_console_rtl.py" and "bench_mismatch" in open_:
            out = text.replace('parameters={"HEARTBEAT_MS": 1}', 'parameters={"HEARTBEAT_MS": 1, "BAUD_DIV_CYCLES": 16}')
        elif name == "console_tb.py" and "bench_mismatch" not in open_ and "bench_cut" in open_:
            out = text.replace("\n\n# req: REQ-07,", SLOW, 1)
        elif name == "main.c" and "program" in open_:
            out = text.replace('put_line("ERR CMD")', 'put_line("ERR CMX")')
        else:
            return text
        assert out != text, f"nothing planted in {name}"
        return out


def clarify_spec(cfg: dict, current: str, ledger: str, sub) -> str:
    """The first visit writes the scripted spec with the questions of run 1b; a later one links what the customer said that no requirement names."""
    import yaml
    if current and "requirements" in current:
        spec = yaml.safe_load(current)
    else:
        spec = yaml.safe_load(sub((Path(cfg["files"]) / "spec.yaml").read_text()))
        asked = json.loads(Path(cfg["questions"]).read_text())["questions"]
        spec["open_questions"] = [{"question": q["text"], "default": q["default"], "reason": q["reason"]} for q in asked[:9]]
    linked = {i for r in spec.get("requirements") or [] for i in (r.get("from") or [])}
    linked |= {d.get("id") for d in spec.get("declined_customer_requirements") or [] if isinstance(d, dict)}
    try:
        entries = json.loads(ledger)["entries"]
    except (ValueError, KeyError, TypeError):
        entries = []
    owed = [e for e in entries if e.get("kind") != "context" and str(e.get("source", "")).startswith("answer") and e["id"] not in linked]
    by_id = {r["id"]: r for r in spec.get("requirements") or []}
    for e in owed:
        word = e["text"].lower()
        rid = next((i for key, i in (("heartbeat", "REQ-26"), ("microsecond", "REQ-26"), ("reset", "REQ-15"), ("err arg", "REQ-22"),
                                     ("led", "REQ-18")) if key in word and i in by_id), "REQ-18")
        by_id[rid].setdefault("from", []).append(e["id"])
    return yaml.safe_dump(spec, sort_keys=False)


async def script(turn: Turn, cfg: dict, role: str, stage: str, design: str, rel: str, planted: Planted) -> None:
    files, ref, hw = Path(cfg["files"]), Path(cfg["ref"]), Path(cfg["stage9"])

    def sub(text: str) -> str:
        return text.replace("{d}", rel)

    stage2, stage9 = stage == "rtl-design-creation", stage == "configuration-and-debug"
    if stage2:
        planted.asked(role)
    await turn.call("list_files", "any", path=".")
    if role == "clarify":
        ledger = await turn.read("build/trace/customer_ledger.json")
        current = await turn.read("spec.yaml")
        await turn.read("spec.md")
        await turn.call("search_docs", "any", query="UART text console on a soft processor", k=2)
        await turn.call("load_skill", "any", sections=["spec-reading"])
        await turn.write("spec.yaml", clarify_spec(cfg, current if "requirements:" in current else "", ledger, sub))
        await turn.call("write_file", "refused", path="model.py", content="x = 1\n")
    elif role == "model":
        await turn.read("spec.yaml")
        await turn.write("model.py", sub((files / "model.py").read_text()))
        await turn.call("write_file", "refused", path="rtl/not_mine.sv", content="module x; endmodule\n")
    elif role == "tests":
        await turn.read("spec.yaml")
        if stage9:
            await turn.write("tests/test_mbv_console_hw.py", (hw / "test_mbv_console_hw.py").read_text())
        elif stage2:
            await turn.read("model.py")
            await turn.call("search_docs", "any", query="cocotb UART bench", k=2)
            await turn.call("load_skill", "any", sections=["verification"])
            await turn.call("spec_items", "any")
            for name in ("console_tb.py", "test_mbv_console_rtl.py"):
                await turn.write(f"tests/{name}", sub(planted.file_text(name, (files / "tests" / name).read_text())))
            # The scripted plan proves a parameter's default with an advisory QoR figure, which is no gate on this part (it reads
            # None and fails). The stand-in names a gate that is judged; the plan is a fixture, not something under test.
            await turn.write("verif/testplan.yaml", sub((files / "verif/testplan.yaml").read_text()).replace(
                "post_synth:post_synth_qor_assessment", "post_synth:post_synth_drc_clean"))
        await turn.call("write_file", "refused", path="rtl/not_mine.sv", content="module x; endmodule\n")
    elif role == "firmware":
        for p in ("spec.yaml", "build.yaml", "build/soc/interface.md", "build/soc/fda_soc.h"):
            await turn.call("read_file", path=p)
        for name in ("crt0.S", "main.c"):
            await turn.write(f"fw/{name}", planted.file_text(name, (ref / "fw" / name).read_text()))
        await turn.call("compile_firmware")
        await turn.call("write_file", "refused", path="rtl/not_mine.sv", content="module x; endmodule\n")
    elif role == "rtl":
        await turn.call("read_file", "any", path="spec.yaml")
        if stage == "board-and-device-planning":
            await turn.call("board_constraints", "any")
            await turn.write("architecture.yaml", sub((files / "architecture.yaml").read_text()))
            await turn.write("ARCHITECTURE.md", sub((files / "ARCHITECTURE.md").read_text()))
            await turn.write("build.yaml", sub((files / "build.yaml").read_text()))
            await turn.write("design.xdc", (ref / "design.xdc").read_text())
            await turn.call("check_constraints", "any")
            await turn.call("gates", "any", kind="architecture")
            await turn.call("search_docs", "any", query="MicroBlaze V block RAM program", k=2)
            await turn.call("load_skill", "any", sections=["clocking"])
            await turn.call("ip_lookup", "any", action="search", query="uart")
            await turn.call("gt_plan", "any")
        elif stage2:
            await turn.write("rtl/mbv_console_top.sv", (ref / "rtl/mbv_console_top.sv").read_text())
            await turn.call("lint", "any")
            await turn.call("check", "any", scope="rtl")
            await turn.call("gates", "any", kind="standards")
            await turn.call("gt_plan", "any")
        elif stage9:
            await turn.write("BRINGUP.md", (hw / "BRINGUP.md").read_text())
            await turn.write("probes.yaml", (hw / "probes.yaml").read_text())
            await turn.write("hw_checks.py", (hw / "hw_checks.py").read_text())
            built = sub((files / "build.yaml").read_text()).rstrip("\n")      # the debug build reads its probes from build.yaml
            await turn.write("build.yaml", built + f"\nprobes: {rel}/probes.yaml\n")
            await turn.call("build", "any", until="bitstream", variant="ila")
            await turn.call("gates", "any", kind="bringup_ready")
        else:                                                           # stages 3 to 8: what a model looks at there
            if stage == "constraints":
                await turn.call("board_constraints", "any")
                await turn.call("check_constraints", "any")
                await turn.call("build", "any", until="synth")          # one build through the server (the caller holds the slot)
            await turn.call("report", "any", name="timing.rpt")
            await turn.call("gates", "any", kind="stages")
            await turn.call("check", "any", scope="auto")


async def agent_turn(cfg: dict, argv: list[str], log: Log) -> None:
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    server = json.loads(Path(opt(argv, "--mcp-config")).read_text())["mcpServers"]["fda"]
    args = server["args"]
    role, stage, design = opt(args, "--role"), opt(args, "--stage"), opt(args, "--design")
    allowed, max_turns, model = allowed_tools(argv), int(opt(argv, "--max-turns", "20")), opt(argv, "--model", "claude-sonnet-5-5")
    log.base.update(role=role, stage=stage)
    env = dict(os.environ)
    env.update({k: re.sub(r"\$\{(\w+)\}", lambda m: os.environ.get(m.group(1), ""), v) for k, v in server["env"].items()})
    env.pop("CLAUDE_CODE_OAUTH_TOKEN", None)
    rel = os.path.relpath(design, env["PYTHONPATH"])
    errfile = Path(cfg["log"]).with_name("server_stderr.log")
    init = {"type": "system", "subtype": "init", "model": model, "permissionMode": "dontAsk", "claude_code_version": VERSION.split()[0],
            "apiKeySource": "none", "slash_commands": [], "skills": [], "output_style": "default"}
    started, n, t0 = False, 0, time.monotonic()
    try:
        with errfile.open("a") as err:
            params = StdioServerParameters(command=server["command"], args=args, env=env, cwd=os.getcwd())
            async with stdio_client(params, errlog=err) as (r, w):
                async with ClientSession(r, w) as session:
                    await session.initialize()
                    served = {t.name for t in (await session.list_tools()).tools}
                    started = True
                    emit({**init, "tools": sorted(PREFIX + t for t in served), "mcp_servers": [{"name": "fda", "status": "connected"}]})
                    missing = sorted(set(allowed) - served)
                    log(kind="start", served=sorted(served), allowed=allowed, **({"fault": f"allowed tools not served: {missing}"} if missing else {}))
                    turn = Turn(session, served, allowed, max_turns, log)
                    turn.model = model
                    await script(turn, cfg, role, stage, design, rel, Planted(cfg, argv, log))
                    n = turn.n
    except BaseException as e:                                          # noqa: BLE001 - anyio wraps a dead server in a group
        if not started:
            tail = " ".join(errfile.read_text().split())[-300:] if errfile.is_file() else ""
            emit({**init, "tools": [], "mcp_servers": [{"name": "fda", "status": "failed"}]})
            log(kind="server", fault=f"the tool server did not start: {type(e).__name__}: {tail}")
            time.sleep(2)                                               # the arm ends the call on the init record
        else:
            log(kind="script", fault=f"stand-in turn failed: {type(e).__name__}: {e}"[:600])
    emit({"type": "result", "subtype": "success", "is_error": False, "num_turns": n + 1, "result": "DONE",
          "usage": {**USAGE, "input_tokens": 100 * (n + 1), "output_tokens": 20 * (n + 1)}, "total_cost_usd": 0.0,
          "duration_ms": int(1000 * (time.monotonic() - t0))})


def main(argv: list[str]) -> int:
    cfg = json.loads(Path(opt(argv, "--standin-config")).read_text())
    if "--version" in argv:
        print(VERSION)
        return 0
    if argv[argv.index("--standin-config") + 2:][:2] == ["auth", "status"]:
        print(json.dumps({"loggedIn": True, "authMethod": "oauth_token", "apiProvider": "firstParty"}))
        return 0
    log = Log(cfg["log"])
    if "--mcp-config" in argv:
        asyncio.run(agent_turn(cfg, argv, log))
        return 0
    reply = text_reply(cfg, opt(argv, "--system-prompt", ""), opt(argv, "-p", ""), log)
    out = {"type": "result", "subtype": "success", "is_error": False, "num_turns": 1, "result": reply, "usage": USAGE, "total_cost_usd": 0.0}
    emit(out)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
